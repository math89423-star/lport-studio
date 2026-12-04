"""
C5.3 — Deterministic Patrol Collector (L0).

Purely deterministic — no LLM calls. Collects PatrolIssues from
resolved anchors, fidelity reports, C3 reports, and release boundary.

Blueprint ref: §C5.3 Passive Patrol Report
AR-14: Deterministic only, summary never overrules L0
AR-15: issue_type 1:1 maps to blame_layer
AR-16: recommended_human_action is data field only
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from ..external_asset_resolver.enums import ResolutionStatus, RendererGate
from .schemas import (
    PatrolReport,
    PatrolIssue,
    PatrolAssetSummary,
    ReleaseCleanSummary,
)


# ── 1:1 Mapping: issue_type → blame_layer (AR-15) ─────────────────────────

ISSUE_TO_BLAME: Dict[str, str] = {
    "provider_unavailable": "external_provider",
    "provider_timeout": "external_provider",
    "provider_coverage_gap": "external_provider",
    "unresolved_asset": "external_provider",
    "descriptive_fallback_used": "external_provider",
    "ambiguous_candidate": "user_decision",
    "non_verified_resolved": "resolver",
    "token_verified_gate_violation": "resolver",
    "fidelity_missing_token": "fidelity_chain",
    "fidelity_modified_token": "fidelity_chain",
    "fidelity_negative_leak": "fidelity_chain",
    "c3_conflict_unresolved": "c3_conflict",
    "safety_block": "safety_gate",
    "release_pollution": "release_boundary",
    "release_clean_not_checked": "release_boundary",
    "ui_state_mismatch": "interaction_layer",
    "decision_without_reverification": "interaction_layer",
    "unknown_log_autofeed": "release_boundary",
    # AR-26/AR-27: Franchise/series verification issues
    "franchise_token_series_mismatch": "resolver",
    "bare_name_ambiguous": "user_decision",
    "llm_inferred_franchise": "resolver",
    "llm_inferred_franchise_rejected": "resolver",
    "system_disambiguated_series": "resolver",
    "bare_name_unresolved": "external_provider",
}


# ── Severity Rules (AR-14) ─────────────────────────────────────────────────

BLOCK_ISSUE_TYPES: set[str] = {
    "safety_block",
    "fidelity_missing_token",
    "fidelity_modified_token",
    "fidelity_negative_leak",
    "release_pollution",
    "non_verified_resolved",
    "token_verified_gate_violation",
}

WARN_ISSUE_TYPES: set[str] = {
    "ambiguous_candidate",
    "unresolved_asset",
    "provider_unavailable",
    "provider_timeout",
    "provider_coverage_gap",
    "descriptive_fallback_used",
    "release_clean_not_checked",
    "ui_state_mismatch",
    "decision_without_reverification",
    # AR-26/AR-27: Franchise verification warnings
    "franchise_token_series_mismatch",
    "bare_name_ambiguous",
    "llm_inferred_franchise",
    "llm_inferred_franchise_rejected",
    "bare_name_unresolved",
}

INFO_ISSUE_TYPES: set[str] = {
    "c3_conflict_unresolved",
    "unknown_log_autofeed",
    # AR-27: System disambiguation is informational
    "system_disambiguated_series",
}


def _severity_for(issue_type: str) -> str:
    """Fixed severity rule for each issue_type."""
    if issue_type in BLOCK_ISSUE_TYPES:
        return "block"
    if issue_type in WARN_ISSUE_TYPES:
        return "warn"
    return "info"


# ── Recommended Human Action (AR-16) ────────────────────────────────────────

RECOMMENDED_ACTIONS: Dict[str, str] = {
    "ambiguous_candidate": "choose_candidate",
    "unresolved_asset": "edit_query",
    "provider_unavailable": "inspect_provider",
    "provider_timeout": "inspect_provider",
    "provider_coverage_gap": "inspect_provider",
    "descriptive_fallback_used": "inspect_provider",
    "fidelity_missing_token": "stop_route",
    "fidelity_modified_token": "stop_route",
    "fidelity_negative_leak": "stop_route",
    "safety_block": "stop_route",
    "release_pollution": "stop_route",
    "non_verified_resolved": "stop_route",
    "token_verified_gate_violation": "stop_route",
    "c3_conflict_unresolved": "confirm_candidate",
    "ui_state_mismatch": "inspect_provider",
    "decision_without_reverification": "edit_query",
    # AR-26/AR-27: Franchise verification actions
    "franchise_token_series_mismatch": "inspect_provider",
    "bare_name_ambiguous": "choose_candidate",
    "llm_inferred_franchise": "inspect_provider",
    "llm_inferred_franchise_rejected": "edit_query",
    "system_disambiguated_series": "confirm_candidate",
    "bare_name_unresolved": "edit_query",
}


# ── Public API ──────────────────────────────────────────────────────────────

def collect_patrol(
    resolved_anchors: List[Any],
    fidelity_report: Optional[Any] = None,
    c3_reports: Optional[List[Any]] = None,
    release_summary: Optional[ReleaseCleanSummary] = None,
    run_id: Optional[str] = None,
) -> PatrolReport:
    """Collect deterministic L0 patrol report from pipeline outputs.

    AR-14: No LLM calls. All decisions are fixed-rule.
    AR-15: Every issue has 1:1 issue_type → blame_layer.
    AR-16: recommended_human_action is data field only.

    Args:
        resolved_anchors: List of ResolvedAssetAnchor (objects or dicts).
        fidelity_report: FidelityReport from C2 validator (optional).
        c3_reports: List of IdentityCreativeConflictReport from C3 (optional).
        release_summary: ReleaseCleanSummary from release scanner (optional).
        run_id: Run identifier (auto-generated if not provided).

    Returns:
        PatrolReport with status, issues, summaries, and agent-readable text.
    """
    if run_id is None:
        run_id = f"patrol_{uuid.uuid4().hex[:12]}"

    issues: List[PatrolIssue] = []
    summaries: List[PatrolAssetSummary] = []

    # ── 1. Per-anchor patrol ───────────────────────────────────────────
    for anchor in resolved_anchors:
        anchor_dict = _to_dict(anchor)

        asset_type = _strval(anchor, "asset_type", "character")
        anchor_id = _strval(anchor, "anchor_id", "")
        asset_token = _strval(anchor, "asset_token", "") or None
        resolution_status = _strval(anchor, "resolution_status", "unresolved")
        token_verified = _boolval(anchor, "token_verified", False)
        renderer_gate = _strval(anchor, "renderer_gate", "restrict")
        evidence_level = _strval(anchor, "evidence_level", "E0_no_evidence")
        providers = list(anchor_dict.get("provenance", {}).get("sources", [])) if isinstance(anchor_dict.get("provenance"), dict) else []
        risk_flags = list(anchor_dict.get("risk_flags", [])) if isinstance(anchor_dict.get("risk_flags"), list) else []

        # ── Safety gate check ──
        if renderer_gate == "block":
            issues.append(_make_issue(
                "safety_block", asset_type=asset_type, anchor_id=anchor_id,
                evidence={"renderer_gate": "block", "asset_token": asset_token},
                risk_flags=risk_flags,
            ))

        # ── Resolution status checks ──
        if resolution_status in ("unresolved",):
            issues.append(_make_issue(
                "unresolved_asset", asset_type=asset_type, anchor_id=anchor_id,
                evidence={"resolution_status": resolution_status, "asset_token": asset_token},
                risk_flags=risk_flags,
            ))

            # C6.2F: Provider timeout / miss / unavailable differentiation
            provider_trace = anchor_dict.get("provenance", {}).get("provider_trace", {}) if isinstance(anchor_dict.get("provenance"), dict) else {}
            if isinstance(provider_trace, dict):
                if any(v == "timeout" for v in provider_trace.values()):
                    issues.append(_make_issue(
                        "provider_timeout", asset_type=asset_type, anchor_id=anchor_id,
                        evidence={"provider_trace": provider_trace, "asset_token": asset_token},
                        risk_flags=risk_flags,
                    ))
                if any(v == "unavailable" for v in provider_trace.values()):
                    issues.append(_make_issue(
                        "provider_unavailable", asset_type=asset_type, anchor_id=anchor_id,
                        evidence={"provider_trace": provider_trace, "asset_token": asset_token},
                        risk_flags=risk_flags,
                    ))

            # C6.2F: Descriptive fallback used
            fallback_mode = _strval(anchor, "fallback_mode", "none")
            fallback_text = _strval(anchor, "fallback_text", "")
            if fallback_mode == "descriptive_english_mention" and fallback_text:
                issues.append(_make_issue(
                    "descriptive_fallback_used", asset_type=asset_type, anchor_id=anchor_id,
                    evidence={
                        "fallback_mode": fallback_mode,
                        "fallback_text": fallback_text,
                        "not_canonical": True,
                        "token_verified_false": True,
                    },
                    risk_flags=risk_flags + ["not_canonical", "token_verified_false"],
                ))
        elif resolution_status == "ambiguous":
            issues.append(_make_issue(
                "ambiguous_candidate", asset_type=asset_type, anchor_id=anchor_id,
                evidence={"resolution_status": resolution_status, "asset_token": asset_token},
                risk_flags=risk_flags,
            ))

        # ── AR-26/AR-27: Franchise/series verification checks ──
        franchise_source = _strval(anchor, "franchise_source", "")
        franchise_verification = _strval(anchor, "franchise_verification", "unchecked")

        if franchise_verification == "mismatch":
            issues.append(_make_issue(
                "franchise_token_series_mismatch", asset_type=asset_type, anchor_id=anchor_id,
                evidence={
                    "franchise_source": franchise_source,
                    "franchise_verification": franchise_verification,
                    "asset_token": asset_token,
                },
                risk_flags=risk_flags + ["franchise_mismatch"],
            ))
        elif franchise_verification == "ambiguous":
            issues.append(_make_issue(
                "bare_name_ambiguous", asset_type=asset_type, anchor_id=anchor_id,
                evidence={
                    "franchise_source": franchise_source,
                    "franchise_verification": franchise_verification,
                    "asset_token": asset_token,
                    "action": "expose_all_candidates",
                },
                risk_flags=risk_flags + ["bare_name_ambiguous"],
            ))
        elif franchise_verification == "unresolved":
            issues.append(_make_issue(
                "bare_name_unresolved", asset_type=asset_type, anchor_id=anchor_id,
                evidence={
                    "franchise_source": franchise_source,
                    "franchise_verification": franchise_verification,
                    "asset_token": asset_token,
                },
                risk_flags=risk_flags + ["bare_name_unresolved"],
            ))
        elif franchise_verification == "unique_series":
            issues.append(_make_issue(
                "system_disambiguated_series", asset_type=asset_type, anchor_id=anchor_id,
                evidence={
                    "franchise_source": franchise_source,
                    "franchise_verification": franchise_verification,
                    "asset_token": asset_token,
                    "action": "inform_user_of_auto_resolution",
                },
                risk_flags=risk_flags,
            ))

        if franchise_source == "llm_inferred":
            issues.append(_make_issue(
                "llm_inferred_franchise", asset_type=asset_type, anchor_id=anchor_id,
                evidence={
                    "franchise_source": franchise_source,
                    "asset_token": asset_token,
                    "not_trusted": True,
                },
                risk_flags=risk_flags + ["llm_inferred_franchise"],
            ))

        # ── Token verified gate check (AR-15) ──
        is_resolved = resolution_status in ("resolved_exact", "resolved_fuzzy")
        verifiable_evidence = evidence_level in (
            "E2_snapshot_token_verified", "E3_live_token_verified", "E4_multi_source_verified"
        )
        if is_resolved and not token_verified:
            # Resolved but not verified — possible gate violation
            if not verifiable_evidence:
                issues.append(_make_issue(
                    "non_verified_resolved", asset_type=asset_type, anchor_id=anchor_id,
                    evidence={
                        "resolution_status": resolution_status,
                        "evidence_level": evidence_level,
                        "token_verified": False,
                    },
                    risk_flags=risk_flags,
                ))

        # ── Build asset summary ──
        summaries.append(PatrolAssetSummary(
            asset_type=asset_type,
            anchor_id=anchor_id,
            asset_token=asset_token,
            resolution_status=resolution_status,
            token_verified=token_verified,
            renderer_gate=renderer_gate,
            fidelity_status=None,  # filled below
            safety_status="block" if renderer_gate == "block" else ("restrict" if renderer_gate == "restrict" else "pass"),
            provider_sources=providers,
            risk_flags=risk_flags,
        ))

    # ── 2. Fidelity issues ────────────────────────────────────────────
    if fidelity_report is not None:
        # Check for violations
        violations = getattr(fidelity_report, 'violations', []) or []
        for v in violations:
            vtype = getattr(v, 'violation_type', '') or ''
            token = getattr(v, 'token', '') or ''
            if vtype == "missing":
                issue_type = "fidelity_missing_token"
            elif vtype == "modified":
                issue_type = "fidelity_modified_token"
            elif vtype == "negative_prompt_position":
                issue_type = "fidelity_negative_leak"
            else:
                issue_type = "fidelity_missing_token"

            # Map token to anchor_id
            matched_anchor_id = _find_anchor_id_by_token(resolved_anchors, token)
            matched_asset_type = _find_asset_type_by_token(resolved_anchors, token)

            issues.append(_make_issue(
                issue_type, asset_type=matched_asset_type, anchor_id=matched_anchor_id,
                evidence={
                    "token": token,
                    "violation_type": vtype,
                    "detail": getattr(v, 'detail', '') or '',
                },
            ))

        # Update fidelity_status on summaries
        report_status = getattr(fidelity_report, 'status', 'PASS') or 'PASS'
        pins = getattr(fidelity_report, 'pins', []) or []
        for s in summaries:
            # Find matching pin by anchor_id
            for pin in pins:
                pin_aid = getattr(pin, 'anchor_id', '') or ''
                if pin_aid and pin_aid == s.anchor_id:
                    s.fidelity_status = "PASS" if getattr(pin, 'required', False) else None
                    break
            else:
                s.fidelity_status = None
        # If HARD_FAIL, mark all required pins
        if report_status == "HARD_FAIL":
            for s in summaries:
                for pin in pins:
                    if getattr(pin, 'anchor_id', '') == s.anchor_id and getattr(pin, 'required', False):
                        s.fidelity_status = "HARD_FAIL"
                        break

    # ── 3. C3 conflict checks ─────────────────────────────────────────
    if c3_reports:
        for cr in c3_reports:
            cr_dict = _to_dict(cr)
            conflict_status = cr_dict.get("conflict_status", "none") if isinstance(cr_dict, dict) else getattr(cr, "conflict_status", "none")
            anchor_id = cr_dict.get("anchor_id", "") if isinstance(cr_dict, dict) else getattr(cr, "anchor_id", "")
            blocked = cr_dict.get("safety_gate", "") == "block" if isinstance(cr_dict, dict) else getattr(cr, "safety_gate", "") == "block"

            if blocked:
                issues.append(_make_issue(
                    "safety_block", asset_type="character", anchor_id=anchor_id,
                    evidence={"c3_safety_gate": "block", "conflict_status": conflict_status},
                ))
            elif conflict_status == "conflict_detected":
                pass  # C3 resolved — info only, not an issue
            elif conflict_status == "blocked_by_safety":
                issues.append(_make_issue(
                    "safety_block", asset_type="character", anchor_id=anchor_id,
                    evidence={"c3_conflict": "blocked_by_safety"},
                ))

    # ── 4. Release boundary ───────────────────────────────────────────
    if release_summary is not None:
        if not release_summary.scanned:
            issues.append(_make_issue(
                "release_clean_not_checked",
                evidence={"reason": "Release clean scanner did not run"},
            ))
        elif not release_summary.clean:
            for f in release_summary.third_party_files:
                issues.append(_make_issue(
                    "release_pollution",
                    evidence={"file": f, "reason": "third_party_data_in_release"},
                ))
            for f in release_summary.external_source_assets:
                issues.append(_make_issue(
                    "release_pollution",
                    evidence={"file": f, "reason": "external_source_asset_in_release"},
                ))

    # ── 5. Compute patrol_status ──────────────────────────────────────
    severities = {iss.severity for iss in issues}
    if "block" in severities:
        patrol_status = "block"
    elif "warn" in severities:
        patrol_status = "warn"
    else:
        patrol_status = "pass"

    # ── 6. Generate agent_readable_summary (AR-14: no LLM) ────────────
    agent_summary = _generate_agent_summary(patrol_status, issues, summaries, release_summary)

    return PatrolReport(
        run_id=run_id,
        patrol_status=patrol_status,
        issues=issues,
        asset_summaries=summaries,
        release_summary=release_summary,
        agent_readable_summary=agent_summary,
        generated_at=datetime.now(timezone.utc).isoformat(),
        deterministic=True,
    )


# ── Agent-readable summary (AR-14: deterministic, no LLM) ──────────────────

def _generate_agent_summary(
    patrol_status: str,
    issues: List[PatrolIssue],
    summaries: List[PatrolAssetSummary],
    release_summary: Optional[ReleaseCleanSummary],
) -> str:
    """Generate agent-readable summary from L0 data only.

    AR-14: Never softens, upgrades, or fabricates. Pure template over L0 data.
    """
    lines: List[str] = []

    if patrol_status == "block":
        block_issues = [i for i in issues if i.severity == "block"]
        lines.append(f"Patrol BLOCK: {len(block_issues)} blocking issue(s) found.")
        for iss in block_issues:
            lines.append(f"  - {iss.asset_type or 'release'}: {iss.issue_type} at {iss.blame_layer}.")
    elif patrol_status == "warn":
        warn_issues = [i for i in issues if i.severity == "warn"]
        lines.append(f"Patrol WARN: {len(warn_issues)} warning(s) found.")
        for iss in warn_issues:
            lines.append(f"  - {iss.asset_type or 'release'}: {iss.issue_type} at {iss.blame_layer}.")
    else:
        lines.append("Patrol PASS: no issues found.")

    # Per-asset summary
    resolved = [s for s in summaries if s.resolution_status in ("resolved_exact", "resolved_fuzzy")]
    unresolved = [s for s in summaries if s.resolution_status == "unresolved"]
    ambiguous = [s for s in summaries if s.resolution_status == "ambiguous"]
    blocked = [s for s in summaries if s.renderer_gate == "block"]

    if resolved:
        lines.append(f"Resolved: {len(resolved)} asset(s).")
    if ambiguous:
        lines.append(f"Ambiguous: {len(ambiguous)} asset(s) — requires user selection.")
    if unresolved:
        lines.append(f"Unresolved: {len(unresolved)} asset(s).")
    if blocked:
        lines.append(f"Blocked: {len(blocked)} asset(s) — route terminated.")

    # Release
    if release_summary and release_summary.scanned:
        if release_summary.clean:
            lines.append("Release boundary: clean.")
        else:
            lines.append(f"Release boundary: POLLUTED ({len(release_summary.third_party_files)} file(s)).")

    lines.append("No automatic action was taken.")
    return "\n".join(lines)


# ── Helpers ─────────────────────────────────────────────────────────────────

def _make_issue(
    issue_type: str,
    asset_type: Optional[str] = None,
    anchor_id: Optional[str] = None,
    evidence: Optional[Dict[str, Any]] = None,
    risk_flags: Optional[List[str]] = None,
) -> PatrolIssue:
    """Build a PatrolIssue with deterministic severity and blame."""
    return PatrolIssue(
        issue_id=f"patrol_{uuid.uuid4().hex[:8]}",
        issue_type=issue_type,
        severity=_severity_for(issue_type),
        asset_type=asset_type,
        anchor_id=anchor_id,
        blame_layer=ISSUE_TO_BLAME.get(issue_type, "unknown"),
        evidence=evidence or {},
        risk_flags=risk_flags or [],
        recommended_human_action=RECOMMENDED_ACTIONS.get(issue_type),
    )


def _strval(obj: Any, key: str, default: str = "") -> str:
    """Enum-safe string extraction from object or dict."""
    if isinstance(obj, dict):
        val = obj.get(key, default)
    else:
        val = getattr(obj, key, default)
    if val is None:
        return default
    if hasattr(val, 'value'):
        return str(val.value)
    return str(val)


def _boolval(obj: Any, key: str, default: bool = False) -> bool:
    """Boolean extraction from object or dict."""
    if isinstance(obj, dict):
        val = obj.get(key, default)
    else:
        val = getattr(obj, key, default)
    if val is None:
        return default
    if hasattr(val, 'value'):
        return bool(val.value)
    return bool(val)


def _to_dict(obj: Any) -> Dict[str, Any]:
    """Convert object to dict if it has to_dict()."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    if hasattr(obj, '__dict__'):
        return obj.__dict__
    return {}


def _find_anchor_id_by_token(anchors: List[Any], token: str) -> Optional[str]:
    """Find anchor_id matching a given asset_token."""
    for a in anchors:
        at = _strval(a, "asset_token", "")
        if at and at == token:
            return _strval(a, "anchor_id", "")
    return None


def _find_asset_type_by_token(anchors: List[Any], token: str) -> Optional[str]:
    """Find asset_type matching a given asset_token."""
    for a in anchors:
        at = _strval(a, "asset_token", "")
        if at and at == token:
            return _strval(a, "asset_type", "")
    return None
