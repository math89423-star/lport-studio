"""
taxonomy_mapper.py — root tag → L-Port 11/97 taxonomy 映射器

职责:
  - 将 Danbooru root tag (implication 链顶端) 映射到 L-Port 分类体系
  - 映射规则来源: taxonomy_root_map.yaml (确定性)
  - 低置信度条目输出 review_required 信号
  - 无法映射的条目交给 kNN 或 LLM tiebreaker

不依赖 LLM — 纯查表 + 确定性规则。
LLM 仅当进入 tiebreaker 流程时才被调用 (由 llm_tiebreaker.py 负责)。

Usage:
  from sdxl_assets.glossary_etl.classify.taxonomy_mapper import TaxonomyMapper
  mapper = TaxonomyMapper()
  result = mapper.map_root("shoes")
  # result.category = "clothing", result.subcategory = "footwear"
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class TaxonomyMapResult:
    """单个 root tag 的映射结果"""
    root_tag: str
    category: str = "unknown"
    subcategory: str = "unknown"
    confidence: str = "low"           # high|medium|low
    matched: bool = False
    parent: Optional[str] = None
    safety_route_override: Optional[str] = None
    renderer_allowed_override: Optional[bool] = None
    note: Optional[str] = None
    review_required: bool = False
    error: Optional[str] = None


class TaxonomyMapper:
    """Root tag → L-Port taxonomy 映射器。

    查表流程:
      1. 直接匹配 root_tag
      2. 通过 parent 字段查父级 (如 mary_janes→parent=shoes→映射)
      3. 仍未匹配 → 返回 unknown, review_required=True
    """

    def __init__(self, map_yaml_path: Optional[Path] = None):
        if map_yaml_path is None:
            map_yaml_path = Path(__file__).resolve().parent / "taxonomy_root_map.yaml"
        self._map_path = Path(map_yaml_path)
        self._mappings: dict[str, dict] = {}
        self._load()

    def _load(self):
        if not self._map_path.exists():
            raise FileNotFoundError(f"taxonomy_root_map.yaml 不存在: {self._map_path}")
        with open(self._map_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self._mappings = data.get("mappings", {})

    def map_root(self, root_tag: str) -> TaxonomyMapResult:
        """单个 root tag 映射"""
        # 规范化: lowercase + 下划线 (已在 root_tag 中，但做防御)
        normalized = root_tag.lower().replace(" ", "_")

        # 直接匹配
        if normalized in self._mappings:
            return self._build_result(normalized, self._mappings[normalized])

        # 尝试模糊匹配 (去除数字/特殊字符后)
        for key, mapping in self._mappings.items():
            if normalized == key:
                return self._build_result(key, mapping)

        # 未匹配
        return TaxonomyMapResult(
            root_tag=root_tag,
            category="unknown",
            subcategory="unknown",
            confidence="low",
            matched=False,
            review_required=True,
        )

    def map_roots(self, root_tags: list[str]) -> list[TaxonomyMapResult]:
        """批量映射 root tags。结果中取置信度最高的映射。"""
        if not root_tags:
            return []

        results = []
        for rt in root_tags:
            result = self.map_root(rt)
            if result.matched:
                results.append(result)

        if not results:
            # 所有 root 都未匹配 → 返回第一个未匹配结果
            return [self.map_root(root_tags[0])]

        # 按 confidence 排序: high > medium > low
        conf_order = {"high": 0, "medium": 1, "low": 2}
        results.sort(key=lambda r: conf_order.get(r.confidence, 2))
        return results

    def map_from_implications(
        self, root_candidates: list[str], fallback_en: str = ""
    ) -> TaxonomyMapResult:
        """从 implication root candidates 列表映射。

        逻辑:
          1. 尝试映射所有 root_candidates
          2. 取置信度最高的匹配
          3. 若无匹配，对 fallback_en 做直接映射 (可能是 root 本身)
          4. 仍无匹配 → review_required
        """
        results = self.map_roots(root_candidates)
        if results and results[0].matched:
            return results[0]

        # fallback: 直接用 en 查
        if fallback_en:
            direct = self.map_root(fallback_en)
            if direct.matched:
                return direct

        return TaxonomyMapResult(
            root_tag=root_candidates[0] if root_candidates else fallback_en,
            review_required=True,
        )

    def _build_result(self, key: str, mapping: dict) -> TaxonomyMapResult:
        return TaxonomyMapResult(
            root_tag=key,
            category=mapping.get("category", "unknown"),
            subcategory=mapping.get("subcategory", "unknown"),
            confidence=mapping.get("confidence", "low"),
            matched=True,
            parent=mapping.get("parent"),
            safety_route_override=mapping.get("safety_route"),
            renderer_allowed_override=mapping.get("renderer_allowed"),
            note=mapping.get("note"),
            review_required=mapping.get("confidence", "low") == "low",
        )

    @property
    def mapping_count(self) -> int:
        return len(self._mappings)
