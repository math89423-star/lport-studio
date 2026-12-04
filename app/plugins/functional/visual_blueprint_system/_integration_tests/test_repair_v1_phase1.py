"""FULL_CHAIN_E2E_REPAIR_V1 — Phase 1 Tests: concept_layer + deterministic guards.

Covers:
  Phase 1.1: LLM-0I three-layer concept classification (4 tests)
  Phase 1.2: TagReviewIR user_stated core must not be dropped (3 tests)
"""

import sys
from pathlib import Path

import pytest

# Path setup (same pattern as other test files in this directory)
_plugins_root = Path(__file__).parent.parent.parent.parent
if str(_plugins_root) not in sys.path:
    sys.path.insert(0, str(_plugins_root))
_backend_root = _plugins_root.parent.parent / "backend"
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))


# ═══════════════════════════════════════════════════════════════
# Phase 1.1: concept_layer classification
# ═══════════════════════════════════════════════════════════════

class TestConceptLayerClassification:
    """LLM-0I output must classify each concept into one of three layers."""

    def test_concept_layer_literal_values(self):
        """concept_layer field must accept only 3 valid Literal values."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            KeyConcept, ConceptLayer,
        )
        # Verify ConceptLayer only allows 3 values
        valid = {"hard_visual", "soft_director", "assembly_guidance"}
        # The Literal type itself enforces this at runtime via pydantic
        assert ConceptLayer.__args__ == tuple(sorted(valid)) or \
               set(ConceptLayer.__args__) == valid, \
            f"ConceptLayer must be exactly {valid}"

    def test_key_concept_layer_is_required_no_default(self):
        """v1.3: concept_layer is a required field (no default). LLM must explicitly output it."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            KeyConcept,
        )
        from pydantic import ValidationError
        import pytest

        # Missing concept_layer → ValidationError
        with pytest.raises(ValidationError, match="concept_layer"):
            KeyConcept(
                concept_id="kc_001",
                text_cn="粉发",
                text_en="pink hair",
                dimension="character",
                source="user_stated",
                importance="core",
                prompt_role="appearance",
                must_cover=True,
                evidence="user explicitly stated pink hair",
            )

        # Explicit concept_layer → accepted
        kc = KeyConcept(
            concept_id="kc_002",
            text_cn="粉发",
            text_en="pink hair",
            dimension="character",
            source="user_stated",
            importance="core",
            concept_layer="hard_visual",
            prompt_role="appearance",
            must_cover=True,
            evidence="user explicitly stated pink hair",
        )
        assert kc.concept_layer == "hard_visual"

    def test_concept_layer_explicit_soft_director(self):
        """Explicit concept_layer='soft_director' must be accepted."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            KeyConcept,
        )

        kc = KeyConcept(
            concept_id="kc_010",
            text_cn="宿命邂逅",
            text_en="fated encounter",
            dimension="expression",
            source="user_stated",
            importance="core",
            concept_layer="soft_director",
            prompt_role="expression_mood",
            must_cover=False,
            evidence="原文明确描述：宿命邂逅的一眼惊艳时光",
        )
        assert kc.concept_layer == "soft_director"
        assert kc.must_cover is False, \
            "soft_director concepts should not auto must_cover (no hard visual)"

    def test_concept_layer_explicit_assembly_guidance(self):
        """Explicit concept_layer='assembly_guidance' must be accepted."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            KeyConcept,
        )

        kc = KeyConcept(
            concept_id="kc_020",
            text_cn="中心构图",
            text_en="centered composition",
            dimension="composition",
            source="inferred",
            importance="important",
            concept_layer="assembly_guidance",
            prompt_role="composition_camera",
            must_cover=False,
            evidence="common composition strategy for single-subject portraits",
        )
        assert kc.concept_layer == "assembly_guidance"


# ═══════════════════════════════════════════════════════════════
# Phase 1.1b: _infer_concept_layer backward compat heuristic
# ═══════════════════════════════════════════════════════════════

class TestInferConceptLayer:
    """Backward-compat heuristic for pre-v1.3 LLM outputs without concept_layer."""

    def test_infer_assembly_from_keywords(self):
        """Text containing 构图/层次/对比 → assembly_guidance."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
            _infer_concept_layer,
        )

        assert _infer_concept_layer({"text_cn": "中心构图", "text_en": "center composition"}) == "assembly_guidance"
        assert _infer_concept_layer({"text_cn": "暖宫灯与冷夜色对比", "text_en": ""}) == "assembly_guidance"
        assert _infer_concept_layer({"text_cn": "", "text_en": "contrast lighting"}) == "assembly_guidance"

    def test_infer_soft_director_from_keywords(self):
        """Text containing 氛围/梦境/邂逅/宿命 → soft_director."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
            _infer_concept_layer,
        )

        assert _infer_concept_layer({"text_cn": "宏大唯美东方梦境", "text_en": ""}) == "soft_director"
        assert _infer_concept_layer({"text_cn": "宿命邂逅", "text_en": ""}) == "soft_director"
        assert _infer_concept_layer({"text_cn": "", "text_en": "romantic atmosphere"}) == "soft_director"

    def test_infer_defaults_to_hard_visual(self):
        """Text without assembly/director keywords → hard_visual."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
            _infer_concept_layer,
        )

        assert _infer_concept_layer({"text_cn": "粉发", "text_en": "pink hair"}) == "hard_visual"
        assert _infer_concept_layer({"text_cn": "油纸伞", "text_en": "oil paper umbrella"}) == "hard_visual"
        assert _infer_concept_layer({"text_cn": "少女", "text_en": "girl"}) == "hard_visual"

    def test_assembly_keywords_take_priority_over_director(self):
        """Assembly keywords checked first — text with both → assembly_guidance."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
            _infer_concept_layer,
        )

        # "对比" (assembly) + "氛围" (director) → assembly wins (checked first)
        result = _infer_concept_layer({"text_cn": "冷暖对比的氛围感", "text_en": ""})
        assert result == "assembly_guidance", \
            f"Assembly keywords take priority, got {result}"


# ═══════════════════════════════════════════════════════════════
# Phase 1.1c: schema validator — must_cover auto-set
# ═══════════════════════════════════════════════════════════════

class TestMustCoverAutoSet:
    """VisualBlueprintIR model_validator: hard_visual + user_stated + core → must_cover=True."""

    def test_auto_sets_must_cover(self):
        """must_cover=False + hard_visual + user_stated + core → auto True."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            VisualBlueprintIR, Meta, PanoramicNarrative, DimensionNarratives,
            Provenance, Safety, KeyConcept,
        )

        kc = KeyConcept(
            concept_id="kc_001",
            text_cn="粉发",
            text_en="pink hair",
            dimension="character",
            source="user_stated",
            importance="core",
            concept_layer="hard_visual",
            prompt_role="appearance",
            must_cover=False,  # ← should be auto-set to True
            evidence="user stated",
        )
        ir = VisualBlueprintIR(
            meta=Meta(source_type="intent", task_mode="general", language="zh",
                       created_at="2026-06-01T00:00:00", producer_node="intent_blueprint_node"),
            panoramic_narrative=PanoramicNarrative(cn="测试", en="test"),
            dimension_narratives=DimensionNarratives(),
            provenance=Provenance(),
            safety=Safety(),
            key_concepts=[kc],
        )
        assert ir.key_concepts[0].must_cover is True, \
            f"must_cover should be auto-set True, got {ir.key_concepts[0].must_cover}"

    def test_must_cover_true_with_decorative_raises(self):
        """must_cover=True + importance=decorative → ValueError."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            VisualBlueprintIR, Meta, PanoramicNarrative, DimensionNarratives,
            Provenance, Safety, KeyConcept,
        )
        import pytest as pt

        kc = KeyConcept(
            concept_id="kc_001",
            text_cn="装饰元素",
            text_en="decoration",
            dimension="object",
            source="inferred",
            importance="decorative",
            concept_layer="hard_visual",
            prompt_role="detail_modifier",
            must_cover=True,  # ← conflict!
            evidence="background element",
        )
        with pt.raises(ValueError, match="must_cover.*decorative"):
            VisualBlueprintIR(
                meta=Meta(source_type="intent", task_mode="general", language="zh",
                           created_at="2026-06-01T00:00:00", producer_node="intent_blueprint_node"),
                panoramic_narrative=PanoramicNarrative(cn="测试", en="test"),
                dimension_narratives=DimensionNarratives(),
                provenance=Provenance(),
                safety=Safety(),
                key_concepts=[kc],
            )

    def test_soft_director_core_does_not_auto_must_cover(self):
        """soft_director + user_stated + core does NOT auto-set must_cover (no hard_visual)."""
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
            VisualBlueprintIR, Meta, PanoramicNarrative, DimensionNarratives,
            Provenance, Safety, KeyConcept,
        )

        kc = KeyConcept(
            concept_id="kc_010",
            text_cn="宿命邂逅",
            text_en="fated encounter",
            dimension="expression",
            source="user_stated",
            importance="core",
            concept_layer="soft_director",
            prompt_role="expression_mood",
            must_cover=False,
            evidence="user stated director-level material",
        )
        ir = VisualBlueprintIR(
            meta=Meta(source_type="intent", task_mode="general", language="zh",
                       created_at="2026-06-01T00:00:00", producer_node="intent_blueprint_node"),
            panoramic_narrative=PanoramicNarrative(cn="测试", en="test"),
            dimension_narratives=DimensionNarratives(),
            provenance=Provenance(),
            safety=Safety(),
            key_concepts=[kc],
        )
        # soft_director should NOT have must_cover auto-set
        assert ir.key_concepts[0].must_cover is False, \
            "soft_director concepts should not auto must_cover"


# ═══════════════════════════════════════════════════════════════
# Phase 1.2: user_stated core guard
# ═══════════════════════════════════════════════════════════════

class TestUserStatedCoreGuard:
    """TagReviewIR _apply_deterministic_guards: user_stated core hard_visual NOT dropped."""

    def test_user_stated_core_moved_from_dropped(self):
        """user_stated core hard_visual in dropped → moved to carryover/miss."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_001",
                    "text_cn": "粉发",
                    "text_en": "pink hair",
                    "source": "user_stated",
                    "importance": "core",
                    "concept_layer": "hard_visual",
                    "must_cover": True,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [
                {"concept_cn": "粉发", "text": "pink hair",
                 "reason": "LLM incorrectly dropped"}
            ],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)

        # The dropped item should be removed
        assert len(tag_review["dropped_inferred_details"]) == 0, \
            "user_stated core hard_visual must be removed from dropped"

        # It should appear in carryover or miss_tags
        rescued = len(tag_review["creative_carryover"]) + len(tag_review["miss_tags"])
        assert rescued >= 1, \
            f"Concept should be rescued to carryover or miss_tags, got {rescued}"

        # Correction must be recorded
        assert len(corrections) >= 1
        assert corrections[0]["action"] == "move_from_dropped"

    def test_inferred_concept_in_dropped_is_allowed(self):
        """inferred (not user_stated) concepts CAN stay in dropped."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_005",
                    "text_cn": "模糊背景",
                    "text_en": "blurred background",
                    "source": "inferred",
                    "importance": "decorative",
                    "concept_layer": "hard_visual",
                    "must_cover": False,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [
                {"concept_cn": "模糊背景", "text": "blurred background"}
            ],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)

        # inferred non-core can stay dropped
        assert len(tag_review["dropped_inferred_details"]) == 1, \
            "inferred non-core should remain in dropped"
        assert len(corrections) == 0, \
            "No corrections expected for inferred non-core in dropped"

    def test_soft_director_user_stated_in_dropped_allowed(self):
        """soft_director concepts CAN stay in dropped (only hard_visual is protected)."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_010",
                    "text_cn": "宿命邂逅",
                    "text_en": "fated encounter",
                    "source": "user_stated",
                    "importance": "core",
                    "concept_layer": "soft_director",
                    "must_cover": False,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [
                {"concept_cn": "宿命邂逅", "text": "fated encounter"}
            ],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)

        # soft_director is NOT protected by the hard_visual guard
        assert len(tag_review["dropped_inferred_details"]) == 1, \
            "soft_director (even user_stated core) is not protected by hard_visual guard"
        # But coverage audit may still kick in and correct
        # The key assertion: the hard_visual guard does not incorrectly rescue soft_director
        rescue_corrections = [c for c in corrections if c["action"] == "move_from_dropped"]
        assert len(rescue_corrections) == 0, \
            f"soft_director should not be rescued by hard_visual guard, got {rescue_corrections}"


# ═══════════════════════════════════════════════════════════════
# Phase 1.2b: coverage audit evidence binding
# ═══════════════════════════════════════════════════════════════

class TestCoverageEvidenceBinding:
    """coverage_audit: covered_by_accepted_tag requires evidence."""

    def test_coverage_covered_requires_covering_tags(self):
        """covered_by_accepted_tag with empty covering_tags → downgraded."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_003",
                    "text_cn": "指尖抵唇",
                    "text_en": "finger touching lips",
                    "source": "user_stated",
                    "importance": "core",
                    "concept_layer": "hard_visual",
                    "must_cover": True,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [
                {
                    "concept_id": "kc_003",
                    "status": "covered_by_accepted_tag",
                    "covering_tags": [],
                    "matched_tags": [],
                }
            ],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)

        # Coverage should be downgraded (no evidence)
        cov_item = tag_review["coverage_audit"][0]
        assert cov_item["status"] != "covered_by_accepted_tag", \
            f"Fake coverage must be downgraded, got {cov_item['status']}"
        assert cov_item.get("_auto_corrected") is True

        # Correction must be recorded
        downgrade_corrections = [c for c in corrections if c["action"] == "coverage_downgrade"]
        assert len(downgrade_corrections) >= 1, \
            f"Expected coverage_downgrade correction, got {corrections}"

    def test_coverage_covered_with_valid_covering_tags_passes(self):
        """covered_by_accepted_tag with valid covering_tags → stays."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {"key_concepts": []}
        tag_review = {
            "accepted_tags": [
                {"tag": "pink_hair", "tag_en": "pink_hair"}
            ],
            "rejected_tags": [],
            "dropped_inferred_details": [],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [
                {
                    "concept_id": "kc_001",
                    "status": "covered_by_accepted_tag",
                    "covering_tags": ["pink_hair"],
                    "matched_tags": [],
                }
            ],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)

        # Valid coverage should NOT be downgraded
        cov_item = tag_review["coverage_audit"][0]
        assert cov_item["status"] == "covered_by_accepted_tag", \
            f"Valid coverage should not be downgraded, got {cov_item['status']}"
        assert cov_item.get("_auto_corrected") is not True

    def test_coverage_soft_director_downgrades_to_deferred(self):
        """soft_director concept with no evidence → deferred_to_prompt_assemble."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_010",
                    "text_cn": "宿命邂逅",
                    "text_en": "fated encounter",
                    "source": "user_stated",
                    "importance": "core",
                    "concept_layer": "soft_director",
                    "must_cover": False,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [
                {
                    "concept_id": "kc_010",
                    "status": "covered_by_accepted_tag",
                    "covering_tags": [],
                    "matched_tags": [],
                }
            ],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)
        cov_item = tag_review["coverage_audit"][0]

        # soft_director → deferred_to_prompt_assemble
        assert cov_item["status"] == "deferred_to_prompt_assemble", \
            f"soft_director should downgrade to deferred_to_prompt_assemble, got {cov_item['status']}"

    def test_coverage_assembly_guidance_downgrades_to_intentionally_deferred(self):
        """assembly_guidance concept with no evidence → intentionally_deferred."""
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import (
            _apply_deterministic_guards,
        )

        blueprint = {
            "key_concepts": [
                {
                    "concept_id": "kc_020",
                    "text_cn": "中心构图",
                    "text_en": "centered composition",
                    "source": "inferred",
                    "importance": "important",
                    "concept_layer": "assembly_guidance",
                    "must_cover": False,
                }
            ]
        }
        tag_review = {
            "accepted_tags": [],
            "rejected_tags": [],
            "dropped_inferred_details": [],
            "creative_carryover": [],
            "miss_tags": [],
            "coverage_audit": [
                {
                    "concept_id": "kc_020",
                    "status": "covered_by_accepted_tag",
                    "covering_tags": [],
                    "matched_tags": [],
                }
            ],
        }

        corrections = _apply_deterministic_guards(blueprint, tag_review)
        cov_item = tag_review["coverage_audit"][0]

        # assembly_guidance → intentionally_deferred
        assert cov_item["status"] == "intentionally_deferred", \
            f"assembly_guidance should downgrade to intentionally_deferred, got {cov_item['status']}"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
