"""
Anima family schemas — canonical data structures for the Anima pipeline.
All schemas follow the blueprint ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1.
No SDXL fields. No text_g/text_l/break_chunks/BREAK.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone


# ── Node 0: IR Readiness ────────────────────────────────────────────────

@dataclass
class IRReadinessScores:
    hard_visual_coverage: float = 0.0
    director_notes_usability: float = 0.0
    character_anchor_coverage: float = 0.0
    multi_character_binding: float = 0.0
    negative_intent_coverage: float = 0.0
    safety_signal_availability: float = 0.0
    source_trace_integrity: float = 0.0


@dataclass
class RequiredIRPatch:
    patch_type: str = "minimal_ir_patch_required"
    ir_field: str = ""       # JSON-path field name that needs patching (e.g. "key_concepts[].dimension")
    reason: str = ""
    affected_cases: List[str] = field(default_factory=list)
    severity: str = "error"  # error | warning

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patch_type": self.patch_type,
            "ir_field": self.ir_field,
            "reason": self.reason,
            "affected_cases": list(self.affected_cases),
            "severity": self.severity,
        }


@dataclass
class IREvidence:
    covered_core_concepts: List[str] = field(default_factory=list)
    missing_core_concepts: List[str] = field(default_factory=list)
    unbound_subject_attributes: List[str] = field(default_factory=list)
    usable_director_notes: List[str] = field(default_factory=list)
    unusable_director_notes: List[str] = field(default_factory=list)


@dataclass
class AnimaIRReadinessReport:
    """Node 0 output — validates whether VisualBlueprintIR is sufficient for Anima downstream."""
    schema_version: str = "anima_ir_readiness_report_v0.1"
    case_id: str = ""
    source_ir_id: str = ""
    status: str = "FAIL"  # PASS | CONDITIONAL_PASS | FAIL | BLOCKED
    readiness_scores: IRReadinessScores = field(default_factory=IRReadinessScores)
    required_ir_patches: List[RequiredIRPatch] = field(default_factory=list)
    evidence: IREvidence = field(default_factory=IREvidence)
    check_results: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return _serialize(self)


# ── Node 1: Assembly Plan ──────────────────────────────────────────────

@dataclass
class QualityStrategy:
    tags: List[str] = field(default_factory=list)
    source: str = "renderer_default"  # renderer_default | pm_policy | ir_hint
    source_refs: List[str] = field(default_factory=list)


@dataclass
class SafetyStrategy:
    mode: str = "unspecified"  # safe | explicit | unspecified
    positive_tags: List[str] = field(default_factory=list)
    negative_tags: List[str] = field(default_factory=list)
    source: str = "pm_policy"  # pm_policy | user_stated | renderer_default | blocked
    source_refs: List[str] = field(default_factory=list)


@dataclass
class CharacterAnchor:
    name: Optional[str] = None
    franchise: Optional[str] = None
    is_ip_character: bool = False
    source_concept_ids: List[str] = field(default_factory=list)
    required: bool = True
    # C2 — Token Slot Fidelity extensions
    display_name: Optional[str] = None          # from profile.display_name
    raw_user_mention: Optional[str] = None      # from anchor.raw_user_mention
    canonical_tag: Optional[str] = None         # Danbooru canonical token (verbatim injection)
    token_verified: bool = False                # from ResolvedAssetAnchor
    resolution_status: str = "unresolved"       # resolved_exact | resolved_fuzzy | ambiguous | unresolved
    # C2.5 — Precise slot routing
    namespace: str = "danbooru"                 # from ResolvedAssetAnchor.namespace
    token_format: str = "canonical_danbooru_tag"  # from ResolvedAssetAnchor.token_format
    anchor_id: str = ""                         # C2.5 cross-stage correlation ID
    # C6.2B — Descriptive fallback fields
    fallback_mode: str = "none"                 # from ResolvedAssetAnchor.fallback_mode
    fallback_text: Optional[str] = None         # e.g. "Daniya" — cleaned English descriptive text
    fallback_render_marker: Optional[str] = None  # e.g. "character: Daniya" — renderer injection form
    # AR-28 — Franchise/series source tracking
    franchise_source: str = ""                  # user_structured | user_text | system_disambiguated | llm_inferred


@dataclass
class SubjectBlock:
    subject_id: str = ""
    subject_type: str = "character"  # character | person | creature | object | abstract_subject
    role: str = "main"               # main | secondary | background
    character_anchor: CharacterAnchor = field(default_factory=CharacterAnchor)
    count_tags: List[str] = field(default_factory=list)
    appearance_tags: List[str] = field(default_factory=list)
    appearance_natural_language: str = ""
    clothing_tags: List[str] = field(default_factory=list)
    pose_action_tags: List[str] = field(default_factory=list)
    expression_tags: List[str] = field(default_factory=list)
    binding_sentence: str = ""
    source_map: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class GlobalVisualTags:
    composition: List[str] = field(default_factory=list)
    scene: List[str] = field(default_factory=list)
    lighting: List[str] = field(default_factory=list)
    style: List[str] = field(default_factory=list)
    objects: List[str] = field(default_factory=list)
    quality: List[str] = field(default_factory=list)


@dataclass
class NaturalLanguageCaption:
    subject_sentence: str = ""
    scene_sentence: str = ""
    composition_sentence: str = ""
    lighting_sentence: str = ""
    atmosphere_sentence: str = ""
    restraint_sentence: str = ""
    source_refs: List[str] = field(default_factory=list)


@dataclass
class StyleStrategy:
    """v0.2: 画师、风格、系列策略."""
    artist_tags: List[str] = field(default_factory=list)   # with @ prefix
    style_tags: List[str] = field(default_factory=list)
    series_tags: List[str] = field(default_factory=list)
    character_tags: List[str] = field(default_factory=list)  # C2: canonical character tokens
    source_refs: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ArtistTagProvenance:
    """Phase 2C: 外部词典画师标签的溯源记录.

    每个用户从外部词典选择的 artist tag 附带一条 provenance，
    可在节点输出或 diagnostics 中追踪数据来源。
    """
    tag: str = ""                                            # e.g. "@kantoku"
    source: str = "user_selected_from_external_dictionary"
    provider: str = "ThetaCursed/Anima-Style-Explorer"
    candidate_only_before_selection: bool = True
    verification_status: str = "third_party_index"
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag,
            "source": self.source,
            "provider": self.provider,
            "candidate_only_before_selection": self.candidate_only_before_selection,
            "verification_status": self.verification_status,
            "risk_flags": list(self.risk_flags),
        }


@dataclass
class LoraStrategy:
    """v0.2: LoRA 触发词策略 — 本节点不加载 LoRA，只记录已有资产引用."""
    requested: bool = False
    lora_assets: List[str] = field(default_factory=list)
    trigger_tags: List[str] = field(default_factory=list)
    source_refs: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# ── C2: Token Slot Fidelity ────────────────────────────────────────────

@dataclass
class FidelityPin:
    """Marks a canonical token that MUST appear verbatim in the final prompt.

    Only created for token_verified=true resolved anchors (E2-E4).
    E0/E1/UNRESOLVED/AMBIGUOUS anchors get required=False.
    """
    asset_token: str = ""                        # Canonical Danbooru tag
    raw_user_mention: str = ""                   # Original user text (e.g. "大黑塔")
    display_name: str = ""                       # Profile display name (e.g. "The Herta")
    series_tag: str = ""                         # Associated series (e.g. "honkai:_star_rail")
    resolution_status: str = "unresolved"        # From ResolutionStatus enum value
    evidence_level: str = "E0_no_evidence"       # From EvidenceLevel enum value
    token_verified: bool = False                 # Must be True for required=True
    required: bool = False                       # Only True for E2-E4 + resolved_*
    typo_corrected: bool = False                 # True if resolved_fuzzy via typo correction
    original_query: str = ""                     # Original user query before correction
    # C2.5 — Cross-stage correlation and slot routing
    anchor_id: str = ""                          # From ResolvedAssetAnchor.anchor_id
    namespace: str = "danbooru"                  # From ResolvedAssetAnchor.namespace
    token_format: str = "canonical_danbooru_tag"  # From ResolvedAssetAnchor.token_format

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset_token": self.asset_token,
            "raw_user_mention": self.raw_user_mention,
            "display_name": self.display_name,
            "series_tag": self.series_tag,
            "resolution_status": self.resolution_status,
            "evidence_level": self.evidence_level,
            "token_verified": self.token_verified,
            "required": self.required,
            "typo_corrected": self.typo_corrected,
            "original_query": self.original_query,
            "anchor_id": self.anchor_id,
            "namespace": self.namespace,
            "token_format": self.token_format,
        }


@dataclass
class FidelityTraceItem:
    """Records each stage's handling of a fidelity token.

    Stages: node_r → node1_plan → renderer → validator
    """
    token: str = ""         # The canonical asset_token being traced
    stage: str = ""         # node_r | node1_plan | renderer | validator
    status: str = ""        # resolved_exact | pin_created | injected | verified | missing | corrupted
    detail: str = ""        # Human-readable detail

    def to_dict(self) -> Dict[str, Any]:
        return {
            "token": self.token,
            "stage": self.stage,
            "status": self.status,
            "detail": self.detail,
        }


@dataclass
class FidelityViolation:
    """A single fidelity violation found by the post-render validator."""
    token: str = ""
    violation_type: str = ""    # missing | modified | negative_prompt_position
    expected: str = ""
    actual: str = ""
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "token": self.token,
            "violation_type": self.violation_type,
            "expected": self.expected,
            "actual": self.actual,
            "detail": self.detail,
        }


@dataclass
class FidelityReport:
    """Post-render fidelity validation report. Attached to AnimaRenderPackage."""
    status: str = "PASS"                              # PASS | HARD_FAIL
    pins: List[FidelityPin] = field(default_factory=list)
    violations: List[FidelityViolation] = field(default_factory=list)
    trace: List[FidelityTraceItem] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "pins": [p.to_dict() for p in self.pins],
            "violations": [v.to_dict() for v in self.violations],
            "trace": [t.to_dict() for t in self.trace],
        }


@dataclass
class NegativePlan:
    """v0.2: baseline_quality_negative 移出，由 Node 2 确定性管理."""
    user_stated_negative: List[str] = field(default_factory=list)
    safety_negative: List[str] = field(default_factory=list)
    technical_negative_candidates: List[str] = field(default_factory=list)
    source_refs: List[str] = field(default_factory=list)


@dataclass
class Omission:
    concept_id: str = ""
    reason: str = ""  # not_visual | duplicate | unsafe_without_explicit_intent | unsupported | conflict
    severity: str = "info"  # info | warning | error


@dataclass
class LLMDecision:
    decision: str = ""
    input_refs: List[str] = field(default_factory=list)
    rationale: str = ""


@dataclass
class GuardHints:
    must_include_concept_ids: List[str] = field(default_factory=list)
    mutual_exclusive_slots: List[str] = field(default_factory=list)
    requires_explicit_intent_checks: List[str] = field(default_factory=list)
    scene_only_mode: bool = False              # v0.2
    anime_scope_warnings: List[str] = field(default_factory=list)  # v0.2


@dataclass
class AnimaAssemblyPlan:
    """Node 1 output — structured assembly plan (v0.2 audit). Does NOT contain final prompt strings."""
    schema_version: str = "anima_assembly_plan_v0.2"
    model_family: str = "anima"
    case_id: str = ""
    source_ir_id: str = ""
    assembler_version: str = "0.2-audit"
    assembly_mode: str = "hybrid"  # hybrid | tag_heavy | natural_language_heavy
    quality_strategy: QualityStrategy = field(default_factory=QualityStrategy)
    safety_strategy: SafetyStrategy = field(default_factory=SafetyStrategy)
    style_strategy: StyleStrategy = field(default_factory=StyleStrategy)      # v0.2 new
    lora_strategy: LoraStrategy = field(default_factory=LoraStrategy)         # v0.2 new
    subject_blocks: List[SubjectBlock] = field(default_factory=list)
    global_visual_tags: GlobalVisualTags = field(default_factory=GlobalVisualTags)
    natural_language_caption: NaturalLanguageCaption = field(default_factory=NaturalLanguageCaption)
    negative_plan: NegativePlan = field(default_factory=NegativePlan)
    omissions: List[Omission] = field(default_factory=list)
    llm_decisions: List[LLMDecision] = field(default_factory=list)
    guard_hints: GuardHints = field(default_factory=GuardHints)
    # C2 — Token Slot Fidelity
    fidelity_pins: List[FidelityPin] = field(default_factory=list)
    fidelity_trace: List[FidelityTraceItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return _serialize(self)


# ── Node 2: Render Package ─────────────────────────────────────────────

@dataclass
class GenerationSettings:
    width: int = 1024
    height: int = 1024
    steps: int = 30
    cfg: float = 4.5
    sampler: str = "euler"
    scheduler: str = "normal"
    seed: int = 0


@dataclass
class WorkflowBinding:
    workflow_template_id: str = ""
    positive_prompt_node_id: str = ""
    negative_prompt_node_id: str = ""
    workflow_template_hash: str = ""


@dataclass
class ConceptTrace:
    concept_id: str = ""
    surface: str = ""
    final_location: str = ""  # positive_tag | positive_caption | negative_prompt | omitted_with_reason
    prompt_span: str = ""


@dataclass
class Provenance:
    assembler_version: str = ""
    renderer_version: str = ""
    linter_rules_version: str = ""
    config_hash: str = ""
    source_trace: Dict[str, Any] = field(default_factory=dict)
    concept_trace: List[ConceptTrace] = field(default_factory=list)


@dataclass
class LintCoverage:
    user_stated_core_present_rate: float = 1.0
    required_character_anchors_present: bool = True
    negative_intent_present: bool = True
    sdxl_residue_count: int = 0
    raw_json_leakage_count: int = 0


@dataclass
class LintEntry:
    rule_id: str = ""
    severity: str = "error"  # error | warning
    message: str = ""
    location: str = ""


@dataclass
class LintReport:
    status: str = "PASS"  # PASS | FAIL
    errors: List[LintEntry] = field(default_factory=list)
    warnings: List[LintEntry] = field(default_factory=list)
    coverage: LintCoverage = field(default_factory=LintCoverage)


@dataclass
class AnimaRenderPackage:
    """Node 2 output — final prompt strings ready for ComfyUI injection."""
    schema_version: str = "anima_render_package_v0.1"
    model_family: str = "anima"
    case_id: str = ""
    source_ir_id: str = ""
    positive_prompt: str = ""
    negative_prompt: str = ""
    generation_settings: GenerationSettings = field(default_factory=GenerationSettings)
    workflow_binding: WorkflowBinding = field(default_factory=WorkflowBinding)
    provenance: Provenance = field(default_factory=Provenance)
    lint_report: LintReport = field(default_factory=LintReport)
    # C2 — Token Slot Fidelity
    fidelity_report: Optional[FidelityReport] = None

    def to_dict(self) -> dict:
        return _serialize(self)


# ── ComfyWorkflowInjectorRunner ─────────────────────────────────────────

@dataclass
class ModelFiles:
    unet: str = ""
    clip: str = ""
    vae: str = ""


@dataclass
class OutputImage:
    path: str = ""
    sha256: str = ""
    width: int = 1024
    height: int = 1024


@dataclass
class ComfyLogs:
    stdout_path: str = ""
    stderr_path: str = ""
    comfy_history_path: str = ""


@dataclass
class RunFailure:
    stage: str = "none"  # workflow_load | prompt_injection | queue_prompt | sampling | save_image | timeout | none
    message: str = ""


@dataclass
class AnimaRunManifest:
    """ComfyWorkflowInjectorRunner output — complete execution record."""
    schema_version: str = "anima_run_manifest_v0.1"
    case_id: str = ""
    comfy_run_id: str = ""
    status: str = "FAILED"  # SUCCESS | FAILED | BLOCKED_BY_LINTER | TIMEOUT
    workflow_template_id: str = ""
    workflow_final_json_path: str = ""
    workflow_hash: str = ""
    positive_prompt_node_id: str = ""
    negative_prompt_node_id: str = ""
    model_files: ModelFiles = field(default_factory=ModelFiles)
    generation_settings: GenerationSettings = field(default_factory=GenerationSettings)
    seed: int = 0
    output_images: List[OutputImage] = field(default_factory=list)
    logs: ComfyLogs = field(default_factory=ComfyLogs)
    failure: RunFailure = field(default_factory=RunFailure)

    def to_dict(self) -> dict:
        return _serialize(self)


# ── Audit Package ───────────────────────────────────────────────────────

@dataclass
class CaseCounts:
    ir_readiness_cases: int = 0
    node_unit_cases: int = 0
    behavior_test_cases: int = 0
    e2e_cases: int = 0
    failed_cases: int = 0
    fallback_cases: int = 0
    repair_cases: int = 0
    excluded_cases: int = 0
    total_cases: int = 0
    passed_cases: int = 0
    blocked_cases: int = 0


@dataclass
class AuditManifest:
    package_id: str = ""
    created_at: str = ""
    created_by: str = "local_agent"
    git_commit: str = ""
    branch: str = "dev"
    model_family: str = "anima"
    scope: str = "IR-after Anima pipeline implementation and tests"
    architecture_source: str = "ANIMA_PIPELINE_ARCHITECTURE_V2.md"
    workflow_template_hash: str = ""
    config_hashes: Dict[str, str] = field(default_factory=dict)
    environment: Dict[str, str] = field(default_factory=dict)
    model_files: Dict[str, str] = field(default_factory=dict)
    case_counts: CaseCounts = field(default_factory=CaseCounts)

    def to_dict(self) -> dict:
        return _serialize(self)


# ── Serialization helper ────────────────────────────────────────────────

def _serialize(obj: Any) -> Any:
    """Recursively convert dataclasses to dicts, handling nested objects."""
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize(v) for v in obj]
    if hasattr(obj, '__dataclass_fields__'):
        return {k: _serialize(v) for k, v in asdict(obj).items()}
    return obj
