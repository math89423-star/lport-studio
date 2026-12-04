# backend/app/services/ai/llm_service.py

import threading
import uuid
from dataclasses import dataclass, field

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, SystemMessagePromptTemplate, HumanMessagePromptTemplate
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from pydantic import ValidationError
from openai import BadRequestError
from typing import List, Dict, Optional, Any, Union, Callable

# 多模态消息 content 类型: 纯文本 str 或 OpenAI vision content block 列表
# LangChain HumanMessage/AIMessage 原生接受两种格式, 此处收敛为精确联合类型
# 例: "hello" 或 [{"type":"text","text":"..."}, {"type":"image_url","image_url":{...}}]
MessageContent = Union[str, List[Dict[str, Any]]]

from src.core.config import Config
from src.models.config_model import LLMConfig
from src.models.agent_contracts import AgentResponseGateway
from src.utils.logger import global_logger
import json
import re
import httpx

# Anthropic 原生支持 (prompt caching via cache_control: ephemeral)
try:
    from langchain_anthropic import ChatAnthropic
    _HAS_ANTHROPIC = True
except ImportError:
    ChatAnthropic = None  # type: ignore
    _HAS_ANTHROPIC = False


# ═══════════════════════════════════════════════════════════════════════════
# 8B 工具精简: 本地小模型仅保留核心高频工具, 移除低频/重载/需强推理的
# 工具 (全量库 search_all_*、verify_artist_training、intent 创作工具
# craft_*/expand_intent/analyze_image、lookup_prompt_craft 等)。
# 工具数从 22→~11, 大幅降低 8B 工具选择噪音。
# ═══════════════════════════════════════════════════════════════════════════

# 每个域的核心工具子集 (≤10, 超出部分直接移除)
_LITE_CORE_TOOLS: dict[str, set[str]] = {
    "pipeline": {
        "search_artists", "get_artist_info",
        "search_danbooru_tags", "lookup_tag_info",
        "lookup_character", "search_franchise",
        "list_available_models", "get_canvas_state",
        "web_search", "fetch_webpage",
        "lookup_param_knowledge",
    },
    "creative": {
        "search_artists", "get_artist_info",
        "search_danbooru_tags", "lookup_tag_info",
        "lookup_character", "search_franchise",
        "list_available_models", "list_available_templates",
        "web_search", "fetch_webpage",
        "lookup_param_knowledge",
    },
    "query": {
        "web_search",
        "fetch_webpage",
        "search_danbooru_tags", "lookup_tag_info",
        "search_all_danbooru_tags",
        "search_artists", "get_artist_info",
        "lookup_character", "search_franchise",
        "verify_tag",
    },
}


def _adapt_tools_for_lite(tools: list, domain: str = "pipeline", ir_confirm_granted: bool = False) -> list:
    """对本地小模型 (8B) 精简工具集, 仅保留核心高频工具。

    8B 模型工具选择准确率与工具数呈反比 — 22 工具时频繁误选/滥调。
    移除低频/重载/需要强推理的工具, 保留 ~11 个核心高频工具。

    移除策略 (按域):
      - 全量库工具 (search_all_*, verify_artist_training): 8B 不擅级联判断
      - intent 创作工具 (expand_intent/analyze_image/craft_*): 8B prompt 已禁调
        (例外: /draw 命令已授权时 ir_confirm_granted=True, 保留 expand_intent + analyze_image)
      - lookup_prompt_craft: 8B 凭模型知识覆盖提示词工艺
      - verify_tag: search + lookup_tag_info 可覆盖
    """
    core_names = _LITE_CORE_TOOLS.get(domain, set())

    # /draw 命令显式授权 → 保留意图创作工具 (8B 被指示直接调 expand_intent/analyze_image)
    if ir_confirm_granted and domain == "creative":
        core_names = core_names | {"expand_intent", "analyze_image"}

    kept = []
    for tool in tools:
        tname = getattr(tool, "name", "?")
        if tname in core_names:
            kept.append(tool)

    return kept


# ═══════════════════════════════════════════════════════════════════════════
# Prompt 缓存优化 (Tealc 两段式缓存 — L-Port 适配)
# ═══════════════════════════════════════════════════════════════════════════
# L-Port 已具备缓存友好的消息结构:
#   - system_prompt = Layer 1 (纯静态, 跨轮次不变)
#   - messages 前缀 = CONDITION 块 + Layer 2 (准静态, 同意图稳定)
#   - messages 后缀 = 历史 + Layer 3 (每轮变化的动态部分)
# 此结构天然适配 DeepSeek/OpenAI 的自动前缀缓存。
#
# 对于 Anthropic 原生 API (ChatAnthropic, 需 langchain_anthropic 安装):
#   可在 system message 内容块上设置 cache_control={"type": "ephemeral"}
#   实现 ~90% 的静态前缀 token 成本减免。
#   当前 L-Port 走 ChatOpenAI 兼容层, Anthropic cache_control 不可用。
#   当项目迁移至 ChatAnthropic 或通过支持 Anthropic 扩展的代理时,
#   调用 _apply_anthropic_cache_control() 激活原生缓存。


def _apply_anthropic_cache_control(chat_messages: list) -> None:
    """对 Anthropic 原生 API 的 system message 添加 cache_control=ephemeral。

    Tealc 两段式缓存模式:
      - System prompt (Layer 1 静态规范) 标记为 ephemeral 缓存
      - 后续消息 (历史/Layer 3 动态状态) 不带缓存标记
      - Anthropic API 自动缓存前缀至 cache_control 断点, 命中后成本 ~10%

    仅在 ChatAnthropic 实例下调用 (ChatOpenAI 兼容层不支持此功能)。

    Args:
        chat_messages: LangChain 消息列表, 第一条必须为 SystemMessage。
    """
    if not chat_messages:
        return
    from langchain_core.messages import SystemMessage

    first = chat_messages[0]
    if not isinstance(first, SystemMessage):
        return

    content = first.content
    if isinstance(content, str):
        # 将纯文本 system prompt 包装为带缓存标记的 content block
        chat_messages[0] = SystemMessage(content=[
            {"type": "text", "text": content, "cache_control": {"type": "ephemeral"}},
        ])
        global_logger.debug(
            f"📦 [Anthropic Cache] system prompt 已标记 cache_control=ephemeral "
            f"({len(content)} chars)"
        )


def _log_cache_prefix_size(system_prompt: str, messages: list) -> None:
    """记录缓存前缀的 token 估算 (可观测性 — 不修改行为)。"""
    from src.services.ai.token_counter import count_text_tokens

    sp_tokens = count_text_tokens(system_prompt)
    # CONDITION 块 + Layer 2 作为消息前缀 (位于历史之前)
    prefix_msg_tokens = 0
    for m in messages[:5]:  # 前 5 条通常是 condition + layer2
        content = m.get("content", "") if isinstance(m, dict) else ""
        if isinstance(content, str):
            prefix_msg_tokens += count_text_tokens(content)

    cacheable = sp_tokens + prefix_msg_tokens
    global_logger.debug(
        f"📦 [Cache] 缓存前缀估算: system_prompt={sp_tokens}t | "
        f"msg_prefix≈{prefix_msg_tokens}t | cacheable≈{cacheable}t"
    )


@dataclass
class ChatResult:
    """LLM 闲聊调用结果，含 token 统计与缓存命中。

    input_tokens / output_tokens: 本地 tiktoken 估算 (始终可用, 作为 fallback)。
    api_input_tokens / api_output_tokens: API 响应中实际报告的 prompt_tokens /
        completion_tokens。为 0 时表示 API 未返回 usage (罕见), 调用方应退用估算值。
    """
    reply: str
    input_tokens: int
    output_tokens: int
    prompt_cache_hit_tokens: int = 0
    prompt_cache_miss_tokens: int = 0
    api_input_tokens: int = 0    # API 实际报告的 prompt_tokens
    api_output_tokens: int = 0   # API 实际报告的 completion_tokens
    search_results: list[dict[str, str]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    # tool_results: 本轮 function calling 中每个工具调用的原始返回文本。
    # 供后置来源校验 (_strip_unsourced_claims) 做差集匹配。
    tool_fallback: bool = False  # True 表示 tools 不可用，已降级为纯文本对话

TAG_SYSTEM_TEMPLATE = """You are an AI data clustering expert.
Your task is to extract 3 to 5 highly accurate semantic clustering tags from the user's stable diffusion prompt.
Output ONLY a valid JSON array of strings, for example: ["Cyberpunk", "1girl", "Neon Lights"]. Do not output any markdown formatting."""

# ── LLM 调用常量 ──
_DEFAULT_TIMEOUT = 90            # LLM HTTP 请求超时 (秒)
_SCHEMA_MAX_RETRIES = 2          # schema 强约束调用最大重试次数
_MAX_TOOL_ROUNDS = 20            # 工具调用最大轮次 (Full 云端)
_LOG_RESPONSE_PREVIEW_LEN = 300  # 异常日志中原始响应预览长度 (字符)
_LOG_REPLY_PREVIEW_LEN = 500     # 正常日志中回复预览长度 (字符)
_VLM_TEMPERATURE = 0.3           # VLM 调用默认 temperature
_FALLBACK_MODEL = "gpt-3.5-turbo"       # get_llm() 无法推断模型时的兜底
_DUMMY_API_KEY = "dummy_empty_key"      # API key 为空时的哨兵值


def _extract_usage_metadata(response) -> dict[str, int]:
    """从 LangChain AIMessage 响应中提取 API 实际报告的用量与缓存命中。

    覆盖三家 provider 的字段差异:
      - DeepSeek: prompt_cache_hit_tokens / prompt_cache_miss_tokens
      - OpenAI:   prompt_tokens_details.cached_tokens (仅命中, miss 由 prompt-cached 推导)
      - Anthropic (OpenAI 兼容代理): cache_read_input_tokens / cache_creation_input_tokens

    LangChain 透传路径 (按优先级):
      1. usage_metadata (langchain-openai >= 0.2 归一化格式)
      2. response_metadata["token_usage"] (原始 OpenAI-format dict)

    Returns:
        {"input_tokens": int, "output_tokens": int,
         "cache_hit_tokens": int, "cache_miss_tokens": int}
        所有字段默认 0, 不存在时不抛异常。
    """
    result = {"input_tokens": 0, "output_tokens": 0,
              "cache_hit_tokens": 0, "cache_miss_tokens": 0}

    try:
        # ── 路径 1: usage_metadata (langchain-openai >= 0.2 归一化) ──
        usage = getattr(response, "usage_metadata", None)
        if usage and isinstance(usage, dict):
            result["input_tokens"] = usage.get("input_tokens", 0) or 0
            result["output_tokens"] = usage.get("output_tokens", 0) or 0

            # OpenAI 归一化: input_token_details.cache_read
            details = usage.get("input_token_details", {}) or {}
            cache_read = details.get("cache_read", 0) or 0
            if cache_read:
                result["cache_hit_tokens"] = int(cache_read)
                result["cache_miss_tokens"] = max(
                    0, result["input_tokens"] - cache_read
                )

            # DeepSeek 归一化 (或原始字段被 LangChain 透传)
            if not result["cache_hit_tokens"]:
                hit = usage.get("prompt_cache_hit_tokens", 0) or 0
                miss = usage.get("prompt_cache_miss_tokens", 0) or 0
                if hit or miss:
                    result["cache_hit_tokens"] = int(hit)
                    result["cache_miss_tokens"] = int(miss)

            # Anthropic 归一化 (cache_read_input_tokens)
            if not result["cache_hit_tokens"]:
                cache_read_anth = usage.get("cache_read_input_tokens", 0) or 0
                cache_create = usage.get("cache_creation_input_tokens", 0) or 0
                if cache_read_anth:
                    result["cache_hit_tokens"] = int(cache_read_anth)
                    result["cache_miss_tokens"] = max(
                        0, result["input_tokens"] - cache_read_anth - cache_create
                    )

        # ── 路径 2: response_metadata["token_usage"] (原始 OpenAI-format) ──
        resp_meta = getattr(response, "response_metadata", None) or {}
        token_usage = resp_meta.get("token_usage", {}) if isinstance(resp_meta, dict) else {}

        # 如果 usage_metadata 没有 input/output, 从原始格式补
        if not result["input_tokens"]:
            result["input_tokens"] = token_usage.get("prompt_tokens", 0) or 0
            result["output_tokens"] = token_usage.get("completion_tokens", 0) or 0

        # OpenAI 原始: prompt_tokens_details.cached_tokens
        if not result["cache_hit_tokens"]:
            details = token_usage.get("prompt_tokens_details", {}) or {}
            cached = details.get("cached_tokens", 0) or 0
            if cached:
                result["cache_hit_tokens"] = int(cached)
                prompt_tokens = token_usage.get("prompt_tokens", 0) or 0
                result["cache_miss_tokens"] = max(0, prompt_tokens - cached)

        # DeepSeek 原始 (与路径 1 的归一化字段名相同, 但可能在 token_usage 层级)
        if not result["cache_hit_tokens"]:
            hit = token_usage.get("prompt_cache_hit_tokens", 0) or 0
            miss = token_usage.get("prompt_cache_miss_tokens", 0) or 0
            if hit or miss:
                result["cache_hit_tokens"] = int(hit)
                result["cache_miss_tokens"] = int(miss)

        # Anthropic 原始 (cache_read_input_tokens)
        if not result["cache_hit_tokens"]:
            cache_read_anth = token_usage.get("cache_read_input_tokens", 0) or 0
            cache_create = token_usage.get("cache_creation_input_tokens", 0) or 0
            if cache_read_anth:
                result["cache_hit_tokens"] = int(cache_read_anth)
                result["cache_miss_tokens"] = max(
                    0, (token_usage.get("prompt_tokens", 0) or 0) - cache_read_anth - cache_create
                )

    except Exception:
        global_logger.warning("⚠️ [LLM] token usage 提取失败, 回退到默认值", exc_info=True)
        pass

    # ── 诊断: 未命中任何已知缓存字段时, 输出可用 keys 以便适配新 provider ──
    if not result["cache_hit_tokens"] and not result["cache_miss_tokens"]:
        try:
            usage = getattr(response, "usage_metadata", None)
            usage_keys = list(usage.keys()) if (usage and isinstance(usage, dict)) else []
            resp_meta = getattr(response, "response_metadata", None) or {}
            token_usage = resp_meta.get("token_usage", {}) if isinstance(resp_meta, dict) else {}
            tu_keys = list(token_usage.keys()) if isinstance(token_usage, dict) else []
            if usage_keys or tu_keys:
                from src.utils.logger import global_logger as _diag_log
                _diag_log.warning(
                    f"🔍 [CacheDiag] 未命中已知缓存字段 | "
                    f"usage_metadata keys={usage_keys} | "
                    f"token_usage keys={tu_keys}"
                )
        except Exception:
            pass

    return result


def _log_raw_response(exc: Exception, log_ctx: str = "LLM") -> None:
    """从异常链中提取原始 HTTP 响应内容并记入日志。

    当 langchain_openai / openai SDK 抛出异常时,
    langchain 内部会将 httpx.Response 挂在异常对象的 .response 属性上。
    此函数遍历异常链, 尝试读取响应体以便诊断 API 返回的实际内容。
    """
    for node in (exc, *(getattr(exc, '__cause__', None),),
                 *(getattr(exc, '__context__', None),)):
        if node is None:
            continue
        http_resp = getattr(node, 'response', None)
        if http_resp is None:
            continue
        try:
            status = getattr(http_resp, 'status_code', '?')
            body = getattr(http_resp, 'text', '')
            global_logger.error(
                f"📡 [{log_ctx}] API 原始响应 | status={status} | "
                f"body={body[:800]}"
            )
            return
        except Exception:
            continue


def _strip_image_content(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """剥离消息中的 image_url 多模态块，保留纯文本。

    降级路径使用 — 部分模型 (DeepSeek 等) 不支持 image_url 格式，
    首轮 tool invoke 失败后回退到纯文本对话前需剥离图片。
    """
    cleaned: list[dict[str, Any]] = []
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, list):
            # 多模态 content blocks → 只保留 text 块
            text_blocks = [b for b in content if b.get("type") == "text"]
            if not text_blocks:
                # 全是图片没有文本 → 跳过这条消息
                continue
            new_msg = dict(msg)
            # 降级到纯字符串 (只有一个 text block 时) 或保留列表
            new_msg["content"] = text_blocks[0]["text"] if len(text_blocks) == 1 else text_blocks
            # 多块时合并文本
            if isinstance(new_msg["content"], list):
                new_msg["content"] = "\n".join(
                    b.get("text", "") for b in text_blocks
                )
            cleaned.append(new_msg)
        else:
            cleaned.append(msg)
    return cleaned


def _opencode_session_headers(provider=None):
    """opencode 网关会话头：无此头网关 400 MissingSessionID。

    provider 为 opencode 时返回 UA + x-opencode-session（每次新 id，
    与插件 llm_client._opencode_headers 同规则）；其余返回 None
    （httpx.Client(headers=None) 即默认空头，不影响其他通道）。
    """
    if (provider or "").lower() != "opencode":
        return None
    return {
        "User-Agent": "Mozilla/5.0 L-Port-TextWS/0.1",
        "x-opencode-session": "lport-" + uuid.uuid4().hex[:12],
    }


def _resolve_opencode_responses(llm_id=None):
    """命中 opencode /responses 模型族时返回调用包，否则 None。

    LangChain 只会讲 /chat/completions，而 muse-spark/grok-/gpt- 等模型
    在网关侧只支持 /responses（否则 400 ModelProtocolUnsupported），
    故 copilot 通道遇到该模型族必须走本分支（与插件 llm_client 同映射规则）。
    Returns: dict(api_url/model/headers/effort) 或 None。
    """
    from src.services.ai.llm_config_service import normalize_reasoning_effort
    from src.services.ai.llm_provider_catalog import OPENCODE_BASE, opencode_test_path

    cfg = LLMConfig.query.get(llm_id) if llm_id else LLMConfig.query.filter_by(is_active=True).first()
    if cfg is None or (cfg.provider or "").lower() != "opencode":
        return None
    bare = re.sub(r"^opencode-go/", "", cfg.model_name or "")
    if opencode_test_path(bare) != "/responses":
        return None
    base = (cfg.base_url or "").strip().rstrip("/") or OPENCODE_BASE
    headers = {"Content-Type": "application/json"}
    if cfg.api_key and cfg.api_key.strip():
        headers["Authorization"] = f"Bearer {cfg.api_key.strip()}"
    headers.update(_opencode_session_headers("opencode") or {})
    return {
        "api_url": f"{base}/responses",
        "model": bare,
        "headers": headers,
        "effort": normalize_reasoning_effort(getattr(cfg, "reasoning_effort", None)),
    }


def _build_opencode_responses_payload(model, text_input, effort=None) -> dict:
    """组装 /responses 请求体（纯函数，可单测）。"""
    payload = {"model": model, "input": text_input}
    if effort:
        payload["reasoning"] = {"effort": effort}
    return payload


def _extract_opencode_responses_text(data: dict) -> str:
    """解析 /responses 输出文本（output[].content[].text 拼接，纯函数可单测）。"""
    texts, _ = _split_responses_output((data or {}).get("output") or [])
    return "\n".join(texts).strip()


def _split_responses_output(output_items) -> tuple:
    """拆 /responses output：assistant 文本 vs function_call（纯函数可单测）。

    Returns: (texts: list[str], calls: list[dict{name, call_id, arguments}]).
    reasoning 等其余 item 类型直接丢弃（不回填，省 token）。
    """
    texts, calls = [], []
    for item in output_items or []:
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "message":
            for c in item.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "output_text" and c.get("text"):
                    texts.append(c["text"])
                elif isinstance(c, dict) and c.get("text") and not c.get("type"):
                    texts.append(c["text"])
        elif itype == "function_call" and item.get("name"):
            calls.append({
                "name": item.get("name"),
                "call_id": item.get("call_id") or item.get("id") or "",
                "arguments": item.get("arguments") or "{}",
                "id": item.get("id") or item.get("call_id") or "",
            })
    return texts, calls


def _convert_tools_to_responses_function(tools) -> list:
    """LangChain tools → Responses function tools（纯函数可单测）。

    复用 langchain 的 chat 格式转换再拍平（schema 细节由其保证），
    不设 strict（部分工具 schema 非 strict 兼容）。
    """
    from langchain_core.utils.function_calling import convert_to_openai_tool

    converted = []
    for t in tools or []:
        try:
            d = convert_to_openai_tool(t)
        except Exception as e:
            global_logger.warning(f"⚠️ [LLM] 工具转 responses 格式失败，已跳过: {getattr(t, 'name', '?')} | {e}")
            continue
        fn = d.get("function", d) if isinstance(d, dict) else {}
        name = fn.get("name") or getattr(t, "name", "")
        if not name:
            continue
        converted.append({
            "type": "function",
            "name": name,
            "description": fn.get("description") or getattr(t, "description", ""),
            "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return converted


def _flatten_chat_input(system_prompt: str, messages) -> str:
    """system + 历史压平成纯文本（与纯文本执行器同口径，复用）。"""
    chunks = [system_prompt] if system_prompt else []
    for msg in messages or []:
        content = (msg or {}).get("content", "")
        if isinstance(content, str):
            chunks.append(content)
        elif isinstance(content, list):
            chunks.append("\n".join(
                b.get("text", "") for b in content
                if isinstance(b, dict) and b.get("text")
            ))
    return "\n\n".join(c for c in chunks if c)


class LLMService:
    @staticmethod
    def get_llm(llm_id: Optional[int] = None, temperature: float = 0.7, top_p: Optional[float] = None, frequency_penalty: Optional[float] = None, presence_penalty: Optional[float] = None, request_timeout: int = _DEFAULT_TIMEOUT, model_kwargs: Optional[dict[str, Any]] = None) -> ChatOpenAI:
        api_key, base_url, model_name = Config.LLM_API_KEY, Config.LLM_BASE_URL, Config.LLM_MODEL_NAME

        config = None
        active_config = None
        if llm_id:
            config = LLMConfig.query.get(llm_id)
            if config:
                api_key, base_url, model_name = config.api_key, config.base_url, config.model_name
        else:
            # 如果没有指定 llm_id，尝试获取激活的配置
            active_config = LLMConfig.query.filter_by(is_active=True).first()
            if active_config:
                api_key, base_url, model_name = active_config.api_key, active_config.base_url, active_config.model_name

        clean_api_key = api_key.strip() if api_key and api_key.strip() else _DUMMY_API_KEY
        clean_base_url = base_url.strip() if base_url and base_url.strip() else None
        clean_model_name = model_name.strip() if model_name and model_name.strip() else _FALLBACK_MODEL

        # ── Anthropic 原生路径: 使用 ChatAnthropic (支持 prompt caching via cache_control) ──
        is_anthropic = (
            _HAS_ANTHROPIC
            and (
                clean_model_name.lower().startswith("claude")
                or (config is not None and (config.provider or "").lower() == "anthropic")
                or (active_config is not None and not llm_id and (active_config.provider or "").lower() == "anthropic")
            )
        )
        if is_anthropic:
            anthropic_kwargs = dict(
                anthropic_api_key=clean_api_key,
                model=clean_model_name,
                temperature=temperature,
                default_request_timeout=float(request_timeout),
            )
            if clean_base_url:
                anthropic_kwargs["anthropic_api_url"] = clean_base_url
            if top_p is not None:
                anthropic_kwargs["top_p"] = top_p
            if model_kwargs:
                anthropic_kwargs["model_kwargs"] = model_kwargs
            global_logger.debug(f"🅰️ [LLM] 使用 Anthropic 原生路径 | model={clean_model_name}")
            return ChatAnthropic(**anthropic_kwargs)  # type: ignore[return-value]

        if clean_base_url:
            clean_base_url = clean_base_url.rstrip('/')
            if not clean_base_url.startswith(('http://', 'https://')):
                clean_base_url = 'https://' + clean_base_url
            if clean_base_url.endswith('/chat/completions'):
                clean_base_url = clean_base_url.replace('/chat/completions', '')
            # 确保 /v1 前缀 — OpenAI SDK 不会自动补, 三方代理通常兼容此路径
            if clean_base_url.endswith('/v1'):
                clean_base_url = clean_base_url[: -len('/v1')]
            clean_base_url = clean_base_url.rstrip('/') + '/v1'

        # opencode 网关强制会话头（config 优先，否则激活配置），其余 provider 为 None
        _eff_provider = ""
        if config is not None:
            _eff_provider = config.provider or ""
        elif active_config is not None:
            _eff_provider = active_config.provider or ""
        llm_kwargs = dict(
            openai_api_key=clean_api_key,
            base_url=clean_base_url,
            model_name=clean_model_name,
            temperature=temperature,
            request_timeout=request_timeout,
            http_client=httpx.Client(
                headers=_opencode_session_headers(_eff_provider),
                trust_env=True, verify=True, timeout=request_timeout,
            ),
        )
        if top_p is not None:
            llm_kwargs['top_p'] = top_p
        if frequency_penalty is not None:
            llm_kwargs['frequency_penalty'] = frequency_penalty
        if presence_penalty is not None:
            llm_kwargs['presence_penalty'] = presence_penalty
        if model_kwargs:
            llm_kwargs['model_kwargs'] = model_kwargs

        return ChatOpenAI(**llm_kwargs)

    @classmethod
    def _stream_and_collect(cls, llm: ChatOpenAI, messages: list[Any], on_chunk: Optional[Callable[[str], None]] = None) -> str:
        """流式接收 LLM 响应并拼接为完整文本，保持 CDN/代理连接活跃。

        原理：非流式请求期间连接空闲，CDN 会判定死连接并超时切断。
        流式模式下每个 token 都有数据流动，CDN 持续刷新 keep-alive，永不超时。

        Args:
            on_chunk: 可选回调, 签名为 fn(text: str) -> None,
                      每收到一个 token 块时调用 (用于 SSE 流式推送)
        """
        chunks = []
        token_count = 0
        for chunk in llm.stream(messages):
            if chunk.content:
                chunks.append(chunk.content)
                token_count += 1
                if on_chunk:
                    on_chunk(chunk.content)
        raw = "".join(chunks).strip()
        global_logger.info(f"📡 [LLM] 流式接收完成 | chunks={token_count} | length={len(raw)}")
        return raw

    @staticmethod
    def _safe_invoke_json(llm: ChatOpenAI, messages: List[Any], default_fallback: str, log_ctx: str = "LLM-Agent") -> Union[Dict[str, Any], List[Any]]:
        try:
            # 记录安全脱敏日志
            api_key_str = llm.openai_api_key.get_secret_value() if hasattr(llm.openai_api_key, 'get_secret_value') else str(llm.openai_api_key)
            masked_key = api_key_str[:4] + "********" + api_key_str[-4:] 
            if len(api_key_str) <= 8:
                masked_key = "****"
            else:
                masked_key = api_key_str[:4] + "********" + api_key_str[-4:]
            global_logger.info(f"🧠 [{log_ctx}] 发起推理 | Model: {llm.model_name} | Key: {masked_key}")

            response = llm.invoke(messages)
            raw_output = response.content.strip()

            # 统一处理 Markdown 污染 (如 ```json ... ```)
            if raw_output.startswith("```"):
                raw_output = re.sub(r'^```[a-zA-Z]*\n', '', raw_output)
                raw_output = re.sub(r'\n```$', '', raw_output)

            # 强行提取包裹在其中的 JSON (支持 {} 对象 和 [] 数组)
            json_match = re.search(r'(\{.*\}|\[.*\])', raw_output, re.DOTALL)
            clean_str = json_match.group(0) if json_match else raw_output
            
            # JSON 语法基础校验并转为 Dict / List
            parsed_json = json.loads(clean_str) 
            
            # 🔥 核心防御网关：依据请求上下文决定是否启用契约拦截
            if log_ctx in ["Copilot", "Healer"]:
                try:
                    # 强类型校验！任何未知的字段、格式错误、或触发自定义防线的参数都会抛出异常
                    validated_response = AgentResponseGateway(**parsed_json)
                    global_logger.info(f"✅ [{log_ctx}] 物理网关审查通过：Agent 契约合法。")
                    return validated_response.model_dump() # 转回安全的字典
                except ValidationError as ve:
                    global_logger.error(f"🚨 [{log_ctx}] 物理网关拦截：Agent 输出了不合法的契约格式！\n错误明细: {ve.errors()}")
                    # 拦截后，触发兜底降级方案 (转换为字典)
                    return json.loads(default_fallback)

            # RAG-Tagger 等只返回简单列表的请求，直接放行基础解析结果
            return parsed_json

        except Exception as e:
            _log_raw_response(e, log_ctx=log_ctx)
            global_logger.error(f"❌ [{log_ctx}] 推理或解析彻底崩溃: {str(e)}", exc_info=True)
            # 确保外部调用方拿到的永远是结构化数据，而不是引发 500 错误的烂字符串
            return json.loads(default_fallback)
    
    @staticmethod
    def generate_image_tags(prompt: str, base_model: str = "Unknown", llm_id: Optional[int] = None) -> List[str]:
        if not prompt or len(prompt.strip()) < 2: 
            return ["Uncategorized"] # 改为直接返回列表
            
        chat_prompt = ChatPromptTemplate.from_messages([
            SystemMessagePromptTemplate.from_template(TAG_SYSTEM_TEMPLATE),
            HumanMessagePromptTemplate.from_template("Base Model: {base_model}\nPrompt: {prompt}")
        ])
        
        fallback_list_json = '["Uncategorized"]'
        # 返回的是标准的 Python List
        return LLMService._safe_invoke_json(LLMService.get_llm(llm_id), chat_prompt.format_prompt(base_model=base_model, prompt=prompt).to_messages(), fallback_list_json, log_ctx="RAG-Tagger")
    
    @classmethod
    def call_with_schema(cls, system_prompt: str, user_message: str, output_schema: type, temperature: float = 0.7, max_retries: int = _SCHEMA_MAX_RETRIES, llm_id: Optional[int] = None, top_p: Optional[float] = None, frequency_penalty: Optional[float] = None, presence_penalty: Optional[float] = None, request_timeout: int = _DEFAULT_TIMEOUT) -> Any:
        """强制 JSON 输出 + Pydantic 校验 + 校验失败自动重试 + Gemini 审查降级"""
        from pydantic import BaseModel, ValidationError
        from openai import BadRequestError

        llm = cls.get_llm(llm_id, temperature=temperature, top_p=top_p, frequency_penalty=frequency_penalty, presence_penalty=presence_penalty, request_timeout=request_timeout)
        gemini_blocked = False  # 标记是否触发了 Gemini 审查

        for attempt in range(max_retries + 1):
            try:
                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_message)
                ]
                raw_output = cls._stream_and_collect(llm, messages)

                # 🆕 检查空响应
                if not raw_output:
                    global_logger.warning(
                        f"⚠️ [LLM] 流式返回空响应 | attempt={attempt + 1}/{max_retries + 1} | "
                        f"llm_id={llm_id}"
                    )
                    if attempt < max_retries:
                        continue  # 直接重试，不尝试 JSON 解析
                    else:
                        raise ValueError("LLM 返回空响应，已达最大重试次数")

                # 检测 CDN/代理返回的 HTML 错误页（非 JSON 响应）
                if raw_output.lstrip().startswith(('<!DOCTYPE', '<html', '<HTML')):
                    global_logger.error(
                        f"🌐 [LLM] 收到 HTML 响应（CDN/代理超时或错误）| "
                        f"attempt={attempt + 1}/{max_retries + 1} | length={len(raw_output)}"
                    )
                    if attempt < max_retries:
                        continue
                    raise ConnectionError(
                        f"LLM API 返回 HTML 而非 JSON（CDN/代理超时），已重试 {max_retries} 次"
                    )

                global_logger.debug(f"🔍 [LLM] 原始响应 | length={len(raw_output)} | preview={raw_output[:200]}")

                # 清理 markdown 代码块标记
                if raw_output.startswith("```"):
                    raw_output = re.sub(r'^```[a-zA-Z]*\n', '', raw_output)
                    raw_output = re.sub(r'\n```$', '', raw_output)

                # 尝试多种 JSON 提取策略
                clean_str = None

                # 策略 1: 尝试直接解析（最常见）
                try:
                    parsed_json = json.loads(raw_output)
                    clean_str = raw_output
                except json.JSONDecodeError as e:
                    global_logger.debug(f"🔍 [LLM] JSON 直接解析失败: {e}")
                    pass

                # 策略 2: 提取第一个完整的 JSON 对象（使用栈匹配花括号）
                if clean_str is None:
                    brace_count = 0
                    start_idx = raw_output.find('{')
                    if start_idx != -1:
                        for i in range(start_idx, len(raw_output)):
                            if raw_output[i] == '{':
                                brace_count += 1
                            elif raw_output[i] == '}':
                                brace_count -= 1
                                if brace_count == 0:
                                    clean_str = raw_output[start_idx:i+1]
                                    break

                # 策略 3: 回退到贪婪正则（可能匹配过多）
                if clean_str is None:
                    json_match = re.search(r'(\{.*\})', raw_output, re.DOTALL)
                    clean_str = json_match.group(1) if json_match else raw_output

                parsed_json = json.loads(clean_str)
                validated = output_schema(**parsed_json)
                global_logger.info(f"✅ [LLM Schema 校验通过] 尝试次数: {attempt + 1}")
                return validated

            except BadRequestError as e:
                # 🆕 捕获 Gemini 审查错误
                error_message = str(e)
                if 'PROHIBITED_CONTENT' in error_message or 'prompt_blocked' in error_message:
                    if not gemini_blocked:
                        gemini_blocked = True
                        global_logger.warning(f"🚨 [LLM] Gemini 内容审查触发，自动降级到 Claude | error={error_message}")

                        # 🔄 切换到 Claude（查找数据库中的 Claude 配置）
                        from src.models.config_model import LLMConfig
                        claude_config = LLMConfig.query.filter(
                            LLMConfig.model_name.ilike('%claude%')
                        ).first()

                        if claude_config:
                            global_logger.info(f"🔄 [LLM] 切换到 Claude | config_id={claude_config.id} | model={claude_config.model_name}")
                            llm = cls.get_llm(
                                llm_id=claude_config.id,
                                temperature=temperature,
                                top_p=top_p,
                                frequency_penalty=frequency_penalty,
                                presence_penalty=presence_penalty,
                                request_timeout=request_timeout
                            )
                            continue  # 重试
                        else:
                            global_logger.error(f"❌ [LLM] 未找到 Claude 配置，无法降级")
                            raise
                    else:
                        # Claude 也被拦截了（极少见），直接抛出
                        global_logger.error(f"❌ [LLM] Claude 也触发审查，无法继续")
                        raise
                else:
                    # 其他 BadRequestError，直接抛出
                    raise

            except (json.JSONDecodeError, ValidationError) as e:
                raw_preview = raw_output[:200] if 'raw_output' in locals() and raw_output else '(empty)'
                raw_len = len(raw_output) if 'raw_output' in locals() and raw_output else 0
                global_logger.warning(
                    f"⚠️ [LLM Schema 校验失败] 尝试 {attempt + 1}/{max_retries + 1}: {e} | "
                    f"raw_output_length={raw_len} | preview={raw_preview}"
                )
                if attempt == max_retries:
                    global_logger.error(f"❌ [LLM Schema 校验失败] 已达最大重试次数")
                    raise
                user_message += f"\n\n[Previous attempt failed with error: {str(e)}. Please output valid JSON matching the schema.]"

            except ValueError as e:
                # 🆕 捕获空响应错误
                if "空响应" in str(e):
                    global_logger.warning(f"⚠️ [LLM] 空响应重试 | attempt={attempt + 1}/{max_retries + 1}")
                    if attempt == max_retries:
                        global_logger.error(f"❌ [LLM] 空响应已达最大重试次数")
                        raise
                    continue  # 重试
                else:
                    raise
        raise RuntimeError("Unexpected error in call_with_schema")

    @staticmethod
    def _chat_opencode_responses(system_prompt: str, messages, route: dict) -> "ChatResult":
        """opencode /responses 原生调用（同步 httpx，不经过 LangChain）。"""
        from src.services.ai.token_counter import count_conversation_tokens, count_text_tokens

        input_tokens = count_conversation_tokens(system_prompt, messages)
        payload = _build_opencode_responses_payload(
            route["model"], _flatten_chat_input(system_prompt, messages), route.get("effort")
        )
        global_logger.info(
            f"💬 [LLM] opencode /responses 调用 | model={route['model']} | "
            f"effort={route.get('effort')} | url={route['api_url']}"
        )
        resp = httpx.post(
            route["api_url"], json=payload, headers=route["headers"],
            timeout=_DEFAULT_TIMEOUT,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"opencode /responses HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        reply = _extract_opencode_responses_text(data)
        if not reply:
            raise ValueError("opencode /responses 返回空 content（请看后端日志原始响应）")
        usage = data.get("usage") or {}
        return ChatResult(
            reply=reply,
            input_tokens=input_tokens,
            output_tokens=count_text_tokens(reply),
            api_input_tokens=usage.get("input_tokens", 0),
            api_output_tokens=usage.get("output_tokens", 0),
        )

    @staticmethod
    def _chat_opencode_responses_with_tools(system_prompt: str, messages, tools: list,
                                            route: dict, max_tool_rounds: int,
                                            callback: Optional[Any]) -> "ChatResult":
        """opencode /responses 原生 tool loop（与 LangChain 版同语义：轮次+去重+串行）。

        无状态累积 input：首轮 user 全文；后续只带回 function_call 原件 +
        function_call_output（reasoning 块丢弃，省 token）。单机串行执行。
        """
        import json as _json
        from src.services.ai.token_counter import count_conversation_tokens, count_text_tokens

        fn_tools = _convert_tools_to_responses_function(tools)
        if not fn_tools:
            global_logger.warning("[LLM] responses tools 为空，退纯文本")
            plain = LLMService._chat_opencode_responses(system_prompt, messages, route)
            plain.tool_fallback = True
            return plain

        input_tokens = count_conversation_tokens(system_prompt, messages)
        input_items = [{"role": "user", "content": _flatten_chat_input(system_prompt, messages)}]
        total_output_tokens = 0
        total_api_input_tokens = 0
        total_api_output_tokens = 0
        all_search_results: list = []
        all_tool_results: list = []
        _tool_call_history: set = set()
        round_count = 0

        def _post(payload_items):
            payload = {
                "model": route["model"],
                "input": payload_items,
                "tools": fn_tools,
            }
            if route.get("effort"):
                payload["reasoning"] = {"effort": route["effort"]}
            resp = httpx.post(
                route["api_url"], json=payload, headers=route["headers"],
                timeout=_DEFAULT_TIMEOUT,
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    f"opencode /responses HTTP {resp.status_code}: {resp.text[:300]}"
                )
            return resp.json()

        while round_count < max_tool_rounds:
            round_count += 1
            global_logger.info(f"🔧 [LLM Tool/responses] round {round_count} | tools={len(fn_tools)}")
            try:
                data = _post(input_items)
            except Exception:
                if round_count == 1:
                    global_logger.warning("⚠️ [LLM] responses 首轮失败，降级纯文本")
                    fallback = LLMService._chat_opencode_responses(system_prompt, messages, route)
                    fallback.tool_fallback = True
                    return fallback
                raise
            usage = data.get("usage") or {}
            total_api_input_tokens += usage.get("input_tokens", 0)
            total_api_output_tokens += usage.get("output_tokens", 0)
            output_items = data.get("output") or []
            texts, calls = _split_responses_output(output_items)
            if not calls:
                reply = "\n".join(texts).strip()
                total_output_tokens += count_text_tokens(reply)
                global_logger.info(
                    f"✅ [LLM Tool/responses] 最终回复 | length={len(reply)} | rounds={round_count}"
                )
                return ChatResult(
                    reply=reply,
                    input_tokens=input_tokens,
                    output_tokens=total_output_tokens,
                    api_input_tokens=total_api_input_tokens,
                    api_output_tokens=total_api_output_tokens,
                    search_results=all_search_results,
                    tool_results=all_tool_results,
                )
            # 执行工具调用（串行；去重口径与 LangChain 版一致）
            carry = [i for i in output_items
                     if isinstance(i, dict) and i.get("type") != "reasoning"]
            for call in calls:
                tname = call["name"]
                try:
                    targs = _json.loads(call["arguments"]) if call["arguments"].strip() else {}
                except Exception:
                    targs = {}
                    global_logger.warning(f"⚠️ [LLM Tool/responses] 参数非 JSON，已用空参: {tname}")
                call_key = (tname, _json.dumps(targs, sort_keys=True, ensure_ascii=False))
                if call_key in _tool_call_history:
                    global_logger.warning(f"🛑 [LLM Tool/responses] 重复调用已阻止: {tname}")
                    result_text = (
                        f"[工具调用被阻止: 重复调用] {tname}"
                        " — 已使用相同参数调用过此工具，本次调用已跳过。"
                        "请使用不同参数或换用其他工具。"
                    )
                else:
                    _tool_call_history.add(call_key)
                    global_logger.info(f"🔨 [LLM Tool/responses] 调用 {tname} | args={targs}")
                    if callback:
                        callback.on_tool_start(tname, targs)
                    try:
                        result_text = LLMService._execute_single_tool(
                            tname, targs, tools,
                            all_search_results, all_tool_results, callback,
                        )
                    except Exception as e:
                        global_logger.error(f"❌ [LLM Tool/responses] 串行执行异常: {tname} | {e}")
                        result_text = f"[工具执行异常] {tname}: {e}"
                total_output_tokens += count_text_tokens(result_text)
                carry.append({
                    "type": "function_call_output",
                    "call_id": call["call_id"],
                    "output": result_text,
                })
            input_items = carry

        # 超轮次 → 强制收尾（不再带 tools）
        global_logger.warning(f"⚠️ [LLM Tool/responses] 达到最大轮次 {max_tool_rounds}，强制生成回复")
        if callback:
            callback.on_section("信息收集已完成，正在整理回复...")
        input_items = [i for i in input_items
                       if not (isinstance(i, dict) and i.get("type") == "reasoning")]
        input_items.append({"role": "user", "content":
            "已到达工具调用轮次上限。请基于目前已获取的全部信息，用中文直接给出最终回答。用户正在等待，请不要再发起新的工具调用。"})
        payload = {
            "model": route["model"],
            "input": input_items,
        }
        if route.get("effort"):
            payload["reasoning"] = {"effort": route["effort"]}
        resp = httpx.post(
            route["api_url"], json=payload, headers=route["headers"],
            timeout=_DEFAULT_TIMEOUT,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"opencode /responses HTTP {resp.status_code}: {resp.text[:300]}"
            )
        data = resp.json()
        usage = data.get("usage") or {}
        total_api_input_tokens += usage.get("input_tokens", 0)
        total_api_output_tokens += usage.get("output_tokens", 0)
        reply = _extract_opencode_responses_text(data)
        total_output_tokens += count_text_tokens(reply)
        return ChatResult(
            reply=reply,
            input_tokens=input_tokens,
            output_tokens=total_output_tokens,
            api_input_tokens=total_api_input_tokens,
            api_output_tokens=total_api_output_tokens,
            search_results=all_search_results,
            tool_results=all_tool_results,
        )

    @staticmethod
    def chat_with_history(
        system_prompt: str,
        messages: List[Dict[str, MessageContent]],
        temperature: float = 0.7,
        llm_id: Optional[int] = None,
        model_kwargs: Optional[dict[str, Any]] = None,
    ) -> ChatResult:
        """
        带历史记录的闲聊（支持多轮对话）
        content 可为 str (纯文本) 或 List[dict] (多模态 content blocks)

        Args:
            system_prompt: 系统提示词
            messages: 消息数组，格式 [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
            temperature: 温度参数
            llm_id: LLM 配置 ID

        Returns:
            ChatResult(reply, input_tokens, output_tokens, prompt_cache_hit_tokens, prompt_cache_miss_tokens)
        """
        try:
            from src.services.ai.token_counter import count_conversation_tokens, count_text_tokens

            # opencode /responses 模型族：LangChain 只讲 chat/completions，网关直接 400，
            # 此处分流走原生分支（header/effort 由 resolver 一并装配）。
            _route = _resolve_opencode_responses(llm_id)
            if _route is not None:
                return LLMService._chat_opencode_responses(system_prompt, messages, _route)

            llm = LLMService.get_llm(llm_id, temperature=temperature, model_kwargs=model_kwargs)

            # ── Token 统计 (输入侧) ──
            input_tokens = count_conversation_tokens(system_prompt, messages)

            # 构建消息链
            chat_messages = [SystemMessage(content=system_prompt)]

            for msg in messages:
                role = msg.get("role")
                content = msg.get("content", "")

                if role == "user":
                    chat_messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    chat_messages.append(AIMessage(content=content))
                elif role == "system":
                    chat_messages.append(SystemMessage(content=content))

            global_logger.info(f"💬 [LLM] 闲聊调用 | messages={len(messages)} | input_tokens={input_tokens}")

            response = llm.invoke(chat_messages)
            reply = response.content.strip()

            # ── Token 统计 (输出侧, 本地估算) ──
            output_tokens = count_text_tokens(reply)

            # ── API 实际用量 + 缓存命中 (多 provider 兼容) ──
            usage_meta = _extract_usage_metadata(response)
            api_input = usage_meta["input_tokens"]
            api_output = usage_meta["output_tokens"]
            cache_hit = usage_meta["cache_hit_tokens"]
            cache_miss = usage_meta["cache_miss_tokens"]

            global_logger.info(
                f"✅ [LLM] 闲聊回复生成 | length={len(reply)} | "
                f"in={input_tokens} out={output_tokens} | "
                f"api_in={api_input} api_out={api_output} | "
                f"cache_hit={cache_hit} cache_miss={cache_miss}"
            )

            return ChatResult(
                reply=reply,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                prompt_cache_hit_tokens=cache_hit,
                prompt_cache_miss_tokens=cache_miss,
                api_input_tokens=api_input,
                api_output_tokens=api_output,
            )

        except Exception as e:
            _log_raw_response(e, log_ctx="LLM")
            global_logger.error(f"❌ [LLM] 闲聊调用失败: {e}", exc_info=True)
            raise

    @staticmethod
    def _build_chat_messages(
        system_prompt: str, messages: List[Dict[str, MessageContent]]
    ) -> list:
        """从 dict 消息列表构建 LangChain 消息对象列表。提取此方法将 chat_with_tools 的嵌套深度降低一层。"""
        chat_messages: list = [SystemMessage(content=system_prompt)]
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                chat_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                chat_messages.append(AIMessage(content=content))
            elif role == "system":
                chat_messages.append(SystemMessage(content=content))
        return chat_messages

    @staticmethod
    def _execute_single_tool(
        tool_name: str,
        tool_args: dict,
        tools: list,
        all_search_results: list,
        all_tool_results: list,
        callback: Optional[Any],
        lock: Optional[threading.Lock] = None,
    ) -> str:
        """执行单个工具调用并收集结果。提取此方法将嵌套深度从 5 层降至 2 层。

        Args:
            lock: 并行执行时的线程锁, 保护 all_search_results / all_tool_results 的写操作。
                  为 None 时 (串行路径) 不加锁。
        NOTE: callback.on_tool_start 已移至调用方 (chat_with_tools), 此处不再调用,
              确保并行时有序触发 on_tool_start 再并发执行。
        """
        tool = next((t for t in tools if t.name == tool_name), None)
        if tool is None:
            if callback:
                callback.on_tool_error(tool_name, f"未知工具: {tool_name}")
            return f"[未知工具] {tool_name}"

        try:
            result = tool.invoke(tool_args)
            # 捕获结构化搜索结果
            try:
                from src.services.ai.tools.web_search import WebSearchResult
                if isinstance(result, WebSearchResult) and result.items:
                    if lock:
                        with lock:
                            all_search_results.extend(result.items)
                    else:
                        all_search_results.extend(result.items)
            except ImportError:
                pass
            result_text = str(result)
            result_entry = {
                "tool_name": tool_name,
                "args": tool_args,
                "result_preview": result_text[:_LOG_REPLY_PREVIEW_LEN],
                "result_full": result_text,
            }
            if lock:
                with lock:
                    all_tool_results.append(result_entry)
            else:
                all_tool_results.append(result_entry)
            if callback:
                callback.on_tool_end(tool_name, result_text[:_LOG_REPLY_PREVIEW_LEN])
            return result_text
        except Exception as e:
            global_logger.error(f"❌ [LLM Tool] 工具执行失败: {e}")
            if callback:
                callback.on_tool_error(tool_name, str(e))
            return f"[工具执行错误] {tool_name}: {e}"

    @staticmethod
    def chat_with_tools(
        system_prompt: str,
        messages: List[Dict[str, MessageContent]],
        tools: list,
        temperature: float = 0.7,
        llm_id: Optional[int] = None,
        max_tool_rounds: int = _MAX_TOOL_ROUNDS,
        callback: Optional[Any] = None,
        allow_parallel: bool = True,
    ) -> ChatResult:
        """带工具调用的聊天 — LLM 可在回复前通过 function calling 调用工具获取信息。

        流程: LLM → tool_calls? → 执行工具 → 注入结果 → LLM 再次生成 → 最终回复

        Args:
            system_prompt: 系统提示词
            messages: 历史消息。content 可为 str (纯文本) 或 List[dict] (多模态 content blocks)
            tools: langchain Tool 列表
            temperature: 温度
            llm_id: LLM 配置 ID
            max_tool_rounds: 最多工具调用轮次（防止死循环）
            callback: 可选 StreamCallback, 在工具调用前后触发事件 (T2 SSE 流式)
            allow_parallel: 是否允许并行工具调用。本地小模型 (8B) 应设为 False,
                            因其并行 tool calling 不可靠 (§F.1)。

        Returns:
            ChatResult(reply, input_tokens, output_tokens)
        """
        from langchain_core.messages import ToolMessage
        from src.services.ai.token_counter import count_conversation_tokens, count_text_tokens

        try:
            # opencode /responses 模型族：走原生 tool loop（与 LangChain 版同语义）。
            _route = _resolve_opencode_responses(llm_id)
            if _route is not None:
                return LLMService._chat_opencode_responses_with_tools(
                    system_prompt, messages, tools, _route, max_tool_rounds, callback,
                )
            llm = LLMService.get_llm(llm_id, temperature=temperature)
            llm_with_tools = llm.bind_tools(tools, strict=True)
        except Exception as e:
            global_logger.warning(
                f"⚠️ [LLM] bind_tools 失败，降级到纯文本: {e}"
            )
            return LLMService.chat_with_history(
                system_prompt, messages, temperature, llm_id
            )

        # 构建消息链 (委托给辅助方法)
        chat_messages = LLMService._build_chat_messages(system_prompt, messages)

        # Anthropic 原生 prompt caching: system message 加 cache_control=ephemeral
        # Tealc 模式 — 静态 Layer 1 跨轮次命中缓存, ~90% token 成本减免
        if _HAS_ANTHROPIC and isinstance(llm, ChatAnthropic):  # type: ignore[misc]
            _apply_anthropic_cache_control(chat_messages)

        # 缓存前缀可观测性: 记录静态前缀大小
        _log_cache_prefix_size(system_prompt, messages)

        input_tokens = count_conversation_tokens(system_prompt, messages)
        total_output_tokens = 0
        cache_hit_tokens = 0
        cache_miss_tokens = 0
        total_api_input_tokens = 0
        total_api_output_tokens = 0

        all_search_results: list = []
        all_tool_results: list = []  # {tool_name, args, result_preview}
        # 工具调用去重: 记录本轮对话中已调用的 (tool_name, args_hash)
        # 防止 8B 模型陷入重复调用死循环 (与 lite prompt 的止损失律形成代码层兜底)
        _tool_call_history: set[tuple[str, str]] = set()
        round_count = 0
        first_round_failed = False
        while round_count < max_tool_rounds:
            round_count += 1
            global_logger.info(
                f"🔧 [LLM Tool] round {round_count} | msgs={len(chat_messages)} | tools={len(tools)}"
            )

            try:
                if callback:
                    # ── T2 Step 2: 全令牌流式 — 逐 token 推送 on_chunk,
                    #     同时聚合 AIMessageChunk 以检测 tool_calls ──
                    full_response = None
                    for chunk in llm_with_tools.stream(chat_messages):
                        full_response = chunk if full_response is None else full_response + chunk
                        if chunk.content and callback:
                            callback.on_chunk(chunk.content)
                    response = full_response
                else:
                    response = llm_with_tools.invoke(chat_messages)
            except Exception as e:
                _log_raw_response(e, log_ctx="LLM")
                # 首轮 invoke/stream 失败通常是模型与 LangChain tool-calling 解析不兼容,
                # 降级到纯文本对话 (不带 tools), 不影响基本聊天功能。
                if round_count == 1:
                    first_round_failed = True
                    global_logger.warning(
                        f"⚠️ [LLM] 首轮 tool invoke 失败，降级到纯文本: {e}"
                    )
                    break
                raise
            tool_calls = getattr(response, "tool_calls", None) or [] if response else []

            # 无工具调用 → 最终回复
            if not tool_calls:
                reply = response.content.strip() if response.content else ""
                output_tokens = count_text_tokens(reply)
                total_output_tokens += output_tokens
                # 提取本轮 API 用量 + 缓存 (累积到跨轮总计)
                usage_meta = _extract_usage_metadata(response)
                total_api_input_tokens += usage_meta["input_tokens"]
                total_api_output_tokens += usage_meta["output_tokens"]
                cache_hit_tokens += usage_meta["cache_hit_tokens"]
                cache_miss_tokens += usage_meta["cache_miss_tokens"]
                global_logger.info(
                    f"✅ [LLM Tool] 最终回复 | length={len(reply)} | "
                    f"rounds={round_count} | in={input_tokens} out={total_output_tokens} | "
                    f"api_in={total_api_input_tokens} api_out={total_api_output_tokens} | "
                    f"cache_hit={cache_hit_tokens} cache_miss={cache_miss_tokens}"
                )
                return ChatResult(
                    reply=reply,
                    input_tokens=input_tokens,
                    output_tokens=total_output_tokens,
                    prompt_cache_hit_tokens=cache_hit_tokens,
                    prompt_cache_miss_tokens=cache_miss_tokens,
                    api_input_tokens=total_api_input_tokens,
                    api_output_tokens=total_api_output_tokens,
                    search_results=all_search_results,
                    tool_results=all_tool_results,
                )

            # 执行工具调用
            chat_messages.append(response)
            # 累积本轮 API 用量 + 缓存 (中间轮也计入, 否则命中率被低报)
            usage_meta = _extract_usage_metadata(response)
            total_api_input_tokens += usage_meta["input_tokens"]
            total_api_output_tokens += usage_meta["output_tokens"]
            cache_hit_tokens += usage_meta["cache_hit_tokens"]
            cache_miss_tokens += usage_meta["cache_miss_tokens"]
            tool_output_tokens = 0

            # ── T2: 去重检查 + 工具调用 ──
            # 代码层兜底: 检测 (tool_name, args_hash) 重复 → 阻止执行
            # 与 lite prompt 的 "禁止用相同参数重复调用同一工具" 形成纵深防御
            import json as _json

            def _args_hash(args: dict) -> str:
                return _json.dumps(args, sort_keys=True, ensure_ascii=False)

            deduped_tool_calls: list[dict] = []  # (tc, is_duplicate)
            for tc in tool_calls:
                tname = tc.get("name", "?")
                targs = tc.get("args", {})
                call_key = (tname, _args_hash(targs))
                if call_key in _tool_call_history:
                    global_logger.warning(
                        f"🛑 [LLM Tool] 重复调用已阻止: {tname} | args={targs}"
                    )
                    deduped_tool_calls.append({**tc, "_dedup_blocked": True})
                else:
                    _tool_call_history.add(call_key)
                    deduped_tool_calls.append({**tc, "_dedup_blocked": False})

            # on_tool_start 必须在主线程统一触发 (有序), 再并发执行。
            for tc in deduped_tool_calls:
                tool_name = tc.get("name", "?")
                tool_args = tc.get("args", {})
                if tc.get("_dedup_blocked"):
                    continue  # 重复调用不触发 on_tool_start (无实际执行)
                global_logger.info(
                    f"🔨 [LLM Tool] 调用 {tool_name} | args={tool_args}"
                )
                if callback:
                    callback.on_tool_start(tool_name, tool_args)

            # 单机模式：工具一律串行（原并行分支已删）。
            for tc in deduped_tool_calls:
                if tc.get("_dedup_blocked"):
                    result_text = (
                        f"[工具调用被阻止: 重复调用] {tc.get('name', '?')} "
                        f"— 已使用相同参数调用过此工具，本次调用已跳过。"
                        f"请使用不同参数或换用其他工具。"
                    )
                else:
                    try:
                        result_text = LLMService._execute_single_tool(
                            tc.get("name", "?"), tc.get("args", {}), tools,
                            all_search_results, all_tool_results, callback,
                        )
                    except Exception as e:
                        global_logger.error(
                            f"❌ [LLM Tool] 串行执行异常: {tc.get('name', '?')} | {e}"
                        )
                        result_text = f"[工具执行异常] {tc.get('name', '?')}: {e}"
                tool_output_tokens += count_text_tokens(result_text)
                chat_messages.append(ToolMessage(
                    content=result_text,
                    tool_call_id=tc.get("id", ""),
                ))

            total_output_tokens += tool_output_tokens

        # 首轮 tool invoke 失败 → 降级到纯文本对话
        if first_round_failed:
            # 剥离多模态内容 (image_url) — 降级路径不走工具调用,
            # 且部分模型 (DeepSeek 等) 不支持 image_url 格式
            text_only_messages = _strip_image_content(messages)
            fallback_result = LLMService.chat_with_history(
                system_prompt, text_only_messages, temperature, llm_id
            )
            fallback_result.tool_fallback = True
            return fallback_result

        # 超过最大轮次 → 强制生成最终回复
        global_logger.warning(
            f"⚠️ [LLM Tool] 达到最大轮次 {max_tool_rounds}，强制生成回复"
        )
        if callback:
            callback.on_section("信息收集已完成，正在整理回复...")
        chat_messages.append(HumanMessage(
            content="已到达工具调用轮次上限。请基于目前已获取的全部信息，用中文直接给出最终回答。用户正在等待，请不要再发起新的工具调用。"
        ))
        try:
            response = llm_with_tools.invoke(chat_messages)
        except Exception as e:
            _log_raw_response(e, log_ctx="LLM")
            raise
        reply = response.content.strip() if response.content else ""
        output_tokens = count_text_tokens(reply)
        total_output_tokens += output_tokens
        # 累积最后一轮的 API 用量 + 缓存
        usage_meta = _extract_usage_metadata(response)
        total_api_input_tokens += usage_meta["input_tokens"]
        total_api_output_tokens += usage_meta["output_tokens"]
        cache_hit_tokens += usage_meta["cache_hit_tokens"]
        cache_miss_tokens += usage_meta["cache_miss_tokens"]

        return ChatResult(
            reply=reply,
            input_tokens=input_tokens,
            output_tokens=total_output_tokens,
            prompt_cache_hit_tokens=cache_hit_tokens,
            prompt_cache_miss_tokens=cache_miss_tokens,
            api_input_tokens=total_api_input_tokens,
            api_output_tokens=total_api_output_tokens,
            search_results=all_search_results,
        )

    def _call_vlm_opencode_responses(self, image_url: str, prompt: str, model: str,
                                     api_key: str, base_url: str) -> Optional[str]:
        """opencode /responses 形态的 VLM 调用（muse-spark/grok-/gpt- 系专用）。

        与 _resolve_opencode_responses 同网关规则：api_url = {base}/responses，
        收图走 input_image（data URI 或可公网回读 URL 均可）。
        """
        base = (base_url or "").strip().rstrip("/") or "https://opencode.ai/zen/go/v1"
        api_url = f"{base}/responses"
        headers = {"Content-Type": "application/json"}
        if (api_key or "").strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        headers.update(_opencode_session_headers("opencode") or {})
        payload = {
            "model": model,
            "input": [{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_image", "image_url": image_url},
                ],
            }],
        }
        global_logger.info(f"🖼️ [VLM] 调用视觉理解(/responses) | model={model}")
        raw_resp = httpx.post(api_url, json=payload, headers=headers, timeout=_DEFAULT_TIMEOUT)
        global_logger.info(
            f"📡 [VLM] 原始 HTTP 响应 | status={raw_resp.status_code} | "
            f"body_preview={raw_resp.text[:_LOG_RESPONSE_PREVIEW_LEN]}"
        )
        raw_resp.raise_for_status()
        text = _extract_opencode_responses_text(raw_resp.json())
        if not text:
            global_logger.warning("⚠️ [VLM] /responses 返回空文本")
            return None
        return text

    def _call_vlm_sync(self, image_url: str, prompt: str, model: str = "gpt-image-2", provider: str = "vectorengine") -> Optional[str]:
        """
        VLM 同步调用核心 — 所有 VLM HTTP 逻辑的唯一实现。
        设计为同步方法，供 call_vlm() (异步委托) 和串行 VLM 调用复用。

        Args:
            image_url: 图片 URL
            prompt: 提示词
            model: 模型名称
            provider: 提供商

        Returns:
            VLM 生成的描述文本, 或 None (gpt-image 模型不支持)
        """
        try:
            from src.services.ai.llm_config_service import LLMConfigService

            # 优先从数据库获取 VLM 专属激活配置
            vlm_config = LLMConfigService.get_active_vlm_config()

            if vlm_config:
                api_key = vlm_config.api_key
                base_url = vlm_config.base_url or Config.LLM_BASE_URL
                model = vlm_config.model_name or model
                provider = vlm_config.provider
                global_logger.info(f"🔧 [VLM] 使用数据库配置 | provider={provider} | model={model}")
            else:
                # 无 VLM 激活配置 → 使用全局默认
                api_key = Config.LLM_API_KEY
                base_url = Config.LLM_BASE_URL
                global_logger.info(f"🔧 [VLM] 无激活 VLM 配置，使用全局默认 | provider={provider} | model={model}")

            # 针对 gpt-image-2 模型，暂时禁用 VLM（不支持 chat completions）
            if model.startswith('gpt-image'):
                global_logger.warning(f"⚠️ [VLM] {model} 不支持 chat completions 格式，跳过 VLM 描述")
                return None

            # ── opencode 网关：muse-spark/grok-/gpt- 系只讲 /responses，
            #    发 /chat/completions 会 400 ModelProtocolUnsupported。
            #    收图走 input_image（data URI 或 URL 均可），与测试接口同规则。
            from src.services.ai.llm_provider_catalog import opencode_test_path as _vlm_path
            _bare_model = re.sub(r"^opencode-go/", "", model or "")
            if (provider or "").lower() == "opencode" and _vlm_path(_bare_model) == "/responses":
                return self._call_vlm_opencode_responses(
                    image_url=image_url, prompt=prompt, model=_bare_model,
                    api_key=api_key, base_url=base_url,
                )

            # 对于其他支持 chat completions 的模型
            import httpx

            # ── 清洗 base_url + 构造 API 端点 (对齐 ChatOpenAI 的 /v1 前缀) ──
            clean_url = base_url.rstrip('/')
            if not clean_url.startswith(('http://', 'https://')):
                clean_url = 'https://' + clean_url
            # 去掉用户可能误填的后缀
            if clean_url.endswith('/chat/completions'):
                clean_url = clean_url[: -len('/chat/completions')]
            if clean_url.endswith('/v1'):
                clean_url = clean_url[: -len('/v1')]
            api_endpoint = f"{clean_url}/v1/chat/completions"

            payload = {
                "model": model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }],
                "temperature": 0.3,
            }

            global_logger.info(
                f"🖼️ [VLM] 调用视觉理解 | model={model} | "
                f"endpoint={api_endpoint} | image={image_url[:50]}..."
            )

            raw_resp = httpx.post(
                api_endpoint,
                json=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    # opencode 网关强制要求会话头，否则 400 MissingSessionID
                    **(_opencode_session_headers(provider) or {}),
                },
                timeout=_DEFAULT_TIMEOUT,
            )

            # ── 取证日志: 始终打印原始 HTTP 响应 (B5/G6 纪律) ──
            content_type = raw_resp.headers.get("content-type", "?")
            body_text = raw_resp.text
            global_logger.info(
                f"📡 [VLM] 原始 HTTP 响应 | status={raw_resp.status_code} | "
                f"content-type={content_type} | body_len={len(body_text)} | "
                f"body_preview={body_text[:_LOG_RESPONSE_PREVIEW_LEN]}"
            )

            raw_resp.raise_for_status()

            # ── 上游响应类型检测 (非 JSON → 代理/网关问题, 非模型问题) ──
            content_type = raw_resp.headers.get("content-type", "")
            body_text = raw_resp.text
            if "html" in content_type.lower() or body_text.lstrip().startswith("<!DOCTYPE"):
                raise ValueError(
                    f"VLM API 端点返回了 HTML 页面而非 JSON — "
                    f"base_url 可能指向了代理首页而非 API 端点。\n"
                    f"  当前 base_url: {base_url}\n"
                    f"  请求路径: {base_url}/chat/completions\n"
                    f"  HTTP {raw_resp.status_code} | content-type={content_type}\n"
                    f"  响应预览: {body_text[: _LOG_RESPONSE_PREVIEW_LEN]}\n"
                    f"  排查方向: 检查 VLM 配置的 base_url 是否正确指向 API 网关 "
                    f"(通常需要 /v1 前缀或特定路径), 而非代理的首页地址。"
                )

            # ── 解析响应体 ──
            body = raw_resp.json()
            # 防御: 双重序列化 JSON (body 是 str 而非 dict)
            if isinstance(body, str):
                global_logger.warning(
                    f"⚠️ [VLM] 响应体是双重序列化 JSON string, 正在解包 | "
                    f"str_preview={body[:_LOG_RESPONSE_PREVIEW_LEN]}"
                )
                import json as _json
                body = _json.loads(body)

            # 防御: 校验 choices 结构存在
            if not isinstance(body, dict):
                raise ValueError(
                    f"VLM 响应体不是 dict: type={type(body).__name__}, "
                    f"preview={str(body)[: _LOG_RESPONSE_PREVIEW_LEN]}"
                )
            choices = body.get("choices")
            if not choices or not isinstance(choices, list) or len(choices) == 0:
                # 检查是否是上游错误 (限流/鉴权/超时)
                error_msg = body.get("error", {}).get("message", "") if isinstance(body.get("error"), dict) else ""
                raise ValueError(
                    f"VLM 响应无 choices 数组 | "
                    f"error={error_msg or '无'} | "
                    f"body_keys={list(body.keys())} | "
                    f"body_preview={str(body)[: _LOG_RESPONSE_PREVIEW_LEN]}"
                )
            description = choices[0].get("message", {}).get("content", "")
            if not description:
                raise ValueError(
                    f"VLM 响应 choices[0].message.content 为空 | "
                    f"choice_keys={list(choices[0].keys()) if isinstance(choices[0], dict) else type(choices[0]).__name__}"
                )
            description = description.strip()

            global_logger.info(f"✅ [VLM] 描述生成成功 | length={len(description)}")
            return description

        except Exception as e:
            global_logger.error(f"❌ [VLM] 调用失败: {e}", exc_info=True)
            raise

    async def call_vlm(self, image_url: str, prompt: str, model: str = "gpt-image-2", provider: str = "vectorengine") -> Optional[str]:
        """
        调用 VLM (Vision Language Model) 进行图片理解。
        保持 async 签名以兼容现有调用方，内部委托给 _call_vlm_sync。

        Args:
            image_url: 图片 URL
            prompt: 提示词
            model: 模型名称
            provider: 提供商

        Returns:
            VLM 生成的描述文本
        """
        return self._call_vlm_sync(image_url=image_url, prompt=prompt, model=model, provider=provider)
