"""
Node R — ExternalAssetResolver schemas.

Asset-type-agnostic envelope: ResolvedAssetAnchor<TProfile>.
CharacterProfile is the first profile type.
ArtistProfile reuses the same envelope (C5 deferred).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Generic, TypeVar

from .enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
    FallbackMode,
    ProviderCapability,
    ProviderStatus,
)


# ── Generic profile type var ───────────────────────────────────────────────

TProfile = TypeVar("TProfile")


# ── Provider result envelope ───────────────────────────────────────────────

@dataclass
class ProviderProvenance:
    """Every provider result MUST include provenance showing it's third-party data."""
    not_lport_owned_data: bool = True
    third_party_data: bool = True
    source: str = ""
    snapshot_version: Optional[str] = None
    fetched_at: Optional[str] = None


@dataclass
class ProviderDiagnostics:
    """Provider call diagnostics for latency/degradation monitoring."""
    latency_ms: float = 0.0
    cache_hit: bool = False
    timeout: bool = False
    error_message: Optional[str] = None


@dataclass
class ProviderResult:
    """Generic provider result envelope — all providers return this."""
    provider_id: str = ""
    status: ProviderStatus = ProviderStatus.MISS
    evidence_level: EvidenceLevel = EvidenceLevel.E0_NO_EVIDENCE
    candidates: List[Dict[str, Any]] = field(default_factory=list)
    provenance: ProviderProvenance = field(default_factory=ProviderProvenance)
    diagnostics: ProviderDiagnostics = field(default_factory=ProviderDiagnostics)
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "status": self.status.value if isinstance(self.status, ProviderStatus) else self.status,
            "evidence_level": self.evidence_level.value if isinstance(self.evidence_level, EvidenceLevel) else self.evidence_level,
            "candidates": list(self.candidates),
            "provenance": {
                "not_lport_owned_data": self.provenance.not_lport_owned_data,
                "third_party_data": self.provenance.third_party_data,
                "source": self.provenance.source,
                "snapshot_version": self.provenance.snapshot_version,
                "fetched_at": self.provenance.fetched_at,
            },
            "diagnostics": {
                "latency_ms": self.diagnostics.latency_ms,
                "cache_hit": self.diagnostics.cache_hit,
                "timeout": self.diagnostics.timeout,
                "error_message": self.diagnostics.error_message,
            },
            "risk_flags": list(self.risk_flags),
        }


# ── Provider request types ─────────────────────────────────────────────────

@dataclass
class NameLookupRequest:
    """Look up a character/artist by name."""
    asset_type: AssetType = AssetType.CHARACTER
    name_candidates: List[str] = field(default_factory=list)
    series_candidates: List[str] = field(default_factory=list)
    raw_query: str = ""


@dataclass
class TokenLookupRequest:
    """Verify a canonical token existence."""
    asset_type: AssetType = AssetType.CHARACTER
    token: str = ""
    namespace: Namespace = Namespace.DANBOORU


@dataclass
class FuzzySearchRequest:
    """Fuzzy search for name disambiguation / typo correction."""
    asset_type: AssetType = AssetType.CHARACTER
    query: str = ""
    series_candidates: List[str] = field(default_factory=list)
    max_candidates: int = 5


@dataclass
class AppearanceLookupRequest:
    """Look up appearance attributes for a verified token."""
    asset_type: AssetType = AssetType.CHARACTER
    token: str = ""
    namespace: Namespace = Namespace.DANBOORU


# ── Character profile ──────────────────────────────────────────────────────

@dataclass
class IdentityAttributes:
    """Physical identity attributes for a character."""
    hair: List[str] = field(default_factory=list)
    eyes: List[str] = field(default_factory=list)
    face: List[str] = field(default_factory=list)
    body: List[str] = field(default_factory=list)


@dataclass
class DefaultOutfitTags:
    """Default/canonical outfit tags for a character (from external source)."""
    headwear: List[str] = field(default_factory=list)
    upper: List[str] = field(default_factory=list)
    lower: List[str] = field(default_factory=list)
    legwear: List[str] = field(default_factory=list)
    footwear: List[str] = field(default_factory=list)
    accessories: List[str] = field(default_factory=list)


@dataclass
class AgeSafety:
    """Age classification and safety gate for a character."""
    age_class: str = "unknown"  # adult | minor | unknown
    renderer_gate_source: str = "default_unknown_restrict"
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    renderer_gate: str = "restrict"  # allow | restrict | block


@dataclass
class CharacterProfile:
    """Character-specific profile data.

    Only character-specific fields live here.
    Common envelope fields (token, resolution_status, etc.) live on ResolvedAssetAnchor.
    """
    series_tag: str = ""
    display_name: str = ""
    aliases: List[str] = field(default_factory=list)
    identity_attributes: IdentityAttributes = field(default_factory=IdentityAttributes)
    default_outfit_tags: DefaultOutfitTags = field(default_factory=DefaultOutfitTags)
    age_safety: AgeSafety = field(default_factory=AgeSafety)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "series_tag": self.series_tag,
            "display_name": self.display_name,
            "aliases": list(self.aliases),
            "identity_attributes": {
                "hair": list(self.identity_attributes.hair),
                "eyes": list(self.identity_attributes.eyes),
                "face": list(self.identity_attributes.face),
                "body": list(self.identity_attributes.body),
            },
            "default_outfit_tags": {
                "headwear": list(self.default_outfit_tags.headwear),
                "upper": list(self.default_outfit_tags.upper),
                "lower": list(self.default_outfit_tags.lower),
                "legwear": list(self.default_outfit_tags.legwear),
                "footwear": list(self.default_outfit_tags.footwear),
                "accessories": list(self.default_outfit_tags.accessories),
            },
            "age_safety": {
                "age_class": self.age_safety.age_class,
                "renderer_gate_source": self.age_safety.renderer_gate_source,
                "evidence": list(self.age_safety.evidence),
                "renderer_gate": self.age_safety.renderer_gate,
            },
        }


# ── Artist profile ───────────────────────────────────────────────────────────

@dataclass
class ArtistSafetySignals:
    """Safety signals for an artist asset (AR-19).

    Artist safety rules are simpler than character age-safety rules
    but must still fill renderer_gate — never default to allow.
    """
    source_policy: str = "external_dictionary"
    preview_image_external: bool = True
    nsfw_risk: str = "unknown"  # safe | mixed | nsfw | unknown
    renderer_gate: RendererGate = RendererGate.RESTRICT

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_policy": self.source_policy,
            "preview_image_external": self.preview_image_external,
            "nsfw_risk": self.nsfw_risk,
            "renderer_gate": self.renderer_gate.value if isinstance(self.renderer_gate, RendererGate) else self.renderer_gate,
        }


@dataclass
class ArtistProfile:
    """Artist-specific profile data.

    Only artist-specific fields live here.
    Common envelope fields (token, resolution_status, etc.) live on ResolvedAssetAnchor.

    C5.0: Zero-envelope-change — ArtistProfile slots into ResolvedAssetAnchor.profile
    without any modification to the envelope dataclass.
    """
    display_name: str = ""
    artist_token: str = ""
    preview_url: Optional[str] = None
    post_count: Optional[int] = None
    uniqueness_score: Optional[float] = None
    safety_signals: ArtistSafetySignals = field(default_factory=ArtistSafetySignals)
    source_refs: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "display_name": self.display_name,
            "artist_token": self.artist_token,
            "preview_url": self.preview_url,
            "post_count": self.post_count,
            "uniqueness_score": self.uniqueness_score,
            "safety_signals": self.safety_signals.to_dict() if hasattr(self.safety_signals, 'to_dict') else self.safety_signals,
            "source_refs": list(self.source_refs),
        }


# ── ResolvedAssetAnchor (generic envelope) ─────────────────────────────────

@dataclass
class ResolvedAssetAnchor:
    """Asset-type-agnostic resolution envelope.

    profile is typed as Any to avoid Python generic dataclass complexity;
    cast to CharacterProfile/ArtistProfile at consumption boundary.
    """
    asset_type: AssetType = AssetType.CHARACTER
    asset_token: Optional[str] = None
    namespace: Namespace = Namespace.DANBOORU
    token_format: TokenFormat = TokenFormat.CANONICAL_DANBOORU_TAG

    resolution_status: ResolutionStatus = ResolutionStatus.UNRESOLVED
    confidence: float = 0.0
    evidence_level: EvidenceLevel = EvidenceLevel.E0_NO_EVIDENCE
    token_verified: bool = False

    renderer_gate: RendererGate = RendererGate.RESTRICT
    fallback_mode: FallbackMode = FallbackMode.NO_CHARACTER_TOKEN
    # C6.2B: Descriptive fallback fields — structurally explicit for renderer/UI/Patrol
    fallback_text: Optional[str] = None          # e.g. "Daniya" — cleaned English descriptive text
    fallback_render_marker: Optional[str] = None  # e.g. "character: Daniya" — renderer injection form
    raw_user_mention: str = ""

    # AR-28: Franchise/series source tracking
    franchise_source: str = ""  # user_structured | user_text | system_disambiguated | llm_inferred
    franchise_verification: str = ""  # verified | mismatch | ambiguous | unchecked

    # C2.5: Stable cross-stage correlation ID
    anchor_id: str = ""

    profile: CharacterProfile = field(default_factory=CharacterProfile)
    candidates: List[Dict[str, Any]] = field(default_factory=list)
    # C6.2E: Readonly fuzzy suggestions — never auto-selected, never change prompt
    suggestions: List[Dict[str, Any]] = field(default_factory=list)
    provenance: Dict[str, Any] = field(default_factory=dict)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset_type": self.asset_type.value if isinstance(self.asset_type, AssetType) else self.asset_type,
            "asset_token": self.asset_token,
            "namespace": self.namespace.value if isinstance(self.namespace, Namespace) else self.namespace,
            "token_format": self.token_format.value if isinstance(self.token_format, TokenFormat) else self.token_format,
            "resolution_status": self.resolution_status.value if isinstance(self.resolution_status, ResolutionStatus) else self.resolution_status,
            "confidence": self.confidence,
            "evidence_level": self.evidence_level.value if isinstance(self.evidence_level, EvidenceLevel) else self.evidence_level,
            "token_verified": self.token_verified,
            "renderer_gate": self.renderer_gate.value if isinstance(self.renderer_gate, RendererGate) else self.renderer_gate,
            "fallback_mode": self.fallback_mode.value if isinstance(self.fallback_mode, FallbackMode) else self.fallback_mode,
            "fallback_text": self.fallback_text,
            "fallback_render_marker": self.fallback_render_marker,
            "raw_user_mention": self.raw_user_mention,
            "franchise_source": self.franchise_source,
            "franchise_verification": self.franchise_verification,
            "anchor_id": self.anchor_id,
            "profile": self.profile.to_dict() if hasattr(self.profile, 'to_dict') else self.profile,
            "candidates": list(self.candidates),
            "suggestions": [dict(s) for s in self.suggestions],
            "provenance": dict(self.provenance),
            "diagnostics": dict(self.diagnostics),
            "risk_flags": list(self.risk_flags),
        }


# ── Resolver input ─────────────────────────────────────────────────────────

@dataclass
class ResolverInput:
    """Input to Node R ExternalAssetResolver.

    Contains raw user mentions, franchise hints, name candidates from IR text_en,
    and creative context that Node R must NOT modify.
    """
    case_id: str = ""
    source_ir_id: str = ""
    character_mentions: List[str] = field(default_factory=list)
    franchise_hints: List[str] = field(default_factory=list)
    # AR-28: Per-franchise-hint source tracking (parallel array to franchise_hints)
    franchise_sources: List[str] = field(default_factory=list)
    creative_context: Dict[str, Any] = field(default_factory=dict)
    # C6.1C: NameCandidates extracted from IR text_en (E0/E1 only, never verified)
    name_candidates: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "source_ir_id": self.source_ir_id,
            "character_mentions": list(self.character_mentions),
            "franchise_hints": list(self.franchise_hints),
            "franchise_sources": list(self.franchise_sources),
            "creative_context": dict(self.creative_context),
            "name_candidates": list(self.name_candidates),
        }


# ── Resolver output ────────────────────────────────────────────────────────

@dataclass
class ResolverOutput:
    """Node R output — collection of resolved anchors + diagnostics."""
    case_id: str = ""
    source_ir_id: str = ""
    resolved_anchors: List[ResolvedAssetAnchor] = field(default_factory=list)
    series_tags: List[str] = field(default_factory=list)
    unresolved_mentions: List[str] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    risk_flags: List[str] = field(default_factory=list)
    total_latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "source_ir_id": self.source_ir_id,
            "resolved_anchors": [a.to_dict() for a in self.resolved_anchors],
            "series_tags": list(self.series_tags),
            "unresolved_mentions": list(self.unresolved_mentions),
            "diagnostics": dict(self.diagnostics),
            "risk_flags": list(self.risk_flags),
            "total_latency_ms": self.total_latency_ms,
        }
