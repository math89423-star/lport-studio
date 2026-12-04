"""
Node R — LiveDanbooruProvider.

Online token verifier using the Danbooru public API.
Produces E3 (live-only) or E4 (multi-source) evidence.

Modes:
  offline       — Zero network; every query returns UNAVAILABLE.
  hybrid        — Cache-first; live query only for cache misses.
  strict_fresh  — Always query live (for P0 / high-change IP).

Cache tiers:
  - Unresolved: 1h TTL (prevents re-querying known-miss tokens)
  - Token results: 24h TTL (caches successful lookups)

Timeout: 1.5s per request. Retry: 0 or 1 (strict_fresh only).

Does NOT:
  - Download images
  - Scrape post content
  - Require authentication
  - Store Danbooru data in L-Port assets

HTTP client contract:
  - trust_env=False (per httpx/SSL/retry iron law)
  - SSL errors detected recursively
  - No one-way ratchet on disable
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
    TokenLookupRequest,
    NameLookupRequest,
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
from .freshness_policy import (
    FreshnessPolicy,
    FreshnessMode,
    FreshnessInput,
    FreshnessDecision,
)
from .live_cache import LiveCache


# ── Constants ────────────────────────────────────────────────────────────────

DANBOORU_API_BASE = "https://danbooru.donmai.us"
LIVE_TIMEOUT = 1.5  # seconds
DEFAULT_USER_AGENT = "L-Port-NodeR/0.1"


# ── SSL error detection ──────────────────────────────────────────────────────

def _is_ssl_error(exc: Exception) -> bool:
    """Recursively detect SSL/TLS errors in exception chains."""
    current: Optional[BaseException] = exc
    while current is not None:
        name = type(current).__name__
        if "SSL" in name or "TLS" in name or "Certificate" in name:
            return True
        if name in ("SSLError", "SSLZeroReturnError", "SSLCertVerificationError"):
            return True
        current = current.__cause__
    return False


# ── Provider ─────────────────────────────────────────────────────────────────

@dataclass
class LiveDanbooruProvider:
    """Online Danbooru token verifier.

    Queries the Danbooru public tag API to verify token existence.
    Used as fallback when site_tags snapshot misses or is stale.

    Usage:
        provider = LiveDanbooruProvider(mode="hybrid")
        result = provider.token_lookup(TokenLookupRequest(token="the_herta_(honkai:_star_rail)"))
        # → E3 if live-only hit, E4 if confirmed against snapshot
    """

    id: str = "live_danbooru"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.TOKEN_LOOKUP,
        ProviderCapability.CANONICAL_TOKEN,
    })
    is_online: bool = True

    # Configuration
    mode: str = "hybrid"  # offline | hybrid | strict_fresh
    api_base: str = DANBOORU_API_BASE
    timeout: float = LIVE_TIMEOUT
    user_agent: str = DEFAULT_USER_AGENT

    # Internal
    _cache: LiveCache = field(default_factory=LiveCache)
    _policy: FreshnessPolicy = field(default_factory=FreshnessPolicy)
    _network_check_done: bool = False
    _network_available: bool = True

    # Track the most recent snapshot version for E4 evidence
    _last_snapshot_version: Optional[str] = None

    def __post_init__(self):
        if self.mode == "offline":
            self.is_online = False

    # ── Network check ────────────────────────────────────────────────────

    def _check_network(self) -> bool:
        """Lazy network availability check (cached after first check)."""
        if self._network_check_done:
            return self._network_available

        if self.mode == "offline":
            self._network_available = False
            self._network_check_done = True
            return False

        self._network_available = True
        self._network_check_done = True
        return True

    # ── Health ────────────────────────────────────────────────────────────

    def healthcheck(self) -> ProviderHealth:
        t0 = time.perf_counter()
        available = self._check_network()

        details = {
            "mode": self.mode,
            "network_available": available,
            **self._cache.stats,
        }

        if not available:
            return ProviderHealth(
                available=False,
                latency_ms=(time.perf_counter() - t0) * 1000,
                error_message="network unavailable or offline mode",
                details=details,
            )

        return ProviderHealth(
            available=True,
            latency_ms=(time.perf_counter() - t0) * 1000,
            details=details,
        )

    # ── Token lookup (E3/E4) ─────────────────────────────────────────────

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Verify a token against Live Danbooru API.

        Produces E3 (live-only) or E4 (multi-source when confirmed against snapshot).
        """
        t0 = time.perf_counter()
        token = request.token.strip()

        if not token:
            return make_miss_result(
                self.id, source="live_danbooru",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        # Freshness evaluation
        fresh_input = FreshnessInput(
            network_available=self._check_network(),
            user_requested_fresh=(self.mode == "strict_fresh"),
        )
        decision = self._policy.evaluate(fresh_input)

        # Offline mode — strictly no network
        if decision.mode == FreshnessMode.OFFLINE:
            return make_error_result(
                self.id,
                "offline mode — no live queries allowed",
                source="live_danbooru",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        # Check unresolved cache (hybrid mode only; strict_fresh bypasses)
        if decision.mode != FreshnessMode.STRICT_FRESH and self._cache.is_unresolved(token):
            return make_miss_result(
                self.id,
                source="live_danbooru",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        # Check token result cache
        cached = self._cache.get_token_result(token)
        if cached is not None:
            return self._build_cached_result(cached, t0)

        # Query live API
        result = self._query_live_tag(token, decision, t0)
        return result

    # ── Live API query ───────────────────────────────────────────────────

    def _query_live_tag(
        self, token: str, decision: FreshnessDecision, t0: float
    ) -> ProviderResult:
        """Perform the actual Danbooru API query with retry logic."""
        max_retries = self._policy.max_retries(decision.mode)

        for attempt in range(max_retries + 1):
            try:
                import httpx

                with httpx.Client(
                    timeout=self.timeout,
                    headers={"User-Agent": self.user_agent},
                    trust_env=False,
                ) as client:
                    resp = client.get(
                        f"{self.api_base}/tags.json",
                        params={"search[name]": token, "limit": 5},
                    )
                    latency_ms = (time.perf_counter() - t0) * 1000

                    if resp.status_code == 200:
                        data = resp.json()
                        if data and len(data) > 0:
                            return self._handle_live_hit(token, data, latency_ms)

                        # Empty result — genuine miss
                        self._cache.set_unresolved(token)
                        return make_provider_result(
                            self.id,
                            status=ProviderStatus.MISS,
                            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                            source="live_danbooru",
                            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            latency_ms=latency_ms,
                            risk_flags=["live_danbooru_miss"],
                        )

                    elif resp.status_code == 404:
                        self._cache.set_unresolved(token)
                        return make_miss_result(
                            self.id,
                            source="live_danbooru",
                            latency_ms=latency_ms,
                        )

                    else:
                        # Non-200, non-404 — server error or rate limit
                        if attempt < max_retries:
                            continue
                        return make_error_result(
                            self.id,
                            f"Danbooru API returned {resp.status_code}",
                            source="live_danbooru",
                            latency_ms=latency_ms,
                        )

            except ImportError:
                return make_error_result(
                    self.id,
                    "httpx not installed — cannot query live API",
                    source="live_danbooru",
                    latency_ms=(time.perf_counter() - t0) * 1000,
                )

            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000

                # Timeout detection (httpx.TimeoutException or generic)
                exc_name = type(exc).__name__
                if "Timeout" in exc_name or "TimeoutError" in exc_name:
                    if attempt < max_retries:
                        continue
                    return make_timeout_result(
                        self.id,
                        source="live_danbooru",
                        latency_ms=latency_ms,
                    )

                # SSL error
                if _is_ssl_error(exc):
                    return make_error_result(
                        self.id,
                        f"SSL error: {exc}",
                        source="live_danbooru",
                        latency_ms=latency_ms,
                    )

                # Other errors
                if attempt < max_retries:
                    continue
                return make_error_result(
                    self.id,
                    f"{type(exc).__name__}: {str(exc)[:200]}",
                    source="live_danbooru",
                    latency_ms=latency_ms,
                )

        # Should not reach here
        return make_error_result(
            self.id,
            "max retries exhausted",
            source="live_danbooru",
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    def _handle_live_hit(
        self, token: str, data: List[Dict[str, Any]], latency_ms: float
    ) -> ProviderResult:
        """Process a successful live API response."""
        best = data[0]
        canonical_name = best.get("name", token)
        category = best.get("category", -1)
        post_count = best.get("post_count", 0)
        is_deprecated = best.get("is_deprecated", False)

        risk_flags: List[str] = []

        # Category check
        if category != 4:
            self._cache.set_unresolved(token)
            return make_provider_result(
                self.id,
                status=ProviderStatus.INVALID_SCHEMA,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=[{
                    "asset_token": canonical_name,
                    "category": category,
                    "post_count": post_count,
                }],
                source="live_danbooru",
                fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                latency_ms=latency_ms,
                risk_flags=["category_mismatch"],
            )

        # Build candidate
        candidate = {
            "asset_token": canonical_name,
            "category": "character",
            "post_count": post_count,
            "score": 1.0,
            "risk_flags": list(risk_flags),
        }

        # Evidence level: E3 (live-only), upgradeable to E4 by caller
        evidence_level = EvidenceLevel.E3_LIVE_TOKEN_VERIFIED

        if is_deprecated:
            risk_flags.append("live_deprecated_tag")

        result = make_provider_result(
            self.id,
            status=ProviderStatus.OK,
            evidence_level=evidence_level,
            candidates=[candidate],
            source="live_danbooru",
            fetched_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            latency_ms=latency_ms,
            risk_flags=risk_flags,
        )

        # Cache successful result
        self._cache.set_token_result(token, result.to_dict())

        # Clear unresolved cache if this was previously a miss
        self._cache.clear_unresolved(token)

        return result

    def _build_cached_result(
        self, cached: Dict[str, Any], t0: float
    ) -> ProviderResult:
        """Rebuild a ProviderResult from cached data."""
        return ProviderResult(
            provider_id=self.id,
            status=ProviderStatus(cached.get("status", "ok")),
            evidence_level=EvidenceLevel(cached.get("evidence_level", "E3_live_token_verified")),
            candidates=list(cached.get("candidates", [])),
            provenance=_dict_to_provenance(cached.get("provenance", {})),
            diagnostics=_dict_to_diagnostics(cached.get("diagnostics", {})),
            risk_flags=list(cached.get("risk_flags", [])),
        )

    # ── Unsupported methods ──────────────────────────────────────────────

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Name lookup is not supported by Live Danbooru — use site_tags."""
        return make_miss_result(self.id, source="live_danbooru")

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search is not supported by Live Danbooru — use site_tags."""
        return make_miss_result(self.id, source="live_danbooru")

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Appearance lookup is not supported by Live Danbooru."""
        return make_miss_result(self.id, source="live_danbooru")


# ── Cached result rebuild helpers ────────────────────────────────────────────

def _dict_to_provenance(d: Dict[str, Any]):
    """Rebuild ProviderProvenance from dict."""
    from ..schemas import ProviderProvenance
    return ProviderProvenance(
        not_lport_owned_data=d.get("not_lport_owned_data", True),
        third_party_data=d.get("third_party_data", True),
        source=d.get("source", "live_danbooru"),
        snapshot_version=d.get("snapshot_version"),
        fetched_at=d.get("fetched_at"),
    )


def _dict_to_diagnostics(d: Dict[str, Any]):
    """Rebuild ProviderDiagnostics from dict."""
    from ..schemas import ProviderDiagnostics
    return ProviderDiagnostics(
        latency_ms=d.get("latency_ms", 0.0),
        cache_hit=d.get("cache_hit", True),
        timeout=d.get("timeout", False),
        error_message=d.get("error_message"),
    )
