"""ConceptAssemblyIR — PromptAssemble Phase 3 thin-LLM output + renderer input.

Phase 3 architecture (per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md):

    [Thin LLM] → ConceptAssemblyIR  (this module's output schema)
         ↓
    [Deterministic Renderer] → positive/negative × text_g/text_l

The thin LLM does NOT write final prompt strings. It outputs structured
concept units that the renderer mechanically assembles.
"""

from __future__ import annotations

from typing import List, Dict, Optional, Literal

from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════
# ConceptUnit — atomic concept in the assembly plan
# ═══════════════════════════════════════════════════════════════════════

ConceptSource = Literal[
    "accepted_tag",
    "creative_carryover",
    "miss_tag",
    "blueprint",
    "profile",
]

UnitType = Literal[
    "canonical_tag",
    "descriptive_modifier",
    "style_modifier",
    "lighting_modifier",
    "composition_modifier",
    "pose_direction",
    "expression_direction",
    "scene_phrase",
    "object_phrase",
    "quality_token",
    "profile_token",
]

CoverageStatus = Literal["exact", "partial", "descriptive", "weak"]

Dimension = Literal[
    "character", "body", "clothing", "pose", "expression",
    "composition", "scene", "lighting", "object", "style", "quality",
]

Block = Literal[
    "subject", "appearance", "clothing", "pose_action", "expression",
    "scene", "composition", "lighting", "style", "quality",
    "object_details", "profile", "lora", "misc",
]

ImportanceTier = Literal["core", "important", "supporting", "decorative"]


class ConceptUnit(BaseModel):
    """A single concept unit in the assembly plan.

    The thin LLM emits these; the renderer sorts, filters, and renders them.
    """

    unit_id: str = Field(
        default="",
        description="Unique identifier within this assembly, e.g. 'cu_001'",
    )
    source: ConceptSource = Field(
        default="accepted_tag",
        description="Where this concept originated: accepted_tag / creative_carryover / miss_tag / blueprint / profile",
    )
    source_ref: str = Field(
        default="",
        description="Back-reference: key_concept id (kc_001), tag name, carryover concept_cn, etc.",
    )
    text: str = Field(
        description="The display text — canonical tag name OR natural-language phrase",
    )
    unit_type: UnitType = Field(
        default="canonical_tag",
        description="What kind of concept this is — determines renderer treatment",
    )
    dimension: Dimension = Field(
        default="character",
        description="Semantic dimension from blueprint taxonomy",
    )
    block: Block = Field(
        default="misc",
        description="Which render block this belongs to",
    )
    importance: ImportanceTier = Field(
        default="supporting",
        description="Core=must survive trimming; decorative=first to drop",
    )
    salience: int = Field(
        default=100,
        ge=0, le=1000,
        description="Relative prominence within block (higher = more prominent). 100 = default.",
    )
    canonical: bool = Field(
        default=True,
        description="True if this is a verified canonical Danbooru tag. False for natural-language phrases.",
    )
    covers_concept_ids: List[str] = Field(
        default_factory=list,
        description="Key concept IDs (kc_XXX) that this unit covers/represents in the final prompt",
    )
    coverage_status: Optional[CoverageStatus] = Field(
        default=None,
        description="How completely this unit covers its bound concepts: exact / partial / descriptive / weak",
    )
    allow_text_l: bool = Field(
        default=True,
        description="Whether this unit can appear in text_l (CLIP-L) output",
    )
    allow_text_g: bool = Field(
        default=True,
        description="Whether this unit can appear in text_g (CLIP-G) output",
    )
    must_keep: bool = Field(
        default=False,
        description="True for user_stated core concepts that must survive trimming",
    )
    forbidden_conflicts: List[str] = Field(
        default_factory=list,
        description="Tags/concepts that conflict with this unit (from rejected_tags / dropped_inferred_details)",
    )
    reason: str = Field(
        default="",
        description="Why this unit was included (audit trail)",
    )


# ═══════════════════════════════════════════════════════════════════════
# UnresolvedConcept — miss that could not be resolved
# ═══════════════════════════════════════════════════════════════════════

class UnresolvedConcept(BaseModel):
    """A missing concept that could not be resolved to a canonical tag."""

    concept_cn: str = ""
    concept_en: str = ""
    dimension: str = ""
    source_concept_id: str = ""
    direction: str = ""
    resolution_attempted: bool = False
    fallback_text: str = Field(
        default="",
        description="Natural-language fallback if no canonical tag found. May be empty (concept dropped).",
    )
    reason: str = ""


# ═══════════════════════════════════════════════════════════════════════
# AssemblyWarning
# ═══════════════════════════════════════════════════════════════════════

class AssemblyWarning(BaseModel):
    """Non-fatal warning from the thin LLM."""

    code: str = Field(default="", description="Warning code, e.g. 'MISS_UNRESOLVED'")
    message: str = ""
    related_unit_id: str = ""
    related_concept_id: str = ""


# ═══════════════════════════════════════════════════════════════════════
# ConceptAssemblyDiagnostics
# ═══════════════════════════════════════════════════════════════════════

class ConceptAssemblyDiagnostics(BaseModel):
    """Diagnostics from the thin LLM assembly step."""

    total_concept_units: int = 0
    accepted_tag_units: int = 0
    creative_carryover_units: int = 0
    miss_fallback_units: int = 0
    blueprint_units: int = 0
    profile_units: int = 0
    unresolved_count: int = 0
    warning_count: int = 0
    forbidden_leakage_detected: bool = False
    forbidden_leakage_details: List[str] = Field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════
# ConceptAssemblyIR — thin LLM output
# ═══════════════════════════════════════════════════════════════════════

class ConceptAssemblyIR(BaseModel):
    """Thin LLM output: structured concept plan for the deterministic renderer.

    This is THE output of the thin LLM. The LLM does NOT output final prompt
    strings — it outputs this structured IR, and the renderer does the rest.
    """

    meta: dict = Field(
        default_factory=lambda: {
            "producer_node": "prompt_assemble_thin_llm",
            "version": "3.0.0",
            "checkpoint_profile": "vanilla_sdxl",
        },
        description="Metadata: producer, version, profile",
    )
    concept_units: List[ConceptUnit] = Field(
        default_factory=list,
        description="Ordered concept units for the renderer. Order is a HINT; renderer may reorder by profile.",
    )
    unresolved_concepts: List[UnresolvedConcept] = Field(
        default_factory=list,
        description="Miss concepts that could not be resolved; renderer may use fallback_text or drop.",
    )
    assembly_warnings: List[AssemblyWarning] = Field(
        default_factory=list,
        description="Non-fatal warnings from the assembly step",
    )
    diagnostics: ConceptAssemblyDiagnostics = Field(
        default_factory=ConceptAssemblyDiagnostics,
    )


# ═══════════════════════════════════════════════════════════════════════
# PromptAssembleInputV2 — Phase 3 full input to thin LLM
# ═══════════════════════════════════════════════════════════════════════

class LoraSpec(BaseModel):
    """LoRA specification for renderer consumption."""

    asset_id: str = ""
    name: str = ""
    primary_trigger: str = ""
    alternative_triggers: List[str] = Field(default_factory=list)
    trigger_placement: Literal["text_g", "text_l", "both"] = "both"
    trigger_mode: Literal["explicit", "implicit"] = "explicit"
    semantic_role: Literal["style", "character", "concept", "pose", "object"] = "style"
    concept_tags: List[str] = Field(default_factory=list)
    weight: float = Field(default=1.0, ge=0.0, le=2.0)


class PromptAssembleInputV2(BaseModel):
    """Phase 3 input: TagReviewIRV2 fields + blueprint + LoRA + config.

    This replaces the old PromptAssembleInput which consumed TagReviewIR v1.
    """

    # ── From TagReviewIRV2.2 ──
    accepted_tags: List[dict] = Field(
        default_factory=list,
        description="accepted_tags from TagReviewIRV2 — canonical semantic tags",
    )
    creative_carryover: List[dict] = Field(
        default_factory=list,
        description="creative_carryover from TagReviewIRV2 — art-direction material",
    )
    dropped_inferred_details: List[dict] = Field(
        default_factory=list,
        description="dropped_inferred_details — FORBIDDEN for assembly",
    )
    rejected_tags: List[dict] = Field(
        default_factory=list,
        description="rejected_tags — FORBIDDEN for positive prompt",
    )
    miss_tags: List[dict] = Field(
        default_factory=list,
        description="miss_tags — unresolved concepts to attempt resolution",
    )
    uncertain_tags: List[dict] = Field(
        default_factory=list,
        description="uncertain_tags — diagnostics only, not for prompt",
    )
    coverage_audit: List[dict] = Field(
        default_factory=list,
        description="coverage_audit from TagReviewIRV2",
    )
    diagnostics: dict = Field(
        default_factory=dict,
        description="diagnostics from TagReviewIRV2",
    )

    # ── From VisualBlueprintIR ──
    raw_intent: str = Field(default="", description="Original user intent text")
    blueprint_passthrough: dict = Field(
        default_factory=dict,
        description="panoramic_narrative + face_descriptors + provenance from blueprint",
    )
    director_notes: dict = Field(
        default_factory=dict,
        description="director_notes from LLM-0I (visual_premise, emotional_thesis, tension, restraint)",
    )

    # ── LoRA context ──
    selected_loras: List[LoraSpec] = Field(
        default_factory=list,
        description="User-selected LoRA models for renderer injection",
    )

    # ── Assembly config ──
    checkpoint_profile: str = Field(default="vanilla_sdxl")
    language: Literal["en", "zh"] = "en"
    positive_word_budget_min: int = 120
    positive_word_budget_max: int = 260
    negative_word_budget_min: int = 30
    negative_word_budget_max: int = 80

    # ── Human edits ──
    force_include: List[str] = Field(default_factory=list)
    force_exclude: List[str] = Field(default_factory=list)
    force_replace: dict = Field(default_factory=dict)
    override_output: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════════
# Renderer input / output
# ═══════════════════════════════════════════════════════════════════════

class RenderedBlock(BaseModel):
    """A single rendered block in the final prompt."""

    block_name: str = ""
    tokens: List[str] = Field(default_factory=list)
    unit_ids: List[str] = Field(default_factory=list)
    text: str = ""
    estimated_tokens: int = 0


class RendererDiagnostics(BaseModel):
    """Diagnostics from the deterministic renderer."""

    blocks: List[RenderedBlock] = Field(default_factory=list)
    trimmed_units: List[dict] = Field(default_factory=list)
    core_concept_overflow: bool = False
    overflow_unit_ids: List[str] = Field(default_factory=list)
    semantic_under_materialization: bool = Field(
        default=False,
        description="上游未将 core concept 物化成 ConceptUnit（与 overflow 不同）"
    )
    under_materialized_core_concepts: List[dict] = Field(
        default_factory=list,
        description="[{concept_id, text_cn, reason}] — 未被物化的核心概念"
    )
    text_g_tokens: int = 0
    text_l_tokens: int = 0
    lora_triggers_injected: List[str] = Field(default_factory=list)
    lora_trigger_missing: List[str] = Field(default_factory=list)
    auto_inject_applied: List[str] = Field(default_factory=list)
    brea_segments: int = 0
    brea_max_segment_tokens: int = 0


class ProvenanceTrace(BaseModel):
    """End-to-end provenance: maps every token in final prompt back to its source."""

    entries: List[dict] = Field(
        default_factory=list,
        description="[{token, source, source_ref, unit_id, block}, ...]",
    )


class Phase3SafetyReport(BaseModel):
    """Post-assembly safety report (process integrity, not content safety)."""

    source: str = Field(default="PromptAssemblePhase3")
    status: Literal["ok", "warning", "llm_fallback", "canonical_block", "linter_fail"] = "ok"
    accepted_tags_preserved: int = 0
    creative_carryover_consumed: int = 0
    dropped_inferred_blocked: int = 0
    rejected_tags_blocked: int = 0
    miss_tags_resolved: int = 0
    miss_tags_unresolved: int = 0
    lora_triggers_present: int = 0
    lora_triggers_missing: int = 0
    core_concepts_retained: int = 0
    canonical_blocks_removed: List[str] = Field(default_factory=list)
    exclude_from_ab_normal_pool: bool = False
    exclude_reasons: List[str] = Field(default_factory=list)
    message: str = ""


class PromptRenderOutput(BaseModel):
    """Phase 3 renderer final output — 4 text ports + diagnostics."""

    positive_text_g: str = ""
    positive_text_l: str = ""
    negative_text_g: str = ""
    negative_text_l: str = ""
    concept_assembly_ir: Optional[ConceptAssemblyIR] = None
    renderer_diagnostics: RendererDiagnostics = Field(default_factory=RendererDiagnostics)
    safety_report: Phase3SafetyReport = Field(default_factory=Phase3SafetyReport)
    provenance_trace: ProvenanceTrace = Field(default_factory=ProvenanceTrace)
