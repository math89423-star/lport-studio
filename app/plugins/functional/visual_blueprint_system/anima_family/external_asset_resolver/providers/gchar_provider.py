"""
Node R — GcharProvider.

HTTP adapter for the gchar character provider REST sidecar.

The sidecar wraps narugo1992/gchar and provides:
  - Name lookup (Chinese / English / Japanese / Korean name candidates)
  - Game character entity metadata (rarity, element, destiny)
  - Fuzzy name search
  - Disambiguation (e.g., Herta 4★ vs The Herta 5★)

GcharProvider ALWAYS returns E1 at best — NEVER token_verified=true.
Gchar is a NAME source, not a TOKEN verifier.

Sidecar unavailable:
  - Pipeline MUST NOT crash
  - Returns UNAVAILABLE with provider_unavailable risk flag
  - site_tags / Live Danbooru continue independently

Iron law:
  - L-Port core never directly imports gchar
  - This module only communicates via HTTP to the sidecar
  - The sidecar has its own venv and requirements
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
    Namespace,
)
from ..schemas import (
    ProviderResult,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
)
from .base import (
    ProviderHealth,
    make_provider_result,
    make_miss_result,
    make_timeout_result,
    make_error_result,
)


# ── Constants ────────────────────────────────────────────────────────────────

DEFAULT_SIDECAR_URL = "http://127.0.0.1:9101"
SIDECAR_TIMEOUT = 2.0  # seconds


# ── Provider ─────────────────────────────────────────────────────────────────

@dataclass
class GcharProvider:
    """HTTP adapter for the gchar character provider REST sidecar.

    Translates gchar sidecar responses into ProviderResult envelopes.
    Evidence is ALWAYS capped at E1 — gchar is a name source, NOT a token verifier.

    Usage:
        provider = GcharProvider(sidecar_url="http://127.0.0.1:9101")
        result = provider.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔", "the herta"],
            raw_query="大黑塔",
        ))
        # → E1 if gchar hit, MISS if gchar miss
    """

    id: str = "gchar"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.NAME_LOOKUP,
        ProviderCapability.FUZZY_SEARCH,
        ProviderCapability.DISAMBIGUATION,
    })
    is_online: bool = True  # depends on sidecar availability

    sidecar_url: str = DEFAULT_SIDECAR_URL
    timeout: float = SIDECAR_TIMEOUT

    # ── Health ────────────────────────────────────────────────────────────

    def healthcheck(self) -> ProviderHealth:
        """Check if the gchar sidecar is reachable."""
        t0 = time.perf_counter()
        try:
            import httpx
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                resp = client.get(f"{self.sidecar_url}/health")
                latency_ms = (time.perf_counter() - t0) * 1000
                return ProviderHealth(
                    available=resp.status_code == 200,
                    latency_ms=latency_ms,
                    details=resp.json() if resp.status_code == 200 else {},
                )
        except ImportError:
            return ProviderHealth(
                available=False,
                latency_ms=(time.perf_counter() - t0) * 1000,
                error_message="httpx not installed",
            )
        except Exception as exc:
            return ProviderHealth(
                available=False,
                latency_ms=(time.perf_counter() - t0) * 1000,
                error_message=f"{type(exc).__name__}: {str(exc)[:200]}",
            )

    # ── Name lookup ──────────────────────────────────────────────────────

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Look up character by name via gchar sidecar.

        Returns E1 at best. gchar NEVER produces token_verified=true.
        """
        t0 = time.perf_counter()

        query = request.raw_query or (
            request.name_candidates[0] if request.name_candidates else ""
        )
        if not query:
            return make_miss_result(
                self.id, source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        series_hint = request.series_candidates[0] if request.series_candidates else ""

        try:
            import httpx

            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                resp = client.post(
                    f"{self.sidecar_url}/api/character/name-lookup",
                    json={
                        "query": query,
                        "locale": "zh-CN",
                        "franchise_hint": series_hint,
                    },
                )
                latency_ms = (time.perf_counter() - t0) * 1000
                return self._parse_sidecar_response(resp, latency_ms)

        except ImportError:
            return make_error_result(
                self.id, "httpx not installed", source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )
        except Exception as exc:
            exc_name = type(exc).__name__
            if "Timeout" in exc_name:
                return make_timeout_result(
                    self.id, source="gchar_sidecar",
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )
            return make_error_result(
                self.id, f"{exc_name}: {str(exc)[:200]}",
                source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

    # ── Fuzzy search ──────────────────────────────────────────────────────

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy name search via gchar sidecar. E1 only."""
        t0 = time.perf_counter()

        if not request.query.strip():
            return make_miss_result(
                self.id, source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        series_hint = request.series_candidates[0] if request.series_candidates else ""

        try:
            import httpx

            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                resp = client.post(
                    f"{self.sidecar_url}/api/character/fuzzy-search",
                    json={
                        "query": request.query,
                        "locale": "zh-CN",
                        "franchise_hint": series_hint,
                        "max_candidates": request.max_candidates,
                    },
                )
                latency_ms = (time.perf_counter() - t0) * 1000
                return self._parse_sidecar_response(resp, latency_ms)

        except ImportError:
            return make_error_result(
                self.id, "httpx not installed", source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )
        except Exception as exc:
            exc_name = type(exc).__name__
            if "Timeout" in exc_name:
                return make_timeout_result(
                    self.id, source="gchar_sidecar",
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )
            return make_error_result(
                self.id, f"{exc_name}: {str(exc)[:200]}",
                source="gchar_sidecar",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

    # ── Other methods (not supported) ─────────────────────────────────────

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """gchar CANNOT verify tokens. Always returns MISS.

        Token verification requires site_tags (E2) or Live Danbooru (E3).
        """
        return make_miss_result(self.id, source="gchar_sidecar")

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """gchar does not provide appearance data."""
        return make_miss_result(self.id, source="gchar_sidecar")

    # ── Response parsing ──────────────────────────────────────────────────

    def _parse_sidecar_response(self, resp, latency_ms: float) -> ProviderResult:
        """Parse a gchar sidecar HTTP response into a ProviderResult.

        Key invariant: ALWAYS caps evidence at E1, NEVER sets token_verified=true.
        """
        if resp.status_code == 200:
            data = resp.json()
            sidecar_status = data.get("status", "miss")

            if sidecar_status == "ok" and data.get("candidates"):
                candidates = []
                for c in data["candidates"]:
                    candidates.append({
                        "display_name": c.get("display_name", ""),
                        "aliases": c.get("aliases", []),
                        "game": c.get("game", ""),
                        "rarity": c.get("rarity", ""),
                        "metadata": c.get("metadata", {}),
                        "score": c.get("score", 0.0),
                        "risk_flags": c.get("risk_flags", []),
                    })

                return make_provider_result(
                    self.id,
                    status=ProviderStatus.OK,
                    evidence_level=EvidenceLevel.E1_NAME_ONLY,
                    candidates=candidates,
                    source="narugo1992/gchar",
                    latency_ms=latency_ms,
                )

            elif sidecar_status == "miss":
                return make_miss_result(
                    self.id, source="gchar_sidecar",
                    latency_ms=latency_ms,
                )

            elif sidecar_status == "unavailable":
                return make_error_result(
                    self.id,
                    data.get("diagnostics", {}).get("error_message", "gchar unavailable"),
                    source="gchar_sidecar",
                    latency_ms=latency_ms,
                )

        # Non-200 or unexpected status
        return make_error_result(
            self.id,
            f"gchar sidecar returned HTTP {resp.status_code}",
            source="gchar_sidecar",
            latency_ms=latency_ms,
        )
