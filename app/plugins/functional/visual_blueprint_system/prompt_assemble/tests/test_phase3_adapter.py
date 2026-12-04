"""Phase 3 Adapter unit tests — TagReviewIRV2 → PromptAssembleInputV2.

Tests per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md §15.1.
"""

import pytest
import sys
from pathlib import Path

# Ensure sdxl_family is importable
_plugins_root = Path(__file__).parent.parent.parent.parent
if str(_plugins_root) not in sys.path:
    sys.path.insert(0, str(_plugins_root))

from sdxl_assets.glossary.src.tag_review_ir import (
    TagReviewIRV2, TagReviewIRMetaV2,
    AcceptedTagV2, RejectedTagV2, MissTagV2,
    CreativeCarryover, DroppedInferredDetail, UncertainTagV2,
    CoverageAuditEntry, DiagnosticsV2,
)
from sdxl_assets.glossary.src.tagreviewir_to_promptassemble_adapter import (
    TagReviewIRToPromptAssembleAdapter,
)
from sdxl_assets.glossary.src.prompt_assembly_ir import (
    PromptAssembleInputV2,
)


class TestTagReviewIRToPromptAssembleAdapter:
    """Adapter: TagReviewIRV2.2 → PromptAssembleInputV2."""

    @pytest.fixture
    def adapter(self):
        return TagReviewIRToPromptAssembleAdapter()

    @pytest.fixture
    def sample_tagreview_v2(self):
        """A minimal but realistic TagReviewIRV2 with all five channels."""
        return TagReviewIRV2(
            meta=TagReviewIRMetaV2(
                version="2.2.0",
                checkpoint_profile="vanilla_sdxl",
            ),
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="high",
                              covers_concept_ids=["kc_001"], reason="user_stated core"),
                AcceptedTagV2(tag="school_uniform", source="retrieved_candidate",
                              dimension="clothing", confidence="high",
                              covers_concept_ids=["kc_005"], reason="user_stated clothing"),
                AcceptedTagV2(tag="smile", source="retrieved_candidate",
                              dimension="expression", confidence="medium",
                              covers_concept_ids=["kc_004"], reason="inferred expression"),
            ],
            rejected_tags=[
                RejectedTagV2(tag="blur", reason_type="pollution",
                              reason="SDXL pollution word", related_concept_ids=["kc_007"]),
            ],
            miss_tags=[
                MissTagV2(concept_cn="女仆营业动作", concept_en="maid service gesture",
                          dimension="pose", source_concept_id="kc_003",
                          direction="playful customer-service pose",
                          tool_attempted=True, tool_result="not_found"),
            ],
            creative_carryover=[
                CreativeCarryover(
                    concept_cn="温馨咖啡店氛围", concept_en="warm cafe atmosphere",
                    dimension="scene", source="panoramic_narrative",
                    carryover_type="scene_atmosphere", strength="medium",
                    reason="director notes atmosphere",
                ),
                CreativeCarryover(
                    concept_cn="柔和暖光", concept_en="soft warm lighting",
                    dimension="lighting", source="panoramic_narrative",
                    carryover_type="lighting_hint", strength="soft",
                ),
            ],
            dropped_inferred_details=[
                DroppedInferredDetail(
                    concept_cn="黑发", concept_en="black hair",
                    dimension="character", reason_type="unspecified_attribute",
                    reason="user did not specify hair color",
                ),
            ],
            uncertain_tags=[
                UncertainTagV2(tag_or_concept="maid_bun", reason="ambiguous hairstyle",
                               tool_status="uncertain"),
            ],
            coverage_audit=[
                CoverageAuditEntry(concept_id="kc_001", text_cn="年轻学生女孩",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["1girl"]),
                CoverageAuditEntry(concept_id="kc_003", text_cn="标志性女仆营业动作",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="missing_no_canonical"),
            ],
            diagnostics=DiagnosticsV2(
                exclude_from_ab_normal_pool=False,
                exclude_reasons=[],
            ),
        )

    def test_accepted_tags_mapped(self, adapter, sample_tagreview_v2):
        """Each AcceptedTagV2 → entry in accepted_tags."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.accepted_tags) == 3
        assert result.accepted_tags[0]["tag"] == "1girl"
        assert result.accepted_tags[0]["dimension"] == "character"
        assert result.accepted_tags[0]["confidence"] == "high"
        assert result.accepted_tags[0]["covers_concept_ids"] == ["kc_001"]

    def test_rejected_tags_mapped(self, adapter, sample_tagreview_v2):
        """Each RejectedTagV2 → entry in rejected_tags with reason."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.rejected_tags) == 1
        assert result.rejected_tags[0]["tag"] == "blur"
        assert result.rejected_tags[0]["reason_type"] == "pollution"

    def test_miss_tags_preserve_direction(self, adapter, sample_tagreview_v2):
        """MissTagV2 direction is preserved, not fabricated as canonical."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.miss_tags) == 1
        assert result.miss_tags[0]["concept_en"] == "maid service gesture"
        assert "direction" in result.miss_tags[0]
        assert result.miss_tags[0]["tool_result"] == "not_found"

    def test_creative_carryover_mapped(self, adapter, sample_tagreview_v2):
        """All creative_carryover items mapped with type + strength."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.creative_carryover) == 2
        cc_types = {cc["carryover_type"] for cc in result.creative_carryover}
        assert "scene_atmosphere" in cc_types
        assert "lighting_hint" in cc_types

    def test_dropped_inferred_details_mapped(self, adapter, sample_tagreview_v2):
        """DroppedInferredDetail → forbidden with allowed_for_prompt_assemble=False."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.dropped_inferred_details) == 1
        assert result.dropped_inferred_details[0]["concept_en"] == "black hair"
        assert result.dropped_inferred_details[0]["allowed_for_prompt_assemble"] == False

    def test_uncertain_tags_to_diagnostics(self, adapter, sample_tagreview_v2):
        """uncertain_tags → diagnostics only, can still be inspected."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.uncertain_tags) == 1
        assert result.uncertain_tags[0]["tag_or_concept"] == "maid_bun"

    def test_coverage_audit_mapped(self, adapter, sample_tagreview_v2):
        """coverage_audit entries preserve must_cover and status."""
        result = adapter.adapt(sample_tagreview_v2)
        assert len(result.coverage_audit) == 2
        must_covers = [ca for ca in result.coverage_audit if ca["must_cover"]]
        assert len(must_covers) == 2
        assert must_covers[0]["status"] == "covered_by_accepted_tag"

    def test_diagnostics_propagated(self, adapter, sample_tagreview_v2):
        """DiagnosticsV2 exclude_from_ab_normal_pool propagates."""
        result = adapter.adapt(sample_tagreview_v2)
        assert result.diagnostics["exclude_from_ab_normal_pool"] == False
        assert result.diagnostics["exclude_reasons"] == []

    def test_empty_tagreview_v2_produces_valid_input(self, adapter):
        """Empty TagReviewIRV2 → valid (empty) PromptAssembleInputV2."""
        empty = TagReviewIRV2()
        result = adapter.adapt(empty)
        assert isinstance(result, PromptAssembleInputV2)
        assert len(result.accepted_tags) == 0
        assert len(result.creative_carryover) == 0
        assert len(result.dropped_inferred_details) == 0
        assert len(result.rejected_tags) == 0
        assert len(result.miss_tags) == 0

    def test_checkpoint_profile_propagates(self, adapter, sample_tagreview_v2):
        """checkpoint_profile from TagReviewIRV2 meta propagates."""
        result = adapter.adapt(sample_tagreview_v2, checkpoint_profile="pony_v6")
        assert result.checkpoint_profile == "pony_v6"

    def test_force_constraints_propagate(self, adapter, sample_tagreview_v2):
        """force_include / force_exclude / force_replace propagate."""
        result = adapter.adapt(
            sample_tagreview_v2,
            force_include=["masterpiece"],
            force_exclude=["worst quality"],
            force_replace={"old_tag": "new_tag"},
        )
        assert "masterpiece" in result.force_include
        assert "worst quality" in result.force_exclude
        assert result.force_replace == {"old_tag": "new_tag"}

    def test_override_output_propagates(self, adapter, sample_tagreview_v2):
        """override_output propagates."""
        result = adapter.adapt(
            sample_tagreview_v2,
            override_output="custom hand-edited prompt text",
        )
        assert result.override_output == "custom hand-edited prompt text"

    def test_lora_specs_converted(self, adapter, sample_tagreview_v2):
        """LoRA dicts converted to LoraSpec objects."""
        loras = [
            {
                "asset_id": "lora_001",
                "name": "Test LoRA",
                "primary_trigger": "test_trigger",
                "trigger_placement": "both",
                "trigger_mode": "explicit",
                "semantic_role": "style",
                "weight": 0.8,
            },
        ]
        result = adapter.adapt(sample_tagreview_v2, selected_loras=loras)
        assert len(result.selected_loras) == 1
        lora = result.selected_loras[0]
        assert lora.primary_trigger == "test_trigger"
        assert lora.trigger_placement == "both"

    def test_director_notes_extracted(self, adapter, sample_tagreview_v2):
        """Blueprint director_notes extracted into PromptAssembleInputV2."""
        blueprint = {
            "dimension_narratives": {
                "director_notes": {
                    "visual_premise": "A cozy cafe interior",
                    "emotional_thesis": "Warmth and playfulness",
                    "tension": "none",
                    "restraint": "Avoid photorealism",
                }
            }
        }
        result = adapter.adapt(sample_tagreview_v2, blueprint=blueprint)
        assert result.director_notes["visual_premise"] == "A cozy cafe interior"
        assert result.director_notes["emotional_thesis"] == "Warmth and playfulness"
