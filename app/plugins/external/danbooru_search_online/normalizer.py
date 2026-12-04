"""
normalizer.py — 外部 API 响应归一化器

职责:
  - 将 DanbooruSearchOnline REST/MCP 原始响应映射到 L-Port CandidateTagSet
  - 补充 origin/provenance 标记
  - 检测并标记风险
"""

from __future__ import annotations

from typing import Any

from .schemas import (
    CandidateTag, CandidateTagSet, RelatedTag,
    Provenance, Diagnostics,
)


def normalize_search_response(
    raw: dict,
    request_id: str,
    transport: str = "rest",
    latency_ms: int = 0,
) -> CandidateTagSet:
    """将外部 /api/search 响应归一化为 CandidateTagSet。

    Args:
        raw: DanbooruSearchOnline /api/search 返回的原始 JSON
        request_id: 对应请求 ID
        transport: rest / mcp
        latency_ms: 调用延迟

    Returns:
        标准化 CandidateTagSet
    """
    warnings: list[str] = []
    candidates: list[CandidateTag] = []

    # 提取候选
    results = raw.get("results", [])
    for i, r in enumerate(results):
        tag = (r.get("tag") or "").strip()
        if not tag:
            warnings.append(f"结果 #{i} 缺少 tag 字段，已跳过")
            continue

        candidates.append(CandidateTag(
            tag=tag,
            category=r.get("category", "general"),
            display_name=r.get("cn_name", tag),
            score=float(r.get("final_score", 0.0)),
            rank=i + 1,
            source_query=r.get("source", ""),
            nsfw=str(r.get("nsfw", "0")) == "1",
            origin="external_plugin",
            wiki_hint=r.get("wiki", ""),
            risk_flags=[],
        ))

    # 提取 tags_string
    tags_string = raw.get("tags_all", raw.get("prompt", ""))
    if not tags_string and candidates:
        tags_string = ", ".join(c.tag for c in candidates)

    # 诊断
    diagnostics = Diagnostics(
        latency_ms=latency_ms,
        timeout=False,
        raw_response_saved=True,
        normalization_warnings=warnings,
    )

    return CandidateTagSet(
        request_id=request_id,
        plugin_id="danbooru_search_online",
        plugin_type="external_tag_search",
        transport=transport,
        status="ok",
        candidates=candidates,
        tags_string=tags_string,
        related_tags=[],
        provenance=Provenance(provider_endpoint_type=transport),
        diagnostics=diagnostics,
    )


def normalize_related_response(
    raw: list | dict,
    transport: str = "rest",
    latency_ms: int = 0,
) -> list[RelatedTag]:
    """将外部 /api/related 响应归一化为 RelatedTag 列表。

    Args:
        raw: DanbooruSearchOnline /api/related 返回的原始 JSON (list 或 {results: [...]})
        transport: rest / mcp
        latency_ms: 调用延迟

    Returns:
        标准化 RelatedTag 列表
    """
    if isinstance(raw, dict):
        items = raw.get("results", raw.get("data", []))
    elif isinstance(raw, list):
        items = raw
    else:
        return []

    related = []
    for r in items:
        tag = (r.get("tag") or "").strip()
        if not tag:
            continue
        related.append(RelatedTag(
            tag=tag,
            display_name=r.get("cn_name", tag),
            origin="external_plugin",
            relation_type="cooccurrence",
            source_tags=r.get("sources", []),
            cooc_score=float(r.get("cooc_score", 0.0)),
        ))

    return related


def create_empty_result(request_id: str, reason: str = "timeout") -> CandidateTagSet:
    """创建空结果 (超时/不可用 fallback)"""
    return CandidateTagSet(
        request_id=request_id,
        plugin_id="danbooru_search_online",
        plugin_type="external_tag_search",
        transport="rest",
        status=reason,
        candidates=[],
        tags_string="",
        provenance=Provenance(),
        diagnostics=Diagnostics(
            timeout=(reason == "timeout"),
            normalization_warnings=[f"Fallback: {reason}"],
        ),
    )
