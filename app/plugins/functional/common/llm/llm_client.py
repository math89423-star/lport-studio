"""
共享 LLM 客户端模块

负责 LLM 配置获取和 API 调用（支持纯文本和视觉模型图片输入）。
所有 visual_blueprint_system / prompt_vision / visual_blueprint_system 内各插件共用此模块。

基础设施层 —— 不包含任何业务管线逻辑。
"""

import asyncio
import logging
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


def _default_read_timeout() -> float:
    """读取超时默认值（秒）。

    云端与本地统一 300s：云端生成大 JSON（如 15 维 IR）或免费档排队时，
    单次响应常超过 120s —— 用 120s 会把「慢」误判成「挂」，触发无意义的
    整轮重试后必失败。可用环境变量 LLM_READ_TIMEOUT 覆盖。
    """
    raw = os.environ.get("LLM_READ_TIMEOUT", "").strip()
    if raw:
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
    return 300.0

# 本地引擎 provider 列表 —— 不设业务层 token 上限
_LOCAL_PROVIDERS = ("ollama", "llama", "lmstudio")

# ── LLM/VLM 提供商分类 ──────────────────────────────────────
# 与 settings_llm.py / llm_config_service.py 保持一致
# get_llm_config_options() 用于 llm_config_id 下拉框，应排除纯 VLM 提供商
# opencode 为双用 (文本 /responses//messages, 有图强制 /chat/completions), 两边都见
_VLM_PROVIDERS = {'gpt4v', 'claude', 'gemini', 'nano_banana', 'llama', 'opencode'}
_LLM_LOCAL_PROVIDERS = {'llama', 'ollama'}
_LLM_DUAL_PROVIDERS = {'opencode'}

# ── tier 检测 ──────────────────────────────────────────────
# 分界线不是云端 vs 本地，是强 vs 弱。
# 云端 GPT-5.5 Pro 和本地 70B llama 都可能走 strong；
# 云端 mini 模型和本地 Qwen3-VL-8B 都该走 lite。
# 这是一个启发式规则，用户可通过节点参数覆盖。

_LITE_MODEL_MARKERS = (
    "mini", "haiku", "flash", "nano", "tiny", "small", "lite",
    "8b", "7b", "3b", "1b", "quant", "q4", "q5", "int4",
)
_STRONG_LOCAL_MARKERS = ("70b", "405b", "command-r", "qwq", "deepseek-r1", "deepseek-v3")


def detect_tier(llm_config: Dict[str, Any]) -> str:
    """根据 provider + model name 自动判定模型 tier。

    Returns:
        "strong" — 强模型，给简洁、高层的 skill（最小脚手架）
        "lite"  — 弱模型，给完整脚手架（示例、刚性模板、防幻觉指令）
    """
    provider = (llm_config.get("provider") or "").lower()
    model = (llm_config.get("model") or "").lower()

    # 显式 lite 标记
    if any(marker in model for marker in _LITE_MODEL_MARKERS):
        return "lite"

    # 本地 provider：默认 lite，除非明确是大型模型
    if provider in _LOCAL_PROVIDERS:
        if any(marker in model for marker in _STRONG_LOCAL_MARKERS):
            return "strong"
        return "lite"

    # 云端 provider：默认 strong
    return "strong"

# 插件未声明 requested_max_tokens 时的保守安全默认值。
# 不使用「无上限」——API 层面不传 max_tokens 会退化为吃满剩余 context，
# 导致成本失控（违背 token_budget_cap 的防烧钱初衷）和本地模型卡死数分钟。
DEFAULT_REQUESTED_MAX_TOKENS = 32768


def unwrap_prompt(raw: str) -> str:
    """防御性 JSON 解包：若 LLM 返回了 {"prompt": "..."} 等单键包装，提取纯文本。

    云模型在 json_mode=False 时也可能自发输出 JSON 包装，
    Translator 节点需要纯文本流入下游引擎的 positive_prompt。
    """
    import json as _json
    s = raw.strip()
    if s.startswith("{") and s.endswith("}"):
        try:
            obj = _json.loads(s)
            if isinstance(obj, dict):
                for k in ("prompt", "text", "positive", "output", "result"):
                    v = obj.get(k)
                    if isinstance(v, str) and v.strip():
                        return v.strip()
        except (_json.JSONDecodeError, ValueError):
            pass
    return s


def resolve_max_tokens(requested: int, llm_config: Dict[str, Any]) -> int:
    """根据插件需求 + 配置预算上限，计算实际的 max_tokens。

    职责拆分：
    - requested_max_tokens：插件根据任务语义需求传递（如 intent_blueprint=6400）
    - token_budget_cap：用户在 LLM 配置中设置的云端预算上限（防烧钱）

    本地引擎不设业务层上限（真实约束在 llama-server 的 -c 参数）。
    """
    provider = (llm_config.get("provider") or "").lower()
    cap = llm_config.get("token_budget_cap")

    if provider in _LOCAL_PROVIDERS:
        # For local models, token_budget_cap configures the request value
        # (not a budget cap). Thinking models need extra room for reasoning tokens.
        if cap and cap > 0:
            return max(requested, cap)
        return requested
    if cap and cap > 0:
        effective = min(requested, cap)
        if effective < requested:
            logger.warning(
                "[LLM] %s 请求 %d token，但配置上限 %d，实际使用 %d。若输出被截断，请调高配置上限。",
                llm_config.get("model", "?"), requested, cap, effective,
            )
        return effective
    return requested


def detect_truncation(response_json: Dict[str, Any], effective_max_tokens: int,
                      requested_max_tokens: int, llm_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """检测输出是否被截断。返回结构化诊断 dict，或 None（未截断）。

    系统端只描述事实，不替插件下结论。区分三种根因：
    - reasoning_starved: 推理 token 吃掉了输出预算
    - budget_cap_clipped: 用户配置的 token_budget_cap 砍了任务需求
    - request_underestimated: 插件作者给的 requested_max_tokens 本身就估小了（或用户未调高）

    Returns:
        None 表示未截断；dict 包含 cause / finish_reason / hint 等字段。
    """
    choices = response_json.get("choices") or []
    if not choices:
        return None
    choice = choices[0]
    finish_reason = choice.get("finish_reason")
    if finish_reason != "length":
        return None

    usage = response_json.get("usage", {})
    reasoning_tokens = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)

    if reasoning_tokens and reasoning_tokens >= effective_max_tokens * 0.7:
        cause = "reasoning_starved"
        hint = (
            f"模型推理(reasoning)消耗了 {reasoning_tokens} token，留给输出的不足。"
            f"建议调高云端配置的 token_budget_cap，或降低 reasoning_effort。"
        )
    elif effective_max_tokens < requested_max_tokens:
        cause = "budget_cap_clipped"
        hint = (
            f"任务需要 {requested_max_tokens} token，但云端配置的 token_budget_cap 只有 "
            f"{effective_max_tokens}。建议在 LLM 配置里调高 token_budget_cap。"
        )
    else:
        cause = "request_underestimated"
        hint = (
            f"输出超过了本节点预设的 {requested_max_tokens} token。"
            f"→ 在本节点的「高级参数」中，把『输出 token 上限』调高后重试。"
        )

    return {
        "truncated": True,
        "cause": cause,
        "finish_reason": finish_reason,
        "effective_max_tokens": effective_max_tokens,
        "requested_max_tokens": requested_max_tokens,
        "reasoning_tokens": reasoning_tokens,
        "completion_tokens": usage.get("completion_tokens", 0),
        "hint": hint,
    }


_backend_src = Path(__file__).parent.parent.parent.parent.parent / "backend"
if str(_backend_src) not in sys.path:
    sys.path.insert(0, str(_backend_src))
try:
    from app.plugins.functional.common.llm.llm_http_tools import (
        CloudEngineError, ErrorCode, check_llm_response_v2, create_httpx_client,
        is_ssl_error, normalize_reasoning_effort, opencode_auth_headers,
    )
except ImportError:
    from functional.common.llm.llm_http_tools import (
        CloudEngineError, ErrorCode, check_llm_response_v2, create_httpx_client,
        is_ssl_error, normalize_reasoning_effort, opencode_auth_headers,
    )


def _opencode_path(model_id: str) -> str:
    """opencode-go 网关端点映射（与 Suli llm.py 同规则）。"""
    m = (model_id or "").lower()
    if m.startswith(("muse-spark", "grok-", "gpt-")):
        return "/responses"
    if m.startswith(("minimax-", "qwen")):
        return "/messages"
    return "/chat/completions"


def _opencode_headers(headers: dict) -> None:
    headers["User-Agent"] = "Mozilla/5.0 L-Port-TextWS/0.1"
    headers["x-opencode-session"] = "lport-" + uuid.uuid4().hex[:12]


def _opencode_auth(headers: dict, api_key: str, path: str) -> None:
    """按**实际端点**挂 opencode 网关鉴权头。

    /messages（minimax-*/qwen*，Anthropic 协议）只认 x-api-key；
    /responses 与 /chat/completions（OpenAI 协议）只认 Bearer。
    规则与实测表见后端 llm_provider_catalog.opencode_auth_headers（本体在本文件
    头部双路 import 的 llm_http_tools 独立副本）。
    """
    for k, v in opencode_auth_headers(path, api_key).items():
        headers[k] = v


def _normalize_opencode_response(response, path):
    """将 /responses、/messages 形状归一为 OpenAI choices 形状供下游校验。

    非 2xx（地域限制 / 凭据过期 / 鉴权失败等）原样返回：交给 check_api_response
    报出真实错误，**不抹平成「200 + 空 content + finish_reason=length」**——
    那会把 403 RegionError / 401 api_key_expired 误报成「token_budget_cap 触顶」，
    让人往 token 配置上排查，掩盖真因。
    """
    if getattr(response, "status_code", 200) >= 400:
        return response
    try:
        data = response.json()
    except Exception:
        return response
    if isinstance(data, dict) and data.get("error"):
        return response
    if path == "/responses":
        parts = []
        for item in data.get("output") or []:
            if not isinstance(item, dict):
                continue
            for c in item.get("content") or []:
                if isinstance(c, dict) and c.get("text"):
                    parts.append(c["text"])
        text = "\n".join(parts)
        # finish_reason 只按真实语义判定：空文本且确实是 max_output_tokens 截断才算 length，
        # 其余空文本标 unknown（走可重试的 generic_empty，而不是误导性的 token 触顶）。
        status = str(data.get("status") or "").lower()
        reason = str(((data.get("incomplete_details") or {}) or {}).get("reason") or "")
        if text:
            finish = "stop"
        elif status == "incomplete" and reason == "max_output_tokens":
            finish = "length"
        elif reason == "content_filter":
            finish = "content_filter"
        else:
            finish = "unknown"
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": text},
                         "finish_reason": finish}],
            "usage": data.get("usage") or {},
        })
    text = "\n".join(
        c.get("text", "") for c in data.get("content") or [] if isinstance(c, dict)
    )
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": text},
                     "finish_reason": "stop" if text else "unknown"}],
        "usage": data.get("usage") or {},
    })


class LLMClient:
    """LLM 客户端，负责配置管理和 API 调用（纯文本 + 多模态）。"""

    def __init__(self):
        self._llm_config_cache = None

    def get_llm_config_model(self):
        """获取 LLMConfig 模型（带缓存）。"""
        if self._llm_config_cache is None:
            backend_src = Path(__file__).parent.parent.parent.parent.parent / "backend"
            if str(backend_src) not in sys.path:
                sys.path.insert(0, str(backend_src))
            from src.models.config_model import LLMConfig

            self._llm_config_cache = LLMConfig
        return self._llm_config_cache

    def get_llm_config_options(self, include_vlm: bool = False) -> List[Dict[str, Any]]:
        """
        从数据库获取 LLM 配置列表作为下拉选项。

        Args:
            include_vlm: 是否包含 VLM 提供商（默认 False，仅展示 LLM 配置）。
                         视觉插件（vision_blueprint 等）应传 True。

        Returns:
            LLM 配置选项列表，格式: [{"label": "配置名称", "value": "配置ID"}]
        """
        try:
            from flask import has_app_context

            if not has_app_context():
                return [{"label": "默认配置", "value": "default"}]

            LLMConfig = self.get_llm_config_model()
            all_configs = LLMConfig.query.all()

            if not all_configs:
                return [{"label": "无可用配置", "value": ""}]

            if include_vlm:
                configs = list(all_configs)
            else:
                # 排除纯 VLM 提供商（llm_config_id 下拉框仅展示 LLM 配置）
                # 与 /api/settings/llm 保持一致的过滤规则
                configs = [
                    c for c in all_configs
                    if c.provider not in _VLM_PROVIDERS or c.provider in _LLM_LOCAL_PROVIDERS or c.provider in _LLM_DUAL_PROVIDERS
                ]

            # 激活配置排前面，非激活排后面
            active_configs = [c for c in configs if c.is_active]
            inactive_configs = [c for c in configs if not c.is_active]

            options = []
            for config in active_configs + inactive_configs:
                label = f"{config.name} ({config.provider} - {config.model_name})"
                if config.is_active:
                    label = f"★ {label}"
                options.append({"label": label, "value": str(config.id)})

            # 仅当没有任何激活配置时，才提供"未配置"选项
            if not active_configs:
                options.insert(0, {"label": "未配置（无激活配置）", "value": ""})

            return options
        except Exception as e:
            logger.error("获取 LLM 配置失败: %s", e)
            return [{"label": "默认配置", "value": "default"}]

    def get_default_llm_config_id(self) -> str:
        """返回首个激活配置的 ID，无激活配置时返回空字符串。"""
        options = self.get_llm_config_options()
        for opt in options:
            val = opt.get("value", "")
            if val and val != "default":
                return val
        return ""

    def get_vlm_config_options(self) -> List[Dict[str, Any]]:
        """获取 VLM 配置列表（含视觉模型）作为下拉选项。

        vision_blueprint / prompt_vision 等需要视觉能力的插件使用此方法。
        等价于 get_llm_config_options(include_vlm=True)。
        """
        return self.get_llm_config_options(include_vlm=True)

    def get_default_vlm_config_id(self) -> str:
        """返回首个激活的 VLM 配置 ID。"""
        options = self.get_vlm_config_options()
        for opt in options:
            val = opt.get("value", "")
            if val and val != "default":
                return val
        return ""

    def get_llm_config_from_db(self, config_id: str) -> Dict[str, Any]:
        """
        从数据库获取 LLM 配置。

        Args:
            config_id: 配置 ID

        Returns:
            LLM 配置字典，包含 api_key, base_url, model, provider 等
        """
        try:
            from flask import has_app_context

            LLMConfig = self.get_llm_config_model()

            if not has_app_context():
                raise ValueError("无法访问数据库：应用上下文不存在")

            if not config_id or config_id == "default":
                config = LLMConfig.query.filter_by(is_active=True).first()
            else:
                config = LLMConfig.query.get(int(config_id))
                # 指定 ID 不存在 → 降级到激活配置（管线节点保存的 ID 可能因配置删建而过期）
                if not config:
                    import logging as _logging
                    _logger = _logging.getLogger(__name__)
                    _logger.warning(
                        "[LLMClient] llm_config_id=%s 不存在，降级到 is_active=True",
                        config_id,
                    )
                    config = LLMConfig.query.filter_by(is_active=True).first()

            if not config:
                raise ValueError("未找到 LLM 配置")

            provider = (config.provider or "").lower()
            return {
                "api_key": config.api_key,
                "base_url": config.base_url,
                "model": config.model_name,
                "provider": provider,
                "supports_response_format": provider not in ("ollama", "lmstudio"),
                "vlm_resize_max_dim": config.vlm_resize_max_dim,
                "token_budget_cap": getattr(config, "token_budget_cap", None),
                "reasoning_effort": normalize_reasoning_effort(getattr(config, "reasoning_effort", None)),
                "llama_command": config.llama_command or "",
            }
        except Exception as e:
            raise ValueError(f"获取 LLM 配置失败: {str(e)}")

    @staticmethod
    def extract_response_text(result: Dict[str, Any]) -> str:
        """兼容 OpenAI / Ollama 原生两种 response 格式。"""
        if "message" in result and "choices" not in result:
            msg = result["message"]
            if isinstance(msg, dict):
                content = msg.get("content", "")
                return content.strip() if isinstance(content, str) else str(content)
            return str(msg).strip()

        choices = result.get("choices") or []
        if not choices:
            raise ValueError("LLM API 返回结果中缺少 choices")

        message = choices[0].get("message") or {}
        content = message.get("content", "")
        if not content or (isinstance(content, str) and not content.strip()):
            content = message.get("reasoning_content", "")

        if isinstance(content, str):
            return content.strip()

        if isinstance(content, list):
            parts: List[str] = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text") or item.get("content")
                    if isinstance(text, str):
                        parts.append(text)
            return "\n".join(parts).strip()

        return str(content).strip()

    async def call_api(
        self,
        llm_config: Dict[str, Any],
        system_prompt: str = "",
        user_prompt: str = "",
        requested_max_tokens: int = DEFAULT_REQUESTED_MAX_TOKENS,
        max_retries: int = 2,
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        read_timeout: Optional[float] = None,
        json_mode: bool = True,
        tools: Optional[List[Dict[str, Any]]] = None,
        messages: Optional[List[Dict[str, Any]]] = None,
        temperature: Optional[float] = None,
    ):
        """
        调用 LLM API 的通用方法，支持自动重试。

        Args:
            llm_config: LLM 配置字典
            system_prompt: 系统提示词（messages 参数提供时忽略）
            user_prompt: 用户提示词（messages 参数提供时忽略）
            requested_max_tokens: 插件根据任务需求请求的 token 数（如 intent_blueprint=6400）
            max_retries: 最大重试次数
            image_base64: 可选的图片 base64 编码（视觉模型）
            image_mime: 可选的图片 MIME 类型
            read_timeout: 读取超时秒数，None 则根据 provider 自动选择
            tools: 可选的 function-calling tool 定义列表（OpenAI 格式）
            messages: 可选，直接传入消息数组（用于 tool-calling 循环）
            temperature: 采样温度，None=沿用 0.2（结构化任务用）；发散类任务显式调高

        Returns:
            (text: str, truncation_info: dict | None, raw_message: dict | None)
            text: LLM 返回的文本内容
            truncation_info: 截断诊断（None=未截断），字段见 detect_truncation()
            raw_message: choices[0].message dict（含 content + tool_calls），供 chat() 内 tool loop 使用
        """
        api_key = llm_config.get("api_key", "")
        base_url = llm_config["base_url"].rstrip("/")
        model = llm_config["model"]
        provider = llm_config.get("provider", "")

        temp = 0.2 if temperature is None else max(0.0, min(2.0, float(temperature)))
        # 应用配置的 token_budget_cap（云端防烧钱），本地引擎不设限
        max_tokens = resolve_max_tokens(requested_max_tokens, llm_config)
        # 配置的 effort 档位（opencode /responses 专用，其余通道忽略）
        reasoning_effort = normalize_reasoning_effort(llm_config.get("reasoning_effort"))

        # 场景化超时：统一走 _default_read_timeout()（默认 300s，LLM_READ_TIMEOUT 可覆盖）
        if read_timeout is None:
            read_timeout = _default_read_timeout()

        if provider in ("ollama", "lmstudio", "llama"):
            http_timeout = httpx.Timeout(connect=10.0, read=read_timeout, write=30.0, pool=10.0)
        else:
            http_timeout = httpx.Timeout(connect=15.0, read=read_timeout, write=60.0, pool=15.0)

        req_headers = {"Content-Type": "application/json"}

        opencode_path = ""
        if messages is not None:
            # ── Raw messages mode (used by chat() tool-calling loop) ──
            payload_messages = messages
            if provider == "ollama":
                api_url = f"{base_url}/api/chat"
                payload = {
                    "model": model,
                    "messages": payload_messages,
                    "stream": False,
                    "keep_alive": 0,
                    "options": {"temperature": temp, "num_predict": max_tokens},
                }
            elif provider == "opencode":
                bare = re.sub(r"^opencode-go/", "", model)
                opencode_path = _opencode_path(bare)
                api_url = f"{base_url.rstrip('/')}{opencode_path}"
                if opencode_path == "/responses":
                    flat = "\n\n".join(
                        (m.get("content") if isinstance(m.get("content"), str)
                         else " ".join(
                             p.get("text", "") for p in (m.get("content") or [])
                             if isinstance(p, dict)))
                        for m in payload_messages if isinstance(m, dict)
                    )
                    payload = {"model": bare, "input": flat, "max_output_tokens": max_tokens}
                else:
                    payload = {
                        "model": bare,
                        "messages": payload_messages,
                        "temperature": temp,
                        "max_tokens": max_tokens,
                    }
                if opencode_path == "/responses" and reasoning_effort:
                    payload["reasoning"] = {"effort": reasoning_effort}
                _opencode_auth(req_headers, api_key, opencode_path)
                _opencode_headers(req_headers)
            else:
                if not base_url.endswith("/v1"):
                    base_url = f"{base_url}/v1"
                api_url = f"{base_url}/chat/completions"
                repeat_penalty = llm_config.get("repeat_penalty", None)
                payload = {
                    "model": model,
                    "messages": payload_messages,
                    "temperature": temp,
                    "max_tokens": max_tokens,
                }
                if repeat_penalty is not None:
                    payload["repeat_penalty"] = repeat_penalty
                if json_mode and llm_config.get("supports_response_format", True):
                    payload["response_format"] = {"type": "json_object"}
                if tools:
                    payload["tools"] = tools
                    payload["tool_choice"] = "auto"
                req_headers["Authorization"] = f"Bearer {api_key}" if api_key else ""
                if not req_headers["Authorization"]:
                    del req_headers["Authorization"]
        elif provider == "ollama":
            api_url = f"{base_url}/api/chat"
            payload_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            payload = {
                "model": model,
                "messages": payload_messages,
                "stream": False,
                "keep_alive": 0,
                "options": {
                    "temperature": temp,
                    "num_predict": max_tokens,
                },
            }
            if image_base64:
                payload["images"] = [image_base64]
        elif provider == "opencode":
            bare = re.sub(r"^opencode-go/", "", model)
            opencode_path = _opencode_path(bare)
            # /responses 原生模型 (muse-spark 等) 收图只认 /responses (input_image),
            # 强转 /chat/completions 会 400 ModelProtocolUnsupported (已实测)。
            # 其余路径维持原逻辑 (有图走 /chat/completions)。
            if image_base64 and image_mime and opencode_path != "/responses":
                opencode_path = "/chat/completions"
            api_url = f"{base_url.rstrip('/')}{opencode_path}"
            combined = (system_prompt + "\n\n" + user_prompt).strip()
            if opencode_path == "/responses":
                if image_base64 and image_mime:
                    payload = {"model": bare, "max_output_tokens": max_tokens,
                               "input": [{"role": "user", "content": [
                                   {"type": "input_text", "text": combined},
                                   {"type": "input_image",
                                    "image_url": f"data:{image_mime};base64,{image_base64}"},
                               ]}]}
                else:
                    payload = {"model": bare, "input": combined, "max_output_tokens": max_tokens}
                if reasoning_effort:
                    payload["reasoning"] = {"effort": reasoning_effort}
            elif opencode_path == "/messages":
                payload = {
                    "model": bare,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": combined}],
                }
            elif image_base64 and image_mime:
                payload = {
                    "model": bare,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": [
                            {"type": "image_url",
                             "image_url": {"url": f"data:{image_mime};base64,{image_base64}"}},
                            {"type": "text", "text": user_prompt},
                        ]},
                    ],
                    "temperature": temp,
                    "max_tokens": max_tokens,
                }
            else:
                payload = {
                    "model": bare,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temp,
                    "max_tokens": max_tokens,
                }
            _opencode_auth(req_headers, api_key, opencode_path)
            _opencode_headers(req_headers)
            payload_messages = []
        else:
            if not base_url.endswith("/v1"):
                base_url = f"{base_url}/v1"
            api_url = f"{base_url}/chat/completions"

            user_content: List[Dict[str, Any]] = []
            if image_base64 and image_mime:
                user_content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{image_mime};base64,{image_base64}"},
                    }
                )
            user_content.append({"type": "text", "text": user_prompt})

            payload_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ]
            payload = {
                "model": model,
                "messages": payload_messages,
                "temperature": temp,
                "max_tokens": max_tokens,
            }

            if json_mode and llm_config.get("supports_response_format", True):
                payload["response_format"] = {"type": "json_object"}

            if tools:
                payload["tools"] = tools
                payload["tool_choice"] = "auto"

            req_headers["Authorization"] = f"Bearer {api_key}" if api_key else ""
            if not req_headers.get("Authorization"):
                del req_headers["Authorization"]

        # 请求摘要日志
        sys_preview = system_prompt[:200].replace('\n', '\\n')
        user_preview = user_prompt[:300].replace('\n', '\\n')
        img_kb = len(image_base64) / 1024 if image_base64 else 0
        logger.info(
            "[LLM] ========== 请求 ==========\n"
            "  Provider: %s | Model: %s\n"
            "  URL: %s\n"
            "  MaxTokens: %d | Image: %s (%d KB)\n"
            "  SystemPrompt(%d chars): %s%s\n"
            "  UserPrompt(%d chars): %s%s",
            provider, model, api_url, max_tokens,
            bool(image_base64), img_kb,
            len(system_prompt), sys_preview, '...' if len(system_prompt) > 200 else '',
            len(user_prompt), user_preview, '...' if len(user_prompt) > 300 else '',
        )

        last_error = None
        use_verify = True
        for attempt in range(max_retries):
            try:
                logger.info("[LLM] --- 第 %d/%d 次尝试 ---", attempt + 1, max_retries)
                async with create_httpx_client(verify=use_verify) as client:
                    response = await client.post(
                        api_url,
                        headers=req_headers,
                        json=payload,
                        timeout=http_timeout,
                    )

                # 一次性解析 + 校验（不再二次 parse）
                if opencode_path in ("/responses", "/messages"):
                    response = _normalize_opencode_response(response, opencode_path)
                result, diagnostics = check_llm_response_v2(response, api_url)

                # tool_calls with empty content is valid (model chose to call a tool)
                if diagnostics.get("empty_content"):
                    raw_msg = (result.get("choices") or [{}])[0].get("message", {})
                    if raw_msg.get("tool_calls"):
                        diagnostics.pop("empty_content", None)
                        logger.info("[LLM] empty content but tool_calls present — valid tool-use response")

                # 空 content 处理：fatal 则抛异常，retryable 则交由外层重试
                if diagnostics.get("empty_content"):
                    cause = diagnostics.get("empty_cause", "generic_empty")
                    if cause == "content_moderation":
                        refusal_hint = diagnostics.get("refusal_text", "")
                        raise CloudEngineError(
                            provider="llm",
                            code=ErrorCode.CONTENT_MODERATION,
                            message=(
                                f"云端模型内容审核拒绝 (finish_reason=content_filter)。"
                                f"建议切换至本地无审查模型 (skill_tier=lite)。\n"
                                f"URL: {api_url}"
                                + (f"\n模型拒绝话术: {refusal_hint}" if refusal_hint else "")
                            ),
                            retryable=False,
                        )
                    if cause == "reasoning_starved":
                        raise CloudEngineError(
                            provider="llm",
                            code=ErrorCode.BAD_RESPONSE,
                            message=(
                                f"reasoning 吃光 token 预算 "
                                f"(reasoning={diagnostics['reasoning_tokens']}/"
                                f"total={diagnostics['completion_tokens']})。"
                                f"建议增大 token_budget_cap 或降低 reasoning_effort。\nURL: {api_url}"
                            ),
                            retryable=False,
                        )
                    if cause == "length_truncated":
                        raise CloudEngineError(
                            provider="llm",
                            code=ErrorCode.BAD_RESPONSE,
                            message=f"token_budget_cap 触顶 (finish_reason=length)，输出被截断为空。\nURL: {api_url}",
                            retryable=False,
                        )
                    # generic_empty: retryable
                    # ★ thinking 吃预算：Anthropic 协议（opencode 网关 /messages）
                    #   下模型先写 thinking 块，**thinking 与正文共用 max_tokens**。
                    #   提示词一复杂（skill 全文 + 纪律 + IR），thinking 就把预算烧光 →
                    #   HTTP 200 但只有 thinking、没有正文 → 这里报"空 content"。
                    #   判据：stop_reason=max_tokens 且 content 里只有 thinking 块。
                    #   修法：重试时把 max_tokens 放大并带上 thinking 预算提示（正文预算不变），
                    #   让 thinking 有地方烧、正文能落地。简单提示词首轮就出正文，不受影响。
                    if cause == "generic_empty" and opencode_path == "/messages":
                        _cur = int(payload.get("max_tokens", 0) or 0)
                        _want = max(_cur * 4, 4096)
                        if _want > _cur:
                            payload["max_tokens"] = _want
                            payload["thinking"] = {
                                "type": "enabled",
                                "budget_tokens": max(1024, _want // 3),
                            }
                            max_tokens = _want
                            logger.warning(
                                "[LLM] 正文为空疑似 thinking 吃满 max_tokens → 预算提到 %d 重试",
                                _want,
                            )
                    raise CloudEngineError(
                        provider="llm",
                        code=ErrorCode.BAD_RESPONSE,
                        message=f"服务端返回空 content（HTTP 200 但内容为空）\nURL: {api_url}",
                        retryable=True,
                    )

                text = self.extract_response_text(result) or ""

                # 截断检测（非空 content 但 finish_reason=length）
                truncation_info = detect_truncation(
                    result,
                    effective_max_tokens=max_tokens,
                    requested_max_tokens=requested_max_tokens,
                    llm_config=llm_config,
                )
                if truncation_info:
                    logger.warning(
                        "[LLM] 输出被截断 (cause=%s, finish_reason=%s, effective=%d, requested=%d)",
                        truncation_info["cause"], truncation_info["finish_reason"],
                        truncation_info["effective_max_tokens"], truncation_info["requested_max_tokens"],
                    )

                raw_msg = (result.get("choices") or [{}])[0].get("message", {}) or {}

                text_preview = text[:500].replace('\n', '\\n')
                # provider 常回 "tool_calls": null —— 取默认值的写法在键存在且为 null 时
                # 会拿到 None，len(None) 直接 TypeError 把整次调用打死（实测随机炸）
                tool_count = len(raw_msg.get("tool_calls") or [])
                logger.info(
                    "[LLM] ========== 响应 ==========\n"
                    "  HTTP状态: %d | 响应长度: %d chars | tool_calls: %d\n"
                    "  内容预览(%d chars): %s%s",
                    response.status_code, len(text),
                    tool_count,
                    len(text), text_preview, '...' if len(text) > 500 else '',
                )
                return text, truncation_info, raw_msg

            except httpx.ConnectError as e:
                last_error = e
                if attempt < max_retries - 1:
                    if is_ssl_error(e) and use_verify:
                        use_verify = False
                        wait_time = min((attempt + 1) * 5, 30)
                        logger.warning("SSL握手失败，%d秒后用 verify=False 重试 (尝试 %d/%d)...", wait_time, attempt + 1, max_retries)
                    else:
                        wait_time = min((attempt + 1) * 3, 30)
                        logger.warning("连接失败，%d秒后重试 (尝试 %d/%d)...", wait_time, attempt + 1, max_retries)
                    await asyncio.sleep(wait_time)
                else:
                    raise ValueError(f"网络连接失败，已重试{max_retries}次: {str(e)}")

            except httpx.TimeoutException as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait_time = min((attempt + 1) * 3, 30)
                    logger.warning("请求超时，%d秒后重试 (尝试 %d/%d)...", wait_time, attempt + 1, max_retries)
                    await asyncio.sleep(wait_time)
                else:
                    raise ValueError(f"请求超时，已重试{max_retries}次: {str(e)}")

            except (httpx.NetworkError, httpx.ProtocolError) as e:
                # 传输层瞬断（连接被对端断开 / 协议错误，典型报文
                # "Server disconnected without sending a response."）。
                # 这不是内容/审核问题，是网络抖动 → 与连接失败、超时同口径重试。
                # 实测：网关偶发断连会让整个节点直接失败（漫画链里一格就空了），
                # 而同一类风险（ReadTimeout）本来就在重试，漏掉它属于口径不一致。
                last_error = e
                if attempt < max_retries - 1:
                    wait_time = min((attempt + 1) * 3, 30)
                    logger.warning(
                        "连接被中断（%s），%ds 后重试 %d/%d...",
                        type(e).__name__, wait_time, attempt + 1, max_retries,
                    )
                    await asyncio.sleep(wait_time)
                else:
                    raise ValueError(f"连接被中断，已重试{max_retries}次: {str(e)}")

            except CloudEngineError as e:
                last_error = e
                if e.retryable and attempt < max_retries - 1:
                    wait = min((attempt + 1) * 3, 30)
                    logger.warning("[LLM] %s (retryable)，%ds 后重试 %d/%d",
                                   e.code.value, wait, attempt + 1, max_retries)
                    await asyncio.sleep(wait)
                else:
                    raise

            except Exception as e:
                if is_ssl_error(e) and use_verify:
                    use_verify = False
                    last_error = e
                    if attempt < max_retries - 1:
                        wait_time = min((attempt + 1) * 5, 30)
                        logger.warning("SSL连接失败，%d秒后用 verify=False 重试 (尝试 %d/%d)...", wait_time, attempt + 1, max_retries)
                        await asyncio.sleep(wait_time)
                    else:
                        raise ValueError(f"SSL连接失败，已重试{max_retries}次: {str(e)}")
                else:
                    raise

        if last_error:
            raise ValueError(f"API 调用失败: {str(last_error)}")

    async def chat(
        self,
        system: str,
        user: str,
        llm_config: Optional[Dict[str, Any]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_executor=None,
        *,
        max_turns: Optional[int] = None,
        max_tool_calls: Optional[int] = None,
        requested_max_tokens: int = DEFAULT_REQUESTED_MAX_TOKENS,
        read_timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Higher-level chat interface used by the dual-node pipeline.

        Wraps call_api() with a simpler signature. Returns a dict with
        'content' key for compatibility with the plugin contract.

        Tool calling (MCP): when tools + tool_executor are provided,
        performs a tool-use loop (default 5 turns, configurable via
        LLM_TOOL_MAX_TURNS env var or max_turns parameter).

        Runtime tool budget: max_tool_calls limits total tool calls across
        all turns (not per-turn). When exceeded, the loop is terminated and
        the model is forced to produce final output. For lite tier this
        should be set to 3.

        tool_status values:
          - "disabled": no tools provided
          - "unsupported_provider": provider doesn't support tools
          - "not_requested": model answered directly without tools
          - "used": tools used, final answer after tool results
          - "exhausted": tool loop hit max_turns without conclusion
          - "exhausted_fallback": exhausted → clean retry succeeded
          - "budget_exhausted": runtime tool budget enforced, blocked further calls
        """
        import json as _json
        import os as _os

        if not llm_config:
            llm_config = self.get_llm_config_from_db("")

        if not tools or not tool_executor:
            text, _truncation, _raw_msg = await self.call_api(
                llm_config=llm_config,
                system_prompt=system,
                user_prompt=user,
                requested_max_tokens=requested_max_tokens,
                read_timeout=read_timeout,
            )
            return {"content": text, "tool_status": "disabled"}

        # ── Tool-calling loop ──
        provider = (llm_config.get("provider") or "").lower()
        if provider in ("ollama", "opencode"):
            logger.warning("[LLM] chat() tools not supported for %s provider, falling back", provider)
            text, _truncation, _raw_msg = await self.call_api(
                llm_config=llm_config,
                system_prompt=system,
                user_prompt=user,
                requested_max_tokens=requested_max_tokens,
                read_timeout=read_timeout,
            )
            return {"content": text, "tool_status": "unsupported_provider"}

        # Resolve max_turns: explicit param > env var > default (5)
        if max_turns is None:
            env_val = _os.environ.get("LLM_TOOL_MAX_TURNS", "")
            if env_val.strip():
                try:
                    max_turns = int(env_val.strip())
                except ValueError:
                    max_turns = 5
            else:
                max_turns = 5

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        content = ""
        tool_status = "not_requested"
        tool_calls_count = 0
        blocked_tool_call_count = 0
        tool_budget_enforced_by_runtime = False
        for turn in range(max_turns):
            # ── Runtime tool budget check (before API call) ──
            if max_tool_calls is not None and tool_calls_count >= max_tool_calls:
                # Budget already exhausted in previous turn — should not reach
                # here normally (loop breaks after exhaustion), but guard against
                # edge case where max_turns allows another iteration.
                blocked_tool_call_count += 1
                logger.warning(
                    "[LLM] chat() turn %d: tool budget already exhausted (%d >= %d), blocking",
                    turn + 1, tool_calls_count, max_tool_calls,
                )
                break

            text, _truncation, raw_msg = await self.call_api(
                llm_config=llm_config,
                messages=messages,
                tools=tools,
                json_mode=False,  # tool_choice vs json_object conflict
            )

            tool_calls = raw_msg.get("tool_calls") or []

            if not tool_calls:
                content = text
                tool_status = "used" if turn > 0 else "not_requested"
                break

            # ── Count tool calls and check budget BEFORE execution ──
            new_count = tool_calls_count + len(tool_calls)
            if max_tool_calls is not None and new_count > max_tool_calls:
                # Partial: execute only enough to reach budget, block the rest
                budget_remaining = max_tool_calls - tool_calls_count
                if budget_remaining > 0:
                    # Execute only the first budget_remaining tool calls
                    executable_calls = tool_calls[:budget_remaining]
                    blocked_calls = tool_calls[budget_remaining:]
                    blocked_tool_call_count += len(blocked_calls)
                    logger.warning(
                        "[LLM] chat() turn %d: tool budget exceeded — executing %d, blocking %d "
                        "(total %d/%d)",
                        turn + 1, len(executable_calls), len(blocked_calls),
                        tool_calls_count + len(executable_calls), max_tool_calls,
                    )
                    tool_calls = executable_calls
                    tool_budget_enforced_by_runtime = True
                else:
                    # budget_remaining == 0 — block all calls
                    blocked_tool_call_count += len(tool_calls)
                    logger.warning(
                        "[LLM] chat() turn %d: tool budget fully exhausted — blocking %d calls",
                        turn + 1, len(tool_calls),
                    )
                    tool_budget_enforced_by_runtime = True
                    # Don't execute any tools; force clean final output below
                    tool_calls = []

            tool_calls_count += len(tool_calls)
            logger.info(
                "[LLM] chat() turn %d/%d: %d tool_calls — %s",
                turn + 1, max_turns, len(tool_calls),
                ", ".join(tc.get("function", {}).get("name", "?") for tc in tool_calls),
            )

            # Append assistant message with tool_calls
            assistant_msg: Dict[str, Any] = {"role": "assistant"}
            if raw_msg.get("content"):
                assistant_msg["content"] = raw_msg["content"]
            assistant_msg["tool_calls"] = tool_calls
            messages.append(assistant_msg)

            # Execute tools and append results
            for tc in tool_calls:
                tc_id = tc.get("id", "")
                func = tc.get("function", {})
                func_name = func.get("name", "")
                try:
                    func_args = _json.loads(func.get("arguments", "{}"))
                except (_json.JSONDecodeError, ValueError):
                    func_args = {}
                try:
                    result = tool_executor(func_name, func_args)
                except Exception as e:
                    result = _json.dumps({"error": str(e)}, ensure_ascii=False)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_id,
                    "content": result if isinstance(result, str) else _json.dumps(result, ensure_ascii=False),
                })

            # ── Runtime tool budget exhaust check ──
            if max_tool_calls is not None and tool_calls_count >= max_tool_calls:
                # Budget exhausted — append instruction to produce final JSON,
                # then do one clean call (no tools) to get final output.
                logger.warning(
                    "[LLM] chat() tool budget exhausted (%d >= %d), forcing final JSON output",
                    tool_calls_count, max_tool_calls,
                )
                tool_status = "budget_exhausted"
                tool_budget_enforced_by_runtime = True
                messages.append({
                    "role": "user",
                    "content": (
                        "Tool call budget exhausted. You have used all "
                        f"{max_tool_calls} allowed tool calls. "
                        "Output the final JSON result NOW. Do NOT request more tools. "
                        "If anything is still uncertain, mark it in miss_tags, "
                        "uncertain_tags, or dropped_inferred_details and set "
                        "diagnostics.verification_uncertain=true. "
                        "Output ONLY valid JSON, no markdown, no explanation."
                    ),
                })
                text, _truncation, raw_msg = await self.call_api(
                    llm_config=llm_config,
                    messages=messages,
                    json_mode=True,
                )
                # Check if LLM still tried to call tools
                still_tool_calls = raw_msg.get("tool_calls") or []
                if still_tool_calls:
                    blocked_tool_call_count += len(still_tool_calls)
                    logger.warning(
                        "[LLM] chat() LLM attempted %d tool calls after budget exhaust — blocked",
                        len(still_tool_calls),
                    )
                content = text
                # Break out of the turn loop — we already have final content
                return {
                    "content": content,
                    "tool_status": tool_status,
                    "exhausted": False,
                    "max_turns": max_turns,
                    "fallback_used": False,
                    "tool_calls_count": tool_calls_count,
                    "blocked_tool_call_count": blocked_tool_call_count,
                    "tool_budget_enforced_by_runtime": tool_budget_enforced_by_runtime,
                    "max_tool_calls": max_tool_calls,
                }

        else:
            # Loop exhausted without final text — model kept calling tools
            # without conclusion. Mark as exhausted, then retry with clean
            # system+user only, no tools, no tool history.
            logger.warning(
                "[LLM] chat() tool loop exhausted (%d turns), retrying clean (no tools/history)",
                max_turns,
            )
            tool_status = "exhausted"
            clean_messages = [m for m in messages if m.get("role") in ("system", "user")]
            text, _truncation, _raw_msg = await self.call_api(
                llm_config=llm_config,
                messages=clean_messages,
                json_mode=True,
            )
            return {
                "content": text,
                "tool_status": "exhausted_fallback",
                "exhausted": True,
                "max_turns": max_turns,
                "fallback_used": True,
                "tool_calls_count": tool_calls_count,
                "blocked_tool_call_count": blocked_tool_call_count,
                "tool_budget_enforced_by_runtime": tool_budget_enforced_by_runtime,
                "max_tool_calls": max_tool_calls,
            }

        return {
            "content": content,
            "tool_status": tool_status,
            "exhausted": False,
            "max_turns": max_turns,
            "fallback_used": False,
            "tool_calls_count": tool_calls_count,
            "blocked_tool_call_count": blocked_tool_call_count,
            "tool_budget_enforced_by_runtime": tool_budget_enforced_by_runtime,
            "max_tool_calls": max_tool_calls,
        }
