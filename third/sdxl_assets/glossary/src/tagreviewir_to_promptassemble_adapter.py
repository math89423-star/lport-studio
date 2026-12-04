"""TagReviewIRV2 → PromptAssembleInputV2 adapter.

Phase 3 field consumption rules per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md §2:

    accepted_tags        → canonical concept units → positive prompt tags
    creative_carryover   → natural-language assembly hints → descriptive concept units
    dropped_inferred_details → forbidden_assembly_choices (blocked from positive + negative)
    rejected_tags        → forbidden_positive_concepts (blocked from positive only)
    miss_tags            → unresolved_concepts / fallback_directions
    uncertain_tags       → diagnostics only (not for prompt)
"""

from __future__ import annotations

from typing import Dict, List, Optional, Any

from .tag_review_ir import TagReviewIRV2
from .prompt_assembly_ir import (
    PromptAssembleInputV2,
    LoraSpec,
)


class TagReviewIRToPromptAssembleAdapter:
    """Convert TagReviewIRV2.2 output → PromptAssembleInputV2.

    This adapter translates the coverage-first concept auditor output into the
    structured input that PromptAssemble Phase 3 (thin LLM + renderer) consumes.

    Field mapping:
        accepted_tags          → PromptAssembleInputV2.accepted_tags
        creative_carryover     → PromptAssembleInputV2.creative_carryover
        dropped_inferred_details → PromptAssembleInputV2.dropped_inferred_details
        rejected_tags          → PromptAssembleInputV2.rejected_tags
        miss_tags              → PromptAssembleInputV2.miss_tags
        uncertain_tags         → PromptAssembleInputV2.uncertain_tags
        coverage_audit         → PromptAssembleInputV2.coverage_audit
        diagnostics            → PromptAssembleInputV2.diagnostics
    """

    def adapt(
        self,
        tag_review_v2: TagReviewIRV2,
        blueprint: Optional[dict] = None,
        raw_intent: str = "",
        checkpoint_profile: str = "vanilla_sdxl",
        selected_loras: Optional[List[dict]] = None,
        force_include: Optional[List[str]] = None,
        force_exclude: Optional[List[str]] = None,
        force_replace: Optional[dict] = None,
        override_output: Optional[str] = None,
        language: str = "en",
        positive_word_budget_min: int = 120,
        positive_word_budget_max: int = 260,
    ) -> PromptAssembleInputV2:
        """Convert TagReviewIRV2 → PromptAssembleInputV2.

        Args:
            tag_review_v2: TagReviewIR v2.2.0 output from LLM-1.
            blueprint: VisualBlueprintIR dict for evidence backfill and director_notes.
            raw_intent: Original user intent text.
            checkpoint_profile: Target checkpoint profile name.
            selected_loras: List of AssetCard dicts for LoRA specs.
            force_include: Artist-mandated include tags.
            force_exclude: Artist-mandated exclude tags.
            force_replace: Artist-mandated tag replacements.
            override_output: Artist hand-edited final text (highest priority).
            language: Output language.
            positive_word_budget_min: Min words for positive prompt.
            positive_word_budget_max: Max words for positive prompt.

        Returns:
            PromptAssembleInputV2 ready for thin LLM consumption.
        """
        blueprint = blueprint or {}

        # ── 1. Map accepted_tags (direct dict pass-through) ──
        accepted_tags = [
            {
                "tag": at.tag,
                "dimension": at.dimension,
                "confidence": at.confidence,
                "source": at.source,
                "covers_concept_ids": at.covers_concept_ids,
                "reason": at.reason,
            }
            for at in (tag_review_v2.accepted_tags or [])
        ]

        # ── 2. Map creative_carryover ──
        creative_carryover = [
            {
                "concept_cn": cc.concept_cn,
                "concept_en": cc.concept_en,
                "dimension": cc.dimension,
                "source": cc.source,
                "source_concept_id": cc.source_concept_id,
                "carryover_type": cc.carryover_type,
                "canonical_tag_required": cc.canonical_tag_required,
                "allowed_for_prompt_assemble": cc.allowed_for_prompt_assemble,
                "strength": cc.strength,
                "reason": cc.reason,
            }
            for cc in (tag_review_v2.creative_carryover or [])
        ]

        # ── 3. Map dropped_inferred_details → forbidden_assembly_choices ──
        dropped_inferred_details = [
            {
                "concept_cn": dd.concept_cn,
                "concept_en": dd.concept_en,
                "dimension": dd.dimension,
                "source_concept_id": dd.source_concept_id,
                "reason_type": dd.reason_type,
                "reason": dd.reason,
                "allowed_for_prompt_assemble": dd.allowed_for_prompt_assemble,
            }
            for dd in (tag_review_v2.dropped_inferred_details or [])
        ]

        # ── 4. Map rejected_tags → forbidden_positive_concepts ──
        rejected_tags = [
            {
                "tag": rt.tag,
                "reason_type": rt.reason_type,
                "reason": rt.reason,
                "related_concept_ids": rt.related_concept_ids,
            }
            for rt in (tag_review_v2.rejected_tags or [])
        ]

        # ── 5. Map miss_tags → unresolved concepts with tool provenance ──
        miss_tags = [
            {
                "concept_cn": mt.concept_cn,
                "concept_en": mt.concept_en,
                "dimension": mt.dimension,
                "source_concept_id": mt.source_concept_id,
                "direction": mt.direction,
                "tool_attempted": mt.tool_attempted,
                "tool_result": mt.tool_result,
                "reason": mt.reason,
            }
            for mt in (tag_review_v2.miss_tags or [])
        ]

        # ── 6. Map uncertain_tags → diagnostics only ──
        uncertain_tags = [
            {
                "tag_or_concept": ut.tag_or_concept,
                "reason": ut.reason,
                "tool_status": ut.tool_status,
            }
            for ut in (tag_review_v2.uncertain_tags or [])
        ]

        # ── 7. Map coverage_audit ──
        coverage_audit = [
            {
                "concept_id": ca.concept_id,
                "text_cn": ca.text_cn,
                "source": ca.source,
                "importance": ca.importance,
                "must_cover": ca.must_cover,
                "status": ca.status,
                "matched_tags": ca.matched_tags,
                "note": ca.note,
            }
            for ca in (tag_review_v2.coverage_audit or [])
        ]

        # ── 8. Map diagnostics ──
        diag = tag_review_v2.diagnostics or {}
        diagnostics = {
            "verification_uncertain": getattr(diag, "verification_uncertain", False),
            "tool_calls_count": getattr(diag, "tool_calls_count", 0),
            "tool_exhausted": getattr(diag, "tool_exhausted", False),
            "sdxl_pollution_found": getattr(diag, "sdxl_pollution_found", []),
            "exclude_from_ab_normal_pool": getattr(diag, "exclude_from_ab_normal_pool", False),
            "exclude_reasons": getattr(diag, "exclude_reasons", []),
            "tool_trace_consistency": getattr(diag, "tool_trace_consistency", True),
            "tool_budget_violation_count": getattr(diag, "tool_budget_violation_count", 0),
        }

        # ── 9. Extract blueprint passthrough + director_notes ──
        blueprint_passthrough = blueprint.get("passthrough", {}) if isinstance(blueprint, dict) else {}
        director_notes_raw = (
            blueprint.get("dimension_narratives", {})
            .get("director_notes", {})
            if isinstance(blueprint, dict)
            else {}
        )
        director_notes = {
            "visual_premise": director_notes_raw.get("visual_premise", "") if isinstance(director_notes_raw, dict) else "",
            "emotional_thesis": director_notes_raw.get("emotional_thesis", "") if isinstance(director_notes_raw, dict) else "",
            "tension": director_notes_raw.get("tension", "") if isinstance(director_notes_raw, dict) else "",
            "restraint": director_notes_raw.get("restraint", "") if isinstance(director_notes_raw, dict) else "",
        }

        # ── 10. Convert LoRA specs ──
        lora_specs = []
        for lora in (selected_loras or []):
            lora_specs.append(LoraSpec(
                asset_id=lora.get("asset_id", ""),
                name=lora.get("name", ""),
                primary_trigger=lora.get("primary_trigger", ""),
                alternative_triggers=lora.get("alternative_triggers", []),
                trigger_placement=lora.get("trigger_placement", "both"),
                trigger_mode=lora.get("trigger_mode", "explicit"),
                semantic_role=lora.get("semantic_role", "style"),
                concept_tags=lora.get("concept_tags", []),
                weight=float(lora.get("weight", 1.0)),
            ))

        return PromptAssembleInputV2(
            accepted_tags=accepted_tags,
            creative_carryover=creative_carryover,
            dropped_inferred_details=dropped_inferred_details,
            rejected_tags=rejected_tags,
            miss_tags=miss_tags,
            uncertain_tags=uncertain_tags,
            coverage_audit=coverage_audit,
            diagnostics=diagnostics,
            raw_intent=raw_intent,
            blueprint_passthrough=blueprint_passthrough,
            director_notes=director_notes,
            selected_loras=lora_specs,
            checkpoint_profile=checkpoint_profile,
            language=language,
            positive_word_budget_min=positive_word_budget_min,
            positive_word_budget_max=positive_word_budget_max,
            force_include=force_include or [],
            force_exclude=force_exclude or [],
            force_replace=force_replace or {},
            override_output=override_output,
        )

    def adapt_from_lite(
        self,
        lite_output,  # TagReviewIRLiteOutput
        expanded_v2: TagReviewIRV2,
        **kwargs,
    ) -> PromptAssembleInputV2:
        """Convert via LiteToFullAdapter expansion → TagReviewIRV2 → PromptAssembleInputV2.

        When the upstream LLM used the lite prompt, the LiteToFullAdapter expands
        TagReviewIRLiteOutput → TagReviewIRV2 deterministically. This method wraps
        that expansion and feeds the result into adapt().
        """
        return self.adapt(expanded_v2, **kwargs)
