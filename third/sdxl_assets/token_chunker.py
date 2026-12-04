"""TokenChunker — 75-token 黄金法则分 chunk。

确定性代码。BREAK 必须落在语义边界（逗号分隔的 tag 之间），
不拆 binding_group、不拆主体与关键修饰、不拆 LoRA trigger。
"""

from __future__ import annotations

from typing import List, Optional

# SDXL CLIP text encoder token limit
CLIP_TOKEN_LIMIT = 75
# Safety margin to avoid edge cases
CHUNK_TARGET = 70


def estimate_tokens(text: str) -> int:
    """近似估算 CLIP token 数。

    CLIP 用 BPE tokenizer (~50k vocab)。Danbooru tag 场景：
    - 常见 tag (1-2 words) ≈ 2-3 tokens
    - 含特殊字符 tag ≈ 3-5 tokens
    - ", " 分隔 ≈ 1 token overhead

    经验公式：tag_count * 2.5 + 特殊调整
    """
    if not text:
        return 0
    tags = [t.strip() for t in text.split(",") if t.strip()]
    base = len(tags) * 2.5  # average tokens per tag
    # Long tags (>20 chars) use more tokens
    for tag in tags:
        if len(tag) > 20:
            base += 0.5
    return max(1, int(base + 0.5))


def chunk_prompt(
    prompt: str,
    *,
    anchors: Optional[List[str]] = None,
    binding_groups: Optional[List[List[str]]] = None,
    token_limit: int = CLIP_TOKEN_LIMIT,
) -> List[str]:
    """将 prompt 按 75-token 法则分 chunk。

    Args:
        prompt: 逗号分隔的完整 prompt。
        anchors: 主体锚点列表（每个 chunk 重复第一个锚点）。
        binding_groups: 不可拆散的 tag 组列表。
            例如 [["1girl", "silver hair", "red eyes"], ...]。
        token_limit: chunk 的 token 上限（默认 75）。

    Returns:
        chunk 列表。若 prompt 未超限则返回单元素列表。
    """
    if not prompt:
        return [""]

    # 按逗号分割 tag
    tags = [t.strip() for t in prompt.split(",") if t.strip()]
    if not tags:
        return [prompt]

    # 单 chunk 够用 → 直接返回
    if estimate_tokens(prompt) <= token_limit:
        return [prompt]

    # 构建 binding 映射：tag → group_index
    binding_map: dict[str, int] = {}
    if binding_groups:
        for gi, group in enumerate(binding_groups):
            for t in group:
                binding_map[t.lower().strip()] = gi

    anchors = anchors or []
    anchor_tags = anchors if anchors else []

    chunks: List[str] = []
    current_tags: List[str] = []
    current_len = 0

    for tag in tags:
        tag_tokens = estimate_tokens(tag)

        # 若当前 tag 属于某个 binding group，收集整个 group 的 token 数
        group_tokens = 0
        group_tags: List[str] = []
        key = tag.lower().strip()
        if key in binding_map:
            gi = binding_map[key]
            group = binding_groups[gi] if binding_groups else []
            group_tags = [g for g in group if g.lower().strip() in {t.lower().strip() for t in tags}]
            group_tokens = sum(estimate_tokens(g) for g in group_tags)

        total_add = group_tokens if group_tokens else tag_tokens
        sep_tokens = 2 if current_tags else 0

        if current_len + sep_tokens + total_add <= CHUNK_TARGET:
            # 能放下：追加
            if group_tags:
                for g in group_tags:
                    if g not in current_tags:
                        current_tags.append(g)
                current_len += sep_tokens + group_tokens
            else:
                current_tags.append(tag)
                current_len += sep_tokens + tag_tokens
        else:
            # 放不下：开启新 chunk
            if current_tags:
                chunks.append(", ".join(current_tags))

            # 新 chunk：复用所有锚点
            current_tags = list(anchor_tags)
            current_len = estimate_tokens(", ".join(current_tags)) + 2 if current_tags else 0

            # 将当前 tag（或 group）放入新 chunk
            if group_tags:
                for g in group_tags:
                    current_tags.append(g)
                current_len += estimate_tokens(", ".join(current_tags)) - (estimate_tokens(", ".join(anchor_tags)) if anchor_tags else 0)
            else:
                current_tags.append(tag)
                current_len += tag_tokens

    # 最后一个 chunk
    if current_tags:
        chunks.append(", ".join(current_tags))

    return chunks if chunks else [prompt]


def chunk_with_break(prompt: str, **kwargs) -> str:
    """分 chunk 后用 BREAK 关键字连接，返回单个字符串。

    SDXL 语法：用 BREAK 关键字分隔 chunk，
    CLIP 文本编码器会将 BREAK 前后的 token 分别编码为 75-token 块。
    """
    chunks = chunk_prompt(prompt, **kwargs)
    return " BREAK ".join(chunks)


def get_chunk_info(prompt: str, **kwargs) -> dict:
    """返回分 chunk 诊断信息，不实际修改 prompt。"""
    chunks = chunk_prompt(prompt, **kwargs)
    return {
        "chunk_count": len(chunks),
        "chunks": [{"text": c[:120] + ("..." if len(c) > 120 else ""), "est_tokens": estimate_tokens(c)} for c in chunks],
        "total_tags": len(prompt.split(",")) if prompt else 0,
        "original_est_tokens": estimate_tokens(prompt),
        "needs_chunking": len(chunks) > 1,
    }
