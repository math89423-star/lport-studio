"""统一 Token 计数工具。

从 ConversationSummarizer 提取 tiktoken 逻辑为独立模块，
供所有需要 Token 统计的服务复用。
"""

from typing import List, Dict, Optional

ENCODING_MODEL = "gpt-4"  # cl100k_base — 覆盖绝大多数现代模型

_encoding = None


def _get_encoding():
    """懒加载 tiktoken 编码器。"""
    global _encoding
    if _encoding is not None:
        return _encoding
    try:
        import tiktoken
        _encoding = tiktoken.encoding_for_model(ENCODING_MODEL)
    except Exception:
        _encoding = None
    return _encoding


def count_text_tokens(text: str) -> int:
    """统计纯文本的 token 数量。

    Args:
        text: 待统计文本

    Returns:
        token 数量
    """
    if not text:
        return 0
    try:
        enc = _get_encoding()
        if enc is not None:
            return len(enc.encode(text))
    except Exception:
        pass
    # 兜底：字符数 / 4
    return len(text) // 4


def count_conversation_tokens(
    system_prompt: str,
    messages: List[Dict[str, str]],
    extra_message: str = "",
) -> int:
    """统计完整 LLM 输入上下文的 token 数量。

    包含: system prompt + 历史消息 + 额外消息 + 结构开销。

    Args:
        system_prompt: 系统提示词
        messages: 历史消息列表 [{"role": "...", "content": "..."}, ...]
        extra_message: 额外的用户消息 (未在 messages 中的)

    Returns:
        估算 token 总量 (含 10% 安全边距)
    """
    total = 0

    # System prompt + 框架开销
    total += count_text_tokens(system_prompt)
    total += 4  # 角色标签 + 结构开销

    # 历史消息
    for msg in messages:
        content = msg.get("content", "")
        total += count_text_tokens(str(content))
        total += 4  # 每条消息的角色标签 + 结构开销

    # 额外消息
    if extra_message:
        total += count_text_tokens(extra_message)
        total += 4

    # 10% 安全边距：不同模型 tokenizer 有差异，宁可高估
    return int(total * 1.1)
