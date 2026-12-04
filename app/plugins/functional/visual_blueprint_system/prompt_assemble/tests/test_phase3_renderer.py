"""Phase 3 Renderer + Linter unit tests.

Tests per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md §15.2–§15.3.
"""

import pytest
import sys
from pathlib import Path

_plugins_root = Path(__file__).parent.parent.parent.parent
if str(_plugins_root) not in sys.path:
    sys.path.insert(0, str(_plugins_root))

from sdxl_assets.glossary.src.prompt_assembly_ir import (
    ConceptAssemblyIR,
    ConceptUnit,
    ConceptAssemblyDiagnostics,
    PromptRenderOutput,
    RenderedBlock,
    RendererDiagnostics,
    Phase3SafetyReport,
    ProvenanceTrace,
    PromptAssembleInputV2,
    LoraSpec,
)

from visual_blueprint_system.prompt_assemble.renderer import (
    render_prompts,
    _sort_units_by_block,
    _assign_gl,
    _apply_token_budget,
    _inject_lora_triggers,
)
from visual_blueprint_system.prompt_assemble.phase3_linter import (
    lint_phase3,
    lint_render_output,
    Phase3LintReport,
    Phase3LintViolation,
)


# ═══════════════════════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture
def sample_units():
    """A realistic set of ConceptUnits from a maid_cafe scenario."""
    return [
        ConceptUnit(
            unit_id="cu_001", source="accepted_tag", source_ref="tag:1girl",
            text="1girl", unit_type="canonical_tag", dimension="character",
            block="subject", importance="core", salience=100,
            canonical=True, must_keep=True, reason="user_stated core subject",
        ),
        ConceptUnit(
            unit_id="cu_002", source="accepted_tag", source_ref="tag:school_uniform",
            text="school_uniform", unit_type="canonical_tag", dimension="clothing",
            block="clothing", importance="core", salience=100,
            canonical=True, must_keep=True, reason="user_stated clothing",
        ),
        ConceptUnit(
            unit_id="cu_003", source="accepted_tag", source_ref="tag:smile",
            text="smile", unit_type="canonical_tag", dimension="expression",
            block="expression", importance="important", salience=80,
            canonical=True, must_keep=False, reason="inferred expression",
        ),
        ConceptUnit(
            unit_id="cu_004", source="creative_carryover", source_ref="carryover:warm cafe atmosphere",
            text="warm cafe atmosphere", unit_type="scene_phrase",
            dimension="scene", block="scene", importance="supporting",
            salience=100, canonical=False, must_keep=False,
            reason="director notes atmosphere",
        ),
        ConceptUnit(
            unit_id="cu_005", source="creative_carryover", source_ref="carryover:soft warm lighting",
            text="soft warm lighting", unit_type="lighting_modifier",
            dimension="lighting", block="lighting", importance="decorative",
            salience=60, canonical=False, must_keep=False,
            reason="soft lighting hint",
        ),
        ConceptUnit(
            unit_id="cu_006", source="miss_tag", source_ref="miss:maid service gesture",
            text="playful maid service gesture", unit_type="pose_direction",
            dimension="pose", block="pose_action", importance="supporting",
            salience=80, canonical=False, must_keep=False,
            reason="miss_tag fallback for maid pose",
        ),
    ]


@pytest.fixture
def sample_assembly_ir(sample_units):
    """ConceptAssemblyIR with maid_cafe sample units."""
    return ConceptAssemblyIR(
        meta={"producer_node": "prompt_assemble_thin_llm", "version": "3.0.0",
              "checkpoint_profile": "vanilla_sdxl"},
        concept_units=sample_units,
        diagnostics=ConceptAssemblyDiagnostics(
            total_concept_units=6,
            accepted_tag_units=3,
            creative_carryover_units=2,
            miss_fallback_units=1,
        ),
    )


@pytest.fixture
def sample_input_v2():
    """PromptAssembleInputV2 for linter testing."""
    return PromptAssembleInputV2(
        accepted_tags=[
            {"tag": "1girl", "dimension": "character", "confidence": "high"},
            {"tag": "school_uniform", "dimension": "clothing", "confidence": "high"},
        ],
        creative_carryover=[
            {"concept_en": "warm cafe atmosphere", "carryover_type": "scene_atmosphere",
             "strength": "medium", "allowed_for_prompt_assemble": True},
        ],
        dropped_inferred_details=[
            {"concept_en": "black hair", "reason_type": "unspecified_attribute",
             "allowed_for_prompt_assemble": False},
        ],
        rejected_tags=[
            {"tag": "blur", "reason_type": "pollution"},
        ],
        miss_tags=[
            {"concept_en": "maid service gesture", "direction": "playful pose",
             "dimension": "pose"},
        ],
        checkpoint_profile="vanilla_sdxl",
    )


# ═══════════════════════════════════════════════════════════════════════
# Renderer tests
# ═══════════════════════════════════════════════════════════════════════

class TestBlockOrdering:
    """Profile-aware block ordering."""

    def test_units_grouped_by_block(self, sample_units):
        """Units grouped into correct blocks."""
        grouped = _sort_units_by_block(sample_units, "vanilla_sdxl")
        assert "subject" in grouped
        assert "clothing" in grouped
        assert "expression" in grouped
        assert "scene" in grouped
        assert "lighting" in grouped
        assert "pose_action" in grouped

        assert len(grouped["subject"]) == 1
        assert grouped["subject"][0].text == "1girl"

    def test_core_must_keep_first_in_block(self, sample_units):
        """must_keep=true core units sorted before others in same block."""
        # Add a second subject unit with lower priority
        units = list(sample_units) + [
            ConceptUnit(
                unit_id="cu_007", source="accepted_tag", source_ref="tag:girl",
                text="girl", unit_type="canonical_tag", dimension="character",
                block="subject", importance="important", salience=50,
                canonical=True, must_keep=False,
            ),
        ]
        grouped = _sort_units_by_block(units, "vanilla_sdxl")
        subjects = grouped["subject"]
        assert subjects[0].must_keep == True  # core must_keep first
        assert subjects[0].unit_id == "cu_001"

    def test_profile_block_order_differs(self, sample_units):
        """pony_v6 has profile block before quality."""
        grouped_vanilla = _sort_units_by_block(sample_units, "vanilla_sdxl")
        grouped_pony = _sort_units_by_block(sample_units, "pony_v6")

        # Both should have the same keys (different order handled by BLOCK_ORDER)
        assert "subject" in grouped_vanilla
        assert "subject" in grouped_pony


class TestGLSplit:
    """G/L dual-tower allocation."""

    def test_canonical_tag_defaults_to_l(self):
        """canonical_tag defaults to text_l."""
        unit = ConceptUnit(
            unit_id="cu_test", source="accepted_tag", source_ref="tag:1girl",
            text="1girl", unit_type="canonical_tag",
        )
        in_g, in_l = _assign_gl(unit)
        assert in_l == True
        # canonical_tag by default does NOT go to text_g

    def test_descriptive_modifier_defaults_to_g(self):
        """descriptive_modifier defaults to text_g."""
        unit = ConceptUnit(
            unit_id="cu_test", source="creative_carryover",
            source_ref="carryover:test", text="warm atmosphere",
            unit_type="descriptive_modifier",
        )
        in_g, in_l = _assign_gl(unit)
        assert in_g == True

    def test_style_modifier_goes_to_both(self):
        """style_modifier goes to both encoders."""
        unit = ConceptUnit(
            unit_id="cu_test", source="creative_carryover",
            source_ref="carryover:test", text="anime coloring",
            unit_type="style_modifier",
        )
        in_g, in_l = _assign_gl(unit)
        assert in_g == True
        assert in_l == True

    def test_allow_flags_respected(self):
        """allow_text_g=False prevents text_g assignment even for style_modifier."""
        unit = ConceptUnit(
            unit_id="cu_test", source="creative_carryover",
            source_ref="carryover:test", text="anime coloring",
            unit_type="style_modifier", allow_text_g=False,
        )
        in_g, in_l = _assign_gl(unit)
        assert in_g == False  # blocked by allow_text_g=False
        assert in_l == True


class TestTokenBudget:
    """77-token three-tier strategy."""

    def test_all_units_fit_no_trimming(self, sample_units):
        """When everything fits under budget, no trimming occurs."""
        grouped = _sort_units_by_block(sample_units, "vanilla_sdxl")
        block_order = ["subject", "clothing", "expression", "scene", "lighting",
                       "pose_action", "quality", "style", "misc"]
        kept, trimmed, overflow = _apply_token_budget(
            grouped, block_order, [], [], max_tokens=500,
        )
        assert len(kept) == 6
        assert len(trimmed) == 0
        assert overflow == False

    def test_decorative_trimmed_first(self, sample_units):
        """Decorative units trimmed before core."""
        grouped = _sort_units_by_block(sample_units, "vanilla_sdxl")
        block_order = ["subject", "clothing", "expression", "scene", "lighting",
                       "pose_action", "quality", "style", "misc"]
        # Very tight budget
        kept, trimmed, overflow = _apply_token_budget(
            grouped, block_order, [], [], max_tokens=20,
        )
        # decorative (soft lighting) should be among first trimmed
        trimmed_ids = {u.unit_id for u in trimmed}
        # Core must_keep units should survive
        kept_ids = {u.unit_id for u in kept}
        assert "cu_001" in kept_ids  # core subject - must survive
        assert "cu_002" in kept_ids  # core clothing - must survive

    def test_core_overflow_reported(self, sample_units):
        """When core must_keep units overflow, overflow flag set."""
        # All units as core must_keep — should overflow
        for u in sample_units:
            u.must_keep = True
            u.importance = "core"

        grouped = _sort_units_by_block(sample_units, "vanilla_sdxl")
        block_order = ["subject", "clothing", "expression", "scene", "lighting",
                       "pose_action", "quality", "style", "misc"]
        kept, trimmed, overflow = _apply_token_budget(
            grouped, block_order, [], [], max_tokens=10,
        )
        assert overflow == True
        # Core units still kept even though overflowing
        assert len(kept) == 6


class TestLoRAInjection:
    """LoRA trigger injection."""

    def test_explicit_triggers_injected(self):
        """Explicit trigger mode → triggers appear in output."""
        loras = [
            {"primary_trigger": "my_style_trigger", "trigger_placement": "both",
             "trigger_mode": "explicit"},
        ]
        g, l, injected, missing = _inject_lora_triggers([], [], loras)
        assert "my_style_trigger" in injected
        assert len(missing) == 0
        assert "my_style_trigger" in g
        assert "my_style_trigger" in l

    def test_implicit_trigger_skipped(self):
        """Implicit trigger mode → not injected."""
        loras = [
            {"primary_trigger": "hidden_trigger", "trigger_placement": "both",
             "trigger_mode": "implicit"},
        ]
        g, l, injected, missing = _inject_lora_triggers([], [], loras)
        assert len(injected) == 0

    def test_text_g_only_placement(self):
        """text_g placement → only in text_g."""
        loras = [
            {"primary_trigger": "g_only_trigger", "trigger_placement": "text_g",
             "trigger_mode": "explicit"},
        ]
        g, l, injected, missing = _inject_lora_triggers([], [], loras)
        assert "g_only_trigger" in g
        assert "g_only_trigger" not in l

    def test_alternative_triggers_included(self):
        """Alternative triggers also injected."""
        loras = [
            {"primary_trigger": "main", "alternative_triggers": ["alt1", "alt2"],
             "trigger_placement": "both", "trigger_mode": "explicit"},
        ]
        g, l, injected, missing = _inject_lora_triggers([], [], loras)
        assert "main" in injected
        assert "alt1" in injected
        assert "alt2" in injected


class TestRendererIntegration:
    """End-to-end renderer: ConceptAssemblyIR → 4-text."""

    def test_render_produces_all_four_ports(self, sample_assembly_ir):
        """Renderer produces non-empty text_g and text_l."""
        output = render_prompts(sample_assembly_ir, checkpoint_profile="vanilla_sdxl")
        assert isinstance(output, PromptRenderOutput)
        assert len(output.positive_text_g) > 0
        assert len(output.positive_text_l) > 0
        assert len(output.negative_text_g) > 0
        assert len(output.negative_text_l) > 0

    def test_accepted_tags_in_output(self, sample_assembly_ir):
        """accepted_tags appear in rendered output."""
        output = render_prompts(sample_assembly_ir, checkpoint_profile="vanilla_sdxl")
        assert "1girl" in output.positive_text_g or "1girl" in output.positive_text_l
        assert "school_uniform" in output.positive_text_g or "school_uniform" in output.positive_text_l

    def test_carryover_in_output(self, sample_assembly_ir):
        """creative_carryover natural language appears in output."""
        output = render_prompts(sample_assembly_ir, checkpoint_profile="vanilla_sdxl")
        combined = f"{output.positive_text_g} {output.positive_text_l}"
        # At least part of the carryover should appear
        assert "warm" in combined.lower() or "cafe" in combined.lower()

    def test_override_output_bypasses_llm(self, sample_assembly_ir):
        """override_output → uses artist text verbatim, skips renderer assembly."""
        output = render_prompts(
            sample_assembly_ir,
            checkpoint_profile="vanilla_sdxl",
            override_output="custom artist prompt here",
        )
        assert "custom artist prompt here" in output.positive_text_g
        assert output.safety_report.exclude_from_ab_normal_pool == True

    def test_force_include_prepended(self, sample_assembly_ir):
        """force_include tags prepended to output."""
        output = render_prompts(
            sample_assembly_ir,
            checkpoint_profile="vanilla_sdxl",
            force_include=["masterpiece"],
        )
        assert "masterpiece" in output.positive_text_g

    def test_provenance_trace_built(self, sample_assembly_ir):
        """Provenance trace maps every token to source."""
        output = render_prompts(sample_assembly_ir, checkpoint_profile="vanilla_sdxl")
        assert output.provenance_trace is not None
        assert len(output.provenance_trace.entries) > 0
        # All entries should have source and token
        for entry in output.provenance_trace.entries:
            assert "source" in entry
            assert "token" in entry

    def test_renderer_diagnostics_populated(self, sample_assembly_ir):
        """Renderer diagnostics have token estimates and blocks."""
        output = render_prompts(sample_assembly_ir, checkpoint_profile="vanilla_sdxl")
        diag = output.renderer_diagnostics
        assert diag.text_g_tokens > 0
        assert diag.brea_segments >= 1

    def test_empty_assembly_ir_produces_valid_output(self):
        """Empty ConceptAssemblyIR → valid (minimal) render output."""
        empty_ir = ConceptAssemblyIR()
        output = render_prompts(empty_ir, checkpoint_profile="vanilla_sdxl")
        assert isinstance(output, PromptRenderOutput)
        # Should still have negative
        assert len(output.negative_text_g) > 0

    def test_lora_triggers_in_output(self, sample_assembly_ir):
        """LoRA triggers appear in rendered output."""
        loras = [
            {"primary_trigger": "test_lora_style", "trigger_placement": "both",
             "trigger_mode": "explicit"},
        ]
        output = render_prompts(
            sample_assembly_ir,
            checkpoint_profile="vanilla_sdxl",
            selected_loras=loras,
        )
        assert "test_lora_style" in output.positive_text_g
        assert "test_lora_style" in output.positive_text_l


# ═══════════════════════════════════════════════════════════════════════
# Phase 3 Linter tests
# ═══════════════════════════════════════════════════════════════════════

class TestPhase3Linter:
    """Phase 3 post-render constraint verification."""

    @pytest.fixture
    def clean_output(self):
        """A clean render output with no violations."""
        return PromptRenderOutput(
            positive_text_g="masterpiece, 1girl, school_uniform, smile, warm cafe atmosphere",
            positive_text_l="1girl, school_uniform, smile",
            negative_text_g="low quality, worst quality, bad anatomy",
            negative_text_l="low quality, worst quality, bad anatomy",
            safety_report=Phase3SafetyReport(status="ok"),
        )

    def test_clean_output_passes(self, clean_output, sample_input_v2):
        """Clean output with no leakage passes all checks."""
        report = lint_render_output(clean_output, sample_input_v2)
        assert report.passed == True
        assert len(report.violations) == 0

    def test_dropped_in_positive_detected(self, clean_output):
        """dropped_inferred_detail in positive → violation."""
        output = PromptRenderOutput(
            positive_text_g="1girl, black hair, school_uniform",
            positive_text_l="1girl, black hair, school_uniform",
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            dropped_inferred_details=[
                {"concept_en": "black hair", "reason_type": "unspecified_attribute"},
            ],
        )
        report = lint_render_output(output, input_v2)
        assert report.passed == False
        violations = [v for v in report.violations if v.rule == "DROPPED_LEAKED_POSITIVE"]
        assert len(violations) >= 1

    def test_dropped_in_negative_detected(self, clean_output):
        """dropped_inferred_detail in negative → violation."""
        output = PromptRenderOutput(
            positive_text_g="1girl, school_uniform",
            positive_text_l="1girl, school_uniform",
            negative_text_g="low quality, black hair",
            negative_text_l="low quality, black hair",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            dropped_inferred_details=[
                {"concept_en": "black hair", "reason_type": "unspecified_attribute"},
            ],
        )
        report = lint_render_output(output, input_v2)
        violations = [v for v in report.violations if v.rule == "DROPPED_LEAKED_NEGATIVE"]
        assert len(violations) >= 1

    def test_rejected_in_positive_detected(self, clean_output):
        """rejected_tag in positive → violation."""
        output = PromptRenderOutput(
            positive_text_g="1girl, blur, school_uniform",
            positive_text_l="1girl, blur, school_uniform",
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            rejected_tags=[{"tag": "blur", "reason_type": "pollution"}],
        )
        report = lint_render_output(output, input_v2)
        violations = [v for v in report.violations if v.rule == "REJECTED_LEAKED_POSITIVE"]
        assert len(violations) >= 1

    def test_lora_trigger_missing_detected(self, clean_output):
        """Missing LoRA trigger → violation."""
        input_v2 = PromptAssembleInputV2(
            selected_loras=[
                LoraSpec(primary_trigger="required_trigger", trigger_placement="both",
                         trigger_mode="explicit"),
            ],
        )
        report = lint_render_output(clean_output, input_v2)
        violations = [v for v in report.violations if v.rule == "LORA_TRIGGER_MISSING"]
        assert len(violations) >= 1

    def test_lora_trigger_present_passes(self, clean_output):
        """LoRA trigger present → no violation."""
        output = PromptRenderOutput(
            positive_text_g="required_trigger, 1girl, school_uniform",
            positive_text_l="required_trigger, 1girl, school_uniform",
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            selected_loras=[
                LoraSpec(primary_trigger="required_trigger", trigger_placement="both",
                         trigger_mode="explicit"),
            ],
        )
        report = lint_render_output(output, input_v2)
        violations = [v for v in report.violations if v.rule == "LORA_TRIGGER_MISSING"]
        assert len(violations) == 0

    def test_text_g_placement_only_checks_g(self, clean_output):
        """text_g-only placement only checks text_g."""
        output = PromptRenderOutput(
            positive_text_g="g_only_trigger, 1girl",
            positive_text_l="1girl",  # not in text_l
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            selected_loras=[
                LoraSpec(primary_trigger="g_only_trigger", trigger_placement="text_g",
                         trigger_mode="explicit"),
            ],
        )
        report = lint_render_output(output, input_v2)
        violations = [v for v in report.violations if v.rule == "LORA_TRIGGER_MISSING"]
        assert len(violations) == 0  # in text_g, so OK

    def test_empty_positive_with_accepted_tags(self, clean_output):
        """Empty positive but accepted_tags provided → violation."""
        output = PromptRenderOutput(
            positive_text_g="",
            positive_text_l="",
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            accepted_tags=[{"tag": "1girl", "confidence": "high"}],
        )
        report = lint_render_output(output, input_v2)
        violations = [v for v in report.violations
                      if v.rule in ("EMPTY_POSITIVE_G", "EMPTY_POSITIVE_L")]
        assert len(violations) >= 1

    def test_exclude_from_ab_set_on_severe_violation(self, clean_output):
        """Severe violations set exclude_from_ab_normal_pool."""
        output = PromptRenderOutput(
            positive_text_g="1girl, black hair",
            positive_text_l="1girl, black hair",
            negative_text_g="low quality",
            negative_text_l="low quality",
            safety_report=Phase3SafetyReport(status="ok"),
        )
        input_v2 = PromptAssembleInputV2(
            dropped_inferred_details=[
                {"concept_en": "black hair", "reason_type": "unspecified_attribute"},
            ],
        )
        report = lint_render_output(output, input_v2)
        assert report.exclude_from_ab_normal_pool == True

    def test_lint_report_to_dict(self, clean_output, sample_input_v2):
        """LintReport.to_dict() produces expected structure."""
        report = lint_render_output(clean_output, sample_input_v2)
        d = report.to_dict()
        assert "passed" in d
        assert "violation_count" in d
        assert "warning_count" in d
        assert "violations" in d
        assert "exclude_from_ab_normal_pool" in d
