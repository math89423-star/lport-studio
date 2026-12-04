"""1C: TagReviewIR strong-type contract tests.

Verifies that Pydantic validation:
- Rejects missing accept_tags / wrong_tags (Field(...) required)
- Accepts missing unknown_tags / miss_tags (default_factory=list)
- Rejects type errors at nested level
- Accepts valid IR
"""

import sys
from pathlib import Path

_glossary_root = Path(__file__).parent.parent
if str(_glossary_root) not in sys.path:
    sys.path.insert(0, str(_glossary_root))

import pytest
from glossary.src.tag_review_ir import TagReviewIR, AcceptTag, WrongTag


class TestTagReviewIRRequiredFields:
    """accept_tags and wrong_tags are Field(...) — required, no default."""

    def test_missing_accept_tags_raises_validation_error(self):
        """Missing accept_tags must raise ValidationError."""
        data = {
            "schema_version": "2.0.0",
            "source_blueprint_ref": "test",
            "llm1_status": "ok",
            # accept_tags INTENTIONALLY MISSING
            "wrong_tags": [],
            "unknown_tags": [],
            "miss_tags": [],
            "passthrough": {},
            "raw_tag_fallback": "",
        }
        with pytest.raises(Exception) as exc_info:
            TagReviewIR.model_validate(data)
        assert "accept_tags" in str(exc_info.value).lower() or any(
            "accept_tags" in str(e.get("loc", [])) for e in exc_info.value.errors()
        ), f"Expected error about accept_tags, got: {exc_info.value}"

    def test_missing_wrong_tags_raises_validation_error(self):
        """Missing wrong_tags must raise ValidationError."""
        data = {
            "schema_version": "2.0.0",
            "source_blueprint_ref": "test",
            "llm1_status": "ok",
            "accept_tags": [],
            # wrong_tags INTENTIONALLY MISSING
            "unknown_tags": [],
            "miss_tags": [],
            "passthrough": {},
            "raw_tag_fallback": "",
        }
        with pytest.raises(Exception) as exc_info:
            TagReviewIR.model_validate(data)
        assert "wrong_tags" in str(exc_info.value).lower() or any(
            "wrong_tags" in str(e.get("loc", [])) for e in exc_info.value.errors()
        ), f"Expected error about wrong_tags, got: {exc_info.value}"

    def test_missing_unknown_tags_passes(self):
        """Missing unknown_tags should pass (has default_factory=list)."""
        data = {
            "accept_tags": [],
            "wrong_tags": [],
            # unknown_tags intentionally missing
        }
        result = TagReviewIR.model_validate(data)
        assert result.unknown_tags == []

    def test_missing_miss_tags_passes(self):
        """Missing miss_tags should pass (has default_factory=list)."""
        data = {
            "accept_tags": [],
            "wrong_tags": [],
        }
        result = TagReviewIR.model_validate(data)
        assert result.miss_tags == []

    def test_missing_passthrough_passes(self):
        """Missing passthrough should pass (has default_factory=Passthrough)."""
        data = {
            "accept_tags": [],
            "wrong_tags": [],
        }
        result = TagReviewIR.model_validate(data)
        assert result.passthrough is not None
        assert result.passthrough.face_descriptors == {}
        assert result.passthrough.face_guard_status == {}


class TestTagReviewIRTypeErrors:
    """Type errors within populated fields must be caught."""

    def test_accept_tags_wrong_type_string(self):
        """accept_tags as string instead of list must raise."""
        data = {
            "accept_tags": "not_a_list",
            "wrong_tags": [],
        }
        with pytest.raises(Exception) as exc_info:
            TagReviewIR.model_validate(data)
        err_str = str(exc_info.value).lower()
        assert "list" in err_str or "accept_tags" in err_str

    def test_accept_tags_item_wrong_type(self):
        """accept_tags item with int tag field must raise."""
        data = {
            "accept_tags": [{"tag": 123, "category": "test"}],
            "wrong_tags": [],
        }
        with pytest.raises(Exception) as exc_info:
            TagReviewIR.model_validate(data)
        errors = exc_info.value.errors()
        assert any(
            "tag" in str(e.get("loc", [])) and "str" in str(e.get("msg", "")).lower()
            for e in errors
        ), f"Expected string type error for tag field, got: {errors}"

    def test_wrong_tags_item_wrong_type(self):
        """wrong_tags item with list tag field must raise."""
        data = {
            "accept_tags": [],
            "wrong_tags": [{"tag": ["not", "a", "string"], "rejected_reason": "test"}],
        }
        with pytest.raises(Exception) as exc_info:
            TagReviewIR.model_validate(data)
        errors = exc_info.value.errors()
        assert any(
            "tag" in str(e.get("loc", [])) for e in errors
        ), f"Expected type error for wrong_tags tag, got: {errors}"


class TestTagReviewIRValid:
    """Valid IR must pass validation."""

    def test_minimal_valid_ir(self):
        """Minimal valid IR with empty accept_tags and wrong_tags."""
        data = {
            "accept_tags": [],
            "wrong_tags": [],
        }
        result = TagReviewIR.model_validate(data)
        assert result.schema_version == "2.0.0"
        assert result.accept_tags == []
        assert result.wrong_tags == []

    def test_full_valid_ir(self):
        """Fully populated valid IR must pass."""
        data = {
            "accept_tags": [
                {
                    "tag": "1girl",
                    "category": "character",
                    "source_dimension": "character",
                    "matched_evidence": "a girl",
                    "polarity": "positive",
                    "confidence": "high",
                    "note": "",
                }
            ],
            "wrong_tags": [
                {
                    "tag": "bad_tag",
                    "rejected_reason": "context mismatch",
                    "source_dimension": "scene",
                }
            ],
            "unknown_tags": [
                {"tag": "mystery", "lookup_done": True, "note": "not found"}
            ],
            "miss_tags": [
                {
                    "concept": "umbrella",
                    "source_dimension": "object",
                    "suggested_direction": "holding_umbrella 类",
                    "needs_canonical_lookup": True,
                }
            ],
            "passthrough": {
                "text_elements": [{"text": "hello"}],
                "face_descriptors": {"subjects": [{"id": "s1", "face_classification": "B"}]},
                "face_guard_status": {"status": "pass", "issues": []},
            },
        }
        result = TagReviewIR.model_validate(data)
        assert len(result.accept_tags) == 1
        assert result.accept_tags[0].tag == "1girl"
        assert len(result.wrong_tags) == 1
        assert result.passthrough.face_descriptors["subjects"][0]["face_classification"] == "B"
        assert result.passthrough.face_guard_status["status"] == "pass"
