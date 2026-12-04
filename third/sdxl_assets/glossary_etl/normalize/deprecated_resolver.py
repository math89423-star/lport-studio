"""
deprecated_resolver.py — 废弃标签重定向解析器

职责:
  - 检测 en 是否为 deprecated alias
  - 解析到 canonical target
  - 输出 deprecated redirect 信息 (供 S1_AUTO_FIX_OBJECTIVE 使用)

不依赖 LLM — 基于 Danbooru API first-party 数据。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sdxl_assets.glossary_etl.sources.danbooru_client import DanbooruClient


@dataclass
class DeprecatedResult:
    """废弃标签解析结果"""
    raw_en: str
    is_deprecated: bool = False
    canonical_target: Optional[str] = None
    reason: str = ""   # alias|api_deprecated|not_deprecated


class DeprecatedResolver:
    """废弃标签解析器。

    判定逻辑:
      1. Danbooru API 标记 is_deprecated=true → 废弃
      2. Tag alias 存在 (antecedent → consequent) → 别名指向
      3. 两者同时存在 → 以 API 为准
    """

    def __init__(self, client: DanbooruClient):
        self._client = client

    def resolve(self, raw_en: str) -> DeprecatedResult:
        """解析单个 tag 的废弃/别名状态"""
        tag_info = self._client.get_tag(raw_en)
        if tag_info is None:
            return DeprecatedResult(raw_en=raw_en, is_deprecated=False, reason="api_no_data")

        # 优先: API 标记 deprecated
        if tag_info.is_deprecated:
            target = tag_info.deprecated_to
            if not target:
                # 尝试 alias API
                _, alias_target = self._client.get_aliases(raw_en)
                target = alias_target
            return DeprecatedResult(
                raw_en=raw_en,
                is_deprecated=True,
                canonical_target=target,
                reason="api_deprecated" if tag_info.is_deprecated else "alias",
            )

        # 次选: alias 指向
        _, alias_target = self._client.get_aliases(raw_en)
        if alias_target and alias_target != raw_en:
            return DeprecatedResult(
                raw_en=raw_en,
                is_deprecated=True,
                canonical_target=alias_target,
                reason="alias",
            )

        return DeprecatedResult(raw_en=raw_en, is_deprecated=False, reason="not_deprecated")
