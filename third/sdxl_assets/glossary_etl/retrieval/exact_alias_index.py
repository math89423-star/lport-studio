"""
exact_alias_index.py — 精确别名匹配索引

职责:
  - 构建 en → entry 和 zh_alias → entry 的精确哈希索引
  - 检索时优先 exact match → dense fallback
  - L-Port 裁决: IP/角色名保留精确匹配但排除语义召回

与现有 ExactRetriever (在 glossary/src/) 兼容设计:
  - 同样是 en + zh_alias + zh_gloss 精确匹配
  - 但数据源改为 candidate entries (而不是 curated glossary)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExactMatchResult:
    """精确匹配结果"""
    matched: bool = False
    match_type: str = ""          # en|zh_alias|zh_gloss|synonym
    match_query: str = ""
    entry_index: int = -1         # entries 列表索引
    en: str = ""
    zh_gloss: str = ""


class ExactAliasIndex:
    """精确别名匹配索引。

    三种匹配优先级:
      1. en 精确 (含 synonyms)
      2. zh_alias 精确
      3. zh_gloss 精确
    """

    def __init__(self):
        self._en_index: dict[str, int] = {}           # en → entry idx
        self._zh_alias_index: dict[str, list[int]] = {}  # zh_alias → [entry idxs]
        self._zh_gloss_index: dict[str, list[int]] = {}  # zh_gloss → [entry idxs]
        self._entries: list[dict] = []

    def build(self, entries: list[dict]):
        """从 entry 列表构建精确匹配索引。

        Args:
            entries: [{"en": ..., "zh_gloss": ..., "zh_aliases": [...], "synonyms": [...]}, ...]
        """
        self._entries = entries
        self._en_index.clear()
        self._zh_alias_index.clear()
        self._zh_gloss_index.clear()

        for i, e in enumerate(entries):
            en = e.get("en", "")
            if en:
                self._en_index[en] = i
                # also index without qualifier
                base = en.split("_(")[0] if "_(" in en else en
                if base != en and base not in self._en_index:
                    self._en_index[base] = i

            for syn in e.get("synonyms", []):
                if syn and syn not in self._en_index:
                    self._en_index[syn] = i

            for alias in e.get("zh_aliases", []):
                if alias:
                    self._zh_alias_index.setdefault(alias, []).append(i)

            gloss = e.get("zh_gloss", "")
            if gloss:
                self._zh_gloss_index.setdefault(gloss, []).append(i)

    def lookup(self, query: str) -> Optional[ExactMatchResult]:
        """精确匹配查询。

        Args:
            query: 用户查询词 (en / zh_alias / zh_gloss)

        Returns:
            ExactMatchResult 或 None (未命中)
        """
        q = query.strip()
        q_lower = q.lower().replace(" ", "_")

        # Priority 1: en exact
        if q_lower in self._en_index:
            idx = self._en_index[q_lower]
            return ExactMatchResult(
                matched=True, match_type="en", match_query=q_lower,
                entry_index=idx, en=self._entries[idx]["en"],
                zh_gloss=self._entries[idx].get("zh_gloss", ""),
            )

        # 尝试 synonym 变体
        if q in self._en_index:
            idx = self._en_index[q]
            return ExactMatchResult(
                matched=True, match_type="synonym", match_query=q,
                entry_index=idx, en=self._entries[idx]["en"],
                zh_gloss=self._entries[idx].get("zh_gloss", ""),
            )

        # Priority 2: zh_alias exact
        if q in self._zh_alias_index:
            idx = self._zh_alias_index[q][0]  # 取第一个
            return ExactMatchResult(
                matched=True, match_type="zh_alias", match_query=q,
                entry_index=idx, en=self._entries[idx]["en"],
                zh_gloss=self._entries[idx].get("zh_gloss", ""),
            )

        # Priority 3: zh_gloss exact
        if q in self._zh_gloss_index:
            idx = self._zh_gloss_index[q][0]
            return ExactMatchResult(
                matched=True, match_type="zh_gloss", match_query=q,
                entry_index=idx, en=self._entries[idx]["en"],
                zh_gloss=self._entries[idx].get("zh_gloss", ""),
            )

        return ExactMatchResult(matched=False)

    def lookup_batch(self, queries: list[str]) -> list[Optional[ExactMatchResult]]:
        """批量精确匹配"""
        return [self.lookup(q) for q in queries]

    @property
    def size(self) -> int:
        return len(self._entries)
