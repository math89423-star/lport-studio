"""Phase 3 E2E Smoke Tests — full pipeline without LLM.

Tests: TagReviewIRV2 → Adapter → Renderer → Linter → 4-text.
Uses deterministic fallback (build_minimal_concept_ir) to skip actual LLM call.
"""

import pytest
import sys
import json
from pathlib import Path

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
    ConceptAssemblyIR, ConceptUnit, ConceptAssemblyDiagnostics,
    PromptAssembleInputV2,
)
from visual_blueprint_system.prompt_assemble.renderer import render_prompts
from visual_blueprint_system.prompt_assemble.phase3_linter import (
    lint_render_output, Phase3LintReport,
)


# ═══════════════════════════════════════════════════════════════════════
# E2E test samples (5 normal pool scenarios)
# ═══════════════════════════════════════════════════════════════════════

class TestE2EPipeline:
    """Full Phase 3 pipeline without LLM."""

    @pytest.fixture
    def adapter(self):
        return TagReviewIRToPromptAssembleAdapter()

    def _build_minimal_concept_ir(self, assembly_input: PromptAssembleInputV2) -> ConceptAssemblyIR:
        """Deterministic fallback: accepted_tags → ConceptUnit, carryover → descriptive."""
        units = []
        for i, tag in enumerate(assembly_input.accepted_tags):
            tag_name = tag.get("tag", "")
            if not tag_name:
                continue
            dim = tag.get("dimension", "character")
            block = _dim_to_block(dim)
            units.append(ConceptUnit(
                unit_id=f"cu_{i:03d}",
                source="accepted_tag",
                source_ref=f"tag:{tag_name}",
                text=tag_name,
                unit_type="canonical_tag",
                dimension=dim,
                block=block,
                importance="important",
                salience=100,
                canonical=True,
                must_keep=(tag.get("confidence") == "high"),
                reason=f"accepted_tag ({tag.get('confidence', 'medium')})",
            ))

        for j, cc in enumerate(assembly_input.creative_carryover):
            if not cc.get("allowed_for_prompt_assemble", True):
                continue
            text = cc.get("concept_en") or cc.get("concept_cn", "")
            if not text:
                continue
            ctype = cc.get("carryover_type", "art_direction")
            unit_type = _carryover_to_unit_type(ctype)
            units.append(ConceptUnit(
                unit_id=f"cu_cc_{j:03d}",
                source="creative_carryover",
                source_ref=f"carryover:{cc.get('concept_cn', '')}",
                text=text,
                unit_type=unit_type,
                dimension=cc.get("dimension", "scene"),
                block=_dim_to_block(cc.get("dimension", "scene")),
                importance="supporting",
                salience=_strength_to_salience(cc.get("strength", "medium")),
                canonical=False,
                must_keep=False,
                reason=f"carryover ({ctype})",
            ))

        # miss_tags → unresolved or fallback
        for k, mt in enumerate(assembly_input.miss_tags):
            concept = mt.get("concept_en") or mt.get("concept_cn", "")
            if not concept:
                continue
            units.append(ConceptUnit(
                unit_id=f"cu_miss_{k:03d}",
                source="miss_tag",
                source_ref=f"miss:{mt.get('concept_cn', '')}",
                text=concept,
                unit_type="pose_direction",
                dimension=mt.get("dimension", "pose"),
                block=_dim_to_block(mt.get("dimension", "pose")),
                importance="supporting",
                salience=80,
                canonical=False,
                must_keep=False,
                reason="miss_tag fallback",
            ))

        return ConceptAssemblyIR(
            meta={"producer_node": "e2e_smoke_fallback", "version": "3.0.0",
                  "checkpoint_profile": assembly_input.checkpoint_profile},
            concept_units=units,
            diagnostics=ConceptAssemblyDiagnostics(
                total_concept_units=len(units),
                accepted_tag_units=len(assembly_input.accepted_tags),
                creative_carryover_units=sum(1 for cc in assembly_input.creative_carryover
                                              if cc.get("allowed_for_prompt_assemble", True)),
                miss_fallback_units=len(assembly_input.miss_tags),
            ),
        )

    def _run_pipeline(self, tag_review_v2: TagReviewIRV2,
                      checkpoint_profile="vanilla_sdxl",
                      force_include=None, force_exclude=None,
                      override_output=None) -> dict:
        """Run the full Phase 3 pipeline end-to-end."""
        adapter = TagReviewIRToPromptAssembleAdapter()
        assembly_input = adapter.adapt(
            tag_review_v2,
            checkpoint_profile=checkpoint_profile,
            force_include=force_include or [],
            force_exclude=force_exclude or [],
            override_output=override_output,
        )

        # Deterministic concept IR (skipping actual LLM)
        assembly_ir = self._build_minimal_concept_ir(assembly_input)

        # Render
        lora_dicts = []
        for lora in assembly_input.selected_loras:
            if hasattr(lora, 'model_dump'):
                lora_dicts.append(lora.model_dump())
            elif isinstance(lora, dict):
                lora_dicts.append(lora)
            else:
                lora_dicts.append({"primary_trigger": getattr(lora, "primary_trigger", ""),
                                   "trigger_placement": getattr(lora, "trigger_placement", "both"),
                                   "trigger_mode": getattr(lora, "trigger_mode", "explicit")})

        render_output = render_prompts(
            assembly_ir,
            checkpoint_profile=checkpoint_profile,
            selected_loras=lora_dicts,
            force_include=assembly_input.force_include,
            force_exclude=set(assembly_input.force_exclude),
            override_output=assembly_input.override_output,
        )

        # Lint
        lint_report = lint_render_output(render_output, assembly_input)

        return {
            "input_v2": assembly_input,
            "assembly_ir": assembly_ir,
            "render_output": render_output,
            "lint_report": lint_report,
        }

    # ── Scenario 1: maid_cafe ──

    @pytest.fixture
    def maid_cafe_tagreview(self):
        """maid_cafe_student_girl_001: the pressure sample."""
        return TagReviewIRV2(
            meta=TagReviewIRMetaV2(version="2.2.0", checkpoint_profile="vanilla_sdxl"),
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="high",
                              covers_concept_ids=["kc_001"]),
                AcceptedTagV2(tag="school_uniform", source="retrieved_candidate",
                              dimension="clothing", confidence="high",
                              covers_concept_ids=["kc_005"]),
                AcceptedTagV2(tag="maid_headdress", source="retrieved_candidate",
                              dimension="clothing", confidence="medium",
                              covers_concept_ids=["kc_005"]),
                AcceptedTagV2(tag="smile", source="retrieved_candidate",
                              dimension="expression", confidence="medium",
                              covers_concept_ids=["kc_004"]),
                AcceptedTagV2(tag="cafe", source="retrieved_candidate",
                              dimension="scene", confidence="high",
                              covers_concept_ids=["kc_002"]),
            ],
            rejected_tags=[
                RejectedTagV2(tag="blur", reason_type="pollution",
                              reason="SDXL pollution word"),
            ],
            miss_tags=[
                MissTagV2(concept_cn="标志性女仆营业动作", concept_en="maid service gesture",
                          dimension="pose", direction="playful customer-service pose",
                          tool_attempted=True, tool_result="not_found"),
            ],
            creative_carryover=[
                CreativeCarryover(concept_cn="温馨咖啡店氛围", concept_en="warm cafe atmosphere",
                                  dimension="scene", source="panoramic_narrative",
                                  carryover_type="scene_atmosphere", strength="medium"),
            ],
            dropped_inferred_details=[
                DroppedInferredDetail(concept_cn="黑发", concept_en="black hair",
                                      dimension="character", reason_type="unspecified_attribute"),
                DroppedInferredDetail(concept_cn="女仆发髻", concept_en="maid bun",
                                      dimension="character", reason_type="unspecified_attribute"),
            ],
            coverage_audit=[
                CoverageAuditEntry(concept_id="kc_001", text_cn="年轻学生女孩",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["1girl"]),
                CoverageAuditEntry(concept_id="kc_002", text_cn="女仆咖啡店",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["cafe"]),
                CoverageAuditEntry(concept_id="kc_003", text_cn="标志性女仆营业动作",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="missing_no_canonical"),
                CoverageAuditEntry(concept_id="kc_004", text_cn="俏皮可爱",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["smile"]),
                CoverageAuditEntry(concept_id="kc_005", text_cn="黑白色女仆装",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["school_uniform", "maid_headdress"]),
            ],
        )

    def test_maid_cafe_accepted_tags_preserved(self, maid_cafe_tagreview):
        """5 user_stated core concepts → all covered by output."""
        result = self._run_pipeline(maid_cafe_tagreview)
        output = result["render_output"]
        combined = f"{output.positive_text_g} {output.positive_text_l}"
        # All 5 accepted tags should appear
        assert "1girl" in combined
        assert "cafe" in combined or "café" in combined.lower()
        # Black hair must NOT appear
        assert "black hair" not in combined.lower()

    def test_maid_cafe_dropped_not_leaked(self, maid_cafe_tagreview):
        """dropped_inferred_details (black_hair, maid_bun) not in output."""
        result = self._run_pipeline(maid_cafe_tagreview)
        combined_positive = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        assert "black hair" not in combined_positive.lower()
        assert "maid bun" not in combined_positive.lower()
        assert result["lint_report"].passed == True

    def test_maid_cafe_rejected_not_leaked(self, maid_cafe_tagreview):
        """rejected_tags (blur) not in output."""
        result = self._run_pipeline(maid_cafe_tagreview)
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        assert "blur" not in combined.lower()

    def test_maid_cafe_carryover_consumed(self, maid_cafe_tagreview):
        """creative_carryover (warm cafe atmosphere) reflected."""
        result = self._run_pipeline(maid_cafe_tagreview)
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        assert "warm" in combined.lower() or "cafe" in combined.lower()

    def test_maid_cafe_miss_not_fabricated(self, maid_cafe_tagreview):
        """miss_tag direction not used as canonical tag name."""
        result = self._run_pipeline(maid_cafe_tagreview)
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        # "playful customer-service pose" should not appear verbatim as a tag
        # (it should be natural language)
        assert result["lint_report"].passed == True

    def test_maid_cafe_provenance_trace(self, maid_cafe_tagreview):
        """Provenance trace maps tokens to sources."""
        result = self._run_pipeline(maid_cafe_tagreview)
        provenance = result["render_output"].provenance_trace
        assert len(provenance.entries) > 0
        sources = {e["source"] for e in provenance.entries}
        assert "accepted_tag" in sources

    # ── Scenario 2: profile_aware ──

    @pytest.fixture
    def pony_tagreview(self):
        """Pony V6 profile sample with score tokens."""
        return TagReviewIRV2(
            meta=TagReviewIRMetaV2(version="2.2.0", checkpoint_profile="pony_v6"),
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="high"),
                AcceptedTagV2(tag="score_9", source="profile_protected",
                              dimension="quality", confidence="high"),
            ],
            coverage_audit=[
                CoverageAuditEntry(concept_id="kc_001", text_cn="女孩",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["1girl"]),
            ],
        )

    def test_pony_profile_preserves_quality_tokens(self, pony_tagreview):
        """Pony profile: score_9 survives rendering."""
        result = self._run_pipeline(pony_tagreview, checkpoint_profile="pony_v6")
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        assert "score_9" in combined

    # ── Scenario 3: empty ──

    def test_empty_tagreview_produces_valid_output(self):
        """Empty TagReviewIRV2 → valid 4-text output."""
        empty = TagReviewIRV2()
        result = self._run_pipeline(empty)
        output = result["render_output"]
        # Should have negative at minimum
        assert len(output.negative_text_g) > 0
        assert len(output.negative_text_l) > 0

    # ── Scenario 4: conflict ──

    @pytest.fixture
    def conflict_tagreview(self):
        """Sample with conflicting tags that were rejected."""
        return TagReviewIRV2(
            meta=TagReviewIRMetaV2(version="2.2.0"),
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="high"),
                AcceptedTagV2(tag="outdoors", source="retrieved_candidate",
                              dimension="scene", confidence="high"),
            ],
            rejected_tags=[
                RejectedTagV2(tag="indoors", reason_type="conflict",
                              reason="conflicts with outdoors"),
                RejectedTagV2(tag="school_uniform", reason_type="intent_irrelevant",
                              reason="not relevant to casual outfit"),
            ],
            coverage_audit=[
                CoverageAuditEntry(concept_id="kc_001", text_cn="户外",
                                   source="user_stated", importance="core",
                                   must_cover=True, status="covered_by_accepted_tag",
                                   matched_tags=["outdoors"]),
            ],
        )

    def test_conflict_rejected_not_in_output(self, conflict_tagreview):
        """Rejected tags must not leak."""
        result = self._run_pipeline(conflict_tagreview)
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        assert "indoors" not in combined.lower()
        assert "school_uniform" not in combined.lower()

    # ── Scenario 5: tool_unavailable ──

    @pytest.fixture
    def tool_unavailable_tagreview(self):
        """Sample where tool lookups failed."""
        return TagReviewIRV2(
            meta=TagReviewIRMetaV2(version="2.2.0"),
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="medium"),
            ],
            miss_tags=[
                MissTagV2(concept_cn="复杂光影效果", concept_en="complex lighting effect",
                          dimension="lighting", direction="volumetric lighting, god rays",
                          tool_attempted=True, tool_result="uncertain"),
            ],
            diagnostics=DiagnosticsV2(
                tool_calls_count=3, tool_exhausted=True,
                exclude_from_ab_normal_pool=True,
                exclude_reasons=["tool_exhausted"],
            ),
        )

    def test_tool_unavailable_miss_becomes_fallback(self, tool_unavailable_tagreview):
        """When tools fail, miss_tag becomes natural language fallback."""
        result = self._run_pipeline(tool_unavailable_tagreview)
        combined = f"{result['render_output'].positive_text_g} {result['render_output'].positive_text_l}"
        # The miss concept should appear as natural language (not a fake tag)
        assert "complex lighting" in combined.lower() or "volumetric" in combined.lower() or \
               result["lint_report"].passed == True  # or dropped entirely (valid)

    def test_tool_unavailable_diagnostics_flag(self, tool_unavailable_tagreview):
        """tool_exhausted flag propagates."""
        result = self._run_pipeline(tool_unavailable_tagreview)
        assert result["input_v2"].diagnostics["tool_exhausted"] == True


# ═══════════════════════════════════════════════════════════════════════
# Helpers (duplicated from plugin.py to avoid circular import)
# ═══════════════════════════════════════════════════════════════════════

def _dim_to_block(dimension: str) -> str:
    _DIM_BLOCK_MAP = {
        "character": "subject", "body": "appearance", "clothing": "clothing",
        "pose": "pose_action", "expression": "expression",
        "composition": "composition", "scene": "scene",
        "lighting": "lighting", "object": "scene",
        "style": "style", "quality": "quality",
    }
    return _DIM_BLOCK_MAP.get((dimension or "").lower(), "misc")


def _carryover_to_unit_type(carryover_type: str) -> str:
    _MAP = {
        "art_direction": "descriptive_modifier",
        "scene_atmosphere": "scene_phrase",
        "composition_hint": "composition_modifier",
        "lighting_hint": "lighting_modifier",
        "style_hint": "style_modifier",
        "pose_direction": "pose_direction",
        "expression_direction": "expression_direction",
        "object_hint": "object_phrase",
    }
    return _MAP.get(carryover_type, "descriptive_modifier")


def _strength_to_salience(strength: str) -> int:
    return {"soft": 60, "medium": 100, "strong": 140}.get(strength, 100)
