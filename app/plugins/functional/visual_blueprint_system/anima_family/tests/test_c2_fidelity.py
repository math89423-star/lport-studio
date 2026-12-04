"""
C2 — Token Slot Fidelity / 保真链 tests.

23 tests across 3 classes covering all 15 P0 cases:
  - TestFidelityPinBuilder: pin creation rules
  - TestRendererTokenInjection: verbatim injection into positive_prompt
  - TestFidelityValidator: post-render hard-fail detection

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c2_fidelity.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    EvidenceLevel,
    ResolutionStatus,
    AssetType,
    Namespace,
    TokenFormat,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    CharacterProfile,
    FallbackMode,
    RendererGate,
)
from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan,
    CharacterAnchor,
    SubjectBlock,
    StyleStrategy,
    QualityStrategy,
    SafetyStrategy,
    FidelityPin,
    FidelityTraceItem,
    FidelityViolation,
    FidelityReport,
)
from anima_family.fidelity import (
    build_fidelity_pins,
    validate_fidelity,
)
from anima_family.nodes.anima_renderer_linter import (
    render_package,
    _is_canonical_danbooru_tag,
    _format_tag,
)
from anima_family.config import get_renderer_config


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_anchor(
    token: str,
    mention: str,
    display_name: str = "",
    series_tag: str = "",
    status: ResolutionStatus = ResolutionStatus.RESOLVED_EXACT,
    evidence: EvidenceLevel = EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    verified: bool = True,
    risk_flags: list = None,
) -> ResolvedAssetAnchor:
    """Build a ResolvedAssetAnchor for testing."""
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        asset_token=token,
        namespace=Namespace.DANBOORU,
        token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
        resolution_status=status,
        confidence=0.95 if verified else 0.0,
        evidence_level=evidence,
        token_verified=verified,
        renderer_gate=RendererGate.ALLOW,
        fallback_mode=FallbackMode.NONE if verified else FallbackMode.NO_CHARACTER_TOKEN,
        raw_user_mention=mention,
        profile=CharacterProfile(
            series_tag=series_tag,
            display_name=display_name or mention,
        ),
        risk_flags=risk_flags or [],
    )


def _make_plan(
    anchors: list = None,
    pins: list = None,
    series_tags: list = None,
) -> AnimaAssemblyPlan:
    """Build an AnimaAssemblyPlan from enriched character anchors."""
    plan = AnimaAssemblyPlan(
        quality_strategy=QualityStrategy(tags=["masterpiece", "best quality"]),
        safety_strategy=SafetyStrategy(mode="safe"),
        style_strategy=StyleStrategy(series_tags=series_tags or []),
    )
    if anchors:
        for i, ca in enumerate(anchors):
            plan.subject_blocks.append(SubjectBlock(
                subject_id=f"subj_{i + 1}",
                subject_type="character",
                role="main",
                character_anchor=ca,
                count_tags=["1girl"],
                clothing_tags=["maid outfit"] if i == 0 else [],
            ))
    if pins:
        plan.fidelity_pins = pins
    return plan


# ══════════════════════════════════════════════════════════════════════════════
# Test: FidelityPinBuilder
# ══════════════════════════════════════════════════════════════════════════════

class TestFidelityPinBuilder:
    """P0-1 through P0-6, P0-13 through P0-15: pin creation rules."""

    def test_resolved_exact_creates_required_pin(self):
        """P0-1: resolved_exact + E2 → required=True."""
        anchors = [_make_anchor("the_herta_(honkai:_star_rail)", "大黑塔")]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        p = pins[0]
        assert p.asset_token == "the_herta_(honkai:_star_rail)"
        assert p.required is True
        assert p.token_verified is True
        assert p.typo_corrected is False
        assert p.raw_user_mention == "大黑塔"

    def test_resolved_fuzzy_creates_required_pin_with_typo(self):
        """P0-4: resolved_fuzzy + E2 → required=True, typo_corrected=True."""
        anchors = [_make_anchor(
            "the_herta_(honkai:_star_rail)", "达黑塔",
            status=ResolutionStatus.RESOLVED_FUZZY,
            risk_flags=["typo_corrected"],
        )]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        p = pins[0]
        assert p.required is True
        assert p.typo_corrected is True
        assert p.resolution_status == "resolved_fuzzy"

    def test_unresolved_never_required(self):
        """P0-5: unresolved → required=False, no hard fail."""
        anchors = [_make_anchor(
            "", "unknown_xyz",
            status=ResolutionStatus.UNRESOLVED,
            evidence=EvidenceLevel.E0_NO_EVIDENCE,
            verified=False,
        )]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        p = pins[0]
        assert p.required is False
        assert p.token_verified is False
        assert p.asset_token == ""

    def test_ambiguous_never_required(self):
        """P0-6: ambiguous → required=False, no hard fail."""
        anchors = [_make_anchor(
            "herta_(honkai:_star_rail)", "herta",
            status=ResolutionStatus.AMBIGUOUS,
            evidence=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            verified=True,
        )]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        p = pins[0]
        assert p.required is False  # ambiguous, not resolved
        assert p.token_verified is True  # but evidence exists

    def test_e0_e1_never_required(self):
        """E0/E1 → required=False regardless of token."""
        for ev in [EvidenceLevel.E0_NO_EVIDENCE, EvidenceLevel.E1_NAME_ONLY]:
            anchors = [_make_anchor(
                "the_herta_(honkai:_star_rail)", "大黑塔",
                evidence=ev, verified=False,
            )]
            pins, trace = build_fidelity_pins(anchors)
            assert pins[0].required is False, f"E0/E1 should not be required, got {ev}"

    def test_empty_provider_all_unresolved(self):
        """P0-13: EmptyProvider → all unresolved, no required pins."""
        anchors = [_make_anchor(
            "", "大黑塔",
            status=ResolutionStatus.UNRESOLVED,
            evidence=EvidenceLevel.E0_NO_EVIDENCE,
            verified=False,
        )]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        assert pins[0].required is False

    def test_multi_character_both_pins(self):
        """P0-14: Two resolved characters → both get required pins."""
        anchors = [
            _make_anchor("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor("march_7th_(honkai:_star_rail)", "三月七"),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 2
        assert all(p.required for p in pins)
        assert pins[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert pins[1].asset_token == "march_7th_(honkai:_star_rail)"

    def test_partial_resolution_mixed_pins(self):
        """P0-15: One resolved, one unresolved → mixed required flags."""
        anchors = [
            _make_anchor("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor("", "unknown_xyz",
                         status=ResolutionStatus.UNRESOLVED,
                         evidence=EvidenceLevel.E0_NO_EVIDENCE,
                         verified=False),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 2
        assert pins[0].required is True   # resolved
        assert pins[1].required is False  # unresolved


# ══════════════════════════════════════════════════════════════════════════════
# Test: Renderer Token Injection
# ══════════════════════════════════════════════════════════════════════════════

class TestRendererTokenInjection:
    """P0-1 through P0-6, P0-11, P0-12, P0-14: verbatim token injection."""

    def test_canonical_tag_injected_verbatim(self):
        """P0-1: canonical_tag + token_verified → verbatim in positive_prompt."""
        ca = CharacterAnchor(
            name="大黑塔",
            display_name="The Herta",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
            resolution_status="resolved_exact",
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="the_herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "the_herta_(honkai:_star_rail)" in pkg.positive_prompt
        # Must NOT be corrupted by _format_tag
        assert "the herta (honkai: star rail)" not in pkg.positive_prompt
        # Must have the right structure
        pos_lower = pkg.positive_prompt.lower()
        assert "masterpiece" in pos_lower

    def test_correct_token_not_the_herta(self):
        """P0-2: 黑塔 → herta_(honkai:_star_rail), NOT the_herta."""
        ca = CharacterAnchor(
            name="黑塔",
            display_name="Herta",
            canonical_tag="herta_(honkai:_star_rail)",
            token_verified=True,
            resolution_status="resolved_exact",
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "herta_(honkai:_star_rail)" in pkg.positive_prompt
        assert "the_herta_(honkai:_star_rail)" not in pkg.positive_prompt

    def test_token_and_series_both_injected(self):
        """P0-3: Character token + series tag both in positive_prompt."""
        ca = CharacterAnchor(
            name="大黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
            resolution_status="resolved_exact",
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="the_herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
            series_tags=["honkai:_star_rail"],
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "the_herta_(honkai:_star_rail)" in pkg.positive_prompt
        # Series tag should also be present (verbatim since it's canonical)
        assert "honkai:_star_rail" in pkg.positive_prompt

    def test_no_canonical_tag_fallback_to_name(self):
        """P0-5/P0-6: No canonical_tag → use name, no hard fail."""
        ca = CharacterAnchor(
            name="Unknown Character",
            token_verified=False,
            resolution_status="unresolved",
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(asset_token="", required=False, token_verified=False)],
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "Unknown Character" in pkg.positive_prompt

    def test_artist_tag_preserved(self):
        """P0-11: @artist tag preserved (bypasses _format_tag corruption)."""
        plan = AnimaAssemblyPlan(
            quality_strategy=QualityStrategy(tags=["masterpiece"]),
            safety_strategy=SafetyStrategy(mode="safe"),
            style_strategy=StyleStrategy(artist_tags=["@kantoku"]),
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "@kantoku" in pkg.positive_prompt

    def test_no_sdxl_pollution(self):
        """P0-12: No SDXL fields (text_g/text_l/BREAK) introduced by C2."""
        ca = CharacterAnchor(
            name="大黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="the_herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
        )
        pkg = render_package(plan, config=get_renderer_config())
        for forbidden in ["text_g", "text_l", "BREAK", "break_chunks", "clip_g", "clip_l"]:
            assert forbidden not in pkg.positive_prompt, f"SDXL field '{forbidden}' leaked into positive_prompt"
            assert forbidden not in pkg.negative_prompt, f"SDXL field '{forbidden}' leaked into negative_prompt"

    def test_multi_character_both_tokens(self):
        """P0-14: Two characters, both canonical tokens in positive_prompt."""
        ca1 = CharacterAnchor(
            name="大黑塔", display_name="The Herta",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
        )
        ca2 = CharacterAnchor(
            name="三月七", display_name="March 7th",
            canonical_tag="march_7th_(honkai:_star_rail)",
            token_verified=True,
        )
        plan = _make_plan(
            anchors=[ca1, ca2],
            pins=[
                FidelityPin(asset_token="the_herta_(honkai:_star_rail)", required=True, token_verified=True),
                FidelityPin(asset_token="march_7th_(honkai:_star_rail)", required=True, token_verified=True),
            ],
        )
        pkg = render_package(plan, config=get_renderer_config())
        assert "the_herta_(honkai:_star_rail)" in pkg.positive_prompt
        assert "march_7th_(honkai:_star_rail)" in pkg.positive_prompt

    def test_is_canonical_danbooru_tag_detection(self):
        """Helper: _is_canonical_danbooru_tag correctly identifies tags."""
        # Canonical character tags
        assert _is_canonical_danbooru_tag("the_herta_(honkai:_star_rail)") is True
        assert _is_canonical_danbooru_tag("herta_(honkai:_star_rail)") is True
        # Canonical series tags
        assert _is_canonical_danbooru_tag("honkai:_star_rail") is True
        # Non-canonical
        assert _is_canonical_danbooru_tag("masterpiece") is False
        assert _is_canonical_danbooru_tag("1girl") is False
        assert _is_canonical_danbooru_tag("") is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: FidelityValidator
# ══════════════════════════════════════════════════════════════════════════════

class TestFidelityValidator:
    """P0-7 through P0-10: post-render hard-fail detection."""

    def test_exact_token_pass(self):
        """Verbatim token in positive_prompt → PASS."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True,
        )]
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), best quality",
            "", pins, [],
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_missing_token_hard_fail(self):
        """P0-8: Token missing from prompt → HARD_FAIL."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True,
        )]
        report = validate_fidelity(
            "masterpiece, best quality",
            "", pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "missing" for v in report.violations)

    def test_modified_token_hard_fail(self):
        """P0-7: Token corrupted by _format_tag → HARD_FAIL."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True,
        )]
        report = validate_fidelity(
            "masterpiece, the herta (honkai: star rail), best quality",
            "", pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "modified" for v in report.violations)

    def test_token_in_negative_hard_fail(self):
        """P0-9: Token in negative_prompt → HARD_FAIL."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True,
        )]
        report = validate_fidelity(
            "masterpiece, best quality",
            "the_herta_(honkai:_star_rail), worst quality",
            pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "negative_prompt_position" for v in report.violations)

    def test_non_required_pin_skipped(self):
        """Unresolved/ambiguous/E0 pins never cause hard fail."""
        pins = [FidelityPin(asset_token="", required=False, token_verified=False)]
        report = validate_fidelity(
            "masterpiece, best quality",
            "",
            pins, [],
        )
        assert report.status == "PASS"

    def test_fuzzy_pin_pass(self):
        """P0-4: resolved_fuzzy token present in prompt → PASS."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True, typo_corrected=True,
        )]
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), best quality",
            "", pins, [],
        )
        assert report.status == "PASS"

    def test_case_sensitivity_preserved(self):
        """Token case must be preserved exactly — lowercase alone is modified."""
        pins = [FidelityPin(
            asset_token="The_Herta_(Honkai:_Star_Rail)",
            required=True, token_verified=True,
        )]
        # Lowercased version (case only changed, underscores preserved)
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), best quality",
            "", pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "modified" for v in report.violations)

    def test_fidelity_report_output_structure(self):
        """FidelityReport has all required output fields."""
        pins = [FidelityPin(
            asset_token="the_herta_(honkai:_star_rail)",
            required=True, token_verified=True,
        )]
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail)",
            "", pins, [],
        )
        d = report.to_dict()
        assert "status" in d
        assert "pins" in d
        assert "violations" in d
        assert "trace" in d
        assert d["status"] == "PASS"


# ══════════════════════════════════════════════════════════════════════════════
# P0-10: Slot Mismatch — multi-character token order
# ══════════════════════════════════════════════════════════════════════════════

class TestSlotOrder:
    """P0-10: Character tokens appear in the correct slot position."""

    def test_character_before_series(self):
        """Character token appears before series tag in prompt order."""
        ca = CharacterAnchor(
            name="大黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="the_herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
            series_tags=["honkai:_star_rail"],
        )
        pkg = render_package(plan, config=get_renderer_config())
        pos = pkg.positive_prompt
        char_idx = pos.find("the_herta_(honkai:_star_rail)")
        series_idx = pos.find("honkai:_star_rail")
        assert char_idx >= 0, "Character token missing"
        assert series_idx >= 0, "Series tag missing"
        assert char_idx < series_idx, (
            f"Character token (idx={char_idx}) must appear before series tag (idx={series_idx})"
        )

    def test_character_before_clothing(self):
        """Character token appears before general clothing tags."""
        ca = CharacterAnchor(
            name="大黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
        )
        plan = _make_plan(
            anchors=[ca],
            pins=[FidelityPin(
                asset_token="the_herta_(honkai:_star_rail)",
                required=True, token_verified=True,
            )],
        )
        # Add explicit clothing tag
        plan.subject_blocks[0].clothing_tags = ["maid outfit"]
        pkg = render_package(plan, config=get_renderer_config())
        pos = pkg.positive_prompt
        char_idx = pos.find("the_herta_(honkai:_star_rail)")
        clothing_idx = pos.find("maid outfit")
        assert char_idx >= 0
        assert clothing_idx >= 0
        assert char_idx < clothing_idx, (
            f"Character token (idx={char_idx}) must appear before clothing (idx={clothing_idx})"
        )
