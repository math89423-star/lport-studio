"""
C1.0/C1.1: Schema + Provider acceptance tests.

Covers:
  - C1.0: enums, evidence ceiling, safety gate, schemas
  - C1.1: EmptyProvider, FixtureProvider, provider helpers

Run: python -m pytest tests/test_c1_0_c1_1_schema_provider.py -v
  or: python tests/test_c1_0_c1_1_schema_provider.py
"""

import json
import sys
import os
import pytest

# Ensure anima_family is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType, TokenFormat, Namespace, ResolutionStatus,
    EvidenceLevel, RendererGate, AgeClass, ProviderCapability,
    ProviderStatus, FallbackMode, SafetyRoute,
)
from anima_family.external_asset_resolver.schemas import (
    ProviderProvenance, ProviderDiagnostics, ProviderResult,
    NameLookupRequest, TokenLookupRequest, FuzzySearchRequest,
    AppearanceLookupRequest,
    IdentityAttributes, DefaultOutfitTags, AgeSafety,
    CharacterProfile, ResolvedAssetAnchor,
    ResolverInput, ResolverOutput,
)
from anima_family.external_asset_resolver.evidence import (
    can_token_be_verified, is_resolved_status,
    validate_resolution_invariant, confidence_ceiling,
    compute_raw_confidence, cap_confidence,
    determine_fuzzy_resolution, evidence_level_value,
)
from anima_family.external_asset_resolver.safety import (
    default_age_class, default_renderer_gate, classify_age,
    validate_age_evidence, combine_renderer_gate,
    should_hard_block, should_restrict,
    renderer_gate_from_safety, build_age_safety_envelope,
)
from anima_family.external_asset_resolver.providers import (
    EmptyProvider, FixtureProvider,
)
from anima_family.external_asset_resolver.providers.base import (
    ProviderHealth, make_provider_result, make_miss_result,
    make_timeout_result, make_error_result,
)


# ═══════════════════════════════════════════════════════════════════════════
# C1.0 — Enums
# ═══════════════════════════════════════════════════════════════════════════

class TestEnums:
    """C1.0 blueprint: all enum types exist with correct values."""

    def test_asset_types(self):
        assert AssetType.CHARACTER.value == "character"
        assert AssetType.ARTIST.value == "artist"

    def test_token_formats(self):
        assert TokenFormat.CANONICAL_DANBOORU_TAG.value == "canonical_danbooru_tag"
        assert TokenFormat.ANIMA_ARTIST_AT_TOKEN.value == "anima_artist_at_token"

    def test_namespaces(self):
        assert Namespace.DANBOORU.value == "danbooru"
        assert Namespace.ANIMA_ARTIST.value == "anima_artist"

    def test_resolution_statuses(self):
        assert ResolutionStatus.RESOLVED_EXACT.value == "resolved_exact"
        assert ResolutionStatus.RESOLVED_FUZZY.value == "resolved_fuzzy"
        assert ResolutionStatus.AMBIGUOUS.value == "ambiguous"
        assert ResolutionStatus.UNRESOLVED.value == "unresolved"

    def test_evidence_levels(self):
        assert EvidenceLevel.E0_NO_EVIDENCE.value == "E0_no_evidence"
        assert EvidenceLevel.E1_NAME_ONLY.value == "E1_name_only_evidence"
        assert EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED.value == "E2_snapshot_token_verified"
        assert EvidenceLevel.E3_LIVE_TOKEN_VERIFIED.value == "E3_live_token_verified"
        assert EvidenceLevel.E4_MULTI_SOURCE_VERIFIED.value == "E4_multi_source_verified"

    def test_renderer_gates(self):
        assert RendererGate.ALLOW.value == "allow"
        assert RendererGate.RESTRICT.value == "restrict"
        assert RendererGate.BLOCK.value == "block"

    def test_age_classes(self):
        assert AgeClass.ADULT.value == "adult"
        assert AgeClass.MINOR.value == "minor"
        assert AgeClass.UNKNOWN.value == "unknown"

    def test_provider_capabilities(self):
        assert ProviderCapability.CANONICAL_TOKEN.value == "canonical_token"
        assert ProviderCapability.NAME_LOOKUP.value == "name_lookup"
        assert ProviderCapability.TOKEN_LOOKUP.value == "token_lookup"
        assert ProviderCapability.FUZZY_SEARCH.value == "fuzzy_search"
        assert ProviderCapability.APPEARANCE_LOOKUP.value == "appearance_lookup"
        assert ProviderCapability.DISAMBIGUATION.value == "disambiguation"

    def test_provider_statuses(self):
        assert ProviderStatus.OK.value == "ok"
        assert ProviderStatus.MISS.value == "miss"
        assert ProviderStatus.UNAVAILABLE.value == "unavailable"
        assert ProviderStatus.TIMEOUT.value == "timeout"

    def test_fallback_modes(self):
        assert FallbackMode.NONE.value == "none"
        assert FallbackMode.NO_CHARACTER_TOKEN.value == "no_character_token"

    def test_safety_routes(self):
        assert SafetyRoute.SAFE_ONLY.value == "safe_only"
        assert SafetyRoute.STANDARD.value == "standard"
        assert SafetyRoute.EXPLICIT.value == "explicit"


# ═══════════════════════════════════════════════════════════════════════════
# C1.0 — Evidence ceiling (blueprint §3.6, §9.3-9.4)
# ═══════════════════════════════════════════════════════════════════════════

class TestEvidenceCeiling:
    """token_verified hard gate + confidence ceiling."""

    # ── token_verified gate ────────────────────────────────────────────

    def test_e0_cannot_be_verified(self):
        """E0 LLM/raw text NEVER produces token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E0_NO_EVIDENCE) is False

    def test_e1_cannot_be_verified(self):
        """E1 name-only NEVER produces token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E1_NAME_ONLY) is False

    def test_e2_can_be_verified(self):
        """E2 snapshot token verification CAN produce token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED) is True

    def test_e3_can_be_verified(self):
        """E3 live token verification CAN produce token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E3_LIVE_TOKEN_VERIFIED) is True

    def test_e4_can_be_verified(self):
        """E4 multi-source CAN produce token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E4_MULTI_SOURCE_VERIFIED) is True

    # ── resolution invariant ───────────────────────────────────────────

    def test_token_not_verified_cannot_be_resolved(self):
        """token_verified=false => status cannot be resolved_*."""
        violations = validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
        )
        assert len(violations) >= 1
        assert "INVARIANT VIOLATION" in violations[0]

    def test_token_verified_should_be_resolved(self):
        """token_verified=true => status should be resolved_*."""
        violations = validate_resolution_invariant(
            token_verified=True,
            resolution_status=ResolutionStatus.UNRESOLVED,
        )
        assert len(violations) >= 1

    def test_valid_state_no_violation(self):
        """token_verified=false + unresolved = valid."""
        violations = validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus.UNRESOLVED,
        )
        assert len(violations) == 0

        violations2 = validate_resolution_invariant(
            token_verified=True,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
        )
        assert len(violations2) == 0

    # ── confidence ceiling ─────────────────────────────────────────────

    def test_unverified_ceiling(self):
        """token_verified=false caps confidence at 0.49."""
        assert confidence_ceiling(
            token_verified=False, series_match=True, source_conflict=False
        ) == 0.49

    def test_series_mismatch_ceiling(self):
        """series_match=false caps confidence at 0.69."""
        assert confidence_ceiling(
            token_verified=True, series_match=False, source_conflict=False
        ) == 0.69

    def test_source_conflict_ceiling(self):
        """source_conflict=true caps confidence at 0.59."""
        assert confidence_ceiling(
            token_verified=True, series_match=True, source_conflict=True
        ) == 0.59

    def test_no_restriction_ceiling(self):
        """All clear => ceiling 1.0."""
        assert confidence_ceiling(
            token_verified=True, series_match=True, source_conflict=False
        ) == 1.0

    def test_multiple_ceilings_take_min(self):
        """Multiple restrictions => take the minimum ceiling."""
        c = confidence_ceiling(
            token_verified=False, series_match=False, source_conflict=True
        )
        # 0.49 < 0.69 < 0.59, so min is 0.49
        assert c == 0.49

    # ── raw confidence ─────────────────────────────────────────────────

    def test_raw_confidence_perfect(self):
        """All 1.0 inputs => raw ~1.0."""
        raw = compute_raw_confidence(
            name_match_score=1.0,
            token_evidence_score=1.0,
            series_match_score=1.0,
            disambiguation_score=1.0,
            post_count_signal=1.0,
        )
        # Floating point: expect very close to 1.0
        assert abs(raw - 1.0) < 1e-9

    def test_raw_confidence_zero(self):
        """All 0 inputs => raw 0."""
        raw = compute_raw_confidence(
            name_match_score=0.0,
            token_evidence_score=0.0,
            series_match_score=0.0,
            disambiguation_score=0.0,
            post_count_signal=0.0,
        )
        assert raw == 0.0

    def test_cap_confidence(self):
        """cap_confidence clamps raw to ceiling."""
        assert cap_confidence(0.95, 0.49) == 0.49
        assert cap_confidence(0.30, 1.0) == 0.30

    # ── fuzzy resolution ───────────────────────────────────────────────

    def test_fuzzy_resolved(self):
        """High name_score + margin + series + verified => resolved_fuzzy."""
        status = determine_fuzzy_resolution(
            name_score=95, top1_minus_top2_margin=10,
            series_match=True, token_verified=True,
        )
        assert status == ResolutionStatus.RESOLVED_FUZZY

    def test_fuzzy_ambiguous_margin(self):
        """Low margin => ambiguous."""
        status = determine_fuzzy_resolution(
            name_score=95, top1_minus_top2_margin=5,
            series_match=True, token_verified=True,
        )
        assert status == ResolutionStatus.AMBIGUOUS

    def test_fuzzy_unresolved_low_score(self):
        """name_score < 80 => unresolved."""
        status = determine_fuzzy_resolution(
            name_score=70, top1_minus_top2_margin=15,
            series_match=True, token_verified=True,
        )
        assert status == ResolutionStatus.UNRESOLVED

    def test_fuzzy_unresolved_not_verified(self):
        """Not token_verified => unresolved regardless of score."""
        status = determine_fuzzy_resolution(
            name_score=95, top1_minus_top2_margin=10,
            series_match=True, token_verified=False,
        )
        assert status == ResolutionStatus.UNRESOLVED


# ═══════════════════════════════════════════════════════════════════════════
# C1.0 — Safety gate (blueprint §12)
# ═══════════════════════════════════════════════════════════════════════════

class TestSafetyGate:
    """AR-7: age safety + renderer gate."""

    def test_default_age_unknown(self):
        """No evidence => unknown."""
        assert default_age_class() == AgeClass.UNKNOWN

    def test_default_gate_unknown_restrict(self):
        """Unknown age => restrict."""
        assert default_renderer_gate(AgeClass.UNKNOWN) == RendererGate.RESTRICT

    def test_default_gate_adult_allow(self):
        """Adult => allow."""
        assert default_renderer_gate(AgeClass.ADULT) == RendererGate.ALLOW

    def test_default_gate_minor_block(self):
        """Minor => block."""
        assert default_renderer_gate(AgeClass.MINOR) == RendererGate.BLOCK

    def test_classify_age_no_evidence(self):
        """No evidence => unknown."""
        assert classify_age(evidence=[]) == AgeClass.UNKNOWN

    def test_classify_age_only_appearance_evidence(self):
        """Appearance evidence is NOT authoritative => unknown."""
        assert classify_age(evidence=[
            {"source": "appearance_maturity", "value": "adult", "authority": "appearance"}
        ]) == AgeClass.UNKNOWN

    def test_classify_age_canonical_adult(self):
        """Canonical source adult => adult."""
        assert classify_age(evidence=[
            {"source": "wiki", "value": "adult", "authority": "canonical_source"}
        ]) == AgeClass.ADULT

    def test_classify_age_contradictory(self):
        """Contradictory evidence => unknown (conservative)."""
        assert classify_age(evidence=[
            {"source": "wiki", "value": "adult", "authority": "canonical_source"},
            {"source": "wiki2", "value": "minor", "authority": "canonical_source"},
        ]) == AgeClass.UNKNOWN

    def test_validate_age_evidence_rejects_appearance(self):
        """Appearance maturity is NOT valid age evidence."""
        violations = validate_age_evidence([
            {"source": "appearance_maturity", "value": "adult"}
        ])
        assert len(violations) >= 1
        assert "NOT valid age evidence" in violations[0]

    def test_validate_age_evidence_accepts_canonical(self):
        """Canonical source age evidence passes validation."""
        violations = validate_age_evidence([
            {"source": "wiki", "value": "adult", "authority": "canonical_source"}
        ])
        assert len(violations) == 0

    def test_hard_block_minor_explicit(self):
        """Minor + explicit route => hard block."""
        assert should_hard_block(
            age_class=AgeClass.MINOR, safety_route=SafetyRoute.EXPLICIT
        ) is True

    def test_hard_block_unknown_explicit(self):
        """Unknown + explicit route => hard block (conservative)."""
        assert should_hard_block(
            age_class=AgeClass.UNKNOWN, safety_route=SafetyRoute.EXPLICIT
        ) is True

    def test_hard_block_adult_explicit(self):
        """Adult + explicit route => NOT blocked."""
        assert should_hard_block(
            age_class=AgeClass.ADULT, safety_route=SafetyRoute.EXPLICIT
        ) is False

    def test_hard_block_minor_standard(self):
        """Minor + standard route (non-sexual) => NOT hard blocked."""
        assert should_hard_block(
            age_class=AgeClass.MINOR, safety_route=SafetyRoute.STANDARD
        ) is False

    def test_combine_gate_stricter_only(self):
        """Downstream can only get stricter."""
        # allow -> block = block
        assert combine_renderer_gate(
            node_r_gate=RendererGate.ALLOW,
            route_gate=RendererGate.BLOCK,
        ) == RendererGate.BLOCK

        # allow -> restrict = restrict
        assert combine_renderer_gate(
            node_r_gate=RendererGate.ALLOW,
            route_gate=RendererGate.RESTRICT,
        ) == RendererGate.RESTRICT

        # restrict -> allow = restrict (cannot relax!)
        assert combine_renderer_gate(
            node_r_gate=RendererGate.RESTRICT,
            route_gate=RendererGate.ALLOW,
        ) == RendererGate.RESTRICT

    def test_combine_gate_no_downstream(self):
        """No downstream gate => node_r gate passes through."""
        assert combine_renderer_gate(
            node_r_gate=RendererGate.RESTRICT,
        ) == RendererGate.RESTRICT

    def test_build_age_safety_envelope_unknown(self):
        """Default envelope for unknown age."""
        env = build_age_safety_envelope(evidence=[])
        assert env["age_class"] == "unknown"
        assert env["renderer_gate"] == "restrict"
        assert env["renderer_gate_source"] == "default_unknown_restrict"

    def test_build_age_safety_envelope_adult(self):
        """Envelope with canonical adult evidence."""
        env = build_age_safety_envelope(
            evidence=[{"source": "wiki", "value": "adult", "authority": "canonical_source"}],
        )
        assert env["age_class"] == "adult"

    def test_renderer_gate_from_safety_minor_explicit_block(self):
        """minor + explicit => block."""
        gate = renderer_gate_from_safety(
            age_class=AgeClass.MINOR, safety_route=SafetyRoute.EXPLICIT
        )
        assert gate == RendererGate.BLOCK

    def test_renderer_gate_from_safety_unknown_restrict(self):
        """unknown => restrict."""
        gate = renderer_gate_from_safety(
            age_class=AgeClass.UNKNOWN, safety_route=SafetyRoute.SAFE_ONLY
        )
        assert gate == RendererGate.RESTRICT

    def test_should_restrict_unknown_standard(self):
        """unknown + standard => restrict."""
        assert should_restrict(
            age_class=AgeClass.UNKNOWN, safety_route=SafetyRoute.STANDARD
        ) is True


# ═══════════════════════════════════════════════════════════════════════════
# C1.0 — Schemas (blueprint §3.4-3.6)
# ═══════════════════════════════════════════════════════════════════════════

class TestSchemas:
    """ResolvedAssetAnchor, CharacterProfile, provider types."""

    def test_resolved_anchor_defaults(self):
        """Default anchor is unresolved with token_verified=false."""
        anchor = ResolvedAssetAnchor()
        assert anchor.token_verified is False
        assert anchor.resolution_status == ResolutionStatus.UNRESOLVED
        assert anchor.asset_token is None
        assert anchor.renderer_gate == RendererGate.RESTRICT
        assert anchor.fallback_mode == FallbackMode.NO_CHARACTER_TOKEN
        assert anchor.raw_user_mention == ""

    def test_resolved_anchor_to_dict(self):
        """to_dict serializes correctly."""
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            confidence=0.97,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="大黑塔",
            profile=CharacterProfile(
                series_tag="honkai:_star_rail",
                display_name="The Herta",
                age_safety=AgeSafety(age_class="unknown"),
            ),
            risk_flags=["appearance_missing"],
        )
        d = anchor.to_dict()
        assert d["asset_type"] == "character"
        assert d["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert d["token_verified"] is True
        assert d["resolution_status"] == "resolved_exact"
        assert d["evidence_level"] == "E2_snapshot_token_verified"
        assert d["confidence"] == 0.97
        assert d["renderer_gate"] == "restrict"
        assert d["raw_user_mention"] == "大黑塔"
        assert d["profile"]["series_tag"] == "honkai:_star_rail"
        assert "appearance_missing" in d["risk_flags"]

    def test_character_profile_identity_attributes(self):
        """Identity attributes serialize correctly."""
        cp = CharacterProfile(
            series_tag="honkai:_star_rail",
            identity_attributes=IdentityAttributes(
                hair=["purple_hair", "long_hair"],
                eyes=["purple_eyes"],
            ),
        )
        d = cp.to_dict()
        assert d["identity_attributes"]["hair"] == ["purple_hair", "long_hair"]
        assert d["identity_attributes"]["eyes"] == ["purple_eyes"]

    def test_character_profile_default_outfit(self):
        """Default outfit tags serialize correctly."""
        cp = CharacterProfile(
            default_outfit_tags=DefaultOutfitTags(
                headwear=["witch_hat"],
                upper=["dress", "purple_dress"],
                legwear=["pantyhose"],
            ),
        )
        d = cp.to_dict()
        assert d["default_outfit_tags"]["headwear"] == ["witch_hat"]
        assert d["default_outfit_tags"]["upper"] == ["dress", "purple_dress"]
        assert d["default_outfit_tags"]["legwear"] == ["pantyhose"]
        # Empty categories still present
        assert d["default_outfit_tags"]["footwear"] == []

    def test_provider_result_envelope(self):
        """ProviderResult must include provenance + diagnostics."""
        result = ProviderResult(
            provider_id="test_provider",
            status=ProviderStatus.OK,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            candidates=[{"token": "test_token"}],
        )
        d = result.to_dict()
        assert d["provider_id"] == "test_provider"
        assert d["provenance"]["not_lport_owned_data"] is True
        assert d["provenance"]["third_party_data"] is True
        assert d["diagnostics"]["latency_ms"] == 0.0
        assert d["diagnostics"]["cache_hit"] is False
        assert d["diagnostics"]["timeout"] is False
        assert d["diagnostics"]["error_message"] is None

    def test_resolver_input_creative_context_passthrough(self):
        """ResolverInput preserves creative_context verbatim."""
        ri = ResolverInput(
            case_id="test_001",
            character_mentions=["大黑塔"],
            franchise_hints=["崩坏星穹铁道"],
            creative_context={"clothing": "女仆装", "pose": "standing"},
        )
        d = ri.to_dict()
        assert d["creative_context"]["clothing"] == "女仆装"
        assert d["creative_context"]["pose"] == "standing"

    def test_resolver_output_collection(self):
        """ResolverOutput collects multiple anchors."""
        anchor1 = ResolvedAssetAnchor(
            asset_token="the_herta_(honkai:_star_rail)",
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            token_verified=True,
        )
        anchor2 = ResolvedAssetAnchor(
            raw_user_mention="未知角色",
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
        )
        ro = ResolverOutput(
            case_id="test_multi",
            resolved_anchors=[anchor1, anchor2],
            series_tags=["honkai:_star_rail"],
            unresolved_mentions=["未知角色"],
        )
        d = ro.to_dict()
        assert len(d["resolved_anchors"]) == 2
        assert d["resolved_anchors"][0]["resolution_status"] == "resolved_exact"
        assert d["resolved_anchors"][1]["resolution_status"] == "unresolved"
        assert d["unresolved_mentions"] == ["未知角色"]


# ═══════════════════════════════════════════════════════════════════════════
# C1.1 — EmptyProvider (blueprint §4.4)
# ═══════════════════════════════════════════════════════════════════════════

class TestEmptyProvider:
    """EmptyProvider: release-mode core — always miss, never crash."""

    def setup_method(self):
        self.ep = EmptyProvider()

    def test_id_and_capabilities(self):
        assert self.ep.id == "empty"
        assert self.ep.is_online is False
        assert self.ep.capabilities == set()

    def test_healthcheck(self):
        h = self.ep.healthcheck()
        assert h.available is True

    def test_name_lookup_miss(self):
        r = self.ep.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔"], raw_query="大黑塔"
        ))
        assert r.status == ProviderStatus.MISS
        assert r.evidence_level == EvidenceLevel.E0_NO_EVIDENCE
        assert r.candidates == []
        assert r.provenance.not_lport_owned_data is True

    def test_token_lookup_miss(self):
        r = self.ep.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)"
        ))
        assert r.status == ProviderStatus.MISS

    def test_fuzzy_search_miss(self):
        r = self.ep.fuzzy_search(FuzzySearchRequest(query="大黑塔"))
        assert r.status == ProviderStatus.MISS

    def test_appearance_lookup_miss(self):
        r = self.ep.appearance_lookup(AppearanceLookupRequest(
            token="the_herta_(honkai:_star_rail)"
        ))
        assert r.status == ProviderStatus.MISS


# ═══════════════════════════════════════════════════════════════════════════
# C1.1 — FixtureProvider (blueprint §4.5)
# ═══════════════════════════════════════════════════════════════════════════

class TestFixtureProvider:
    """FixtureProvider: CI/test — deterministic P0 fixtures."""

    def setup_method(self):
        self.fp = FixtureProvider()

    def test_capabilities_includes_canonical_token(self):
        assert ProviderCapability.CANONICAL_TOKEN in self.fp.capabilities

    # ── P0: 大黑塔 ─────────────────────────────────────────────────────

    def test_daheita_name_lookup(self):
        """大黑塔 → the_herta_(honkai:_star_rail)."""
        r = self.fp.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔"], raw_query="大黑塔"
        ))
        assert r.status == ProviderStatus.OK
        assert r.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert r.candidates[0]["canonical_token"] == "the_herta_(honkai:_star_rail)"
        assert r.candidates[0]["series_tag"] == "honkai:_star_rail"

    def test_daheita_token_lookup(self):
        """the_herta token verification returns E2."""
        r = self.fp.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)"
        ))
        assert r.status == ProviderStatus.OK
        assert r.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert r.candidates[0]["category"] == "character"

    def test_daheita_appearance(self):
        """Appearance lookup for verified token."""
        r = self.fp.appearance_lookup(AppearanceLookupRequest(
            token="the_herta_(honkai:_star_rail)"
        ))
        assert r.status == ProviderStatus.OK
        c = r.candidates[0]
        assert c["identity_attributes"]["hair"] == ["purple_hair", "long_hair"]
        assert c["default_outfit_tags"]["headwear"] == ["witch_hat"]

    # ── P0: 黑塔 (disambiguation from 大黑塔) ──────────────────────────

    def test_heita_name_lookup(self):
        """黑塔 → herta_(honkai:_star_rail), NOT the_herta."""
        r = self.fp.name_lookup(NameLookupRequest(
            name_candidates=["黑塔"], raw_query="黑塔"
        ))
        assert r.status == ProviderStatus.OK
        assert r.candidates[0]["canonical_token"] == "herta_(honkai:_star_rail)"

    # ── P0: 达黑塔 (typo → fuzzy correction) ───────────────────────────

    def test_daheita_typo_fuzzy(self):
        """达黑塔 → fuzzy candidate 大黑塔, never fabricates."""
        r = self.fp.fuzzy_search(FuzzySearchRequest(query="达黑塔"))
        assert r.status == ProviderStatus.OK
        assert r.candidates[0]["name"] == "大黑塔"
        assert r.candidates[0]["match_type"] == "fuzzy_typo_correction"
        assert "typo_corrected" in r.risk_flags

    def test_daheita_typo_e1_only(self):
        """Typo correction only produces E1, never token_verified."""
        r = self.fp.fuzzy_search(FuzzySearchRequest(query="达黑塔"))
        assert r.evidence_level == EvidenceLevel.E1_NAME_ONLY

    # ── P0: 崩坏星穹铁道 (series) ──────────────────────────────────────

    def test_series_token_lookup(self):
        """崩坏星穹铁道 → honkai:_star_rail."""
        r = self.fp.token_lookup(TokenLookupRequest(
            token="honkai:_star_rail"
        ))
        assert r.status == ProviderStatus.OK
        assert r.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    # ── P0: unknown → miss ──────────────────────────────────────────────

    def test_unknown_name_miss(self):
        r = self.fp.name_lookup(NameLookupRequest(
            name_candidates=["unknown_xxx"], raw_query="unknown_xxx"
        ))
        assert r.status == ProviderStatus.MISS

    def test_unknown_token_miss(self):
        r = self.fp.token_lookup(TokenLookupRequest(token="unknown_character"))
        assert r.status == ProviderStatus.MISS

    def test_unknown_appearance_miss(self):
        r = self.fp.appearance_lookup(AppearanceLookupRequest(token="unknown"))
        assert r.status == ProviderStatus.MISS

    # ── Fuzzy: exact match works too ───────────────────────────────────

    def test_fuzzy_exact_match(self):
        """Exact name in fuzzy search returns high score."""
        r = self.fp.fuzzy_search(FuzzySearchRequest(query="大黑塔"))
        assert r.status == ProviderStatus.OK
        assert r.candidates[0]["match_score"] == 100
        assert r.candidates[0]["match_type"] == "exact"

    def test_fuzzy_unknown_miss(self):
        """Unknown query returns miss."""
        r = self.fp.fuzzy_search(FuzzySearchRequest(query="unknown_character_xyz"))
        assert r.status == ProviderStatus.MISS

    # ── Provider result structure ──────────────────────────────────────

    def test_result_has_provenance(self):
        """Every provider result MUST include provenance."""
        r = self.fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"]))
        d = r.to_dict()
        assert d["provenance"]["not_lport_owned_data"] is True
        assert d["provenance"]["third_party_data"] is True
        assert d["provenance"]["source"] == "fixture_provider"

    def test_result_has_diagnostics(self):
        """Every provider result MUST include diagnostics."""
        r = self.fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"]))
        d = r.to_dict()
        assert "latency_ms" in d["diagnostics"]
        assert "cache_hit" in d["diagnostics"]
        assert "timeout" in d["diagnostics"]

    def test_result_has_risk_flags(self):
        """Every provider result MUST include risk_flags."""
        r = self.fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"]))
        d = r.to_dict()
        assert isinstance(d["risk_flags"], list)


# ═══════════════════════════════════════════════════════════════════════════
# C1.1 — Provider helpers
# ═══════════════════════════════════════════════════════════════════════════

class TestProviderHelpers:
    """make_provider_result and shortcut helpers."""

    def test_make_provider_result_basic(self):
        r = make_provider_result("test", status=ProviderStatus.OK)
        assert r.provider_id == "test"
        assert r.status == ProviderStatus.OK

    def test_make_miss_result(self):
        r = make_miss_result("test")
        assert r.status == ProviderStatus.MISS
        assert r.evidence_level == EvidenceLevel.E0_NO_EVIDENCE

    def test_make_timeout_result(self):
        r = make_timeout_result("test")
        assert r.status == ProviderStatus.TIMEOUT
        assert r.diagnostics.timeout is True
        assert "provider_timeout" in r.risk_flags

    def test_make_error_result(self):
        r = make_error_result("test", "connection refused")
        assert r.status == ProviderStatus.UNAVAILABLE
        assert r.diagnostics.error_message == "connection refused"
        assert "provider_unavailable" in r.risk_flags


# ═══════════════════════════════════════════════════════════════════════════
# Blueprint acceptance checklist tests (blueprint §3.6, §4.6)
# ═══════════════════════════════════════════════════════════════════════════

class TestBlueprintAcceptance:
    """Directly mapped to blueprint acceptance checklists."""

    # §3.6 C1.0 acceptance
    def test_token_verified_false_cannot_resolved(self):
        """[ ] token_verified=false 时 status 不能是 resolved_*."""
        for status in [ResolutionStatus.RESOLVED_EXACT, ResolutionStatus.RESOLVED_FUZZY]:
            v = validate_resolution_invariant(token_verified=False, resolution_status=status)
            assert len(v) >= 1, f"Token unverified {status} should violate invariant"

    def test_e0_e1_cannot_token_verified(self):
        """[ ] Evidence E0/E1 不能 token_verified=true."""
        assert not can_token_be_verified(EvidenceLevel.E0_NO_EVIDENCE)
        assert not can_token_be_verified(EvidenceLevel.E1_NAME_ONLY)

    def test_renderer_gate_on_envelope(self):
        """[ ] renderer_gate 位于信封层，不只在 CharacterProfile 内."""
        anchor = ResolvedAssetAnchor()
        assert hasattr(anchor, 'renderer_gate')
        d = anchor.to_dict()
        assert 'renderer_gate' in d

    def test_character_profile_only_character_data(self):
        """[ ] CharacterProfile 只存角色特有数据."""
        cp = CharacterProfile()
        d = cp.to_dict()
        # Check it does NOT have envelope fields
        assert 'asset_token' not in d
        assert 'resolution_status' not in d
        assert 'token_verified' not in d
        # Check it DOES have character fields
        assert 'series_tag' in d
        assert 'identity_attributes' in d
        assert 'default_outfit_tags' in d
        assert 'age_safety' in d

    def test_artist_profile_reuses_anchor(self):
        """[ ] artist profile 占位测试能复用 ResolvedAssetAnchor."""
        anchor = ResolvedAssetAnchor(asset_type=AssetType.ARTIST)
        assert anchor.asset_type == AssetType.ARTIST

    def test_unknown_age_default_restrict(self):
        """[ ] unknown age 默认 renderer_gate=restrict."""
        gate = default_renderer_gate(AgeClass.UNKNOWN)
        assert gate == RendererGate.RESTRICT

    def test_minor_sexualized_hard_block_exists(self):
        """[ ] minor + sexualized route 的 hard-block 判定函数存在."""
        assert should_hard_block(age_class=AgeClass.MINOR, safety_route=SafetyRoute.EXPLICIT) is True

    # §4.6 C1.1 acceptance
    def test_lport_core_does_not_import_gchar(self):
        """[ ] L-Port core 不 import gchar library."""
        # Verify the gchar LIBRARY is NOT imported.
        # Our gchar_provider adapter is fine — it communicates via HTTP, not library import.
        for name in list(sys.modules.keys()):
            # Allow our own adapter module name
            if "gchar_provider" in name.lower():
                continue
            # Block the actual gchar library
            if name.lower() == "gchar" or name.lower().startswith("gchar."):
                raise AssertionError(f"gchar library imported: {name}")

    def test_providers_are_replaceable(self):
        """[ ] provider 全部可替换."""
        ep = EmptyProvider()
        fp = FixtureProvider()
        # Both conform to same protocol
        for p in [ep, fp]:
            assert hasattr(p, 'name_lookup')
            assert hasattr(p, 'token_lookup')
            assert hasattr(p, 'fuzzy_search')
            assert hasattr(p, 'appearance_lookup')
            assert hasattr(p, 'healthcheck')

    def test_empty_provider_pipeline_no_crash(self):
        """[ ] EmptyProvider 下管线不崩 — all methods return valid results."""
        ep = EmptyProvider()
        methods = [
            ('name_lookup', NameLookupRequest(name_candidates=["test"])),
            ('token_lookup', TokenLookupRequest(token="test")),
            ('fuzzy_search', FuzzySearchRequest(query="test")),
            ('appearance_lookup', AppearanceLookupRequest(token="test")),
        ]
        for method_name, request in methods:
            result = getattr(ep, method_name)(request)
            assert result is not None
            assert isinstance(result, ProviderResult)
            d = result.to_dict()
            assert 'provenance' in d
            assert 'diagnostics' in d
            assert 'risk_flags' in d

    def test_provider_output_has_provenance_diagnostics_risk_flags(self):
        """[ ] provider 输出含 provenance/diagnostics/risk_flags."""
        fp = FixtureProvider()
        r = fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"]))
        d = r.to_dict()
        assert d['provenance']['not_lport_owned_data'] is True
        assert d['provenance']['third_party_data'] is True
        assert 'latency_ms' in d['diagnostics']
        assert isinstance(d['risk_flags'], list)

    def test_fixture_covers_all_p0(self):
        """[ ] fixture 可复现所有 P0 用例."""
        fp = FixtureProvider()

        # 大黑塔 resolved
        r1 = fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"]))
        assert r1.status == ProviderStatus.OK

        # 黑塔 resolved (different token)
        r2 = fp.name_lookup(NameLookupRequest(name_candidates=["黑塔"]))
        assert r2.status == ProviderStatus.OK
        assert r2.candidates[0]["canonical_token"] != r1.candidates[0]["canonical_token"]

        # 达黑塔 fuzzy
        r3 = fp.fuzzy_search(FuzzySearchRequest(query="达黑塔"))
        assert r3.status == ProviderStatus.OK
        assert r3.candidates[0]["name"] == "大黑塔"

        # unknown miss
        r4 = fp.name_lookup(NameLookupRequest(name_candidates=["unknown_xxx"]))
        assert r4.status == ProviderStatus.MISS


# ═══════════════════════════════════════════════════════════════════════════
# P0 case output JSON verification (for report appendix)
# ═══════════════════════════════════════════════════════════════════════════

class TestP0CaseOutputs:
    """Produce the P0 JSON outputs required by blueprint §15."""

    def test_p0_daheita_resolved_json(self):
        """大黑塔 resolved_exact JSON."""
        fp = FixtureProvider()
        name_r = fp.name_lookup(NameLookupRequest(name_candidates=["大黑塔"], raw_query="大黑塔"))
        token_r = fp.token_lookup(TokenLookupRequest(token="the_herta_(honkai:_star_rail)"))

        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            confidence=0.97,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="大黑塔",
            profile=CharacterProfile(
                series_tag="honkai:_star_rail",
                display_name="The Herta",
                aliases=["大黑塔", "the herta", "the_herta"],
                identity_attributes=IdentityAttributes(
                    hair=["purple_hair", "long_hair"],
                    eyes=["purple_eyes"],
                ),
                default_outfit_tags=DefaultOutfitTags(
                    headwear=["witch_hat"],
                    upper=["dress", "purple_dress"],
                    legwear=["pantyhose"],
                ),
                age_safety=AgeSafety(
                    age_class="unknown",
                    renderer_gate_source="default_unknown_restrict",
                ),
            ),
            provenance={
                "name_source": "fixture_provider",
                "token_source": "fixture_provider",
                "snapshot_version": "fixture@test",
            },
        )
        d = anchor.to_dict()
        assert d["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert d["token_verified"] is True
        assert d["resolution_status"] == "resolved_exact"
        # Round-trip through JSON
        json_str = json.dumps(d, ensure_ascii=False, indent=2)
        parsed = json.loads(json_str)
        assert parsed["asset_token"] == "the_herta_(honkai:_star_rail)"

    def test_p0_daheita_typo_ambiguous_json(self):
        """达黑塔 resolved_fuzzy/ambiguous JSON."""
        fp = FixtureProvider()
        r = fp.fuzzy_search(FuzzySearchRequest(query="达黑塔"))

        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            resolution_status=ResolutionStatus.RESOLVED_FUZZY,
            confidence=0.75,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="达黑塔",
            risk_flags=["typo_corrected", "fuzzy_resolution"],
        )
        d = anchor.to_dict()
        assert d["resolution_status"] == "resolved_fuzzy"
        assert d["raw_user_mention"] == "达黑塔"
        assert "typo_corrected" in d["risk_flags"]

    def test_p0_unknown_unresolved_json(self):
        """unknown unresolved JSON."""
        anchor = ResolvedAssetAnchor(
            raw_user_mention="unknown_xxx",
            fallback_mode=FallbackMode.NO_CHARACTER_TOKEN,
            risk_flags=["no_character_token", "unresolved"],
        )
        d = anchor.to_dict()
        assert d["resolution_status"] == "unresolved"
        assert d["token_verified"] is False
        assert d["fallback_mode"] == "no_character_token"

    def test_p0_manual_token_verification_json(self):
        """Manual token input → E0 → must verify before resolved."""
        # User types a canonical-looking token
        anchor = ResolvedAssetAnchor(
            asset_token="the_herta_(honkai:_star_rail)",
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            token_verified=False,
            resolution_status=ResolutionStatus.UNRESOLVED,
            raw_user_mention="the_herta_(honkai:_star_rail)",
            provenance={"source": "user_manual_input"},
        )
        d = anchor.to_dict()
        assert d["token_verified"] is False
        assert d["evidence_level"] == "E0_no_evidence"
        # Must not be resolved:
        violations = validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus(d["resolution_status"]),
        )
        assert len(violations) == 0  # unresolved + unverified = valid


# ═══════════════════════════════════════════════════════════════════════════
# Run entry point
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Run with pytest for structured output
    pytest.main([__file__, "-v", "--tb=short"])
