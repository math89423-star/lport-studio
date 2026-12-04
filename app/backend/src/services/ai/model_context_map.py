"""模型→上下文窗口大小映射。

硬编码注册表，按 model_name 前缀匹配。新模型在此加一行即可，不走 DB。

统一探测: 对所有 provider 优先 HTTP 探测运行中服务的实际上下文窗口，
探测成功即用（5 min TTL 缓存）；探测失败 / 不可达 → 回退静态注册表。

优先级: token_budget_cap > HTTP 动态探测 > llama_command 解析 > 前缀匹配 > 默认值
"""

from __future__ import annotations

import logging
import re
import time
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# ── 注册表 (前缀 → 上下文窗口 tokens) ──
# DeepSeek v4-flash 128K / v4-pro 1M
MODEL_CONTEXT_WINDOWS: dict[str, int] = {
    # DeepSeek
    "deepseek-v4-flash": 128_000,
    "deepseek-v4-pro": 1_048_576,
    # OpenAI
    "gpt-4o": 128_000,
    "gpt-4-turbo": 128_000,
    "gpt-4-32k": 32_768,
    "gpt-4": 8_192,
    "gpt-3.5-turbo": 16_384,
    "o1": 200_000,
    "o3": 200_000,
    "o4": 200_000,
    # Anthropic / Claude
    "claude-3-opus": 200_000,
    "claude-3-sonnet": 200_000,
    "claude-3-haiku": 48_000,
    "claude-3-5": 200_000,
    "claude-3-7": 200_000,
    "claude-4": 200_000,
    # Google Gemini
    "gemini-2": 1_048_576,
    "gemini-1.5": 1_048_576,
    "gemini-1.0": 32_768,
    # 本地模型 (ollama/llama.cpp 典型上下文)
    "qwen2": 128_000,
    "qwen3": 128_000,
    "llama-3": 128_000,
    "llama3": 128_000,
    "mistral": 32_768,
    "mixtral": 32_768,
    "command-r": 128_000,
    # 未列出模型的兜底
    "default": 128_000,
}

DEFAULT_CONTEXT_WINDOW = 128_000

# ── HTTP 探测常量 ──
_PROBE_TIMEOUT = 3.0       # 探测超时（秒），快速失败不阻塞调用链
_PROBE_CACHE_TTL = 300.0   # 缓存 5 分钟，避免每次对话都发 HTTP

# 模块级缓存: {cache_key: (timestamp, n_ctx)}
_probe_cache: dict[str, tuple[float, int]] = {}


def get_context_window(model_name: str) -> int:
    """按前缀匹配查找模型原生上下文窗口。未匹配返回 DEFAULT_CONTEXT_WINDOW。

    Args:
        model_name: 模型标识符，如 "deepseek-v4-flash"、"gpt-4o-2024-08-06"

    Returns:
        上下文窗口大小 (tokens)
    """
    if not model_name:
        return DEFAULT_CONTEXT_WINDOW
    lower = model_name.lower().strip()
    for prefix, size in MODEL_CONTEXT_WINDOWS.items():
        if lower.startswith(prefix):
            return size
    return DEFAULT_CONTEXT_WINDOW


def _parse_ctx_from_llama_command(llama_command: str) -> Optional[int]:
    """从 llama.cpp 启动命令中提取 -c <ctx_size>。

    Args:
        llama_command: 完整启动命令字符串

    Returns:
        上下文窗口大小，未找到返回 None
    """
    if not llama_command:
        return None
    m = re.search(r'(?:^|\s)-c\s+(\d+)', str(llama_command))
    if m:
        try:
            return int(m.group(1))
        except (ValueError, TypeError):
            pass
    return None


def _extract_ctx_from_model_list(data: dict) -> Optional[int]:
    """从 /v1/models 或等效端点的响应中提取上下文窗口。

    兼容多种 provider 的返回格式:
      - llama.cpp:  data[0].meta.n_ctx
      - Gemini:     models[0].inputTokenLimit
      - 通用回退:   遍历所有字段找 max_tokens / context_window / context_length 等
    """
    if not isinstance(data, dict):
        return None

    # ── 路径 1: OpenAI 格式 data[] ──
    models = data.get('data', [])
    if isinstance(models, list):
        for entry in models:
            if not isinstance(entry, dict):
                continue
            # llama.cpp
            meta = entry.get('meta', {})
            if isinstance(meta, dict) and meta.get('n_ctx'):
                try:
                    return int(meta['n_ctx'])
                except (ValueError, TypeError):
                    pass
            # 通用: 直接在 entry 上找
            for key in ('max_tokens', 'context_window', 'context_length',
                         'max_seq_len', 'n_ctx', 'max_input_tokens'):
                val = entry.get(key)
                if val:
                    try:
                        return int(val)
                    except (ValueError, TypeError):
                        continue

    # ── 路径 2: Gemini 格式 models[] ──
    gemini_models = data.get('models', [])
    if isinstance(gemini_models, list):
        for entry in gemini_models:
            if not isinstance(entry, dict):
                continue
            input_limit = entry.get('inputTokenLimit')
            if input_limit:
                try:
                    return int(input_limit)
                except (ValueError, TypeError):
                    pass

    return None


def _probe_context_window(base_url: str, provider: str, model_name: str = "") -> Optional[int]:
    """HTTP 探测运行中 LLM 服务的上下文窗口。

    统一探测所有 provider:
      1. ollama:        POST /api/show → model_info.context_length
      2. OpenAI 兼容:   GET  /v1/models → 多格式提取 (llama.cpp / Gemini / 通用)
      3. 通用回退:      GET  /slots → [0].n_ctx

    所有异常静默捕获，探测失败返回 None 让调用方走兜底逻辑。

    Args:
        base_url: 服务地址
        provider: provider 标识
        model_name: 模型名 (ollama /api/show 需要)

    Returns:
        上下文窗口大小，探测失败返回 None
    """
    if not base_url:
        return None

    clean_url = base_url.strip().rstrip('/')
    if not clean_url.startswith(('http://', 'https://')):
        clean_url = 'https://' + clean_url

    provider_lower = (provider or '').lower()

    try:
        with httpx.Client(trust_env=True, verify=True, timeout=_PROBE_TIMEOUT) as client:
            # ── ollama: /api/show ──
            if provider_lower == 'ollama' and model_name:
                try:
                    r = client.post(f'{clean_url}/api/show', json={'name': model_name})
                    if r.status_code == 200:
                        data = r.json()
                        model_info = data.get('model_info', {}) if isinstance(data, dict) else {}
                        ctx = model_info.get('context_length')
                        if not ctx:
                            for val in model_info.values():
                                if isinstance(val, dict) and 'context_length' in val:
                                    ctx = val['context_length']
                                    break
                        if ctx:
                            try:
                                return int(ctx)
                            except (ValueError, TypeError):
                                pass
                except Exception:
                    pass

            # ── /v1/models (llama.cpp / OpenAI / Gemini / DeepSeek 等) ──
            try:
                r = client.get(f'{clean_url}/v1/models')
                if r.status_code == 200:
                    ctx = _extract_ctx_from_model_list(r.json())
                    if ctx:
                        return ctx
            except Exception:
                pass

            # ── /slots (llama.cpp 专用回退) ──
            try:
                r = client.get(f'{clean_url}/slots')
                if r.status_code == 200:
                    data = r.json()
                    if isinstance(data, list) and data:
                        n_ctx = data[0].get('n_ctx')
                        if n_ctx:
                            try:
                                return int(n_ctx)
                            except (ValueError, TypeError):
                                pass
            except Exception:
                pass

    except Exception:
        pass

    return None


def _cached_probe(base_url: str, provider: str, model_name: str = "") -> Optional[int]:
    """带 TTL 缓存的 HTTP 探测。

    缓存 key = f"{provider}:{base_url}"，5 分钟内命中直接返回缓存的 n_ctx。
    """
    cache_key = f"{provider}:{base_url}"
    now = time.monotonic()
    cached = _probe_cache.get(cache_key)
    if cached:
        ts, val = cached
        if now - ts < _PROBE_CACHE_TTL:
            return val
        else:
            del _probe_cache[cache_key]

    result = _probe_context_window(base_url, provider, model_name)
    if result is not None:
        _probe_cache[cache_key] = (now, result)
    return result


def get_effective_context_window(llm_config: Optional[object] = None) -> int:
    """确定有效上下文窗口——统一探测 + 多级回退。

    优先级 (所有 provider 通用):
      1. token_budget_cap     — 用户显式覆盖（最高优先）
      2. HTTP 动态探测        — 从运行中服务读取实际上下文窗口 (5 min TTL)
      3. llama_command 解析   — 仅 llama / ollama, DB 中的 -c 参数快照
      4. model_name 前缀匹配  — 静态注册表
      5. DEFAULT_CONTEXT_WINDOW — 128K

    Args:
        llm_config: LLMConfig ORM 对象

    Returns:
        有效上下文窗口大小 (tokens)
    """
    # ── 优先级 1: token_budget_cap 用户显式覆盖 ──
    if llm_config is not None:
        cap = getattr(llm_config, "token_budget_cap", None)
        if cap:
            try:
                cap_int = int(cap)
                if cap_int > 0:
                    return cap_int
            except (ValueError, TypeError):
                pass

    # ── 优先级 2~3: HTTP 动态探测 (所有 provider) ──
    if llm_config is not None:
        provider = (getattr(llm_config, "provider", "") or "").lower()
        base_url = getattr(llm_config, "base_url", "") or ""
        model_name = getattr(llm_config, "model_name", "") or ""

        # [优先级 2] HTTP 动态探测 — 所有 provider 通用
        if base_url:
            probed = _cached_probe(base_url, provider, model_name)
            if probed:
                logger.info(
                    "🔍 [ContextProbe] 动态探测成功 | provider=%s base_url=%s n_ctx=%d",
                    provider, base_url, probed,
                )
                return probed
            logger.debug(
                "🔍 [ContextProbe] 探测未命中 | provider=%s base_url=%s → 回退",
                provider, base_url,
            )

        # [优先级 3] llama_command 解析 — 仅本地 provider 有此字段
        llama_cmd = getattr(llm_config, "llama_command", "") or ""
        parsed = _parse_ctx_from_llama_command(llama_cmd)
        if parsed:
            logger.info(
                "🔍 [ContextProbe] llama_command 解析 | provider=%s -c %d",
                provider, parsed,
            )
            return parsed

    # ── 优先级 4: model_name 前缀匹配 ──
    model_name: str = getattr(llm_config, "model_name", "") if llm_config else ""
    return get_context_window(model_name)
