"""
Node R — ResolverConfig.

Centralized configuration for the resolver pipeline.
Thresholds are seeds for AR-11 calibration — not final constants.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .providers.base import ResolverProvider


@dataclass
class ResolverConfig:
    """Configuration for the Resolver pipeline.

    All thresholds are seeds for AR-11 calibration with real annotation data.
    They are not final constants and should be tuned against labeled datasets.

    Attributes:
        providers: Ordered list of providers. Order matters for capability routing.
        series_map: Franchise hint → canonical series tag mapping.
        exact_confidence: Confidence for resolved_exact anchors.
        fuzzy_confidence: Confidence for resolved_fuzzy anchors.
        unknown_query_log_path: Write-only JSONL path for unknown character queries.
        max_fuzzy_candidates: Max candidates to generate from name lookups.
    """

    # ── Providers ────────────────────────────────────────────────────────

    providers: List[ResolverProvider] = field(default_factory=list)

    # ── Series mapping ───────────────────────────────────────────────────

    series_map: Dict[str, str] = field(default_factory=lambda: {
        "崩坏星穹铁道": "honkai:_star_rail",
        "honkai: star rail": "honkai:_star_rail",
        "honkai star rail": "honkai:_star_rail",
        "原神": "genshin_impact",
        "genshin impact": "genshin_impact",
        "鸣潮": "wuthering_waves",
        "wuthering waves": "wuthering_waves",
        "绝区零": "zenless_zone_zero",
        "zenless zone zero": "zenless_zone_zero",
        "明日方舟": "arknights",
        "arknights": "arknights",
        "崩坏3rd": "honkai_impact_3rd",
        "honkai impact 3rd": "honkai_impact_3rd",
    })

    # ── Confidence thresholds (AR-11 seeds) ──────────────────────────────

    exact_confidence: float = 0.97
    fuzzy_confidence: float = 0.75
    fuzzy_name_score_threshold: float = 90.0
    fuzzy_margin_threshold: float = 8.0

    # ── Candidate limits ─────────────────────────────────────────────────

    max_fuzzy_candidates: int = 5

    # ── Unknown query log ────────────────────────────────────────────────

    unknown_query_log_path: str = ""

    # ── High-change IP series (stale faster, always strict_fresh) ────────

    high_change_ip_series: set[str] = field(default_factory=lambda: {
        "honkai:_star_rail",
        "genshin_impact",
        "wuthering_waves",
    })
