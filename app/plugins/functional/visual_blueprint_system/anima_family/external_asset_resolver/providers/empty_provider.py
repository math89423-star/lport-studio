"""
Node R — EmptyProvider.

Release-mode default provider. Always returns MISS.
No external data, no network, no third-party library dependencies.

This is the ACCEPTANCE CORE: with EmptyProvider, the pipeline MUST:
  - Not crash
  - Output unresolved + fallback_mode=no_character_token
  - Preserve raw_user_mention verbatim
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from ..enums import AssetType, ProviderCapability, EvidenceLevel, ProviderStatus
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
    make_miss_result,
)


@dataclass
class EmptyProvider:
    """No-op provider: always returns MISS.

    Used as the default when no external data sources are available.
    Guarantees the pipeline degrades gracefully.
    """

    id: str = "empty"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER, AssetType.ARTIST})
    capabilities: set[ProviderCapability] = field(default_factory=set)
    is_online: bool = False

    def healthcheck(self) -> ProviderHealth:
        return ProviderHealth(available=True, latency_ms=0.0)

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        return make_miss_result(self.id, source="empty_provider")

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        return make_miss_result(self.id, source="empty_provider")

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        return make_miss_result(self.id, source="empty_provider")

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        return make_miss_result(self.id, source="empty_provider")
