"""Token 用量计算辅助函数。

聚合 token_counter、model_context_map、LLMConfig 三方信息，
产出 TokenUsage，供 ChatService 返回给前端。
"""

from dataclasses import dataclass
from typing import List, Dict, Optional

from src.models.config_model import LLMConfig
from src.services.ai.token_counter import count_conversation_tokens
from src.services.ai.model_context_map import get_effective_context_window


@dataclass
class TokenUsage:
    """一次对话调用的 token 用量快照，含多 provider 缓存命中统计。

    input_tokens / output_tokens: 优先使用 API 实际报告值, 退用本地估算。
    """
    used: int
    total: int
    percentage: float
    input_tokens: int
    output_tokens: int
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0


def calculate_usage(
    system_prompt: str,
    messages: List[Dict[str, str]],
    output_tokens: int = 0,
    llm_config: Optional[LLMConfig] = None,
    cache_hit_tokens: int = 0,
    cache_miss_tokens: int = 0,
    api_input_tokens: int = 0,
    api_output_tokens: int = 0,
) -> TokenUsage:
    """计算上下文窗口用量。

    Args:
        system_prompt: 系统提示词
        messages: 历史消息列表
        output_tokens: LLM 输出 token 数 (本地估算, api_output_tokens 非零时被覆盖)
        llm_config: 活跃 LLM 配置 (None 时自动查找)
        cache_hit_tokens: 缓存命中 token 数 (多 provider 兼容)
        cache_miss_tokens: 缓存未命中 token 数
        api_input_tokens: API 实际报告的 prompt_tokens (非零时优先使用)
        api_output_tokens: API 实际报告的 completion_tokens (非零时优先使用)

    Returns:
        TokenUsage
    """
    # 输入 token 数: API 实际值优先, 本地估算 fallback
    local_input: int = count_conversation_tokens(system_prompt, messages)
    input_tokens: int = api_input_tokens if api_input_tokens > 0 else local_input

    # 输出 token 数: API 实际值优先, 本地估算 fallback
    resolved_output: int = api_output_tokens if api_output_tokens > 0 else output_tokens

    # 有效上下文窗口
    if llm_config is None:
        try:
            llm_config = LLMConfig.query.filter_by(is_active=True).first()
        except Exception:
            llm_config = None
    context_window: int = get_effective_context_window(llm_config)

    # 总消耗 = 输入 + 输出
    used: int = input_tokens + resolved_output

    # 百分比
    percentage: float = (
        round((used / context_window) * 100, 1) if context_window > 0 else 0.0
    )

    return TokenUsage(
        used=used,
        total=context_window,
        percentage=percentage,
        input_tokens=input_tokens,
        output_tokens=resolved_output,
        cache_hit_tokens=cache_hit_tokens,
        cache_miss_tokens=cache_miss_tokens,
    )
