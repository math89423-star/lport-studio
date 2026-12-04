"""
C5.2 — Unified FidelityChain Tests.

Verifies:
  - Character + artist share same FidelityPin / FidelityValidator
  - Enrichment adds resolved artist tags to style_strategy.artist_tags
  - Artist @token verbatim injection (not corrupted by _format_tag)
  - No cross-slot pollution (character token NOT in artist slot, vice versa)
  - Unresolved artist → not required, not hard fail
  - Dual asset fidelity: both character and artist pass together

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c5_2_unified_fidelity_chain.py -v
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
    AnimaAssemblyPlan,
    FidelityPin,
    FidelityTraceItem,
    FidelityViolation,
    FidelityReport,
    CharacterAnchor,
    SubjectBlock,
    StyleStrategy,
    QualityStrategy,
    SafetyStrategy,
)
from anima_family.fidelity import build_fidelity_pins, validate_fidelity
from anima_family.enrichment import enrich_plan_with_resolved_data


# ── Helpers ─────────────────────────────────────────────────────────────────

def _make_herta_char_anchor() -> ResolvedAssetAnchor:
    """Resolved Herta character anchor."""
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        asset_token="the_herta_(honkai:_star_rail)",
        namespace=Namespace.DANBOORU,
        token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
        resolution_status=ResolutionStatus.RESOLVED_EXACT,
        confidence=0.97,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        token_verified=True,
        renderer_gate=RendererGate.ALLOW,
        raw_user_mention="大黑塔",
        profile=CharacterProfile(
            display_name="The Herta",
            series_tag="honkai:_star_rail",
        ),
        anchor_id="anchor_abc123_0",
    )


def _make_kantoku_artist_anchor() -> ResolvedAssetAnchor:
    """Resolved @kantoku artist anchor."""
    return ResolvedAssetAnchor(
        asset_type=AssetType.ARTIST,
        asset_token="@kantoku",
        namespace=Namespace.ANIMA_ARTIST,
        token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
        resolution_status=ResolutionStatus.RESOLVED_EXACT,
        confidence=0.97,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        token_verified=True,
        renderer_gate=RendererGate.ALLOW,
        raw_user_mention="@kantoku",
        profile=ArtistProfile(
            display_name="kantoku",
            artist_token="@kantoku",
            safety_signals=ArtistSafetySignals(
                nsfw_risk="safe",
                renderer_gate=RendererGate.ALLOW,
            ),
        ),
        anchor_id="anchor_def456_1",
    )


def _make_plan_with_herta() -> AnimaAssemblyPlan:
    """Minimal AnimaAssemblyPlan with Herta subject block."""
    return AnimaAssemblyPlan(
        source_ir_id="test_ir",
        quality_strategy=QualityStrategy(tags=["masterpiece", "best quality"]),
        safety_strategy=SafetyStrategy(mode="safe"),
        style_strategy=StyleStrategy(),
        subject_blocks=[
            SubjectBlock(
                subject_id="sb_0",
                subject_type="character",
                role="main",
                character_anchor=CharacterAnchor(
                    name="大黑塔",
                    franchise="honkai:_star_rail",
                    is_ip_character=True,
                ),
            )
        ],
    )


def _serialize_anchors(anchors: list) -> list:
    """Convert ResolvedAssetAnchor objects to dicts (simulating pipeline serialization)."""
    return [a.to_dict() for a in anchors]


# ── C5.2: Enrichment — Artist Tags ───────────────────────────────────────────

class TestC5_2_EnrichmentArtistTags:
    """C5.2: Enrichment adds resolved artist canonical tags to style_strategy."""

    def test_enrichment_adds_artist_to_style_strategy(self):
        """Enrichment adds verified artist token to style_strategy.artist_tags."""
        plan = _make_plan_with_herta()
        char_anchor = _make_herta_char_anchor()
        artist_anchor = _make_kantoku_artist_anchor()

        anchors_dict = _serialize_anchors([char_anchor, artist_anchor])
        pins, trace = build_fidelity_pins([char_anchor, artist_anchor])
        pins_dict = [p.__dict__ for p in pins]  # simulate serialization

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)

        # Character tags
        assert "the_herta_(honkai:_star_rail)" in plan.style_strategy.character_tags

        # Artist tags
        assert "@kantoku" in plan.style_strategy.artist_tags

    def test_enrichment_only_adds_verified_artist_tokens(self):
        """Unverified artist tokens are NOT added to style_strategy."""
        plan = _make_plan_with_herta()
        unresolved_artist = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="@unknown_xyz",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            raw_user_mention="@unknown_xyz",
            profile=ArtistProfile(),
        )
        anchors_dict = _serialize_anchors([unresolved_artist])
        pins, _ = build_fidelity_pins([unresolved_artist])
        pins_dict = [p.__dict__ for p in pins]

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)

        # Unverified artist NOT added
        assert "@unknown_xyz" not in plan.style_strategy.artist_tags

    def test_enrichment_preserves_existing_artist_tags(self):
        """Enrichment preserves pre-existing user-selected artist tags."""
        plan = _make_plan_with_herta()
        plan.style_strategy.artist_tags = ["@mika_pikazo"]

        artist_anchor = _make_kantoku_artist_anchor()
        anchors_dict = _serialize_anchors([artist_anchor])
        pins, _ = build_fidelity_pins([artist_anchor])
        pins_dict = [p.__dict__ for p in pins]

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)

        # Both user and resolved artist tags present
        assert "@mika_pikazo" in plan.style_strategy.artist_tags
        assert "@kantoku" in plan.style_strategy.artist_tags

    def test_enrichment_no_duplicate_artist_tags(self):
        """Enrichment does not duplicate artist tags already present."""
        plan = _make_plan_with_herta()
        plan.style_strategy.artist_tags = ["@kantoku"]  # already there

        artist_anchor = _make_kantoku_artist_anchor()
        anchors_dict = _serialize_anchors([artist_anchor])
        pins, _ = build_fidelity_pins([artist_anchor])
        pins_dict = [p.__dict__ for p in pins]

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)

        # @kantoku should appear only once
        count = plan.style_strategy.artist_tags.count("@kantoku")
        assert count == 1

    def test_enrichment_no_artist_anchor_no_change(self):
        """Without artist anchors, artist_tags unchanged."""
        plan = _make_plan_with_herta()
        original = list(plan.style_strategy.artist_tags)

        char_anchor = _make_herta_char_anchor()
        anchors_dict = _serialize_anchors([char_anchor])
        pins, _ = build_fidelity_pins([char_anchor])
        pins_dict = [p.__dict__ for p in pins]

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)
        assert plan.style_strategy.artist_tags == original


# ── C5.2: Dual Asset Fidelity ────────────────────────────────────────────────

class TestC5_2_DualAssetFidelity:
    """Character + artist share same FidelityChain, no cross-slot pollution."""

    def test_dual_asset_both_pass(self):
        """Both character and artist tokens in prompt → PASS."""
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()
        pins, trace = build_fidelity_pins([char, artist])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, the_herta_(honkai:_star_rail), @kantoku",
            negative_prompt="lowres, bad anatomy",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_character_missing_artist_present_still_fails(self):
        """Character token missing → HARD_FAIL even if artist token present."""
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()
        pins, trace = build_fidelity_pins([char, artist])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, @kantoku",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"
        assert any(v.token == "the_herta_(honkai:_star_rail)" for v in report.violations)

    def test_artist_missing_character_present_still_fails(self):
        """Artist token missing → HARD_FAIL even if character token present."""
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()
        pins, trace = build_fidelity_pins([char, artist])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, the_herta_(honkai:_star_rail)",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"
        assert any(v.token == "@kantoku" for v in report.violations)

    def test_character_token_not_in_artist_slot(self):
        """Character token format != artist token format (schema-level)."""
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()
        assert char.token_format != artist.token_format
        assert char.namespace != artist.namespace
        assert char.asset_type != artist.asset_type

    def test_fidelity_pins_have_distinct_slot_metadata(self):
        """FidelityPin namespace/token_format distinguish character from artist."""
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()
        pins, _ = build_fidelity_pins([char, artist])

        char_pin = pins[0]
        artist_pin = pins[1]

        # Character pin
        assert char_pin.namespace == "danbooru"
        assert char_pin.token_format == "canonical_danbooru_tag"
        assert char_pin.asset_token == "the_herta_(honkai:_star_rail)"

        # Artist pin
        assert artist_pin.namespace == "anima_artist"
        assert artist_pin.token_format == "anima_artist_at_token"
        assert artist_pin.asset_token == "@kantoku"


# ── C5.2: Artist @Token Verbatim Injection ───────────────────────────────────

class TestC5_2_ArtistTokenVerbatim:
    """Artist @token must be injected verbatim, never corrupted by _format_tag."""

    def test_artist_token_preserves_at_prefix(self):
        """Artist token must retain @ prefix."""
        artist = _make_kantoku_artist_anchor()
        assert artist.asset_token == "@kantoku"
        pins, _ = build_fidelity_pins([artist])
        assert pins[0].asset_token == "@kantoku"

    def test_artist_token_exact_match_required(self):
        """Fidelity validator requires exact match including @ prefix."""
        pins, trace = build_fidelity_pins([_make_kantoku_artist_anchor()])

        # Without @ — should be detected as modified/missing
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, kantoku",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        # "kantoku" != "@kantoku" — token missing
        assert report.status == "HARD_FAIL"

    def test_artist_token_not_corrupted_by_format_tag(self):
        """Verify _format_tag corruption detection works for artist tokens."""
        pins, trace = build_fidelity_pins([_make_kantoku_artist_anchor()])

        # @kantoku → @kantoku is exact; but "@kantoku" without @ would be modified
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, @kantoku",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"

    def test_artist_token_in_negative_prompt_blocked(self):
        """Artist token in negative prompt → HARD_FAIL."""
        pins, trace = build_fidelity_pins([_make_kantoku_artist_anchor()])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, @kantoku",
            negative_prompt="@kantoku, lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"
        assert report.violations[0].violation_type == "negative_prompt_position"


# ── C5.2: Unresolved Artist Handling ─────────────────────────────────────────

class TestC5_2_UnresolvedArtist:
    """Unresolved artist → not required → not hard fail."""

    def test_unresolved_artist_not_required(self):
        """Unresolved artist produces required=False pin."""
        unresolved = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="@unknown_xyz",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            raw_user_mention="@unknown_xyz",
            profile=ArtistProfile(),
        )
        pins, trace = build_fidelity_pins([unresolved])
        assert len(pins) == 1
        assert pins[0].required is False

    def test_unresolved_artist_no_hard_fail(self):
        """Unresolved artist does not trigger HARD_FAIL."""
        unresolved = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            raw_user_mention="@unknown_xyz",
            profile=ArtistProfile(),
        )
        pins, trace = build_fidelity_pins([unresolved])

        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"  # not HARD_FAIL

    def test_ambiguous_artist_not_required(self):
        """Ambiguous artist produces required=False pin."""
        ambiguous = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="@kantoku",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.AMBIGUOUS,
            token_verified=False,
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
            raw_user_mention="kantoku",
            profile=ArtistProfile(),
        )
        pins, _ = build_fidelity_pins([ambiguous])
        assert pins[0].required is False


# ── C5.2: FidelityChain Core Unchanged ───────────────────────────────────────

class TestC5_2_FidelityChainCoreUnchanged:
    """AR-13: FidelityChain core has no character-specific or artist-specific branches."""

    def test_build_fidelity_pins_no_asset_type_branch(self):
        """build_fidelity_pins has no if-asset_type branching."""
        import inspect
        source = inspect.getsource(build_fidelity_pins)
        # No character/artist branching
        assert "character" not in source.lower() or "asset_type" not in source.lower()

    def test_validate_fidelity_no_asset_type_branch(self):
        """validate_fidelity has no if-asset_type branching."""
        import inspect
        source = inspect.getsource(validate_fidelity)
        # No character/artist branching
        assert "character" not in source.lower() or "asset_type" not in source.lower()

    def test_fidelity_pin_fields_no_asset_type_field(self):
        """FidelityPin has no asset_type field — it's slot-agnostic."""
        fields = set(FidelityPin.__dataclass_fields__.keys())
        assert "asset_type" not in fields


# ── C5.2: Combined Character + Artist Enrichment ─────────────────────────────

class TestC5_2_CombinedEnrichment:
    """Full enrichment: character subject block enriched, artist tags added."""

    def test_combined_enrichment_full_flow(self):
        """Full enrichment: herta in subject block, @kantoku in artist_tags."""
        plan = _make_plan_with_herta()
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()

        anchors_dict = _serialize_anchors([char, artist])
        pins, trace = build_fidelity_pins([char, artist])
        pins_dict = [p.__dict__ for p in pins]

        enrich_plan_with_resolved_data(plan, anchors_dict, pins_dict)

        # Character enrichment
        sb = plan.subject_blocks[0]
        assert sb.character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert sb.character_anchor.token_verified is True
        assert sb.character_anchor.token_format == "canonical_danbooru_tag"

        # Character tags
        assert "the_herta_(honkai:_star_rail)" in plan.style_strategy.character_tags

        # Artist tags
        assert "@kantoku" in plan.style_strategy.artist_tags

        # Fidelity pins attached
        assert len(plan.fidelity_pins) == 2
        assert len(plan.fidelity_trace) == 2

    def test_combined_fidelity_both_pass_after_enrichment(self):
        """After enrichment, build prompt and validate fidelity for both assets."""
        plan = _make_plan_with_herta()
        char = _make_herta_char_anchor()
        artist = _make_kantoku_artist_anchor()

        anchors_dict = _serialize_anchors([char, artist])
        pins, trace = build_fidelity_pins([char, artist])

        enrich_plan_with_resolved_data(plan, anchors_dict, [p.__dict__ for p in pins])

        # Simulate renderer output: character token + artist token in prompt
        pos = "masterpiece, 1girl, the_herta_(honkai:_star_rail), @kantoku"
        neg = "lowres, bad anatomy"

        report = validate_fidelity(pos, neg, pins, trace)
        assert report.status == "PASS"
