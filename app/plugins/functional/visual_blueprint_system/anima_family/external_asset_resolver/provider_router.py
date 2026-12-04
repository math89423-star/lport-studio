"""
Node R — ProviderRouter.

Capability-aware provider routing. Routes resolver operations to the
correct provider methods without hardcoding provider IDs.

Every provider call is wrapped in try/except — failures produce
error results, never exceptions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .enums import ProviderCapability
from .schemas import (
    AppearanceLookupRequest,
    FuzzySearchRequest,
    NameLookupRequest,
    ProviderResult,
    TokenLookupRequest,
)
from .providers.base import (
    ResolverProvider,
    make_error_result,
)


@dataclass
class ProviderRouter:
    """Routes resolver operations to providers by capability.

    Does NOT make business decisions — only routes calls.
    Provider ordering is determined by capability and online/offline status.
    """

    providers: List[ResolverProvider] = field(default_factory=list)

    # ── Capability queries ───────────────────────────────────────────────

    def get_providers_with(self, *capabilities: ProviderCapability) -> List[ResolverProvider]:
        """Return providers that have ALL specified capabilities.

        Order: offline first, then online.
        """
        result = []
        for p in self.providers:
            if all(c in p.capabilities for c in capabilities):
                result.append(p)
        # Sort: offline first
        result.sort(key=lambda p: (1 if p.is_online else 0))
        return result

    def get_online_providers(self) -> List[ResolverProvider]:
        """Return all online providers."""
        return [p for p in self.providers if p.is_online]

    def get_offline_providers(self) -> List[ResolverProvider]:
        """Return all offline providers."""
        return [p for p in self.providers if not p.is_online]

    # ── Name lookup ──────────────────────────────────────────────────────

    def name_lookup(self, request: NameLookupRequest) -> List[ProviderResult]:
        """Call name_lookup on all NAME_LOOKUP-capable providers.

        Order: disambiguation-capable first (gchar gives richer multi-locale data),
        then remaining name providers (site_tags for token-name mapping).
        """
        results: List[ProviderResult] = []

        # Phase 1: DISAMBIGUATION-capable providers first
        disambig = self.get_providers_with(
            ProviderCapability.NAME_LOOKUP,
            ProviderCapability.DISAMBIGUATION,
        )
        for p in disambig:
            result = self._safe_call(p, "name_lookup", request)
            results.append(result)

        # Phase 2: Remaining NAME_LOOKUP providers (exclude those already called)
        remaining = [
            p for p in self.get_providers_with(ProviderCapability.NAME_LOOKUP)
            if p not in disambig
        ]
        for p in remaining:
            result = self._safe_call(p, "name_lookup", request)
            results.append(result)

        return results

    # ── Token verification ───────────────────────────────────────────────

    def token_verify(self, request: TokenLookupRequest) -> List[ProviderResult]:
        """Call token_lookup on CANONICAL_TOKEN-capable providers.

        Order: offline first (site_tags E2), then online (live E3).
        """
        results: List[ProviderResult] = []
        providers = self.get_providers_with(
            ProviderCapability.TOKEN_LOOKUP,
            ProviderCapability.CANONICAL_TOKEN,
        )
        for p in providers:
            result = self._safe_call(p, "token_lookup", request)
            results.append(result)
        return results

    # ── Fuzzy search ─────────────────────────────────────────────────────

    def fuzzy_search(self, request: FuzzySearchRequest) -> List[ProviderResult]:
        """Call fuzzy_search on all FUZZY_SEARCH-capable providers."""
        results: List[ProviderResult] = []
        providers = self.get_providers_with(ProviderCapability.FUZZY_SEARCH)
        for p in providers:
            result = self._safe_call(p, "fuzzy_search", request)
            results.append(result)
        return results

    # ── Appearance lookup ────────────────────────────────────────────────

    def appearance_lookup(self, request: AppearanceLookupRequest) -> Optional[ProviderResult]:
        """Call appearance_lookup on the first APPEARANCE_LOOKUP-capable provider.

        Only one provider (character_index) provides appearance data.
        If multiple exist, returns the first OK result.
        Returns None if no provider is available.
        """
        providers = self.get_providers_with(ProviderCapability.APPEARANCE_LOOKUP)
        if not providers:
            return None
        for p in providers:
            result = self._safe_call(p, "appearance_lookup", request)
            return result  # Only first provider
        return None

    # ── Healthcheck all ──────────────────────────────────────────────────

    def healthcheck_all(self) -> Dict[str, Any]:
        """Run healthcheck on all providers."""
        status: Dict[str, Any] = {}
        for p in self.providers:
            try:
                h = p.healthcheck()
                status[p.id] = {
                    "available": h.available,
                    "latency_ms": round(h.latency_ms, 2),
                }
            except Exception as e:
                status[p.id] = {
                    "available": False,
                    "error": str(e),
                }
        return status

    # ── Safe call wrapper ────────────────────────────────────────────────

    @staticmethod
    def _safe_call(
        provider: ResolverProvider,
        method: str,
        request: Any,
    ) -> ProviderResult:
        """Call a provider method safely — never raise.

        Returns make_error_result on any exception.
        """
        try:
            fn = getattr(provider, method)
            return fn(request)
        except Exception as e:
            return make_error_result(
                provider.id,
                f"{method} failed: {e}",
                source=provider.id,
            )
