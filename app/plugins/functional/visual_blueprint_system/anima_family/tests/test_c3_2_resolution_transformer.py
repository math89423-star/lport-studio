"""
C3.2 — Resolution transformer tests.

Covers:
  - Full conflict resolution: default outfit suppressed, creative kept, support signal added
  - No conflict: subject block unchanged
  - No default outfit: creative applied, support signal added, risk flagged
  - Unresolved character: no resolution
  - Multi-character per-anchor resolution
  - Canonical token preservation (C3-INV-1)
  - Reports attached to plan
  - Tag roles classification

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c3_2_resolution_transformer.py -v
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
    StyleStrategy,
)
from anima_family.identity_creative_conflict import (
    resolve_identity_creative_conflict,
    IdentityCreativeConflictReport,
    TagRole,
)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_herta_anchor(**overrides) -> dict:
    data = {
        "anchor_id": "anchor_a1b2c3d4_0",
        "asset_token": "the_herta_(honkai:_star_rail)",
        "raw_user_mention": "大黑塔",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "resolved_exact",
        "evidence_level": "E2_snapshot_token_verified",
        "token_verified": True,
        "profile": {
            "display_name": "The Herta",
            "series_tag": "honkai:_star_rail",
            "identity_attributes": {
                "hair": ["grey_hair", "long_hair"],
                "eyes": ["purple_eyes"],
            },
            "default_outfit_tags": {
                "headwear": ["witch_hat"],
                "upper": ["coat"],
                "lower": ["skirt"],
                "footwear": ["boots"],
            },
            "age_safety": {
                "age_class": "unknown",
                "renderer_gate": "restrict",
            },
        },
    }
    data.update(overrides)
    return data


def _make_herta_subject(clothing_tags=None) -> SubjectBlock:
    ca = CharacterAnchor(
        name="大黑塔",
        display_name="The Herta",
        canonical_tag="the_herta_(honkai:_star_rail)",
        token_verified=True,
        resolution_status="resolved_exact",
        namespace="danbooru",
        token_format="canonical_danbooru_tag",
        anchor_id="anchor_a1b2c3d4_0",
    )
    sb = SubjectBlock(
        subject_id="subj_0",
        subject_type="character",
        role="main",
        character_anchor=ca,
    )
    if clothing_tags:
        sb.clothing_tags = list(clothing_tags)
    return sb


def _make_plan(subject_blocks=None) -> AnimaAssemblyPlan:
    return AnimaAssemblyPlan(
        schema_version="anima_assembly_plan_v0.2",
        model_family="anima",
        case_id="test_c3",
        source_ir_id="test_ir_001",
        subject_blocks=subject_blocks or [],
    )


def _make_march7th_anchor() -> dict:
    return {
        "anchor_id": "anchor_m7_001",
        "asset_token": "march_7th_(honkai:_star_rail)",
        "raw_user_mention": "三月七",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "resolved_exact",
        "evidence_level": "E2_snapshot_token_verified",
        "token_verified": True,
        "profile": {
            "display_name": "March 7th",
            "series_tag": "honkai:_star_rail",
            "identity_attributes": {
                "hair": ["pink_hair"],
                "eyes": ["blue_eyes"],
            },
            "default_outfit_tags": {
                "upper": ["jacket"],
                "lower": ["skirt"],
                "footwear": ["boots"],
            },
            "age_safety": {
                "age_class": "unknown",
                "renderer_gate": "restrict",
            },
        },
    }


def _make_march7th_subject(clothing_tags=None) -> SubjectBlock:
    ca = CharacterAnchor(
        name="三月七",
        display_name="March 7th",
        canonical_tag="march_7th_(honkai:_star_rail)",
        token_verified=True,
        resolution_status="resolved_exact",
        namespace="danbooru",
        token_format="canonical_danbooru_tag",
        anchor_id="anchor_m7_001",
    )
    sb = SubjectBlock(
        subject_id="subj_1",
        subject_type="character",
        role="main",
        character_anchor=ca,
    )
    if clothing_tags:
        sb.clothing_tags = list(clothing_tags)
    return sb


# ══════════════════════════════════════════════════════════════════════════════
# Test: Full Conflict Resolution
# ══════════════════════════════════════════════════════════════════════════════

class TestFullConflictResolution:
    def test_maid_outfit_suppresses_default(self):
        """大黑塔穿女仆装 → default outfit suppressed, creative kept."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="画一个崩坏星穹铁道的大黑塔，穿女仆装"
        )

        assert len(reports) == 1
        report = reports[0]
        assert report.conflict_status == "conflict_detected"

    def test_canonical_tag_preserved(self):
        """C3-INV-1: canonical_tag never modified."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"

    def test_report_has_correct_data(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        report = reports[0]
        assert report.anchor_id == "anchor_a1b2c3d4_0"
        assert report.character_token == "the_herta_(honkai:_star_rail)"
        assert "the_herta_(honkai:_star_rail)" in report.kept_identity_tags
        assert "maid outfit" in report.applied_creative_tags
        assert "alternate costume" in report.support_tags

    def test_suppressed_tags_in_report(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        report = reports[0]
        suppressed = report.suppressed_default_outfit_tags
        assert "witch_hat" in suppressed.get("headwear", [])
        assert "coat" in suppressed.get("upper", [])

    def test_report_attached_to_plan(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        assert hasattr(plan, 'identity_creative_reports')
        assert len(plan.identity_creative_reports) == 1

    def test_tag_roles_attached_to_plan(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        assert hasattr(plan, 'tag_roles')
        assert len(plan.tag_roles) > 0
        roles = [tr.role for tr in plan.tag_roles]
        assert "identity_anchor" in roles
        assert "suppressed_default" in roles
        assert "creative_modifier" in roles
        assert "support_signal" in roles


# ══════════════════════════════════════════════════════════════════════════════
# Test: No Conflict Resolution
# ══════════════════════════════════════════════════════════════════════════════

class TestNoConflictResolution:
    def test_no_creative_intent_no_change(self):
        sb = _make_herta_subject()  # No clothing_tags
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
        )

        assert len(reports) == 1
        assert reports[0].conflict_status == "none"
        assert reports[0].support_tags == []
        assert reports[0].suppressed_default_outfit_tags == {}

    def test_scene_only_no_conflict_report(self):
        """P0-4: 大黑塔在女仆咖啡厅 → no conflict."""
        sb = _make_herta_subject(clothing_tags=["maid cafe"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔在女仆咖啡厅"
        )

        assert reports[0].conflict_status == "none"


# ══════════════════════════════════════════════════════════════════════════════
# Test: No Default Outfit
# ══════════════════════════════════════════════════════════════════════════════

class TestNoDefaultOutfitResolution:
    def test_creative_tags_applied_support_added(self):
        """P0-6: No default outfit → creative applied, support signal added."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchor = _make_herta_anchor()
        anchor["profile"]["default_outfit_tags"] = {}

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[anchor],
            raw_user_text="大黑塔穿女仆装"
        )

        report = reports[0]
        assert report.conflict_status == "no_default_outfit"
        assert "maid outfit" in report.applied_creative_tags
        assert "alternate costume" in report.support_tags
        assert report.diagnostics.get("default_outfit_unavailable") is True

    def test_risk_flag_no_suppression_claim(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchor = _make_herta_anchor()
        anchor["profile"]["default_outfit_tags"] = {}

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[anchor],
            raw_user_text="大黑塔穿女仆装"
        )

        report = reports[0]
        assert report.suppressed_default_outfit_tags == {}


# ══════════════════════════════════════════════════════════════════════════════
# Test: Unknown/Unresolved Character
# ══════════════════════════════════════════════════════════════════════════════

class TestUnresolvedCharacterResolution:
    def test_unresolved_no_resolution_no_support(self):
        """P0-7: Unknown character → no C3 resolution, no support signal."""
        ca = CharacterAnchor(
            name="未知角色",
            token_verified=False,
            resolution_status="unresolved",
        )
        sb = SubjectBlock(
            subject_id="subj_x",
            subject_type="character",
            character_anchor=ca,
            clothing_tags=["maid outfit"],
        )
        plan = _make_plan([sb])

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[], raw_user_text="未知角色穿女仆装"
        )

        assert reports[0].conflict_status == "none"
        assert reports[0].support_tags == []

    def test_unresolved_no_crash(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        sb.character_anchor.token_verified = False
        sb.character_anchor.resolution_status = "unresolved"
        plan = _make_plan([sb])

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=[], raw_user_text="大黑塔穿女仆装"
        )

        assert len(reports) == 1
        assert reports[0].conflict_status in ("none", "no_default_outfit")


# ══════════════════════════════════════════════════════════════════════════════
# Test: Multi-Character Per-Anchor Resolution
# ══════════════════════════════════════════════════════════════════════════════

class TestMultiCharacterResolution:
    def test_two_characters_different_outfits(self):
        """P0-3: 大黑塔穿女仆装，三月七穿校服 → per-anchor resolution."""
        herta_sb = _make_herta_subject(clothing_tags=["maid outfit"])
        march_sb = _make_march7th_subject(clothing_tags=["school uniform"])
        plan = _make_plan([herta_sb, march_sb])
        anchors = [_make_herta_anchor(), _make_march7th_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装，三月七穿校服"
        )

        assert len(reports) == 2

        # Herta report
        herta_report = next(r for r in reports if r.anchor_id == "anchor_a1b2c3d4_0")
        assert herta_report.conflict_status == "conflict_detected"
        assert "maid outfit" in herta_report.applied_creative_tags

        # March 7th report
        march_report = next(r for r in reports if r.anchor_id == "anchor_m7_001")
        assert march_report.conflict_status == "conflict_detected"
        assert "school uniform" in march_report.applied_creative_tags

    def test_no_cross_binding(self):
        """C3-INV-7: Outfit suppression doesn't cross-bind between characters."""
        herta_sb = _make_herta_subject(clothing_tags=["maid outfit"])
        march_sb = _make_march7th_subject(clothing_tags=["school uniform"])
        plan = _make_plan([herta_sb, march_sb])
        anchors = [_make_herta_anchor(), _make_march7th_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装，三月七穿校服"
        )

        # Herta's suppressed tags should NOT include March 7th's jacket
        herta_report = next(r for r in reports if r.anchor_id == "anchor_a1b2c3d4_0")
        herta_suppressed = set()
        for tags in herta_report.suppressed_default_outfit_tags.values():
            herta_suppressed.update(tags)
        assert "jacket" not in herta_suppressed  # March 7th tag, not Herta's

    def test_one_conflict_one_no_conflict(self):
        """Herta with outfit, March without → mixed resolution."""
        herta_sb = _make_herta_subject(clothing_tags=["maid outfit"])
        march_sb = _make_march7th_subject()  # No clothing
        plan = _make_plan([herta_sb, march_sb])
        anchors = [_make_herta_anchor(), _make_march7th_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装，三月七"
        )

        herta_report = next(r for r in reports if r.anchor_id == "anchor_a1b2c3d4_0")
        march_report = next(r for r in reports if r.anchor_id == "anchor_m7_001")

        assert herta_report.conflict_status == "conflict_detected"
        assert march_report.conflict_status == "none"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Tag Roles Classification
# ══════════════════════════════════════════════════════════════════════════════

class TestTagRolesClassification:
    def test_identity_anchor_role(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        identity_roles = [tr for tr in tag_roles if tr.role == "identity_anchor"]
        identity_tags = [tr.tag for tr in identity_roles]
        assert "the_herta_(honkai:_star_rail)" in identity_tags
        assert "grey_hair" in identity_tags
        assert "purple_eyes" in identity_tags

    def test_suppressed_default_role(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        suppressed = [tr for tr in tag_roles if tr.role == "suppressed_default"]
        suppressed_tags = [tr.tag for tr in suppressed]
        assert "witch_hat" in suppressed_tags

    def test_creative_modifier_role(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        creative = [tr for tr in tag_roles if tr.role == "creative_modifier"]
        creative_tags = [tr.tag for tr in creative]
        assert "maid outfit" in creative_tags

    def test_support_signal_role(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        support = [tr for tr in tag_roles if tr.role == "support_signal"]
        support_tags = [tr.tag for tr in support]
        assert "alternate costume" in support_tags

    def test_no_support_signal_when_no_conflict(self):
        sb = _make_herta_subject()  # No outfit
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
        )

        support = [tr for tr in tag_roles if tr.role == "support_signal"]
        assert len(support) == 0


# ══════════════════════════════════════════════════════════════════════════════
# Test: Enriched Plan + C3 Pipeline
# ══════════════════════════════════════════════════════════════════════════════

class TestC3PipelineIntegration:
    def test_plan_plus_c3_ready_for_renderer(self):
        """Ensure plan after C3 has all fields renderer needs."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, tag_roles = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        assert hasattr(plan, 'identity_creative_reports')
        assert hasattr(plan, 'tag_roles')
        assert len(plan.subject_blocks) == 1
        # Canonical tag unchanged
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"

    def test_provenance_in_report(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        plan = _make_plan([sb])
        anchors = [_make_herta_anchor()]

        plan, reports, _ = resolve_identity_creative_conflict(
            plan, resolved_anchors=anchors,
            raw_user_text="大黑塔穿女仆装"
        )

        report = reports[0]
        assert report.provenance["identity_from"] == "NodeR"
        assert report.provenance["default_outfit_from"] == "deepghs/character_index"
        assert report.provenance["creative_from"] == "user_stated"
