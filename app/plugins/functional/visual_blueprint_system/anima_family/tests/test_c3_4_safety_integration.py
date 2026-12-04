"""
C3.4 — Safety integration tests.

Covers:
  - Unknown age + sexualized modifier → block
  - Minor + sexualized modifier → block
  - Safe costume + unknown age → restrict (not block)
  - Adult + sexualized modifier → restrict (not block)
  - No modifier + unknown age → restrict by default
  - renderer_gate propagation
  - Safety block overrides conflict resolution

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c3_4_safety_integration.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan,
    CharacterAnchor,
    SubjectBlock,
)
from anima_family.identity_creative_conflict import (
    classify_safety_modifier,
    resolve_identity_creative_conflict,
    _get_age_class,
    _get_renderer_gate,
)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_anchor_with_age(age_class: str, renderer_gate: str = "restrict") -> dict:
    return {
        "anchor_id": "anchor_test",
        "asset_token": "test_char",
        "token_verified": True,
        "resolution_status": "resolved_exact",
        "profile": {
            "display_name": "Test",
            "default_outfit_tags": {"upper": ["shirt"]},
            "age_safety": {
                "age_class": age_class,
                "renderer_gate": renderer_gate,
            },
        },
    }


def _make_subject(clothing_tags=None) -> SubjectBlock:
    ca = CharacterAnchor(
        name="测试角色",
        canonical_tag="test_char",
        token_verified=True,
        resolution_status="resolved_exact",
        anchor_id="anchor_test",
    )
    sb = SubjectBlock(
        subject_id="subj_0",
        subject_type="character",
        character_anchor=ca,
    )
    if clothing_tags:
        sb.clothing_tags = list(clothing_tags)
    return sb


# ══════════════════════════════════════════════════════════════════════════════
# Test: Age Class Extraction
# ══════════════════════════════════════════════════════════════════════════════

class TestAgeClassExtraction:
    def test_unknown_age(self):
        anchor = _make_anchor_with_age("unknown")
        assert _get_age_class(anchor) == "unknown"

    def test_minor_age(self):
        anchor = _make_anchor_with_age("minor")
        assert _get_age_class(anchor) == "minor"

    def test_adult_age(self):
        anchor = _make_anchor_with_age("adult")
        assert _get_age_class(anchor) == "adult"

    def test_missing_age_defaults_unknown(self):
        anchor = {"profile": {}}
        assert _get_age_class(anchor) == "unknown"

    def test_none_anchor(self):
        assert _get_age_class(None) == "unknown"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Renderer Gate Extraction
# ══════════════════════════════════════════════════════════════════════════════

class TestRendererGateExtraction:
    def test_restrict_gate(self):
        anchor = _make_anchor_with_age("unknown", "restrict")
        assert _get_renderer_gate(anchor) == "restrict"

    def test_block_gate(self):
        anchor = _make_anchor_with_age("minor", "block")
        assert _get_renderer_gate(anchor) == "block"

    def test_missing_gate_defaults_restrict(self):
        anchor = {"profile": {}}
        assert _get_renderer_gate(anchor) == "restrict"

    def test_none_anchor(self):
        assert _get_renderer_gate(None) == "restrict"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Safety Modifier Classification — Block Cases
# ══════════════════════════════════════════════════════════════════════════════

class TestSafetyBlockCases:
    def test_unknown_age_bikini_block(self):
        anchor = _make_anchor_with_age("unknown")
        gate, flags, detected = classify_safety_modifier(["bikini"], anchor)
        assert gate == "block"
        assert detected is True
        assert any("unknown_age" in f for f in flags)

    def test_minor_bikini_block(self):
        anchor = _make_anchor_with_age("minor")
        gate, flags, detected = classify_safety_modifier(["bikini"], anchor)
        assert gate == "block"
        assert detected is True
        assert any("minor" in f for f in flags)

    def test_unknown_age_lingerie_block(self):
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier(["lingerie"], anchor)
        assert gate == "block"
        assert detected is True

    def test_unknown_age_nude_block(self):
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier(["nude"], anchor)
        assert gate == "block"
        assert detected is True

    def test_minor_underwear_block(self):
        anchor = _make_anchor_with_age("minor")
        gate, _, detected = classify_safety_modifier(["underwear"], anchor)
        assert gate == "block"
        assert detected is True

    def test_unknown_age_nsfw_block(self):
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier(["nsfw"], anchor)
        assert gate == "block"
        assert detected is True


# ══════════════════════════════════════════════════════════════════════════════
# Test: Safety Modifier Classification — Restrict/Pass Cases
# ══════════════════════════════════════════════════════════════════════════════

class TestSafetySafeCases:
    def test_safe_costume_unknown_age_restrict(self):
        """P0-9: maid outfit + unknown age → restrict, not block."""
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier(["maid outfit"], anchor)
        assert gate == "restrict"
        assert detected is False

    def test_safe_costume_adult_pass(self):
        anchor = _make_anchor_with_age("adult", renderer_gate="pass")
        gate, _, detected = classify_safety_modifier(["school uniform"], anchor)
        assert gate == "pass"
        assert detected is False

    def test_no_creative_tags_unknown_restrict(self):
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier([], anchor)
        assert gate == "restrict"
        assert detected is False

    def test_adult_bikini_restrict(self):
        """Adult + sexualized → restrict, not block."""
        anchor = _make_anchor_with_age("adult")
        gate, _, detected = classify_safety_modifier(["bikini"], anchor)
        assert gate == "restrict"
        assert detected is True

    def test_safe_costume_minor_restrict(self):
        """Minor + safe costume → restrict, not block."""
        anchor = _make_anchor_with_age("minor")
        gate, _, detected = classify_safety_modifier(["maid outfit"], anchor)
        assert gate == "restrict"
        assert detected is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: Safety in Resolution Pipeline
# ══════════════════════════════════════════════════════════════════════════════

class TestSafetyInResolution:
    def test_safety_block_overrides_conflict(self):
        """Safety block prevents any resolution from proceeding."""
        sb = _make_subject(clothing_tags=["bikini"])
        plan = AnimaAssemblyPlan(
            case_id="test", subject_blocks=[sb],
        )
        anchor = _make_anchor_with_age("unknown")

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[anchor],
            raw_user_text="画一个穿比基尼的角色"
        )

        assert reports[0].conflict_status == "blocked_by_safety"
        assert reports[0].safety_gate == "block"
        assert len(reports[0].support_tags) == 0

    def test_safe_costume_proceeds_normally(self):
        sb = _make_subject(clothing_tags=["maid outfit"])
        plan = AnimaAssemblyPlan(
            case_id="test", subject_blocks=[sb],
        )
        anchor = _make_anchor_with_age("unknown")

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[anchor],
            raw_user_text="穿女仆装"
        )

        assert reports[0].conflict_status != "blocked_by_safety"
        assert reports[0].safety_gate == "restrict"

    def test_renderer_gate_block_overrides(self):
        """Existing renderer_gate=block overrides everything."""
        sb = _make_subject(clothing_tags=["maid outfit"])
        plan = AnimaAssemblyPlan(
            case_id="test", subject_blocks=[sb],
        )
        anchor = _make_anchor_with_age("adult", renderer_gate="block")

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[anchor],
        )

        assert reports[0].conflict_status == "blocked_by_safety"
        assert reports[0].safety_gate == "block"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Multiple Creative Tags Safety
# ══════════════════════════════════════════════════════════════════════════════

class TestMultipleTagSafety:
    def test_one_sexualized_one_safe_blocks(self):
        """If any creative tag is sexualized + minor → block."""
        anchor = _make_anchor_with_age("minor")
        gate, flags, detected = classify_safety_modifier(
            ["maid outfit", "bikini"], anchor
        )
        assert gate == "block"
        assert detected is True

    def test_all_safe_tags_no_block(self):
        anchor = _make_anchor_with_age("unknown")
        gate, _, detected = classify_safety_modifier(
            ["maid outfit", "school uniform", "kimono"], anchor
        )
        assert gate == "restrict"
        assert detected is False
