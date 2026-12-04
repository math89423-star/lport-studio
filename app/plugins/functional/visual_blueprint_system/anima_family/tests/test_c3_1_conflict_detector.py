"""
C3.1 — Conflict detector tests.

Covers:
  - Conflict detection with full default outfit data
  - No conflict when no creative intent
  - No conflict when no default outfit data
  - Unresolved character bypass
  - Full-body outfit conflicts with all regions
  - Headwear-only partial conflict
  - Multi-region conflict
  - Scene-only no conflict

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c3_1_conflict_detector.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.schemas.anima_schemas import (
    CharacterAnchor,
    SubjectBlock,
)
from anima_family.identity_creative_conflict import (
    detect_identity_creative_conflict,
    ConflictDetectionResult,
)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_herta_anchor(**overrides) -> dict:
    """Create a resolved anchor dict for 大黑塔."""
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
                "accessories": [],
            },
            "age_safety": {
                "age_class": "unknown",
                "renderer_gate": "restrict",
            },
        },
    }
    data.update(overrides)
    return data


def _make_herta_subject(**overrides) -> SubjectBlock:
    """Create a SubjectBlock for 大黑塔."""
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
    # Apply overrides
    for k, v in overrides.items():
        if hasattr(sb, k):
            setattr(sb, k, v)
    return sb


def _make_unresolved_subject(**overrides) -> SubjectBlock:
    """Create a SubjectBlock for an unresolved character."""
    ca = CharacterAnchor(
        name="未知角色",
        token_verified=False,
        resolution_status="unresolved",
    )
    sb = SubjectBlock(
        subject_id="subj_x",
        subject_type="character",
        role="main",
        character_anchor=ca,
    )
    for k, v in overrides.items():
        if hasattr(sb, k):
            setattr(sb, k, v)
    return sb


# ══════════════════════════════════════════════════════════════════════════════
# Test: Conflict Detection — Herta + Maid Outfit (full conflict)
# ══════════════════════════════════════════════════════════════════════════════

class TestHertaMaidOutfitFullConflict:
    """P0-1 scenario: 大黑塔穿女仆装 → full body outfit conflict."""

    def test_full_conflict_detected(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "conflict_detected"
        # Full body outfit conflicts with headwear, upper, lower, footwear
        assert "headwear" in result.conflict_regions
        assert "upper" in result.conflict_regions
        assert "lower" in result.conflict_regions
        assert "footwear" in result.conflict_regions

    def test_default_outfit_suppressed(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert "witch_hat" in result.suppressed_tags.get("headwear", [])
        assert "coat" in result.suppressed_tags.get("upper", [])
        assert "skirt" in result.suppressed_tags.get("lower", [])
        assert "boots" in result.suppressed_tags.get("footwear", [])

    def test_creative_tags_preserved(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert "maid outfit" in result.creative_tags


# ══════════════════════════════════════════════════════════════════════════════
# Test: No Conflict Cases
# ══════════════════════════════════════════════════════════════════════════════

class TestNoConflict:
    def test_no_creative_intent_no_conflict(self):
        """Without creative outfit intent, no conflict detected."""
        sb = _make_herta_subject()  # No clothing_tags
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "none"
        assert result.suppressed_tags == {}

    def test_scene_only_no_conflict(self):
        """P0-4: 大黑塔在女仆咖啡厅 → scene only, no costume conflict."""
        sb = _make_herta_subject(clothing_tags=["maid cafe"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor,
                                                    raw_user_text="大黑塔在女仆咖啡厅")

        assert result.conflict_status == "none"

    def test_empty_default_outfit_no_conflict(self):
        """No default outfit data → no conflict (no_default_outfit)."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()
        anchor["profile"]["default_outfit_tags"] = {}

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "no_default_outfit"
        assert result.suppressed_tags == {}

    def test_non_clothing_tags_no_conflict(self):
        """Tags that aren't clothing don't trigger conflict."""
        sb = _make_herta_subject(clothing_tags=["purple_eyes", "smile"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "none"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Unresolved Character — No Resolution
# ══════════════════════════════════════════════════════════════════════════════

class TestUnresolvedCharacter:
    def test_unresolved_no_conflict(self):
        """P0-7: Unknown character wearing maid outfit → no C3 resolution."""
        sb = _make_unresolved_subject(clothing_tags=["maid outfit"])
        anchor = {
            "anchor_id": "",
            "asset_token": "",
            "token_verified": False,
            "resolution_status": "unresolved",
            "profile": {},
        }

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor,
                                                    raw_user_text="画一个穿女仆装的未知角色")

        assert result.conflict_status == "none"

    def test_unresolved_creative_tags_still_extracted(self):
        """Creative tags are extracted even for unresolved characters."""
        sb = _make_unresolved_subject(clothing_tags=["maid outfit"])

        result = detect_identity_creative_conflict(sb)

        assert "maid outfit" in result.creative_tags


# ══════════════════════════════════════════════════════════════════════════════
# Test: Partial Region Conflict
# ══════════════════════════════════════════════════════════════════════════════

class TestPartialRegionConflict:
    def test_headwear_only_conflict(self):
        """P0-5: 大黑塔戴女仆头饰 → headwear conflict only."""
        sb = _make_herta_subject(clothing_tags=["maid headdress"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "conflict_detected"
        assert "headwear" in result.conflict_regions
        # Only headwear should be in conflict
        assert "upper" not in result.conflict_regions
        assert "lower" not in result.conflict_regions
        # Only witch_hat suppressed
        assert "witch_hat" in result.suppressed_tags.get("headwear", [])

    def test_footwear_only_conflict(self):
        """User requests different shoes → only footwear conflict."""
        sb = _make_herta_subject(clothing_tags=["high heels"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "conflict_detected"
        assert "footwear" in result.conflict_regions
        assert "boots" in result.suppressed_tags.get("footwear", [])
        # Other regions untouched
        assert "headwear" not in result.conflict_regions

    def test_two_region_conflict(self):
        """Dress + headdress → upper/lower via full_body but specifically headwear."""
        sb = _make_herta_subject(clothing_tags=["dress", "maid headdress"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "conflict_detected"
        # dress maps to full_body_outfit → conflicts with everything
        assert "headwear" in result.conflict_regions
        assert "upper" in result.conflict_regions


# ══════════════════════════════════════════════════════════════════════════════
# Test: No Default Outfit Available
# ══════════════════════════════════════════════════════════════════════════════

class TestNoDefaultOutfit:
    def test_no_default_outfit_status(self):
        """P0-6: appearance_missing + creative outfit → no_default_outfit."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()
        anchor["profile"]["default_outfit_tags"] = None  # Explicitly None

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "no_default_outfit"
        assert result.diagnostics.get("default_outfit_unavailable") is True
        assert "maid outfit" in result.creative_tags

    def test_missing_profile_no_default(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()
        del anchor["profile"]["default_outfit_tags"]

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "no_default_outfit"

    def test_no_resolved_anchor_no_default(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])

        result = detect_identity_creative_conflict(sb, resolved_anchor=None)

        assert result.conflict_status == "no_default_outfit"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Creative Context Extraction
# ══════════════════════════════════════════════════════════════════════════════

class TestCreativeContextDetection:
    def test_from_creative_context_dict(self):
        sb = _make_herta_subject()
        cc = {"clothing_concepts": [{"text_en_hint": "maid outfit", "text_cn": "女仆装"}]}
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor,
                                                    creative_context=cc)

        assert result.conflict_status == "conflict_detected"
        assert any("maid outfit" in t for t in result.creative_tags)

    def test_raw_user_text_穿(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(
            sb, resolved_anchor=anchor,
            raw_user_text="画一个崩坏星穹铁道的大黑塔，穿女仆装"
        )

        assert result.conflict_status == "conflict_detected"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Edge Cases
# ══════════════════════════════════════════════════════════════════════════════

class TestEdgeCases:
    def test_empty_subject_no_crash(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            character_anchor=CharacterAnchor(),
        )
        result = detect_identity_creative_conflict(sb)
        assert result.conflict_status == "none"

    def test_unknown_creative_tag_region(self):
        """Sexualized modifier without known region → conservatively treated as full_body_outfit."""
        sb = _make_herta_subject(clothing_tags=["lingerie"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        # "lingerie" is sexualized → triggers intent, but no known region → full_body_outfit
        assert result.conflict_status == "conflict_detected"
        assert "full_body_outfit" in result.creative_regions

    def test_anchor_id_preserved_in_result(self):
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.anchor_id == "anchor_a1b2c3d4_0"

    def test_token_verified_false_no_resolution(self):
        """Even with creative outfit, token_verified=False → no conflict."""
        ca = CharacterAnchor(
            name="大黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=False,
            resolution_status="unresolved",
            anchor_id="anchor_xxx",
        )
        sb = SubjectBlock(
            subject_id="subj_0",
            subject_type="character",
            character_anchor=ca,
            clothing_tags=["maid outfit"],
        )
        anchor = _make_herta_anchor(token_verified=False)

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "none"
        assert result.diagnostics.get("character_not_resolved") is True

    def test_resolved_fuzzy_still_detects_conflict(self):
        """resolved_fuzzy with token_verified → still eligible for conflict detection."""
        ca = CharacterAnchor(
            name="达黑塔",
            canonical_tag="the_herta_(honkai:_star_rail)",
            token_verified=True,
            resolution_status="resolved_fuzzy",
            anchor_id="anchor_xxx",
        )
        sb = SubjectBlock(
            subject_id="subj_0",
            subject_type="character",
            character_anchor=ca,
            clothing_tags=["maid outfit"],
        )
        anchor = _make_herta_anchor(resolution_status="resolved_fuzzy")

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.conflict_status == "conflict_detected"

    def test_default_outfit_tags_region_order(self):
        """Default outfit tags order within region is preserved."""
        sb = _make_herta_subject(clothing_tags=["maid outfit"])
        anchor = _make_herta_anchor()

        result = detect_identity_creative_conflict(sb, resolved_anchor=anchor)

        assert result.default_outfit_tags["headwear"] == ["witch_hat"]
        assert result.default_outfit_tags["upper"] == ["coat"]
        assert result.default_outfit_tags["lower"] == ["skirt"]
        assert result.default_outfit_tags["footwear"] == ["boots"]
