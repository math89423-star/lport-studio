"""
C5.0 — Generic Contract Audit Tests.

Verifies AR-13: ArtistProfile can slot into ResolvedAssetAnchor with
zero envelope changes. FidelityChain core is asset-type agnostic.
Patrol schema is asset-type agnostic (verified in C5.3).

Audit gates covered:
  C5-A: ArtistProfile zero-envelope-change
  C5-B: FidelityPin no artist-specific fields needed
  C5-C: Enums already support artist asset type

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c5_0_generic_contract_audit.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    CharacterProfile,
    ArtistProfile,
    ArtistSafetySignals,
)
from anima_family.schemas.anima_schemas import (
    FidelityPin,
    FidelityTraceItem,
    FidelityViolation,
    FidelityReport,
)
from anima_family.fidelity import build_fidelity_pins, validate_fidelity


# ── Helpers ─────────────────────────────────────────────────────────────────

def _make_artist_anchor(
    artist_token: str = "@kantoku",
    display_name: str = "kantoku",
    resolution_status: ResolutionStatus = ResolutionStatus.RESOLVED_EXACT,
    token_verified: bool = True,
    evidence_level: EvidenceLevel = EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    nsfw_risk: str = "unknown",
) -> ResolvedAssetAnchor:
    """Build a ResolvedAssetAnchor with ArtistProfile."""
    profile = ArtistProfile(
        display_name=display_name,
        artist_token=artist_token,
        post_count=1234,
        uniqueness_score=0.85,
        safety_signals=ArtistSafetySignals(
            nsfw_risk=nsfw_risk,
            renderer_gate=RendererGate.RESTRICT,
        ),
        source_refs=["anima_artist_dictionary_v0.1.1"],
    )
    return ResolvedAssetAnchor(
        asset_type=AssetType.ARTIST,
        asset_token=artist_token,
        namespace=Namespace.ANIMA_ARTIST,
        token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
        resolution_status=resolution_status,
        confidence=0.97,
        evidence_level=evidence_level,
        token_verified=token_verified,
        renderer_gate=RendererGate.RESTRICT,
        raw_user_mention=artist_token,
        profile=profile,
        provenance={"source": "artist_dictionary", "not_lport_owned_data": True},
    )


# ── C5-A: ArtistProfile Zero-Envelope-Change ─────────────────────────────────

class TestC5A_ArtistProfileEnvelopeFit:
    """C5-A: ArtistProfile slots into ResolvedAssetAnchor without envelope changes."""

    def test_a1_artist_profile_assignable_to_envelope(self):
        """ArtistProfile can be assigned to ResolvedAssetAnchor.profile field."""
        anchor = _make_artist_anchor()
        assert anchor.asset_type == AssetType.ARTIST
        assert isinstance(anchor.profile, ArtistProfile)
        assert anchor.profile.display_name == "kantoku"
        assert anchor.profile.artist_token == "@kantoku"

    def test_a2_artist_anchor_to_dict_works(self):
        """ResolvedAssetAnchor.to_dict() works with ArtistProfile."""
        anchor = _make_artist_anchor()
        d = anchor.to_dict()
        assert d["asset_type"] == "artist"
        assert d["namespace"] == "anima_artist"
        assert d["token_format"] == "anima_artist_at_token"
        assert d["profile"]["display_name"] == "kantoku"
        assert d["profile"]["artist_token"] == "@kantoku"
        assert d["profile"]["safety_signals"]["nsfw_risk"] == "unknown"

    def test_a3_envelope_fields_unchanged_for_artist(self):
        """All ResolvedAssetAnchor envelope fields are asset-type agnostic."""
        # The envelope must have exactly these fields — no more, no fewer
        anchor = _make_artist_anchor()
        expected_fields = {
            "asset_type", "asset_token", "namespace", "token_format",
            "resolution_status", "confidence", "evidence_level", "token_verified",
            "renderer_gate", "fallback_mode", "raw_user_mention",
            "anchor_id", "profile", "candidates", "provenance", "diagnostics",
            "risk_flags",
        }
        actual_fields = set(anchor.__dataclass_fields__.keys())
        assert actual_fields == expected_fields, (
            f"Envelope field mismatch: extra={actual_fields - expected_fields}, "
            f"missing={expected_fields - actual_fields}"
        )

    def test_a4_no_character_specific_field_on_envelope(self):
        """Envelope must not leak character-specific fields (series_tag, age_safety, etc.)."""
        anchor = _make_artist_anchor()
        field_names = set(anchor.__dataclass_fields__.keys())
        character_leaks = {"series_tag", "age_class", "age_safety", "identity_attributes",
                           "default_outfit_tags", "aliases"}
        leaked = field_names & character_leaks
        assert not leaked, f"Character-specific fields leaked to envelope: {leaked}"

    def test_a5_artist_safety_signals_to_dict(self):
        """ArtistSafetySignals.to_dict() serializes correctly."""
        signals = ArtistSafetySignals(
            nsfw_risk="safe",
            renderer_gate=RendererGate.ALLOW,
        )
        d = signals.to_dict()
        assert d["nsfw_risk"] == "safe"
        assert d["renderer_gate"] == "allow"
        assert d["source_policy"] == "external_dictionary"
        assert d["preview_image_external"] is True

    def test_a6_character_profile_still_works(self):
        """CharacterProfile is unaffected by ArtistProfile addition."""
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            raw_user_mention="大黑塔",
        )
        assert isinstance(anchor.profile, CharacterProfile)
        d = anchor.to_dict()
        assert "series_tag" in d["profile"]
        assert "age_safety" in d["profile"]


# ── C5-B: FidelityPin Asset-Type Agnostic ────────────────────────────────────

class TestC5B_FidelityPinAgnostic:
    """C5-B: FidelityPin core is asset-type agnostic — no artist-specific fields needed."""

    def test_b1_fidelity_pin_fields_are_generic(self):
        """FidelityPin fields are all asset-type agnostic."""
        expected_fields = {
            "asset_token", "raw_user_mention", "display_name", "series_tag",
            "resolution_status", "evidence_level", "token_verified", "required",
            "typo_corrected", "original_query",
            "anchor_id", "namespace", "token_format",
        }
        actual_fields = set(FidelityPin.__dataclass_fields__.keys())
        assert actual_fields == expected_fields, (
            f"FidelityPin field mismatch: extra={actual_fields - expected_fields}, "
            f"missing={expected_fields - actual_fields}"
        )

    def test_b2_fidelity_pin_no_character_leak(self):
        """FidelityPin has no character-specific fields."""
        character_fields = {"character_name", "age_class", "default_outfit",
                            "identity_attributes", "franchise", "is_ip_character"}
        pin_fields = set(FidelityPin.__dataclass_fields__.keys())
        leaked = pin_fields & character_fields
        assert not leaked, f"Character-specific fields leaked to FidelityPin: {leaked}"

    def test_b3_fidelity_trace_item_is_generic(self):
        """FidelityTraceItem is asset-type agnostic."""
        expected_fields = {"token", "stage", "status", "detail"}
        actual_fields = set(FidelityTraceItem.__dataclass_fields__.keys())
        assert actual_fields == expected_fields

    def test_b4_fidelity_violation_is_generic(self):
        """FidelityViolation is asset-type agnostic."""
        expected_fields = {"token", "violation_type", "expected", "actual", "detail"}
        actual_fields = set(FidelityViolation.__dataclass_fields__.keys())
        assert actual_fields == expected_fields

    def test_b5_fidelity_report_is_generic(self):
        """FidelityReport is asset-type agnostic."""
        expected_fields = {"status", "pins", "violations", "trace"}
        actual_fields = set(FidelityReport.__dataclass_fields__.keys())
        assert actual_fields == expected_fields

    def test_b6_build_fidelity_pins_accepts_artist_anchor(self):
        """build_fidelity_pins() works with artist ResolvedAssetAnchor."""
        artist_anchor = _make_artist_anchor()
        pins, trace = build_fidelity_pins([artist_anchor])
        assert len(pins) == 1
        pin = pins[0]
        assert pin.asset_token == "@kantoku"
        assert pin.namespace == "anima_artist"
        assert pin.token_format == "anima_artist_at_token"
        assert pin.required is True  # E2 + resolved_exact + token_verified
        assert len(trace) == 1
        assert trace[0].token == "@kantoku"

    def test_b7_fidelity_validate_artist_token_verbatim(self):
        """validate_fidelity checks artist @token verbatim in positive prompt."""
        pins, trace = build_fidelity_pins([_make_artist_anchor()])
        # Artist token present verbatim → PASS
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, @kantoku",
            negative_prompt="lowres, bad anatomy",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_b8_fidelity_validate_artist_token_missing(self):
        """Artist token missing → HARD_FAIL."""
        pins, trace = build_fidelity_pins([_make_artist_anchor()])
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="lowres, bad anatomy",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"
        assert len(report.violations) == 1
        assert report.violations[0].violation_type == "missing"

    def test_b9_fidelity_validate_artist_token_in_negative(self):
        """Artist token in negative prompt → HARD_FAIL."""
        pins, trace = build_fidelity_pins([_make_artist_anchor()])
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="@kantoku, lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"
        assert report.violations[0].violation_type == "negative_prompt_position"

    def test_b10_unresolved_artist_not_required(self):
        """Unresolved artist → required=False, no hard fail."""
        anchor = _make_artist_anchor(
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
        )
        pins, trace = build_fidelity_pins([anchor])
        assert len(pins) == 1
        assert pins[0].required is False
        # Validation should skip non-required pins
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"  # not HARD_FAIL for non-required


# ── C5-C: Enum Support for Artist ────────────────────────────────────────────

class TestC5C_EnumArtistSupport:
    """C5-C: Enums already support artist asset type."""

    def test_c1_asset_type_artist_exists(self):
        """AssetType.ARTIST is defined."""
        assert AssetType.ARTIST.value == "artist"

    def test_c2_token_format_artist_exists(self):
        """TokenFormat.ANIMA_ARTIST_AT_TOKEN is defined."""
        assert TokenFormat.ANIMA_ARTIST_AT_TOKEN.value == "anima_artist_at_token"

    def test_c3_namespace_artist_exists(self):
        """Namespace.ANIMA_ARTIST is defined."""
        assert Namespace.ANIMA_ARTIST.value == "anima_artist"

    def test_c4_artist_enum_roundtrip(self):
        """Artist enums serialize and are distinguishable from character enums."""
        # Artist
        assert AssetType.ARTIST.value == "artist"
        assert TokenFormat.ANIMA_ARTIST_AT_TOKEN.value == "anima_artist_at_token"
        assert Namespace.ANIMA_ARTIST.value == "anima_artist"
        # Character (should differ)
        assert AssetType.CHARACTER.value == "character"
        assert TokenFormat.CANONICAL_DANBOORU_TAG.value == "canonical_danbooru_tag"
        assert Namespace.DANBOORU.value == "danbooru"
        # Artist values are distinct
        assert AssetType.ARTIST != AssetType.CHARACTER
        assert TokenFormat.ANIMA_ARTIST_AT_TOKEN != TokenFormat.CANONICAL_DANBOORU_TAG
        assert Namespace.ANIMA_ARTIST != Namespace.DANBOORU


# ── C5: Artist Safety Signals (AR-19) ────────────────────────────────────────

class TestC5_ArtistSafetyAR19:
    """AR-19: Artist safety signals must fill renderer_gate, never default allow."""

    def test_ar19_default_is_restrict(self):
        """Default ArtistSafetySignals has renderer_gate=RESTRICT."""
        signals = ArtistSafetySignals()
        assert signals.renderer_gate == RendererGate.RESTRICT
        assert signals.nsfw_risk == "unknown"

    def test_ar19_safe_to_allow(self):
        """nsfw_risk=safe → renderer_gate=ALLOW (explicit, not default)."""
        signals = ArtistSafetySignals(
            nsfw_risk="safe",
            renderer_gate=RendererGate.ALLOW,
        )
        assert signals.renderer_gate == RendererGate.ALLOW

    def test_ar19_mixed_to_restrict(self):
        """nsfw_risk=mixed → renderer_gate=RESTRICT."""
        signals = ArtistSafetySignals(
            nsfw_risk="mixed",
            renderer_gate=RendererGate.RESTRICT,
        )
        assert signals.renderer_gate == RendererGate.RESTRICT

    def test_ar19_nsfw_to_restrict(self):
        """nsfw_risk=nsfw → renderer_gate=RESTRICT."""
        signals = ArtistSafetySignals(
            nsfw_risk="nsfw",
            renderer_gate=RendererGate.RESTRICT,
        )
        assert signals.renderer_gate == RendererGate.RESTRICT

    def test_ar19_forbidden_to_block(self):
        """nsfw_risk=forbidden → renderer_gate=BLOCK."""
        signals = ArtistSafetySignals(
            nsfw_risk="forbidden",
            renderer_gate=RendererGate.BLOCK,
        )
        assert signals.renderer_gate == RendererGate.BLOCK

    def test_ar19_never_default_allow(self):
        """Default ArtistSafetySignals is NOT allow."""
        signals = ArtistSafetySignals()
        assert signals.renderer_gate != RendererGate.ALLOW


# ── C5: Dual Asset-Type Roundtrip ────────────────────────────────────────────

class TestC5_DualAssetRoundtrip:
    """Character + Artist anchors coexist in the same envelope."""

    def test_dual_anchors_side_by_side(self):
        """Character and artist anchors in the same list."""
        char_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            renderer_gate=RendererGate.ALLOW,
            raw_user_mention="大黑塔",
            profile=CharacterProfile(
                display_name="The Herta",
                series_tag="honkai:_star_rail",
            ),
        )
        artist_anchor = _make_artist_anchor()

        anchors = [char_anchor, artist_anchor]

        # Both serialize
        dicts = [a.to_dict() for a in anchors]
        assert dicts[0]["asset_type"] == "character"
        assert dicts[1]["asset_type"] == "artist"
        assert dicts[0]["profile"]["display_name"] == "The Herta"
        assert dicts[1]["profile"]["display_name"] == "kantoku"

        # build_fidelity_pins handles both
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 2
        assert pins[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert pins[0].namespace == "danbooru"
        assert pins[1].asset_token == "@kantoku"
        assert pins[1].namespace == "anima_artist"

        # Both required (E2 + resolved_exact + token_verified)
        assert pins[0].required is True
        assert pins[1].required is True

    def test_dual_assets_fidelity_both_pass(self):
        """Dual asset fidelity: both character and artist tokens in prompt → PASS."""
        char_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            raw_user_mention="大黑塔",
            profile=CharacterProfile(display_name="The Herta"),
        )
        artist_anchor = _make_artist_anchor()
        pins, trace = build_fidelity_pins([char_anchor, artist_anchor])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, the_herta_(honkai:_star_rail), @kantoku",
            negative_prompt="lowres, bad anatomy",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_dual_assets_no_cross_slot_pollution(self):
        """Character token NOT in artist slot; artist token NOT in character slot."""
        # This is a schema-level test: verify slot routing fields differ
        artist_anchor = _make_artist_anchor()
        char_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
        )
        # Artist token format != character token format
        assert artist_anchor.token_format != char_anchor.token_format
        # Artist namespace != character namespace
        assert artist_anchor.namespace != char_anchor.namespace
        # Artist asset_type != character asset_type
        assert artist_anchor.asset_type != char_anchor.asset_type


# ── C5: Profile to_dict Compatibility ────────────────────────────────────────

class TestC5_ProfileToDictCompatibility:
    """Both CharacterProfile and ArtistProfile have to_dict() for envelope serialization."""

    def test_character_profile_to_dict(self):
        """CharacterProfile.to_dict() works."""
        cp = CharacterProfile(display_name="The Herta", series_tag="honkai:_star_rail")
        d = cp.to_dict()
        assert d["display_name"] == "The Herta"
        assert d["series_tag"] == "honkai:_star_rail"
        assert "identity_attributes" in d
        assert "age_safety" in d

    def test_artist_profile_to_dict(self):
        """ArtistProfile.to_dict() works."""
        ap = ArtistProfile(display_name="kantoku", artist_token="@kantoku")
        d = ap.to_dict()
        assert d["display_name"] == "kantoku"
        assert d["artist_token"] == "@kantoku"
        assert "safety_signals" in d
        assert "source_refs" in d

    def test_envelope_to_dict_delegates_to_profile(self):
        """ResolvedAssetAnchor.to_dict() delegates to profile.to_dict()."""
        # Character
        char_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            raw_user_mention="大黑塔",
            profile=CharacterProfile(display_name="The Herta"),
        )
        cd = char_anchor.to_dict()
        assert cd["profile"]["display_name"] == "The Herta"

        # Artist
        artist_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="@kantoku",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            raw_user_mention="@kantoku",
            profile=ArtistProfile(display_name="kantoku", artist_token="@kantoku"),
        )
        ad = artist_anchor.to_dict()
        assert ad["profile"]["display_name"] == "kantoku"
        assert ad["profile"]["artist_token"] == "@kantoku"
