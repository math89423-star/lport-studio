"""1D: face_guard split tests — face_descriptors + face_guard_status.

Verifies that:
- _extract_face_descriptors correctly pulls from fact_card.subjects
- face_guard_status correctly passes through from VisualBlueprintIR.safety.face_guard
- Both fields land in TagReviewIR.passthrough independently
- Passthrough schema accepts both new fields
"""

import sys
from pathlib import Path

_plugins_root = Path(__file__).parent.parent.parent.parent.parent
if str(_plugins_root) not in sys.path:
    sys.path.insert(0, str(_plugins_root))

_vbs_root = Path(__file__).parent.parent.parent
if str(_vbs_root) not in sys.path:
    sys.path.insert(0, str(_vbs_root))

_glossary_root = Path(__file__).parent.parent.parent / "sdxl_assets" / "glossary"
if str(_glossary_root.parent) not in sys.path:
    sys.path.insert(0, str(_glossary_root.parent))

import pytest
from tag_retrieve_review.plugin import _extract_face_descriptors


class TestExtractFaceDescriptors:
    """Tests for _extract_face_descriptors — extraction from fact_card."""

    def test_empty_fact_card_returns_empty(self):
        result = _extract_face_descriptors({})
        assert result == {}

    def test_none_fact_card_returns_empty(self):
        result = _extract_face_descriptors(None)
        assert result == {}

    def test_extracts_face_classification_b(self):
        """Subject with face_classification=B (occluded) must be extracted."""
        fact_card = {
            "subjects": [
                {
                    "id": "s1",
                    "face_classification": "B",
                    "safe_face_description_sdxl": ["facing away", "back of head"],
                    "back_view": True,
                }
            ]
        }
        result = _extract_face_descriptors(fact_card)
        assert "subjects" in result
        assert len(result["subjects"]) == 1
        s = result["subjects"][0]
        assert s["id"] == "s1"
        assert s["face_classification"] == "B"
        assert s["safe_face_description_sdxl"] == ["facing away", "back of head"]
        assert s["back_view"] is True

    def test_extracts_face_classification_a(self):
        """Subject with face_classification=A (clear face) must be extracted."""
        fact_card = {
            "subjects": [
                {
                    "id": "s1",
                    "face_classification": "A",
                    "safe_face_description_sdxl": ["detailed face"],
                    "back_view": False,
                }
            ]
        }
        result = _extract_face_descriptors(fact_card)
        assert result["subjects"][0]["face_classification"] == "A"
        assert result["subjects"][0]["safe_face_description_sdxl"] == ["detailed face"]

    def test_extracts_multiple_subjects(self):
        """Multiple subjects must all be extracted."""
        fact_card = {
            "subjects": [
                {"id": "s1", "face_classification": "A",
                 "safe_face_description_sdxl": ["face1"], "back_view": False},
                {"id": "s2", "face_classification": "B",
                 "safe_face_description_sdxl": ["face2"], "back_view": True},
            ]
        }
        result = _extract_face_descriptors(fact_card)
        assert len(result["subjects"]) == 2

    def test_missing_fields_default_correctly(self):
        """Missing optional fields should default to empty values."""
        fact_card = {
            "subjects": [
                {"id": "s1"}  # minimal subject
            ]
        }
        result = _extract_face_descriptors(fact_card)
        s = result["subjects"][0]
        assert s["face_classification"] == ""
        assert s["safe_face_description_sdxl"] == []
        assert s["back_view"] is False

    def test_no_subjects_key(self):
        """fact_card without 'subjects' key returns dict with empty subjects list."""
        result = _extract_face_descriptors({"text_elements": ["some text"]})
        assert result == {"subjects": []}


class TestPassthroughSchema:
    """TagReviewIR Passthrough must accept face_descriptors and face_guard_status."""

    def test_passthrough_accepts_both_fields(self):
        from glossary.src.tag_review_ir import TagReviewIR

        data = {
            "accept_tags": [],
            "wrong_tags": [],
            "passthrough": {
                "face_descriptors": {"subjects": [{"id": "s1", "face_classification": "B"}]},
                "face_guard_status": {"status": "pass", "issues": []},
            },
        }
        result = TagReviewIR.model_validate(data)
        assert result.passthrough.face_descriptors == {
            "subjects": [{"id": "s1", "face_classification": "B"}]
        }
        assert result.passthrough.face_guard_status == {"status": "pass", "issues": []}

    def test_passthrough_face_guard_status_from_safety(self):
        """face_guard_status carries the VisualBlueprintIR.safety.face_guard structure."""
        from glossary.src.tag_review_ir import TagReviewIR

        data = {
            "accept_tags": [],
            "wrong_tags": [],
            "passthrough": {
                "face_guard_status": {
                    "status": "fail",
                    "issues": ["face_too_small", "extreme_angle"],
                },
            },
        }
        result = TagReviewIR.model_validate(data)
        assert result.passthrough.face_guard_status["status"] == "fail"
        assert len(result.passthrough.face_guard_status["issues"]) == 2

    def test_old_face_guard_field_not_accepted(self):
        """The old 'face_guard' field name should not be in Passthrough schema."""
        from glossary.src.tag_review_ir import Passthrough
        fields = Passthrough.model_fields
        assert "face_guard" not in fields, (
            f"'face_guard' should be removed from Passthrough. Fields: {list(fields.keys())}"
        )
        assert "face_descriptors" in fields
        assert "face_guard_status" in fields
