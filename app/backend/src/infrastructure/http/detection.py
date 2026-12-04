"""SSL 错误检测 + CDN/网关 HTML 响应检测 + LLM empty-content 检测。

is_ssl_error: 递归遍历 __cause__/__context__ 链，兼容 httpx 0.28+ 包装。
check_api_response: 检测 HTTP 200 + HTML error page（CDN 回源失败常见场景）。
check_llm_response_v2: 扩展 check_api_response，返回 (parsed_json, diagnostics_dict)，LLM 内容问题不抛异常。
"""

import httpx


def is_ssl_error(exc: Exception) -> bool:
    """检测异常是否为 SSL 相关（含 httpx 0.28+ 包装的 ConnectError）。

    httpx 0.28+ 可能将 ssl.SSLError 包装为 httpx.ConnectError，
    此时异常名不含 "SSL"，但 __cause__ / __context__ 链中有 SSL 异常。
    """
    if "SSL" in type(exc).__name__ or "ssl" in str(exc).lower():
        return True
    cause = exc.__cause__ or exc.__context__
    if cause is not None:
        return is_ssl_error(cause)
    return False


def check_api_response(response: httpx.Response, url: str) -> None:
    """校验 API 响应，检测 CDN/网关 HTML 错误页。

    某些 CDN (Cloudflare / 阿里云 CDN / 腾讯云 CDN) 在源站超时时
    会返回 HTTP 200 + HTML 错误页，而非标准 HTTP 错误码。
    """
    from .errors import CloudEngineError, ErrorCode

    content_type = response.headers.get("content-type", "")
    body = response.text[:1000]

    if response.status_code != 200 and "text/html" in content_type:
        raise CloudEngineError(
            provider="http",
            code=ErrorCode.CDN_HTML_RESPONSE,
            message=(
                f"API returned {response.status_code} HTML error page "
                f"(possible CDN/gateway origin failure)\nURL: {url}"
            ),
            status_code=response.status_code,
        )

    if "text/html" in content_type:
        snippet = body[:500]
        cdn_hints = []
        if "CDN" in body or "cdn" in body:
            cdn_hints.append("CDN error page")
        if "源服务器" in body or "源站" in body or "origin" in body.lower():
            cdn_hints.append("origin unreachable")
        if "回源" in body:
            cdn_hints.append("origin fetch failed")
        hint = " / ".join(cdn_hints) if cdn_hints else "gateway error"
        raise CloudEngineError(
            provider="http",
            code=ErrorCode.CDN_HTML_RESPONSE,
            message=(
                f"API returned HTML instead of JSON ({hint})\n"
                f"URL: {url}\n{snippet}"
            ),
            status_code=response.status_code,
        )


def check_llm_response_v2(response: httpx.Response, url: str):
    """校验 LLM API 响应 —— 解析一次 JSON，返回 (parsed_json, diagnostics)。

    HTTP 层错误（非 200 / CDN HTML 回源错误）仍抛 CloudEngineError。
    LLM 内容层问题不再内部 throw，而是通过 diagnostics dict 透传给上层决策。

    Returns:
        (parsed_json: dict, diagnostics: dict)
        diagnostics 字段：
        - choices_present: bool
        - empty_content: bool
        - empty_cause: "reasoning_starved" | "length_truncated" | "generic_empty" | None
        - finish_reason: str | None
        - reasoning_tokens: int
        - completion_tokens: int
        - retryable: bool（仅当 empty_content=True 时有效）
    """
    from .errors import CloudEngineError, ErrorCode

    check_api_response(response, url)

    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        # Surface the upstream error body so non-200 rejections
        # (e.g. llama-server 400) are diagnosable instead of being
        # silently swallowed as "missing choices".
        status = response.status_code
        body_preview = response.text[:1200]
        server_error = data.get("error", {})
        server_msg = ""
        if isinstance(server_error, dict):
            server_msg = server_error.get("message", "")
        elif isinstance(server_error, str):
            server_msg = server_error
        detail = (
            f"HTTP {status}, 响应缺少 choices 字段\n"
            f"URL: {url}\n"
            f"server_error: {server_msg}\n"
            f"response_body_preview: {body_preview}"
        )
        raise CloudEngineError(
            provider="llm",
            code=ErrorCode.BAD_RESPONSE,
            message=detail,
            retryable=True,
        )

    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content", "")
    # Some models (Qwen3 Instruct via llama.cpp) emit all text into
    # reasoning_content even when reasoning_budget=0. Fall back.
    reasoning_content = message.get("reasoning_content", "")
    finish_reason = choice.get("finish_reason")
    usage = data.get("usage", {})
    reasoning_tokens = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)

    diagnostics = {
        "choices_present": True,
        "empty_content": False,
        "empty_cause": None,
        "finish_reason": finish_reason,
        "reasoning_tokens": reasoning_tokens,
        "completion_tokens": completion_tokens,
        "retryable": False,
    }

    # ── content_filter 检测（OpenAI / DeepSeek 内容审核拒绝）──
    # finish_reason="content_filter" 是云端模型明确的内容政策拒绝信号。
    # 不论 content 是否为空（有些模型会输出拒绝话术如"抱歉，我无法..."），
    # 这都是不可重试的外部审核拒绝，必须与 generic_empty 区分开。
    if finish_reason == "content_filter":
        diagnostics["empty_content"] = True
        diagnostics["empty_cause"] = "content_moderation"
        diagnostics["retryable"] = False
        # 如果模型输出了拒绝话术文本，保留以便上层诊断
        refusal_text = str(content or "").strip()
        if refusal_text:
            diagnostics["refusal_text"] = refusal_text[:500]
        return data, diagnostics

    effective_content = content if (content and str(content).strip()) else reasoning_content
    # ── 拒绝话术文本检测（部分模型不设 finish_reason=content_filter，直接输出拒绝文本）──
    _refusal_patterns = [
        "抱歉，我无法", "对不起，我无法", "我不能", "我无法满足",
        "I cannot", "I'm unable to", "I am unable to",
        "content policy", "content moderation", "安全政策",
        "不符合", "违反", "violates", "inappropriate",
        "not able to", "can't fulfill", "cannot fulfill",
    ]
    if effective_content and str(effective_content).strip():
        text_lower = str(effective_content).lower()
        for pat in _refusal_patterns:
            if pat.lower() in text_lower:
                diagnostics["empty_content"] = True
                diagnostics["empty_cause"] = "content_moderation"
                diagnostics["retryable"] = False
                diagnostics["refusal_text"] = str(effective_content).strip()[:500]
                return data, diagnostics

    if not effective_content or not str(effective_content).strip():
        diagnostics["empty_content"] = True
        if reasoning_tokens > 0 and completion_tokens > 0 and reasoning_tokens >= completion_tokens * 0.9:
            diagnostics["empty_cause"] = "reasoning_starved"
            diagnostics["retryable"] = False
        elif finish_reason == "length":
            diagnostics["empty_cause"] = "length_truncated"
            diagnostics["retryable"] = False
        else:
            diagnostics["empty_cause"] = "generic_empty"
            diagnostics["retryable"] = True

    return data, diagnostics
