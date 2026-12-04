"""
Node R — Provider base interface (Protocol).

All providers MUST return ProviderResult with provenance/diagnostics/risk_flags.
Providers are read-only adapters; they never modify external data.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
)
from ..schemas import (
    ProviderResult,
    ProviderProvenance,
    ProviderDiagnostics,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
)


@dataclass
class ProviderHealth:
    """Provider health check result."""
    available: bool = False
    latency_ms: float = 0.0
    error_message: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)


# ── Provider Protocol ──────────────────────────────────────────────────────

@runtime_checkable
class ResolverProvider(Protocol):
    """Read-only provider protocol for external asset resolution.

    Each provider is a stateless adapter over one third-party source.
    L-Port core calls these methods; providers handle the I/O translation.
    """

    id: str
    asset_types: set[AssetType]
    capabilities: set[ProviderCapability]
    is_online: bool

    def healthcheck(self) -> ProviderHealth:
        """Check if the provider is available and responsive."""
        ...

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Look up an asset by name candidates.

        Returns candidate names with evidence_level=E1 at best.
        Never returns token_verified=true — that requires a token provider.
        """
        ...

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Verify a canonical token exists in the source.

        This is the ONLY method that can produce token_verified=true.
        Requires CANONICAL_TOKEN capability.
        """
        ...

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search for disambiguation / typo correction.

        Returns ranked candidates with match scores.
        Never produces token_verified=true.
        """
        ...

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Look up appearance attributes for a verified token.

        Returns identity_attributes and default_outfit_tags.
        Appearance is NOT token evidence (AR-2).
        """
        ...


# ── Provider result builder helpers ────────────────────────────────────────

def make_provider_result(
    provider_id: str,
    *,
    status: ProviderStatus = ProviderStatus.MISS,
    evidence_level: EvidenceLevel = EvidenceLevel.E0_NO_EVIDENCE,
    candidates: Optional[List[Dict[str, Any]]] = None,
    source: str = "",
    snapshot_version: Optional[str] = None,
    fetched_at: Optional[str] = None,
    latency_ms: float = 0.0,
    cache_hit: bool = False,
    timeout: bool = False,
    error_message: Optional[str] = None,
    risk_flags: Optional[List[str]] = None,
) -> ProviderResult:
    """Build a standard ProviderResult with mandatory provenance."""
    return ProviderResult(
        provider_id=provider_id,
        status=status,
        evidence_level=evidence_level,
        candidates=candidates or [],
        provenance=ProviderProvenance(
            not_lport_owned_data=True,
            third_party_data=True,
            source=source or provider_id,
            snapshot_version=snapshot_version,
            fetched_at=fetched_at,
        ),
        diagnostics=ProviderDiagnostics(
            latency_ms=latency_ms,
            cache_hit=cache_hit,
            timeout=timeout,
            error_message=error_message,
        ),
        risk_flags=risk_flags or [],
    )


def make_miss_result(
    provider_id: str,
    *,
    source: str = "",
    latency_ms: float = 0.0,
) -> ProviderResult:
    """Shortcut for a clean miss result."""
    return make_provider_result(
        provider_id=provider_id,
        status=ProviderStatus.MISS,
        evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
        source=source,
        latency_ms=latency_ms,
    )


def make_timeout_result(
    provider_id: str,
    *,
    source: str = "",
    latency_ms: float = 0.0,
) -> ProviderResult:
    """Shortcut for a timeout result."""
    return make_provider_result(
        provider_id=provider_id,
        status=ProviderStatus.TIMEOUT,
        evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
        source=source,
        latency_ms=latency_ms,
        timeout=True,
        error_message="provider timed out",
        risk_flags=["provider_timeout"],
    )


def make_error_result(
    provider_id: str,
    error_message: str,
    *,
    source: str = "",
    latency_ms: float = 0.0,
) -> ProviderResult:
    """Shortcut for an error/unavailable result."""
    return make_provider_result(
        provider_id=provider_id,
        status=ProviderStatus.UNAVAILABLE,
        evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
        source=source,
        latency_ms=latency_ms,
        error_message=error_message,
        risk_flags=["provider_unavailable"],
    )
