"""1A: HumanEdits + override_output unit tests.

Tests the deterministic enforce logic of _enforce_human_edits and the
override_output code path. LLM calls are stubbed — these tests verify
the hard-constraint enforcement, not LLM quality.
"""

import sys
from pathlib import Path

# Ensure repo root is on path for 'app.plugins.functional...' namespace imports
_repo_root = Path(__file__).parent.parent.parent.parent.parent.parent.parent
if str(_repo_root) not in sys.path:
    sys.path.insert(0, str(_repo_root))

import pytest
from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin


class TestEnforceHumanEdits:
    """Tests for _enforce_human_edits static method — the deterministic
    post-validation of LLM-2 output against artist hard constraints."""

    def test_force_exclude_removes_tag(self):
        """force_exclude containing 'red_hair' must remove all occurrences."""
        positive = "red_hair, blue_eyes, smile, red_hair"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=[],
            force_exclude={"red_hair"},
            force_replace={},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert "red_hair" not in tags, f"red_hair should be removed, got: {tags}"
        assert "blue_eyes" in tags
        assert "smile" in tags
        assert any("REMOVED" in v and "red_hair" in v for v in violations)

    def test_force_exclude_noop_when_tag_absent(self):
        """force_exclude of a tag not in output should be a no-op."""
        positive = "blue_eyes, smile"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=[],
            force_exclude={"nonexistent_tag"},
            force_replace={},
        )
        assert corrected == "blue_eyes, smile"
        assert violations == []

    def test_force_include_adds_missing_tag(self):
        """force_include containing 'blue_sky' must add it when absent."""
        positive = "red_hair, smile"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=["blue_sky"],
            force_exclude=set(),
            force_replace={},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert "blue_sky" in tags
        assert "red_hair" in tags
        assert "smile" in tags
        assert any("ADDED" in v and "blue_sky" in v for v in violations)

    def test_force_include_noop_when_tag_exists(self):
        """force_include of an already-present tag should not duplicate it."""
        positive = "blue_sky, red_hair"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=["blue_sky"],
            force_exclude=set(),
            force_replace={},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert tags.count("blue_sky") == 1
        assert violations == []

    def test_force_replace_substitutes_tag(self):
        """force_replace {short_hair: long_hair} must substitute."""
        positive = "short_hair, blue_eyes, smile"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=[],
            force_exclude=set(),
            force_replace={"short_hair": "long_hair"},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert "long_hair" in tags
        assert "short_hair" not in tags
        assert any("REPLACED" in v and "short_hair" in v for v in violations)

    def test_force_replace_noop_when_tag_absent(self):
        """force_replace of absent tag should be no-op."""
        positive = "blue_eyes, smile"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=[],
            force_exclude=set(),
            force_replace={"absent_tag": "something"},
        )
        assert corrected == "blue_eyes, smile"
        assert violations == []

    def test_all_three_constraints_applied_in_order(self):
        """Order: exclude → replace → include. Excluded tag won't be replaced."""
        positive = "short_hair, red_hair, blue_eyes"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=["blue_sky"],
            force_exclude={"red_hair"},
            force_replace={"short_hair": "long_hair"},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert "red_hair" not in tags, "red_hair should be excluded"
        assert "short_hair" not in tags, "short_hair should be replaced"
        assert "long_hair" in tags, "long_hair should be present from replacement"
        assert "blue_sky" in tags, "blue_sky should be force-included"
        assert "blue_eyes" in tags
        assert len(violations) == 3  # REMOVED red_hair + REPLACED short_hair + ADDED blue_sky

    def test_empty_human_edits_is_noop(self):
        """Empty constraints should return input unchanged."""
        positive = "red_hair, blue_eyes, smile"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=[],
            force_exclude=set(),
            force_replace={},
        )
        assert corrected == positive
        assert violations == []

    def test_preserves_tag_order_except_includes(self):
        """Non-excluded, non-replaced tags should keep relative order."""
        positive = "character_a, scene_b, style_c"
        corrected, violations = PromptAssemblePlugin._enforce_human_edits(
            positive,
            force_include=["must_have"],
            force_exclude={"scene_b"},
            force_replace={},
        )
        tags = [t.strip() for t in corrected.split(",")]
        assert "scene_b" not in tags
        # must_have prepended to front
        assert tags[0] == "must_have"
        # rest in original order
        rest = tags[1:]
        assert rest == ["character_a", "style_c"]


class TestOverrideOutput:
    """Test the override_output path in PromptAssemblePlugin.execute().

    override_output (§2.4): artist's hand-edited final positive text.
    HIGHEST PRIORITY — bypasses LLM-2 for positive but still runs for negative.
    """

    @pytest.mark.asyncio
    async def test_override_output_preserves_text_verbatim(self):
        """override_output text is used as-is for both positive_g and positive_l."""
        from unittest.mock import MagicMock

        plugin = PromptAssemblePlugin()
        plugin.llm_client = MagicMock()
        plugin.llm_client.get_llm_config_from_db.return_value = {}

        called_llm2 = False

        async def stub_llm2(*args, **kwargs):
            nonlocal called_llm2
            called_llm2 = True
            return {"positive": "SHOULD_NOT_APPEAR", "negative": "bad quality"}

        plugin._prompt_assemble_llm = stub_llm2

        tag_review = {
            "schema_version": "2.0.0",
            "source_blueprint_ref": "test",
            "llm1_status": "ok",
            "accept_tags": [{"tag": "test_tag", "category": "character",
                             "source_dimension": "character", "matched_evidence": "test",
                             "polarity": "positive", "confidence": "high", "note": ""}],
            "wrong_tags": [],
            "unknown_tags": [],
            "miss_tags": [],
            "passthrough": {
                "text_elements": [],
                "selected_loras_hint": None,
                "face_descriptors": {},
                "face_guard_status": {},
                "provenance_summary": {},
                "panoramic_narrative": {},
            },
            "raw_tag_fallback": "test_tag",
        }

        artist_text = "masterpiece, best quality, 1girl, blue sky, cherry blossoms"

        result = await plugin.execute({
            "tag_review": tag_review,
            "selected_loras": [],
            "llm_config_id": "",
            "language": "en",
            "human_edits": {"override_output": artist_text},
        }, {})

        assert result["positive_text_g"] == artist_text, (
            f"override_output must be verbatim in positive_g, got: {result['positive_text_g']}"
        )
        assert result["positive_text_l"] == artist_text, (
            f"override_output must be verbatim in positive_l, got: {result['positive_text_l']}"
        )
        assert called_llm2 is True, "LLM-2 should still be called for negative prompt"

    @pytest.mark.asyncio
    async def test_override_output_whitespace_only_treated_as_none(self):
        """Whitespace-only override_output should not trigger the override path."""
        from unittest.mock import MagicMock

        plugin = PromptAssemblePlugin()
        plugin.llm_client = MagicMock()
        plugin.llm_client.get_llm_config_from_db.return_value = {}

        llm_called = False

        async def stub_llm2(*args, **kwargs):
            nonlocal llm_called
            llm_called = True
            return {"positive": "real_positive", "negative": "real_negative"}

        plugin._prompt_assemble_llm = stub_llm2

        tag_review = {
            "schema_version": "2.0.0",
            "source_blueprint_ref": "test",
            "llm1_status": "ok",
            "accept_tags": [{"tag": "test_tag", "category": "character",
                             "source_dimension": "character", "matched_evidence": "test",
                             "polarity": "positive", "confidence": "high", "note": ""}],
            "wrong_tags": [],
            "unknown_tags": [],
            "miss_tags": [],
            "passthrough": {
                "text_elements": [],
                "selected_loras_hint": None,
                "face_descriptors": {},
                "face_guard_status": {},
                "provenance_summary": {},
                "panoramic_narrative": {},
            },
            "raw_tag_fallback": "test_tag",
        }

        result = await plugin.execute({
            "tag_review": tag_review,
            "selected_loras": [],
            "llm_config_id": "",
            "language": "en",
            "human_edits": {"override_output": "   "},
        }, {})

        # Whitespace-only → treated as None → LLM-2 runs normally
        assert result["positive_text_g"] != "   "
        assert llm_called is True
