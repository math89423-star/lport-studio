"""
Node R — ExternalAssetResolver.

Asset-type-agnostic external asset resolution.
Character is the first profile type; Artist reuses the same envelope (C5).
"""

from .enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
    AgeClass,
    ProviderCapability,
    ProviderStatus,
    FallbackMode,
    SafetyRoute,
)

from .schemas import (
    ProviderProvenance,
    ProviderDiagnostics,
    ProviderResult,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
    IdentityAttributes,
    DefaultOutfitTags,
    AgeSafety,
    CharacterProfile,
    ArtistSafetySignals,
    ArtistProfile,
    ResolvedAssetAnchor,
    ResolverInput,
    ResolverOutput,
)

from .evidence import (
    can_token_be_verified,
    is_resolved_status,
    validate_resolution_invariant,
    confidence_ceiling,
    compute_raw_confidence,
    cap_confidence,
    determine_fuzzy_resolution,
    evidence_level_value,
)

from .safety import (
    default_age_class,
    default_renderer_gate,
    classify_age,
    validate_age_evidence,
    combine_renderer_gate,
    should_hard_block,
    should_restrict,
    renderer_gate_from_safety,
    build_age_safety_envelope,
)

from .resolver_config import ResolverConfig
from .provider_router import ProviderRouter
from .candidate_builder import CandidateBuilder, TokenCandidate
from .resolution_policy import ResolutionPolicy, ResolutionDecision
from .diagnostics import DiagnosticsBuilder
from .resolver import Resolver

__all__ = [
    # Enums
    "AssetType", "TokenFormat", "Namespace", "ResolutionStatus",
    "EvidenceLevel", "RendererGate", "AgeClass", "ProviderCapability",
    "ProviderStatus", "FallbackMode", "SafetyRoute",
    # Schemas
    "ProviderProvenance", "ProviderDiagnostics", "ProviderResult",
    "NameLookupRequest", "TokenLookupRequest", "FuzzySearchRequest",
    "AppearanceLookupRequest",
    "IdentityAttributes", "DefaultOutfitTags", "AgeSafety",
    "CharacterProfile", "ArtistSafetySignals", "ArtistProfile",
    "ResolvedAssetAnchor",
    "ResolverInput", "ResolverOutput",
    # Evidence
    "can_token_be_verified", "is_resolved_status",
    "validate_resolution_invariant", "confidence_ceiling",
    "compute_raw_confidence", "cap_confidence",
    "determine_fuzzy_resolution", "evidence_level_value",
    # Safety
    "default_age_class", "default_renderer_gate", "classify_age",
    "validate_age_evidence", "combine_renderer_gate",
    "should_hard_block", "should_restrict",
    "renderer_gate_from_safety", "build_age_safety_envelope",
    # Resolver
    "ResolverConfig", "ProviderRouter", "CandidateBuilder", "TokenCandidate",
    "ResolutionPolicy", "ResolutionDecision", "DiagnosticsBuilder", "Resolver",
]
