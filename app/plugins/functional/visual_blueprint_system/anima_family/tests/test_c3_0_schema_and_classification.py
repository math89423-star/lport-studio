"""
C3.0 — Schema and classification tests.

Covers:
  - TagRole and IdentityCreativeConflictReport serialization
  - classify_outfit_region() region mapping
  - classify_creative_outfit_tags() extraction
  - Creative outfit intent detection

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c3_0_schema_and_classification.py -v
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
    TagRole,
    IdentityCreativeConflictReport,
    classify_outfit_region,
    classify_outfit_regions,
    classify_creative_outfit_tags,
    _has_creative_outfit_intent,
    ConflictDetectionResult,
)


# ══════════════════════════════════════════════════════════════════════════════
# Test: TagRole
# ══════════════════════════════════════════════════════════════════════════════

class TestTagRole:
    def test_tag_role_identity_anchor(self):
        tr = TagRole(
            tag="the_herta_(honkai:_star_rail)",
            role="identity_anchor",
            source="node_r",
            anchor_id="anchor_a1b2c3d4_0",
        )
        d = tr.to_dict()
        assert d["tag"] == "the_herta_(honkai:_star_rail)"
        assert d["role"] == "identity_anchor"
        assert d["region"] is None
        assert d["source"] == "node_r"
        assert d["anchor_id"] == "anchor_a1b2c3d4_0"

    def test_tag_role_creative_modifier(self):
        tr = TagRole(
            tag="maid outfit",
            role="creative_modifier",
            region="full_body_outfit",
            source="user_stated",
            anchor_id="anchor_xxx",
        )
        d = tr.to_dict()
        assert d["role"] == "creative_modifier"
        assert d["region"] == "full_body_outfit"
        assert d["source"] == "user_stated"

    def test_tag_role_suppressed_default(self):
        tr = TagRole(
            tag="witch_hat",
            role="suppressed_default",
            region="headwear",
            source="c3_conflict_resolver",
            anchor_id="anchor_xxx",
        )
        d = tr.to_dict()
        assert d["role"] == "suppressed_default"
        assert d["region"] == "headwear"

    def test_tag_role_support_signal(self):
        tr = TagRole(
            tag="alternate costume",
            role="support_signal",
            source="c3_conflict_resolver",
        )
        d = tr.to_dict()
        assert d["role"] == "support_signal"
        assert d["region"] is None

    def test_tag_role_default_values(self):
        tr = TagRole()
        assert tr.tag == ""
        assert tr.role == ""
        assert tr.region is None
        assert tr.source == ""
        assert tr.anchor_id is None
        assert tr.provenance == {}
        assert tr.risk_flags == []


# ══════════════════════════════════════════════════════════════════════════════
# Test: IdentityCreativeConflictReport
# ══════════════════════════════════════════════════════════════════════════════

class TestIdentityCreativeConflictReport:
    def test_report_conflict_detected(self):
        report = IdentityCreativeConflictReport(
            anchor_id="anchor_xxx",
            character_token="the_herta_(honkai:_star_rail)",
            conflict_status="conflict_detected",
            conflict_regions=["full_body_outfit", "headwear"],
            kept_identity_tags=["the_herta_(honkai:_star_rail)", "grey_hair", "purple_eyes"],
            suppressed_default_outfit_tags={"headwear": ["witch_hat"], "upper": ["coat"]},
            applied_creative_tags=["maid outfit"],
            support_tags=["alternate costume"],
            safety_gate="restrict",
        )
        d = report.to_dict()
        assert d["conflict_status"] == "conflict_detected"
        assert "full_body_outfit" in d["conflict_regions"]
        assert "headwear" in d["conflict_regions"]
        assert d["suppressed_default_outfit_tags"]["headwear"] == ["witch_hat"]
        assert "maid outfit" in d["applied_creative_tags"]
        assert "alternate costume" in d["support_tags"]
        assert d["safety_gate"] == "restrict"

    def test_report_no_conflict(self):
        report = IdentityCreativeConflictReport(
            anchor_id="anchor_xxx",
            character_token="the_herta_(honkai:_star_rail)",
            conflict_status="none",
        )
        d = report.to_dict()
        assert d["conflict_status"] == "none"
        assert d["conflict_regions"] == []
        assert d["suppressed_default_outfit_tags"] == {}
        assert d["applied_creative_tags"] == []
        assert d["support_tags"] == []

    def test_report_blocked_by_safety(self):
        report = IdentityCreativeConflictReport(
            anchor_id="anchor_xxx",
            character_token="",
            conflict_status="blocked_by_safety",
            safety_gate="block",
            safety_flags=["minor_character_with_sexualized_modifier"],
        )
        d = report.to_dict()
        assert d["conflict_status"] == "blocked_by_safety"
        assert d["safety_gate"] == "block"
        assert "minor_character_with_sexualized_modifier" in d["safety_flags"]

    def test_report_no_default_outfit(self):
        report = IdentityCreativeConflictReport(
            anchor_id="anchor_xxx",
            character_token="some_char",
            conflict_status="no_default_outfit",
            diagnostics={"default_outfit_unavailable": True},
        )
        assert report.conflict_status == "no_default_outfit"
        assert report.diagnostics["default_outfit_unavailable"] is True


# ══════════════════════════════════════════════════════════════════════════════
# Test: Region Classification
# ══════════════════════════════════════════════════════════════════════════════

class TestRegionClassification:
    def test_maid_outfit_is_full_body(self):
        assert classify_outfit_region("maid outfit") == "full_body_outfit"

    def test_witch_hat_is_headwear(self):
        assert classify_outfit_region("witch hat") == "headwear"

    def test_maid_headdress_is_headwear(self):
        assert classify_outfit_region("maid headdress") == "headwear"

    def test_coat_is_upper(self):
        assert classify_outfit_region("coat") == "upper"

    def test_skirt_is_lower(self):
        assert classify_outfit_region("skirt") == "lower"

    def test_boots_is_footwear(self):
        assert classify_outfit_region("boots") == "footwear"

    def test_stockings_is_legwear(self):
        assert classify_outfit_region("stockings") == "legwear"

    def test_gloves_is_accessories(self):
        assert classify_outfit_region("gloves") == "accessories"

    def test_school_uniform_is_full_body(self):
        assert classify_outfit_region("school uniform") == "full_body_outfit"

    def test_bunny_suit_is_full_body(self):
        assert classify_outfit_region("bunny suit") == "full_body_outfit"

    def test_dress_is_full_body(self):
        assert classify_outfit_region("dress") == "full_body_outfit"

    def test_sneakers_is_footwear(self):
        assert classify_outfit_region("sneakers") == "footwear"

    def test_necklace_is_accessories(self):
        assert classify_outfit_region("necklace") == "accessories"

    def test_unknown_tag_returns_none(self):
        assert classify_outfit_region("nonexistent_tag_12345") is None

    def test_empty_tag_returns_none(self):
        assert classify_outfit_region("") is None

    def test_tag_with_underscores(self):
        assert classify_outfit_region("maid_outfit") == "full_body_outfit"

    def test_tag_case_insensitive(self):
        assert classify_outfit_region("Maid Outfit") == "full_body_outfit"


class TestRegionMultiMapping:
    def test_classify_outfit_regions_single(self):
        regions = classify_outfit_regions("maid outfit")
        assert "full_body_outfit" in regions

    def test_classify_outfit_regions_unknown(self):
        regions = classify_outfit_regions("xyz123")
        assert regions == []


# ══════════════════════════════════════════════════════════════════════════════
# Test: Creative Outfit Tag Extraction
# ══════════════════════════════════════════════════════════════════════════════

class TestCreativeOutfitExtraction:
    def test_extract_maid_outfit_from_clothing_tags(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            subject_type="character",
            clothing_tags=["maid outfit"],
        )
        tags = classify_creative_outfit_tags(sb)
        assert "maid outfit" in tags

    def test_extract_from_creative_context(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            subject_type="character",
        )
        cc = {"clothing_concepts": [{"text_en_hint": "maid outfit", "text_cn": "女仆装"}]}
        tags = classify_creative_outfit_tags(sb, creative_context=cc)
        assert any("maid outfit" in t for t in tags)

    def test_scene_only_terms_excluded(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["maid cafe"],
        )
        tags = classify_creative_outfit_tags(sb)
        assert len(tags) == 0

    def test_non_clothing_tags_not_extracted(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["purple_eyes", "grey_hair"],
        )
        tags = classify_creative_outfit_tags(sb)
        assert len(tags) == 0

    def test_multiple_creative_tags_extracted(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["maid outfit", "maid headdress", "boots"],
        )
        tags = classify_creative_outfit_tags(sb)
        assert len(tags) == 3
        assert "maid outfit" in tags
        assert "maid headdress" in tags
        assert "boots" in tags

    def test_partial_creative_tags(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["maid outfit", "school uniform", "not_a_tag"],
        )
        tags = classify_creative_outfit_tags(sb)
        assert "maid outfit" in tags
        assert "school uniform" in tags

    def test_string_clothing_concepts(self):
        sb = SubjectBlock(subject_id="subj_0")
        cc = {"clothing_concepts": ["maid outfit", "school uniform"]}
        tags = classify_creative_outfit_tags(sb, creative_context=cc)
        assert len(tags) == 2


# ══════════════════════════════════════════════════════════════════════════════
# Test: Creative Outfit Intent Detection
# ══════════════════════════════════════════════════════════════════════════════

class TestCreativeOutfitIntent:
    def test_clothing_tags_trigger_intent(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["maid outfit"],
        )
        assert _has_creative_outfit_intent(sb) is True

    def test_no_clothing_no_intent(self):
        sb = SubjectBlock(subject_id="subj_0")
        assert _has_creative_outfit_intent(sb) is False

    def test_non_clothing_tags_no_intent(self):
        sb = SubjectBlock(
            subject_id="subj_0",
            clothing_tags=["purple_eyes"],
        )
        assert _has_creative_outfit_intent(sb) is False

    def test_raw_text_outfit_keyword(self):
        sb = SubjectBlock(subject_id="subj_0", clothing_tags=["maid outfit"])
        assert _has_creative_outfit_intent(sb, raw_user_text="穿女仆装") is True

    def test_raw_text_wearing_keyword(self):
        sb = SubjectBlock(subject_id="subj_0", clothing_tags=["maid outfit"])
        assert _has_creative_outfit_intent(sb, raw_user_text="wearing a maid outfit") is True

    def test_creative_context_clothing_concepts(self):
        sb = SubjectBlock(subject_id="subj_0")
        cc = {"clothing_concepts": [{"text_cn": "女仆装", "text_en_hint": "maid outfit"}]}
        assert _has_creative_outfit_intent(sb, creative_context=cc) is True

    def test_scene_only_no_intent(self):
        sb = SubjectBlock(subject_id="subj_0")
        assert _has_creative_outfit_intent(sb, raw_user_text="大黑塔在女仆咖啡厅") is False

    def test_scene_plus_outfit_keyword_triggers_intent(self):
        sb = SubjectBlock(subject_id="subj_0", clothing_tags=["maid outfit"])
        assert _has_creative_outfit_intent(sb, raw_user_text="大黑塔在女仆咖啡厅穿女仆装") is True


# ══════════════════════════════════════════════════════════════════════════════
# Test: ConflictDetectionResult
# ══════════════════════════════════════════════════════════════════════════════

class TestConflictDetectionResult:
    def test_default_values(self):
        cdr = ConflictDetectionResult()
        assert cdr.anchor_id == ""
        assert cdr.conflict_status == "none"
        assert cdr.conflict_regions == []
        assert cdr.suppressed_tags == {}
        assert cdr.creative_tags == []

    def test_conflict_detected_populated(self):
        cdr = ConflictDetectionResult(
            anchor_id="anchor_xxx",
            conflict_status="conflict_detected",
            conflict_regions=["full_body_outfit", "headwear"],
            suppressed_tags={"headwear": ["witch_hat"], "upper": ["coat"]},
            creative_tags=["maid outfit"],
            creative_regions={"full_body_outfit"},
            default_outfit_tags={"headwear": ["witch_hat"], "upper": ["coat"]},
        )
        assert cdr.conflict_status == "conflict_detected"
        assert "full_body_outfit" in cdr.conflict_regions
        assert cdr.suppressed_tags["headwear"] == ["witch_hat"]
        assert "maid outfit" in cdr.creative_tags
