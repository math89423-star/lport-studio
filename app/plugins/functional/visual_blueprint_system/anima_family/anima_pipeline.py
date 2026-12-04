"""
Anima Pipeline Orchestrator — full end-to-end pipeline.

Chains: Node 0 → Node 1 → Node 2 → ComfyWorkflowInjectorRunner

Blueprint ref: ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1 §18.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .nodes import (
    assemble_plan,
    lint_package,
    quick_check,
    render_package,
    run_workflow,
    validate_ir_readiness,
)
from .schemas.anima_schemas import (
    AnimaAssemblyPlan,
    AnimaIRReadinessReport,
    AnimaRenderPackage,
    AnimaRunManifest,
    ArtistTagProvenance,
    FidelityPin,
    FidelityReport,
)
from .fidelity import build_fidelity_pins, validate_fidelity
from .identity_creative_conflict import resolve_identity_creative_conflict
from .patrol import collect_patrol
from .external_asset_resolver.schemas import ResolvedAssetAnchor
from .external_asset_resolver.enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
    FallbackMode,
)
from .config import get_renderer_config

_logger = logging.getLogger(__name__)


# ── C2.5: Deserialization ──────────────────────────────────────────────────

def _deserialize_resolved_anchors(
    raw_anchors: List[Dict[str, Any]],
) -> List[ResolvedAssetAnchor]:
    """Deserialize dict list from Node R into ResolvedAssetAnchor objects.

    Handles both enum-value strings and raw enum objects in serialized data.
    Raises ValueError on critical deserialization failure.
    """
    from .external_asset_resolver.schemas import CharacterProfile

    anchors: List[ResolvedAssetAnchor] = []
    for i, data in enumerate(raw_anchors):
        if not isinstance(data, dict):
            raise ValueError(
                f"resolved_anchors[{i}] is not a dict: {type(data).__name__}"
            )

        try:
            # ── Deserialize profile ──
            profile_data = data.get("profile", {}) or {}
            profile = CharacterProfile(
                series_tag=profile_data.get("series_tag", ""),
                display_name=profile_data.get("display_name", ""),
                aliases=profile_data.get("aliases", []),
            )

            # ── Resolve enums from string values ──
            def _resolve_enum(enum_cls, value, default):
                if value is None:
                    return default
                if isinstance(value, str):
                    try:
                        return enum_cls(value)
                    except ValueError:
                        return default
                return value

            anchor = ResolvedAssetAnchor(
                asset_type=_resolve_enum(AssetType, data.get("asset_type"), AssetType.CHARACTER),
                asset_token=data.get("asset_token"),
                namespace=_resolve_enum(Namespace, data.get("namespace"), Namespace.DANBOORU),
                token_format=_resolve_enum(TokenFormat, data.get("token_format"), TokenFormat.CANONICAL_DANBOORU_TAG),
                resolution_status=_resolve_enum(ResolutionStatus, data.get("resolution_status"), ResolutionStatus.UNRESOLVED),
                confidence=float(data.get("confidence", 0.0)),
                evidence_level=_resolve_enum(EvidenceLevel, data.get("evidence_level"), EvidenceLevel.E0_NO_EVIDENCE),
                token_verified=bool(data.get("token_verified", False)),
                renderer_gate=_resolve_enum(RendererGate, data.get("renderer_gate"), RendererGate.RESTRICT),
                fallback_mode=_resolve_enum(FallbackMode, data.get("fallback_mode"), FallbackMode.NO_CHARACTER_TOKEN),
                raw_user_mention=str(data.get("raw_user_mention", "")),
                anchor_id=str(data.get("anchor_id", "")),
                profile=profile,
                candidates=data.get("candidates", []),
                provenance=data.get("provenance", {}),
                diagnostics=data.get("diagnostics", {}),
                risk_flags=data.get("risk_flags", []),
            )
            anchors.append(anchor)
        except Exception as e:
            raise ValueError(
                f"Failed to deserialize resolved_anchors[{i}]: {e}"
            ) from e

    return anchors


async def run_anima_pipeline(
    visual_blueprint_ir: Dict[str, Any],
    raw_user_intent: str = "",
    case_id: str = "",
    llm_call: Optional[Callable] = None,
    comfyui_url: str = "http://127.0.0.1:8188",
    workflow_template_path: Optional[str] = None,
    run_dir: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    skip_comfyui: bool = False,
    artist_tags_override: Optional[List[str]] = None,
    resolved_anchors: Optional[List[Dict[str, Any]]] = None,  # C2: from Node R
) -> Dict[str, Any]:
    """
    Run the full Anima pipeline end-to-end.

    Args:
        visual_blueprint_ir: The VisualBlueprintIR dict (v1.3) from LLM-0I.
        raw_user_intent: Original user intent text.
        case_id: Case identifier.
        llm_call: Async callable for LLM calls (system_prompt, user_prompt) -> str.
        comfyui_url: ComfyUI server URL.
        workflow_template_path: Path to Anima workflow template JSON.
        run_dir: Output directory.
        config: Optional pipeline config overrides.
        skip_comfyui: If True, stop after Node 2 (no ComfyUI execution).
        artist_tags_override: Optional user-selected @artist tags from external
            dictionary (ThetaCursed/Anima-Style-Explorer). Injected into
            StyleStrategy.artist_tags after Node 1 assembly. Tags without @
            prefix are auto-prefixed.

    Returns:
        Dict with all intermediate and final outputs.
    """
    cfg = _resolve_config(config)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if run_dir is None:
        run_dir = f"runs/anima/{timestamp}_{case_id or 'unknown'}"

    results: Dict[str, Any] = {
        "run_id": f"anima_{timestamp}",
        "case_id": case_id,
        "timestamp": timestamp,
    }

    # ── Node 0: IR Readiness Validation ─────────────────────────────
    _logger.info("[Node 0] Validating IR readiness for case %s...", case_id)
    readiness_report = validate_ir_readiness(
        visual_blueprint_ir,
        raw_user_intent=raw_user_intent,
        case_id=case_id,
        config=cfg.get("node0_config"),
    )
    results["node0_readiness"] = readiness_report.to_dict()

    # Save Node 0 output
    _save_node_output(run_dir, "node0_ir_readiness", f"{case_id}_readiness_report.json",
                      readiness_report.to_dict())

    if readiness_report.status == "FAIL":
        _logger.warning("[Node 0] IR readiness FAIL for case %s — aborting pipeline", case_id)
        results["pipeline_status"] = "BLOCKED_BY_NODE0"
        results["node0_patches"] = [p.to_dict() for p in readiness_report.required_ir_patches]
        return results

    if readiness_report.status == "BLOCKED":
        _logger.warning("[Node 0] IR readiness BLOCKED for case %s", case_id)
        results["pipeline_status"] = "BLOCKED_BY_NODE0"
        return results

    _logger.info("[Node 0] IR readiness: %s (scores: %s)",
                 readiness_report.status, readiness_report.readiness_scores)

    # ── C2: Build fidelity pins from resolved anchors ──────────────
    fidelity_pins_serialized: List[Dict[str, Any]] = []
    resolved_anchor_objects: List[ResolvedAssetAnchor] = []
    if resolved_anchors:
        _logger.info("[C2] Deserializing %d resolved anchor(s) from dicts", len(resolved_anchors))
        try:
            resolved_anchor_objects = _deserialize_resolved_anchors(resolved_anchors)
        except ValueError as e:
            _logger.error("[C2] Failed to deserialize resolved_anchors: %s", e)
            results["pipeline_status"] = "PIPELINE_ERROR"
            results["pipeline_error"] = f"invalid_resolved_anchor: {e}"
            return results

        _logger.info("[C2] Building fidelity pins from %d resolved anchor object(s)", len(resolved_anchor_objects))
        pins, trace = build_fidelity_pins(resolved_anchor_objects)
        fidelity_pins_serialized = [p.to_dict() for p in pins]
        results["c2_fidelity_pins"] = fidelity_pins_serialized
        results["c2_fidelity_trace"] = [t.to_dict() for t in trace]
        _save_node_output(run_dir, "c2_fidelity", f"{case_id}_fidelity_pins.json",
                          {"pins": [p.to_dict() for p in pins],
                           "trace": [t.to_dict() for t in trace]})

    # ── Node 1: Assemble Plan ───────────────────────────────────────
    _logger.info("[Node 1] Assembling plan for case %s...", case_id)
    assembly_plan = await assemble_plan(
        visual_blueprint_ir,
        raw_user_intent=raw_user_intent,
        case_id=case_id,
        llm_call=llm_call,
        config=cfg.get("node1_config"),
        resolved_anchors=resolved_anchors,       # C2
        fidelity_pins=fidelity_pins_serialized,  # C2
    )
    _logger.info("[Node 1] Assembly plan ready: mode=%s, subjects=%d, omissions=%d",
                 assembly_plan.assembly_mode,
                 len(assembly_plan.subject_blocks),
                 len(assembly_plan.omissions))

    # ── Inject user-selected artist tags (external dictionary) ─────────
    # Must run BEFORE to_dict() snapsnots so injected tags appear in results.
    artist_tag_provenance: List[Dict[str, Any]] = []
    if artist_tags_override:
        _logger.info("[Pipeline] Injecting %d user-selected artist tag(s): %s",
                     len(artist_tags_override), artist_tags_override)
        for tag in artist_tags_override:
            formatted = tag.strip()
            if not formatted.startswith("@"):
                formatted = "@" + formatted
            if formatted not in assembly_plan.style_strategy.artist_tags:
                assembly_plan.style_strategy.artist_tags.append(formatted)
                assembly_plan.style_strategy.source_refs.append(
                    "user_selected_from_external_dictionary__ThetaCursed/Anima-Style-Explorer"
                )
            # Phase 2C: 为每个用户选择的 tag 记录 provenance
            provenance = ArtistTagProvenance(
                tag=formatted,
                source="user_selected_from_external_dictionary",
                provider="ThetaCursed/Anima-Style-Explorer",
                candidate_only_before_selection=True,
                verification_status="third_party_index",
                risk_flags=[],
            )
            artist_tag_provenance.append(provenance.to_dict())
    results["artist_tag_provenance"] = artist_tag_provenance

    # Snapshot plan AFTER injection (so artist_tags appear in results)
    results["node1_assembly_plan"] = assembly_plan.to_dict()
    _save_node_output(run_dir, "node1_assembly", f"{case_id}_assembly_plan.json",
                      assembly_plan.to_dict())

    # ── C3: Identity / Creative Conflict Resolution ──────────────────
    # Runs AFTER Node 1 enrichment, BEFORE Node 2 rendering.
    # Blueprint ref: C3_IDENTITY_CREATIVE_CONFLICT_RESOLUTION_BLUEPRINT §9
    c3_reports: List[Any] = []
    c3_tag_roles: List[Any] = []
    if resolved_anchors:
        _logger.info("[C3] Resolving identity/creative conflicts for case %s...", case_id)
        try:
            c3_plan, c3_reports, c3_tag_roles = resolve_identity_creative_conflict(
                plan=assembly_plan,
                resolved_anchors=resolved_anchors,
                raw_user_text=raw_user_intent,
            )
            # Update assembly_plan with C3-modified plan for Node 2 consumption
            assembly_plan = c3_plan
            results["c3_conflict_resolution"] = {
                "reports": [r.to_dict() for r in c3_reports],
                "tag_roles": [tr.to_dict() for tr in c3_tag_roles],
            }
            _save_node_output(run_dir, "c3_conflict", f"{case_id}_c3_conflict.json",
                              results["c3_conflict_resolution"])
            _logger.info("[C3] Conflict resolution complete: %d report(s), %d tag role(s)",
                         len(c3_reports), len(c3_tag_roles))
        except Exception as e:
            _logger.warning("[C3] Conflict resolution failed (non-fatal): %s", e)
            results["c3_conflict_error"] = str(e)

    # ── Node 2: Render + Lint ───────────────────────────────────────
    _logger.info("[Node 2] Rendering package for case %s...", case_id)
    renderer_config = cfg.get("node2_config") or get_renderer_config()

    render_pkg = render_package(
        assembly_plan,
        case_id=case_id,
        config=renderer_config,
        workflow_binding=cfg.get("workflow_binding"),
    )
    results["node2_render_package"] = render_pkg.to_dict()

    # Save Node 2 output
    _save_node_output(run_dir, "node2_render_lint", f"{case_id}_render_package.json",
                      render_pkg.to_dict())

    lint_status = render_pkg.lint_report.status
    _logger.info("[Node 2] Render package ready: lint=%s, errors=%d, pos_prompt=%d chars, neg_prompt=%d chars",
                 lint_status,
                 len(render_pkg.lint_report.errors),
                 len(render_pkg.positive_prompt),
                 len(render_pkg.negative_prompt))

    if lint_status == "FAIL":
        _logger.warning("[Node 2] Linter FAIL for case %s — aborting before ComfyUI", case_id)
        results["pipeline_status"] = "BLOCKED_BY_LINTER"
        results["lint_errors"] = [e.to_dict() for e in render_pkg.lint_report.errors]
        return results

    # ── C2: Post-render Fidelity Validation ─────────────────────────
    if fidelity_pins_serialized:
        pos = render_pkg.positive_prompt
        neg = render_pkg.negative_prompt
        # Reconstruct FidelityPin objects from serialized dicts
        fpins = [FidelityPin(**p) for p in fidelity_pins_serialized]
        # Use plan-level trace if available, else empty
        ftrace = list(assembly_plan.fidelity_trace) if hasattr(assembly_plan, 'fidelity_trace') else []

        fidelity_validation = validate_fidelity(pos, neg, fpins, ftrace)
        render_pkg.fidelity_report = fidelity_validation
        results["c2_fidelity_report"] = fidelity_validation.to_dict()

        _logger.info("[C2] Fidelity validation: %s (%d violation(s))",
                     fidelity_validation.status, len(fidelity_validation.violations))

        if fidelity_validation.status == "HARD_FAIL":
            _logger.warning("[C2] Fidelity HARD_FAIL for case %s — aborting pipeline", case_id)
            results["pipeline_status"] = "BLOCKED_BY_FIDELITY"
            results["c2_fidelity_violations"] = [v.to_dict() for v in fidelity_validation.violations]
            return results

    # ── C5: Patrol ────────────────────────────────────────────────────
    # L0 deterministic patrol. Collects issues from all upstream modules.
    # Blueprint ref: C5_3_PASSIVE_PATROL_COLLECTOR §2
    _logger.info("[C5] Collecting patrol for case %s...", case_id)
    try:
        patrol_report = collect_patrol(
            resolved_anchors=resolved_anchors,
            fidelity_report=fidelity_validation if fidelity_pins_serialized else None,
            c3_reports=c3_reports if c3_reports else None,
            run_id=results.get("run_id", ""),
        )
        results["c5_patrol_report"] = patrol_report.to_dict()
        _save_node_output(run_dir, "c5_patrol", f"{case_id}_patrol_report.json",
                          patrol_report.to_dict())
        _logger.info("[C5] Patrol complete: %d issue(s), status=%s",
                     len(patrol_report.issues), patrol_report.patrol_status)
    except Exception as e:
        _logger.warning("[C5] Patrol collection failed (non-fatal): %s", e)
        results["c5_patrol_error"] = str(e)

    # ── ComfyWorkflowInjectorRunner ──────────────────────────────────
    if skip_comfyui:
        _logger.info("[ComfyUI] Skipped (skip_comfyui=True)")
        results["pipeline_status"] = "NODE2_ONLY"
        return results

    _logger.info("[ComfyUI] Running workflow injection for case %s...", case_id)

    if workflow_template_path is None:
        workflow_template_path = _resolve_workflow_template(cfg)

    comfyui_url_resolved = cfg.get("comfyui_url", comfyui_url)

    run_manifest = await run_workflow(
        render_pkg,
        workflow_template_path=workflow_template_path,
        comfyui_api_url=comfyui_url_resolved,
        case_id=case_id,
        run_dir=os.path.join(run_dir, "comfy_runs"),
        timeout_seconds=cfg.get("comfyui_timeout", 600),
        config=cfg.get("comfyui_config"),
    )
    results["comfyui_run_manifest"] = run_manifest.to_dict()

    # Save manifest
    _save_node_output(run_dir, "comfy_runs", f"{case_id}_run_manifest.json",
                      run_manifest.to_dict())

    results["pipeline_status"] = "SUCCESS" if run_manifest.status == "SUCCESS" else "FAILED"
    _logger.info("[Pipeline] Complete: status=%s", results["pipeline_status"])

    return results


def run_anima_pipeline_sync(
    visual_blueprint_ir: Dict[str, Any],
    **kwargs,
) -> Dict[str, Any]:
    """Synchronous wrapper for run_anima_pipeline (no ComfyUI execution).

    Runs Node 0 → Node 1 (deterministic fallback) → Node 2.
    Suitable for testing without async/LLM/ComfyUI dependencies.
    """
    import asyncio

    kwargs["skip_comfyui"] = True
    kwargs.setdefault("llm_call", None)  # Use deterministic fallback

    return asyncio.run(run_anima_pipeline(visual_blueprint_ir, **kwargs))


# ── Helpers ──────────────────────────────────────────────────────────────

def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolve pipeline config with defaults."""
    defaults = {
        "node0_config": None,
        "node1_config": None,
        "node2_config": None,
        "comfyui_config": None,
        "comfyui_url": "http://127.0.0.1:8188",
        "comfyui_timeout": 600,
        "workflow_binding": {
            "template_id": "anima_standard_t2i_v0",
            "positive_prompt_node_id": "7",
            "negative_prompt_node_id": "5",
        },
    }
    if config:
        defaults.update(config)
    return defaults


def _resolve_workflow_template(cfg: Dict[str, Any]) -> str:
    """Resolve the Anima workflow template path."""
    paths = [
        cfg.get("workflow_template_path"),
        os.path.join(os.path.dirname(__file__), "workflow_templates",
                     "Anima标准文生图模版_457224f2.json"),
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                     "backend", "workflows_template",
                     "Anima标准文生图模版_457224f2.json"),
    ]
    for p in paths:
        if p and os.path.exists(p):
            return p
    raise FileNotFoundError("Anima workflow template not found")


def _save_node_output(run_dir: str, subdir: str, filename: str, data: Any) -> None:
    """Save a node output to the run directory."""
    path = os.path.join(run_dir, subdir)
    os.makedirs(path, exist_ok=True)
    filepath = os.path.join(path, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
