"""TagReviewIR + PromptAssemble I/O Schemas — v2.0 node-split data contracts.

Per SDXL_Translator_Rearchitecture_Plan.md §2.3 and §2.4.

Key invariant: LLM-1→LLM-2 passes TagReviewIR as JSON, never serialized to text.
LLM-1 only classifies (accept/wrong/unknown/miss).  LLM-2 does all modification.
"""

from __future__ import annotations

from typing import List, Dict, Optional, Literal

from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════
# TagReviewIR  —  LLM-1 (TagRetrieveReview)  output
# ═══════════════════════════════════════════════════════════════════════

ConfidenceTier = Literal["high", "medium", "low", "raw"]
Polarity = Literal["positive", "negative"]
LLM1Status = Literal["ok", "llm_failed", "retriever_failed", "empty_blueprint"]


class AcceptTag(BaseModel):
    """A tag that passed all gates — ready for LLM-2 assembly."""

    tag: str = Field(description="Canonical Danbooru tag name (en)")
    category: str = Field(description="11-class canonical category")
    source_dimension: str = Field(description="Which blueprint dimension produced this tag")
    matched_evidence: str = Field(description="Original text evidence from blueprint")
    polarity: Polarity = Field(default="positive", description="positive=goes to positive prompt, negative=goes to negative")
    confidence: ConfidenceTier = Field(default="medium")
    note: str = Field(default="", description="FOR HUMAN AUDIT ONLY. LLM-2 MUST NOT consume this field for decisions.")


class WrongTag(BaseModel):
    """A tag that was retrieved but is incompatible with current context."""

    tag: str = Field(description="Canonical tag name")
    rejected_reason: str = Field(description="Why this tag is wrong for this context")
    source_dimension: str = Field(default="")
    note: str = Field(default="", description="FOR HUMAN AUDIT ONLY. LLM-2 MUST NOT consume this field for decisions.")


class UnknownTag(BaseModel):
    """A tag that LLM-1 could not resolve even after local+external lookup."""

    tag: str = Field(description="Canonical tag name")
    lookup_done: bool = Field(default=False, description="Whether external Danbooru lookup was attempted")
    note: str = Field(default="", description="FOR HUMAN AUDIT ONLY. LLM-2 MUST NOT consume this field for decisions.")


class MissTag(BaseModel):
    """A concept needed by context but missing from retrieval results.

    Solution A (per §2.3): LLM-1 only gives concept + direction.
    LLM-2 performs the canonical lookup and fills in the real tag.
    """

    concept: str = Field(description="Missing concept description")
    source_dimension: str = Field(description="Which blueprint dimension needs this")
    suggested_direction: str = Field(description="Search direction, e.g. 'holding_umbrella 类'. NOT a canonical tag.")
    needs_canonical_lookup: bool = Field(default=True, description="LLM-2 must resolve to a real canonical tag")


class Passthrough(BaseModel):
    """Information LLM-2 needs that LLM-1 does not modify."""

    text_elements: List[dict] = Field(default_factory=list, description="fact_card.text_elements — verbatim text on image")
    selected_loras_hint: Optional[List[dict]] = Field(default=None, description="LoRA trigger hints, filled by LLM-2 input")
    face_descriptors: dict = Field(default_factory=dict, description="From fact_card.subjects: face_classification / safe_face_description_sdxl / back_view — for Linter consumption (§0.5)")
    face_guard_status: dict = Field(default_factory=dict, description="From VisualBlueprintIR.safety.face_guard: FaceGuard(status, issues) — for safety_report consumption")
    provenance_summary: dict = Field(default_factory=dict, description="Confidence info for LLM-2 trade-off decisions")
    panoramic_narrative: dict = Field(default_factory=dict, description="{cn, en} — full-scope narrative for assembly context")


class HumanEdits(BaseModel):
    """Artist-in-the-loop edits — NON-NEGOTIABLE hard constraints for LLM-2.

    Artist edits are the LAST line of defense.  LLM-2 MUST respect them
    exactly and MUST NOT override, soften, or "optimize" them away.

    The loop: artist reviews output → applies edits → PromptAssemble re-executes
    with human_edits → output respects constraints.  Artist decides when done.
    """

    force_include: List[str] = Field(
        default_factory=list,
        description="Tags the artist INSISTS must appear in the positive prompt. LLM-2 MUST include every one."
    )
    force_exclude: List[str] = Field(
        default_factory=list,
        description="Tags the artist explicitly REMOVED. LLM-2 MUST NOT include any of these in the positive prompt."
    )
    force_replace: Dict[str, str] = Field(
        default_factory=dict,
        description="Tag replacements mandated by artist: {old_tag: new_tag}. LLM-2 MUST apply every replacement."
    )
    override_output: Optional[str] = Field(
        default=None,
        description="Artist's hand-edited final positive prompt text. HIGHEST PRIORITY. When non-null, overrides LLM-2 positive output entirely. Persisted + re-injected on rerun (§2.4)."
    )
    free_text_note: str = Field(
        default="",
        description="Artist's natural-language feedback. FOR HUMAN AUDIT ONLY. LLM-2 MUST NOT consume this field."
    )


class TagReviewIR(BaseModel):
    """LLM-1 (TagRetrieveReview) output — structured tag classification.

    LLM-1 ONLY classifies.  It does NOT modify, add, or remove tags.
    The four quadrants are mutually exclusive by construction:
      accept_tags — ready, no issues
      wrong_tags  — retrieved but incompatible with context
      unknown_tags — unresolvable even after lookup
      miss_tags   — missing concepts (direction only, not canonical)
    """

    schema_version: str = Field(
        default="2.0.0",
        description="TagReviewIR schema version. LLM-2 checks compatibility on receipt."
    )
    source_blueprint_ref: str = Field(default="", description="Blueprint meta reference for traceability")
    llm1_status: LLM1Status = Field(
        default="ok",
        description="LLM-1 execution status: ok | llm_failed | retriever_failed | empty_blueprint"
    )

    accept_tags: List[AcceptTag] = Field(..., description="MUST be present — even if empty. Structural guarantee against key-drift.")
    wrong_tags: List[WrongTag] = Field(..., description="MUST be present — even if empty. Structural guarantee against key-drift.")
    unknown_tags: List[UnknownTag] = Field(default_factory=list)
    miss_tags: List[MissTag] = Field(default_factory=list)

    passthrough: Passthrough = Field(default_factory=Passthrough)

    raw_tag_fallback: str = Field(
        default="",
        description="Best-effort fallback text (built from accept_tags high/medium).  LLM-2 uses this if assembly fails."
    )


# ═══════════════════════════════════════════════════════════════════════
# TagReviewIR v2.2.0 — Coverage-First Concept Auditor schema (RC2.2 closeout)
# ═══════════════════════════════════════════════════════════════════════
# Per Prompt Repair Sprint Phase 2 (2026-05-31).
# RC2.2 fixes RC2.1 issues: creative_carryover eligibility tightened,
# dropped_inferred_details added, carryover_type enum tightened,
# tool_trace consistency enforced, tool budget gate hardened.

TagSource = Literal["retrieved_candidate", "tool_verified", "tool_verified_external", "profile_protected"]
RejectReasonType = Literal[
    "conflict", "semantic_mismatch", "pollution", "rating_risk",
    "profile_mismatch", "not_visual", "duplicate", "over_specific",
    "intent_irrelevant", "not_canonical", "source_misaligned",
]
CoverageStatus = Literal[
    "covered_by_accepted_tag",
    "deferred_to_prompt_assemble",
    "missing_no_canonical",
    "rejected_conflict",
    "rejected_over_specific",
    "not_representable",
    "intentionally_deferred",
]
CarryoverType = Literal[
    "art_direction",
    "scene_atmosphere",
    "composition_hint",
    "lighting_hint",
    "style_hint",
    "pose_direction",
    "expression_direction",
    "object_hint",
]
# Rationale for expression_direction: expression is about facial emotional states
# (smile, angry, tearful, etc.) which is a distinct dimension from art_direction
# (overall creative vision/atmosphere).  Pose-direction covers body language;
# expression_direction covers facial affect.  Both are legitimate carryover
# dimensions when no canonical tag exists for the specific emotional nuance.
CarryoverStrength = Literal["soft", "medium", "strong"]
CarryoverSource = Literal[
    "director_notes", "panoramic_narrative", "dimension_narrative",
    "key_concept_inferred", "retrieved_supported",
]
DroppedInferredReason = Literal["unspecified_attribute", "locks_open_intent"]
ToolResultStatus = Literal["not_found", "uncertain", "found_but_rejected", "not_called"]
UncertainToolStatus = Literal["uncertain", "timeout", "unavailable", "ambiguous"]
SourceAlignmentIssue = Literal[
    "source_claim_too_strong", "inferred_detail_overweighted",
    "defaulted_detail_must_not_override_user",
]


class TagReviewIRMetaV2(BaseModel):
    """TagReviewIR v2.2 metadata block."""
    producer_node: str = Field(default="tag_review_ir")
    version: str = Field(default="2.2.0")
    checkpoint_profile: str = Field(default="vanilla_sdxl")
    canonical_metadata_prefed: bool = Field(default=True)


class CoverageAuditEntry(BaseModel):
    """Per-concept coverage status for every must_cover=true or importance=core concept."""
    concept_id: str
    text_cn: str
    source: str  # user_stated / inferred / defaulted / low_confidence
    importance: str  # core / important / decorative
    must_cover: bool = False
    status: CoverageStatus
    matched_tags: List[str] = Field(default_factory=list)
    note: str = ""


class AcceptedTagV2(BaseModel):
    """v2.1 accepted tag — with source provenance and concept coverage links."""
    tag: str
    source: TagSource = Field(default="retrieved_candidate")
    dimension: str = ""
    confidence: ConfidenceTier = Field(default="medium")
    covers_concept_ids: List[str] = Field(default_factory=list)
    reason: str = ""


class RejectedTagV2(BaseModel):
    """v2.1 rejected tag — with structured reason_type."""
    tag: str
    reason_type: RejectReasonType = Field(default="semantic_mismatch")
    reason: str = ""
    related_concept_ids: List[str] = Field(default_factory=list)


class MissTagV2(BaseModel):
    """v2.1 missing concept — concept_cn/en + tool provenance."""
    concept_cn: str
    concept_en: str = ""
    dimension: str = ""
    source_concept_id: str = ""
    direction: str = Field(default="", description="Search hint, NOT a canonical tag name")
    tool_attempted: bool = False
    tool_result: ToolResultStatus = Field(default="not_called")
    reason: str = ""


class CreativeCarryover(BaseModel):
    """v2.1 creative carryover — reasonable art-direction content preserved for PromptAssemble.

    These are concepts that should NOT be canonical tags but should NOT be killed.
    They carry director_notes, panoramic narrative, inferred-important, and
    atmosphere/style/composition material forward as natural language for LLM-2.
    """

    concept_cn: str
    concept_en: str = ""
    dimension: str = ""
    source: CarryoverSource = Field(default="director_notes")
    source_concept_id: str = ""
    carryover_type: CarryoverType = Field(default="art_direction")
    canonical_tag_required: bool = False
    allowed_for_prompt_assemble: bool = True
    strength: CarryoverStrength = Field(default="medium")
    reason: str = ""


class DroppedInferredDetail(BaseModel):
    """v2.2 dropped inferred detail — decorative inferred content that must NOT
    enter creative_carryover because it would lock unspecified user attributes.

    These are concepts that LLM-0I inferred but the user did NOT request.
    They are explicitly dropped to prevent leakage into PromptAssemble as
    carryover material that could bias the final prompt.

    Examples:
      - black_hair / blonde_hair (user didn't specify hair color)
      - maid_bun / ponytail (user didn't specify hairstyle)
      - holding_tray (user didn't mention tray)
      - bowing (locks open-ended gesture to specific action)
    """

    concept_cn: str
    concept_en: str = ""
    dimension: str = ""
    source_concept_id: str = ""
    reason_type: DroppedInferredReason = Field(default="unspecified_attribute")
    reason: str = ""
    allowed_for_prompt_assemble: bool = False


class UncertainTagV2(BaseModel):
    """v2.1 uncertain tag/concept — tool provenance included."""
    tag_or_concept: str
    reason: str = ""
    tool_status: UncertainToolStatus = Field(default="uncertain")


class SourceAlignmentWarning(BaseModel):
    """Warning for source honesty violations in upstream key_concepts."""
    concept_id: str
    issue: SourceAlignmentIssue
    reason: str = ""


class ToolTraceEntry(BaseModel):
    """Per-tool-call trace for auditability."""
    tool: str
    query: str
    status: str = Field(default="ok", description="ok | not_found | uncertain | timeout | error")
    used_in_decision: bool = False


class DiagnosticsV2(BaseModel):
    """v2.2 diagnostics block — tool health, pollution, profile warnings, RC2.2 gates."""
    verification_uncertain: bool = False
    tool_calls_count: int = 0
    tool_exhausted: bool = False
    sdxl_pollution_found: List[str] = Field(default_factory=list)
    profile_token_detected: List[str] = Field(default_factory=list)
    profile_token_requires_explicit_intent: List[str] = Field(default_factory=list)
    profile_token_not_semantic_canonical: List[str] = Field(default_factory=list)
    exclude_from_ab_normal_pool: bool = False
    exclude_reasons: List[str] = Field(default_factory=list)
    # ── RC2.2 gate fields ──
    tool_trace_consistency: bool = True
    tool_budget_violation_count: int = 0
    carryover_enum_violation_count: int = 0
    over_specific_carryover_count: int = 0


class TagReviewIRV2(BaseModel):
    """LLM-1 output v2.2.0 — coverage-first concept auditor (RC2.2 closeout).

    Upgraded from v2.1.0 (RC2.1 Artistic Carryover Repair) with:
    - dropped_inferred_details: decorative inferred content explicitly dropped
      (not leaked into creative_carryover)
    - tightened carryover_type enum (expression_direction added, body_hint excluded)
    - tool_trace consistency gate
    - hard tool budget enforcement
    - expanded pass criteria (8 mandatory gates)
    """

    meta: TagReviewIRMetaV2 = Field(default_factory=TagReviewIRMetaV2)
    coverage_audit: List[CoverageAuditEntry] = Field(default_factory=list)
    accepted_tags: List[AcceptedTagV2] = Field(default_factory=list)
    rejected_tags: List[RejectedTagV2] = Field(default_factory=list)
    miss_tags: List[MissTagV2] = Field(default_factory=list)
    creative_carryover: List[CreativeCarryover] = Field(default_factory=list)
    dropped_inferred_details: List[DroppedInferredDetail] = Field(default_factory=list)
    uncertain_tags: List[UncertainTagV2] = Field(default_factory=list)
    source_alignment_warnings: List[SourceAlignmentWarning] = Field(default_factory=list)
    tool_trace: List[ToolTraceEntry] = Field(default_factory=list)
    diagnostics: DiagnosticsV2 = Field(default_factory=DiagnosticsV2)


# ═══════════════════════════════════════════════════════════════════════
# TagReviewIR Lite Output — D1 8B lightweight schema (Runtime Closeout D0/D1/D2)
# ═══════════════════════════════════════════════════════════════════════
# The lite format reduces 8B output burden. The deterministic LiteToFullAdapter
# expands lite output to full TagReviewIRV2 using blueprint + retrieved metadata.
# Strong prompt (cloud) continues to output full TagReviewIRV2 directly.

class AcceptedTagLite(BaseModel):
    """Lightweight accepted tag — 8B outputs tag + source (v2.2.1: migrated from basis to TagSource)."""
    tag: str
    source: str = Field(default="retrieved_candidate",
                        description="retrieved_candidate | tool_verified | tool_verified_external | profile_protected")
    basis: str | None = Field(default=None,
                               description="DEPRECATED v2.2.0: use source instead. Kept for backward compat.")


class RejectedTagLite(BaseModel):
    """Lightweight rejected tag — 8B only outputs tag + reason_type."""
    tag: str
    reason_type: str = Field(default="semantic_mismatch")


class CreativeCarryoverLite(BaseModel):
    """Lightweight creative carryover — core fields only."""
    concept_cn: str
    concept_en: str = ""
    carryover_type: str = Field(default="art_direction")
    source_concept_id: str = ""


class DroppedInferredDetailLite(BaseModel):
    """Lightweight dropped detail — core fields only."""
    concept_cn: str
    concept_en: str = ""
    reason_type: str = Field(default="unspecified_attribute")
    source_concept_id: str = ""


class MissTagLite(BaseModel):
    """Lightweight miss tag — concept + direction."""
    concept_cn: str
    concept_en: str = ""
    dimension: str = ""
    source_concept_id: str = ""
    direction: str = ""


class CoverageAuditLite(BaseModel):
    """Lightweight coverage audit — just concept_id + status."""
    concept_id: str
    status: str = Field(default="covered_by_accepted_tag")


class TagReviewIRLiteOutput(BaseModel):
    """D1 lightweight output format for 8B lite tier.

    The LiteToFullAdapter deterministically expands this to full TagReviewIRV2
    using blueprint.key_concepts + retrieved_tags metadata. This is NOT a repair
    — it's a schema adaptation, converting a lightweight transport format to the
    full downstream contract.
    """
    meta: TagReviewIRMetaV2 = Field(default_factory=TagReviewIRMetaV2)
    accepted_tags_lite: List[AcceptedTagLite] = Field(default_factory=list)
    rejected_tags_lite: List[RejectedTagLite] = Field(default_factory=list)
    creative_carryover: List[CreativeCarryoverLite] = Field(default_factory=list)
    dropped_inferred_details: List[DroppedInferredDetailLite] = Field(default_factory=list)
    miss_tags: List[MissTagLite] = Field(default_factory=list)
    coverage_audit: List[CoverageAuditLite] = Field(default_factory=list)
    uncertain_tags: List[dict] = Field(default_factory=list)
    source_alignment_warnings: List[dict] = Field(default_factory=list)
    tool_trace: List[ToolTraceEntry] = Field(default_factory=list)
    diagnostics: DiagnosticsV2 = Field(default_factory=DiagnosticsV2)


# ═══════════════════════════════════════════════════════════════════════
# PromptAssemble  —  LLM-2 input / output
# ═══════════════════════════════════════════════════════════════════════

TextGLMode = Literal["merged", "differentiated"]


class AssemblyConfig(BaseModel):
    """Assembly parameters for LLM-2."""

    text_g_l_mode: TextGLMode = Field(
        default="merged",
        description="merged=same content for G and L; differentiated=separate (experimental, default off)"
    )
    language: Literal["zh", "en"] = Field(default="en", description="Output language for prompt text")
    positive_word_budget: List[int] = Field(
        default_factory=lambda: [120, 260],
        description="[min, max] word budget for positive prompt"
    )
    negative_word_budget: List[int] = Field(
        default_factory=lambda: [30, 80],
        description="[min, max] word budget for negative prompt"
    )


class PromptAssembleInput(BaseModel):
    """LLM-2 (PromptAssemble) input."""

    tag_review: TagReviewIR = Field(description="Structured tag classification from LLM-1")
    selected_loras: List[dict] = Field(
        default_factory=list,
        description="AssetCard[] — user-selected LoRA models with triggers"
    )
    assembly_config: AssemblyConfig = Field(default_factory=AssemblyConfig)
    llm_config_id: str = Field(default="", description="LLM config override (optional)")
    human_edits: Optional[HumanEdits] = Field(
        default=None,
        description="Artist-in-loop hard constraints. When present, LLM-2 MUST treat these as NON-NEGOTIABLE."
    )


class SafetyReport(BaseModel):
    """Post-assembly status report.

    NOTE: 'safety' here refers to PROCESS integrity, NOT content safety.
    Content尺度 is the artist's responsibility (§0.5).
    """

    source: str = Field(default="PromptAssemble", description="Which node produced this report")
    status: Literal["ok", "llm_fallback", "canonical_block"] = Field(
        default="ok",
        description="ok=normal; llm_fallback=LLM failed, used raw_tag_fallback; canonical_block=made-up tag blocked"
    )
    hits: List[str] = Field(
        default_factory=list,
        description="Tags that were blocked by canonical verification (made-up by LLM)"
    )
    action: str = Field(default="", description="What action was taken")
    message: str = Field(default="", description="Human-readable summary")


class PromptAssembleOutput(BaseModel):
    """LLM-2 (PromptAssemble) output — 4 text ports + safety_report.

    Output port contract is STATIC (per §2.4): always these 5 ports,
    regardless of input parameter values.
    """

    positive_text_g: str = Field(default="", description="CLIP-G positive prompt text")
    positive_text_l: str = Field(default="", description="CLIP-L positive prompt text")
    negative_text_g: str = Field(default="", description="CLIP-G negative prompt text")
    negative_text_l: str = Field(default="", description="CLIP-L negative prompt text")
    safety_report: SafetyReport = Field(default_factory=SafetyReport)
