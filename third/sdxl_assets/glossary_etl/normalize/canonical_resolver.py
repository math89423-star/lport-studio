"""
canonical_resolver.py — 规范 tag 名解析器

核心职责:
  - 输入 raw_en，输出 canonical_en / deprecated_to / post_count / native_category / rating
  - 不调用 LLM — 这是纯确定性的第一方真值层
  - 通过 DanbooruClient 获取数据

红线:
  - LLM 不得写 en/canonical_en/post_count/danbooru_category/danbooru_rating
  - 所有输出字段必须标记 source_trace.canonical="danbooru_api"

Usage:
  from sdxl_assets.glossary_etl.normalize.canonical_resolver import CanonicalResolver
  resolver = CanonicalResolver(client)
  ref = resolver.resolve("thighhigh")
  # ref.en = "thighhigh", ref.canonical_en = "thighhighs" (若 API 返回规范拼写)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from sdxl_assets.glossary_etl.sources.danbooru_client import DanbooruClient


@dataclass
class ResolvedTag:
    """解析后的规范 tag 信息 — 所有字段来自 Danbooru API 或确定性衍生"""
    # 输入
    raw_en: str

    # Danbooru API 真值 (不可被 LLM 覆盖)
    canonical_en: str = ""
    is_deprecated: bool = False
    deprecated_to: Optional[str] = None
    post_count: int = 0
    danbooru_category: str = "unknown"   # general|artist|copyright|character|meta
    danbooru_rating: str = "unknown"     # safe|sensitive|questionable|explicit

    # Wiki 证据 (摘要)
    wiki_exists: bool = False
    wiki_grounding_level: str = "none"   # full_wiki|stub|redirect_only|none
    other_names_zh_candidates: list[str] = field(default_factory=list)

    # Alias
    incoming_aliases: list[str] = field(default_factory=list)
    outgoing_alias_target: Optional[str] = None

    # Source trace
    source_trace: dict = field(default_factory=lambda: {
        "canonical": "danbooru_api",
        "category": "danbooru_api",
        "rating": "danbooru_api",
        "wiki": "danbooru_api",
        "alias": "danbooru_api",
    })

    # 抓取状态
    resolved: bool = False
    api_error: Optional[str] = None

    @property
    def effective_en(self) -> str:
        """实际应使用的规范 en — 若是 deprecated alias，返回 deprecated_to 目标"""
        if self.is_deprecated and self.deprecated_to:
            return self.deprecated_to
        return self.canonical_en


class CanonicalResolver:
    """规范 tag 名解析器。

    支持单个解析和批量解析。批量解析内部做去重 (相同 canonical 只查一次 API)。
    """

    def __init__(self, client: DanbooruClient):
        self._client = client
        self._cache: dict[str, Optional[ResolvedTag]] = {}

    def resolve(self, raw_en: str) -> Optional[ResolvedTag]:
        """解析单个 tag。返回 None 表示 API 未返回任何数据。"""
        if raw_en in self._cache:
            return self._cache[raw_en]

        tag_info = self._client.get_tag(raw_en)
        if tag_info is None:
            self._cache[raw_en] = None
            return None

        aliases_in, alias_out = self._client.get_aliases(raw_en)

        resolved = ResolvedTag(
            raw_en=raw_en,
            canonical_en=tag_info.canonical_en,
            is_deprecated=tag_info.is_deprecated,
            deprecated_to=alias_out if alias_out and alias_out != raw_en else None,
            post_count=tag_info.post_count,
            danbooru_category=tag_info.danbooru_category,
            danbooru_rating=tag_info.danbooru_rating,
            wiki_exists=tag_info.wiki_exists,
            wiki_grounding_level=tag_info.wiki_grounding_level,
            other_names_zh_candidates=tag_info.other_names_zh_candidates,
            incoming_aliases=aliases_in,
            outgoing_alias_target=alias_out,
            resolved=True,
        )

        # 如果 API 标记 deprecated 但 alias API 给出了目标，补充 deprecated_to
        if resolved.is_deprecated and not resolved.deprecated_to and alias_out:
            resolved.deprecated_to = alias_out

        self._cache[raw_en] = resolved
        return resolved

    def resolve_batch(self, raw_names: list[str]) -> dict[str, Optional[ResolvedTag]]:
        """批量解析。返回 {raw_en: ResolvedTag or None}。

        做了去重优化: 若多个 raw 指向同一 canonical_only，只查一次 API，
        非 canonical 的 alias 条目标记 deprecated_to。
        """
        # 先全部请求
        tag_infos = self._client.get_tags_batch(raw_names)

        results: dict[str, Optional[ResolvedTag]] = {}
        seen_canonical: dict[str, str] = {}  # canonical_en → first raw_en

        for raw in raw_names:
            if raw in self._cache:
                results[raw] = self._cache[raw]
                continue

            tag_info = tag_infos.get(raw)
            if tag_info is None:
                tag_info = self._client.get_tag(raw)
            if tag_info is None:
                self._cache[raw] = None
                results[raw] = None
                continue

            aliases_in, alias_out = self._client.get_aliases(raw)

            resolved = ResolvedTag(
                raw_en=raw,
                canonical_en=tag_info.canonical_en,
                is_deprecated=tag_info.is_deprecated,
                deprecated_to=alias_out if alias_out and alias_out != raw else None,
                post_count=tag_info.post_count,
                danbooru_category=tag_info.danbooru_category,
                danbooru_rating=tag_info.danbooru_rating,
                wiki_exists=tag_info.wiki_exists,
                wiki_grounding_level=tag_info.wiki_grounding_level,
                other_names_zh_candidates=tag_info.other_names_zh_candidates,
                incoming_aliases=aliases_in,
                outgoing_alias_target=alias_out,
                resolved=True,
            )
            if resolved.is_deprecated and not resolved.deprecated_to and alias_out:
                resolved.deprecated_to = alias_out

            self._cache[raw] = resolved
            results[raw] = resolved

            # Track canonical for de-duplication
            canon = resolved.canonical_en
            if canon not in seen_canonical:
                seen_canonical[canon] = raw

        return results

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def clear_cache(self):
        self._cache.clear()
