"""
rerank_pipeline.py — 召回重排管线

职责:
  - exact match → dense multi-view top-80 → reranker top-30
  - gate: category / tier / safety / renderer_allowed
  - PMI 相容性重排

不自动扩 prompt。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RerankConfig:
    """重排管线配置"""
    dense_top_k: int = 80
    rerank_top_k: int = 30
    pmi_compatibility_weight: float = 0.15  # PMI 相容性在最终排序中的权重
    min_score_threshold: float = 0.35
    popularity_weight: float = 0.15


@dataclass
class RerankItem:
    """重排单项"""
    en: str
    zh_gloss: str = ""
    category: str = ""
    tier: str = ""
    semantic_score: float = 0.0
    popularity_score: float = 0.0
    pmi_compatibility: float = 0.0
    final_score: float = 0.0
    passed_gate: bool = True
    gate_reason: str = ""


class RerankPipeline:
    """召回重排管线。

    流程:
      1. 输入: dense multi-view top-80 candidates
      2. Gate: 过滤 category block/tier block/safety block/renderer block
      3. Score: semantic + popularity + PMI compatibility 加权
      4. 输出: top-30
    """

    def __init__(self, config: Optional[RerankConfig] = None):
        self.config = config or RerankConfig()

    def gate(self, items: list[dict], allowed_tiers: Optional[set[str]] = None) -> list[dict]:
        """门控过滤。

        Gate rules:
          - renderer_allowed=false → blocked
          - safety_route=blocked/political → blocked
          - tier not in allowed_tiers → blocked (if specified)
          - category=entity → blocked (不进 visual glossary)
        """
        if allowed_tiers is None:
            allowed_tiers = {"core", "common", "longtail"}

        passed = []
        for item in items:
            # Safety gate
            if item.get("renderer_allowed") is False:
                continue
            if item.get("safety_route") in ("blocked", "political"):
                continue

            # Entity gate
            if item.get("category") == "entity":
                continue

            # Tier gate
            tier = item.get("tier", "")
            if tier and allowed_tiers and tier not in allowed_tiers:
                continue

            passed.append(item)

        return passed

    def score(self, items: list[dict], semantic_scores: Optional[dict[str, float]] = None) -> list[RerankItem]:
        """计算最终得分。

        final_score = semantic * (1 - w_pop - w_pmi) + popularity * w_pop + pmi * w_pmi
        """
        cfg = self.config
        results = []

        for item in items:
            en = item.get("en", "")
            semantic = semantic_scores.get(en, item.get("semantic_score", 0.5)) if semantic_scores else item.get("semantic_score", 0.5)
            post_count = item.get("post_count", 0)
            pmi = item.get("pmi_compatibility", 0.0)

            # Normalize popularity score
            import math
            pop_score = math.log1p(post_count) / 15.0 if post_count > 0 else 0.0

            final = (
                semantic * (1 - cfg.popularity_weight - cfg.pmi_compatibility_weight)
                + pop_score * cfg.popularity_weight
                + pmi * cfg.pmi_compatibility_weight
            )

            results.append(RerankItem(
                en=en,
                zh_gloss=item.get("zh_gloss", ""),
                category=item.get("category", ""),
                tier=item.get("tier", ""),
                semantic_score=round(semantic, 4),
                popularity_score=round(pop_score, 4),
                pmi_compatibility=round(pmi, 4),
                final_score=round(final, 4),
            ))

        # Sort by final score
        results.sort(key=lambda x: -x.final_score)
        return results[:self.config.rerank_top_k]

    def run(
        self,
        dense_candidates: list[dict],
        seed_tags: Optional[list[str]] = None,
        pmi_index=None,
        allowed_tiers: Optional[set[str]] = None,
    ) -> list[RerankItem]:
        """完整重排管线: gate → score → output"""
        # Gate
        gated = self.gate(dense_candidates, allowed_tiers)

        # Compute PMI compatibility if seed_tags + pmi_index provided
        if seed_tags and pmi_index:
            for item in gated:
                en = item.get("en", "")
                item["pmi_compatibility"] = sum(
                    pmi_index.get_compatibility(en, seed)
                    for seed in seed_tags
                ) / max(len(seed_tags), 1)

        # Score
        return self.score(gated)
