"""Anima family schemas — canonical data structures."""
from .anima_schemas import (
    # Node 0
    AnimaIRReadinessReport,
    IRReadinessScores,
    RequiredIRPatch,
    IREvidence,
    # Node 1
    AnimaAssemblyPlan,
    QualityStrategy,
    SafetyStrategy,
    CharacterAnchor,
    SubjectBlock,
    GlobalVisualTags,
    NaturalLanguageCaption,
    StyleStrategy,
    LoraStrategy,
    NegativePlan,
    Omission,
    LLMDecision,
    GuardHints,
    # C2 — Token Slot Fidelity
    FidelityPin,
    FidelityTraceItem,
    FidelityViolation,
    FidelityReport,
    # Node 2
    AnimaRenderPackage,
    GenerationSettings,
    WorkflowBinding,
    ConceptTrace,
    Provenance,
    LintReport,
    LintEntry,
    LintCoverage,
    # ComfyWorkflowInjectorRunner
    AnimaRunManifest,
    ModelFiles,
    OutputImage,
    ComfyLogs,
    RunFailure,
    # Audit
    AuditManifest,
    CaseCounts,
)

__all__ = [
    "AnimaIRReadinessReport", "IRReadinessScores", "RequiredIRPatch", "IREvidence",
    "AnimaAssemblyPlan", "QualityStrategy", "SafetyStrategy", "CharacterAnchor",
    "SubjectBlock", "GlobalVisualTags", "NaturalLanguageCaption", "StyleStrategy",
    "LoraStrategy", "NegativePlan", "Omission", "LLMDecision", "GuardHints",
    "ArtistTagProvenance",
    "FidelityPin", "FidelityTraceItem", "FidelityViolation", "FidelityReport",
    "AnimaRenderPackage", "GenerationSettings", "WorkflowBinding", "ConceptTrace",
    "Provenance", "LintReport", "LintEntry", "LintCoverage",
    "AnimaRunManifest", "ModelFiles", "OutputImage", "ComfyLogs", "RunFailure",
    "AuditManifest", "CaseCounts",
]
