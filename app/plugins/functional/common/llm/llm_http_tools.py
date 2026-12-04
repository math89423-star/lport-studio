"""llm_client 专用 http 工具集 —— 插件双运行面独立副本。

双面契约要求插件可在 `python -m app.plugins.<name>.plugin` 独立运行，不得依赖
后端进程，故此处持有 src/infrastructure/http/{client,detection,errors} 与
src/services/ai/{llm_config_service,llm_provider_catalog} 中本客户端所需函数的
独立副本；后端侧为规范源，改动此文件前先核对其实现是否已漂移。
"""

import os
import re
import ssl
from enum import Enum
from typing import Any, Optional

import httpx

_OP_IGNORE_UNEXPECTED_EOF = getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0)


# ── errors（副本自 functional/common/http_errors.py，规范源同 src/infrastructure/http/errors.py）──

from ..http_errors import CloudEngineError, RETRYABLE_CODES, ErrorCode


# ── detection（副本自 src/infrastructure/http/detection.py）────────────────

def is_ssl_error(exc: Exception) -> bool:
    """检测异常是否为 SSL 相关（含 httpx 0.28+ 包装的 ConnectError）。"""
    if "SSL" in type(exc).__name__ or "ssl" in str(exc).lower():
        return True
    cause = exc.__cause__ or exc.__context__
    if cause is not None:
        return is_ssl_error(cause)
    return False


def _check_api_response(response: httpx.Response, url: str) -> None:
    """校验 API 响应，检测 CDN/网关 HTML 错误页。"""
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
    """校验 LLM API 响应 —— 解析一次 JSON，返回 (parsed_json, diagnostics)。"""
    _check_api_response(response, url)

    data = response.json()
    choices = data.get("choices") or []
    if not choices:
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

    # finish_reason="content_filter" 是云端模型明确的内容政策拒绝信号，不可重试。
    if finish_reason == "content_filter":
        diagnostics["empty_content"] = True
        diagnostics["empty_cause"] = "content_moderation"
        diagnostics["retryable"] = False
        refusal_text = str(content or "").strip()
        if refusal_text:
            diagnostics["refusal_text"] = refusal_text[:500]
        return data, diagnostics

    effective_content = content if (content and str(content).strip()) else reasoning_content
    # 部分模型不设 finish_reason=content_filter，直接输出拒绝话术文本。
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


# ── client（副本自 src/infrastructure/http/client.py）──────────────────────

def sanitize_no_proxy_env() -> bool:
    """清掉 no_proxy/NO_PROXY 里会炸 httpx URL 解析的裸中括号条目（如 [::1]）。

    httpx 0.28 在 trust_env=True 时把每条 no_proxy 按 URL 建 URLPattern，
    '[::1]' 会切出 port=':1]' 抛 InvalidURL。裸 '::1' 本体保留，直连语义不变。
    幂等。
    """
    changed = False
    for var in ("no_proxy", "NO_PROXY"):
        val = os.environ.get(var)
        if not val:
            continue
        parts = [p.strip() for p in val.split(",")]
        kept = [p for p in parts if not re.fullmatch(r"\[[^\]]+\]", p)]
        if len(kept) != len(parts):
            os.environ[var] = ",".join(kept)
            changed = True
    return changed


def _build_ssl_context(verify: bool) -> ssl.SSLContext:
    """构建 SSL 上下文，兼容不规范的 TLS 服务端。"""
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if _OP_IGNORE_UNEXPECTED_EOF:
        ctx.options |= _OP_IGNORE_UNEXPECTED_EOF
    return ctx


def create_httpx_client(
    *,
    verify: bool = True,
    connect_timeout: float = 60.0,
    read_timeout: float = 600.0,
    write_timeout: float = 120.0,
    pool_timeout: float = 60.0,
    max_keepalive: int = 5,
    max_connections: int = 10,
) -> httpx.AsyncClient:
    """创建配置好 SSL 和超时的 httpx AsyncClient（LLM 客户端用）。"""
    sanitize_no_proxy_env()
    ssl_ctx = _build_ssl_context(verify)
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=write_timeout,
            pool=pool_timeout,
        ),
        limits=httpx.Limits(
            max_keepalive_connections=max_keepalive,
            max_connections=max_connections,
        ),
        verify=ssl_ctx,
        trust_env=True,
    )


# ── LLM 配置侧（副本自 src/services/ai/llm_config_service.py）──────────────

# OpenAI Responses 系 effort 五档；跟 LLM 配置走（per-config），null=不传走网关默认。
REASONING_EFFORT_LEVELS = ("minimal", "low", "medium", "high", "xhigh")


def normalize_reasoning_effort(value) -> str | None:
    """归一化 effort 档位：五档内（大小写/首尾空格容忍）返回小写，其余一律 None。"""
    if isinstance(value, str) and value.strip().lower() in REASONING_EFFORT_LEVELS:
        return value.strip().lower()
    return None


# ── opencode 网关侧（副本自 src/services/ai/llm_provider_catalog.py）────────

def opencode_auth_headers(path: str, api_key: str) -> dict:
    """opencode Go 网关鉴权头 —— 按端点不同。

    /messages（Anthropic 协议，minimax-*/qwen* 族）认 x-api-key；
    /chat/completions、/responses（OpenAI 协议）认 Authorization: Bearer。
    同一 key 在两条出路上一条通一条不通，必须按实际端点选头。
    """
    key = (api_key or "").strip()
    if not key:
        return {}
    if path == "/messages":
        return {"x-api-key": key}
    return {"Authorization": f"Bearer {key}"}
