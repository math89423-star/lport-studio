"""
Node R — FixtureProvider.

Synthetic fixture data for CI / unit tests. No external data dependency.

P0 fixtures:
  - 大黑塔 → the_herta_(honkai:_star_rail)
  - 黑塔 → herta_(honkai:_star_rail)
  - 达黑塔 → fuzzy candidate → 大黑塔
  - 崩坏星穹铁道 → honkai:_star_rail (series)
  - unknown_xxx → miss
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..enums import (
    AssetType,
    ProviderCapability,
    EvidenceLevel,
    ProviderStatus,
    Namespace,
    TokenFormat,
)
from ..schemas import (
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
    ProviderResult,
)
from .base import (
    ResolverProvider,
    ProviderHealth,
    make_provider_result,
    make_miss_result,
)


# ── Fixture data ───────────────────────────────────────────────────────────

_FIXTURE_CHARACTERS: Dict[str, Dict[str, Any]] = {
    "大黑塔": {
        "canonical_token": "the_herta_(honkai:_star_rail)",
        "series_tag": "honkai:_star_rail",
        "display_name": "The Herta",
        "aliases": ["大黑塔", "the herta", "the_herta"],
        "post_count": 3346,
        "identity_attributes": {
            "hair": ["purple_hair", "long_hair"],
            "eyes": ["purple_eyes"],
            "face": [],
            "body": [],
        },
        "default_outfit_tags": {
            "headwear": ["witch_hat"],
            "upper": ["dress", "purple_dress"],
            "lower": [],
            "legwear": ["pantyhose"],
            "footwear": ["heels"],
            "accessories": [],
        },
    },
    "黑塔": {
        "canonical_token": "herta_(honkai:_star_rail)",
        "series_tag": "honkai:_star_rail",
        "display_name": "Herta",
        "aliases": ["黑塔", "herta"],
        "post_count": 1800,
        "identity_attributes": {
            "hair": ["brown_hair", "long_hair"],
            "eyes": ["brown_eyes"],
            "face": [],
            "body": [],
        },
        "default_outfit_tags": {
            "headwear": ["beret"],
            "upper": ["dress"],
            "lower": [],
            "legwear": [],
            "footwear": [],
            "accessories": [],
        },
    },
    "三月七": {
        "canonical_token": "march_7th_(honkai:_star_rail)",
        "series_tag": "honkai:_star_rail",
        "display_name": "March 7th",
        "aliases": ["三月七", "march 7th", "march_7th"],
        "post_count": 2100,
        "identity_attributes": {
            "hair": ["pink_hair", "twin_tails"],
            "eyes": ["pink_eyes"],
            "face": [],
            "body": [],
        },
        "default_outfit_tags": {
            "headwear": [],
            "upper": ["dress", "pink_dress"],
            "lower": [],
            "legwear": [],
            "footwear": ["boots"],
            "accessories": [],
        },
    },
    "崩坏星穹铁道": {
        "canonical_token": "honkai:_star_rail",
        "series_tag": "honkai:_star_rail",
    },
    "鸣潮": {
        "canonical_token": "wuthering_waves",
        "series_tag": "wuthering_waves",
    },
}


# Typo → correct mapping
_FIXTURE_TYPOS: Dict[str, str] = {
    "达黑塔": "大黑塔",
    "三月其": "三月七",
    "那西达": "纳西妲",
}


# Exact token → character mapping (for token_lookup verification)
_FIXTURE_TOKENS: Dict[str, Dict[str, Any]] = {
    "the_herta_(honkai:_star_rail)": _FIXTURE_CHARACTERS["大黑塔"],
    "herta_(honkai:_star_rail)": _FIXTURE_CHARACTERS["黑塔"],
    "march_7th_(honkai:_star_rail)": _FIXTURE_CHARACTERS["三月七"],
    "honkai:_star_rail": _FIXTURE_CHARACTERS["崩坏星穹铁道"],
    "wuthering_waves": _FIXTURE_CHARACTERS["鸣潮"],
}


# ── Provider implementation ────────────────────────────────────────────────

@dataclass
class FixtureProvider:
    """Synthetic fixture provider for CI and unit tests.

    Provides deterministic results for P0 test cases.
    Does NOT require any external data or network access.
    """

    id: str = "fixture"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.NAME_LOOKUP,
        ProviderCapability.TOKEN_LOOKUP,
        ProviderCapability.FUZZY_SEARCH,
        ProviderCapability.APPEARANCE_LOOKUP,
        ProviderCapability.DISAMBIGUATION,
        ProviderCapability.CANONICAL_TOKEN,
    })
    is_online: bool = False

    def healthcheck(self) -> ProviderHealth:
        return ProviderHealth(available=True, latency_ms=0.0)

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Look up character by name from fixture data."""
        candidates: List[Dict[str, Any]] = []

        for name in request.name_candidates:
            entry = _FIXTURE_CHARACTERS.get(name)
            if entry:
                candidates.append({
                    "name": name,
                    "canonical_token": entry["canonical_token"],
                    "series_tag": entry.get("series_tag", ""),
                    "display_name": entry.get("display_name", name),
                    "post_count": entry.get("post_count", 0),
                    "match_type": "exact",
                })

        if not candidates:
            # try raw_query
            entry = _FIXTURE_CHARACTERS.get(request.raw_query)
            if entry:
                candidates.append({
                    "name": request.raw_query,
                    "canonical_token": entry["canonical_token"],
                    "series_tag": entry.get("series_tag", ""),
                    "display_name": entry.get("display_name", request.raw_query),
                    "post_count": entry.get("post_count", 0),
                    "match_type": "exact",
                })

        if candidates:
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="fixture_provider",
            )

        return make_miss_result(self.id, source="fixture_provider")

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Verify canonical token against fixture token list."""
        entry = _FIXTURE_TOKENS.get(request.token)

        if entry:
            candidates = [{
                "token": request.token,
                "category": "character",
                "series_tag": entry.get("series_tag", ""),
                "post_count": entry.get("post_count", 0),
                "match_type": "exact",
            }]
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                candidates=candidates,
                source="fixture_provider",
                snapshot_version="fixture@test",
            )

        return make_miss_result(self.id, source="fixture_provider")

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search — handles typos via fixture typo table."""
        candidates: List[Dict[str, Any]] = []

        query = request.query.strip()

        # exact match first
        entry = _FIXTURE_CHARACTERS.get(query)
        if entry:
            candidates.append({
                "name": query,
                "canonical_token": entry["canonical_token"],
                "series_tag": entry.get("series_tag", ""),
                "display_name": entry.get("display_name", query),
                "post_count": entry.get("post_count", 0),
                "match_score": 100,
                "match_type": "exact",
            })
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="fixture_provider",
            )

        # typo check
        if query in _FIXTURE_TYPOS:
            corrected = _FIXTURE_TYPOS[query]
            entry = _FIXTURE_CHARACTERS.get(corrected)
            if entry:
                candidates.append({
                    "name": corrected,
                    "original_query": query,
                    "canonical_token": entry["canonical_token"],
                    "series_tag": entry.get("series_tag", ""),
                    "display_name": entry.get("display_name", corrected),
                    "post_count": entry.get("post_count", 0),
                    "match_score": 90,
                    "match_type": "fuzzy_typo_correction",
                })
                return make_provider_result(
                    self.id,
                    status=ProviderStatus.OK,
                    evidence_level=EvidenceLevel.E1_NAME_ONLY,
                    candidates=candidates,
                    source="fixture_provider",
                    risk_flags=["typo_corrected"],
                )

        return make_miss_result(self.id, source="fixture_provider")

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Look up appearance attributes for a verified token."""
        entry = _FIXTURE_TOKENS.get(request.token)

        if entry:
            candidates = [{
                "token": request.token,
                "identity_attributes": entry.get("identity_attributes", {}),
                "default_outfit_tags": entry.get("default_outfit_tags", {}),
            }]
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="fixture_provider",
            )

        return make_miss_result(self.id, source="fixture_provider")
