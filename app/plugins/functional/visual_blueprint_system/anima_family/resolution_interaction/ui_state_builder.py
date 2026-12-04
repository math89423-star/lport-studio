"""
C4.0 — UI state builder.

Converts Node R / C2 / C3 output into frontend-consumable
CharacterResolutionUIState objects.

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §4, §6

Hard constraints:
  - Never modifies Node R / C2 / C3 original objects.
  - Display status is derived, not invented.
  - ambiguous MUST be shown as ambiguous, never as resolved.
  - unresolved MUST be shown as unresolved, never as "已识别".
  - resolved_fuzzy MUST have typo/fuzzy markers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from .schemas import CharacterResolutionUIState
from ..external_asset_resolver.enums import ResolutionStatus

_logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _strval(obj: Any, key: str, default: str = "") -> str:
    """Extract a string value from a dict or object attribute.

    Handles enum objects by extracting their .value, not the class repr.
    """
    if isinstance(obj, dict):
        val = obj.get(key, default)
    else:
        val = getattr(obj, key, default)

    if val is None:
        return default

    # If it's an enum, use .value; otherwise str()
    if hasattr(val, 'value'):
        return str(val.value)
    return str(val)


def _boolval(obj: Any, key: str, default: bool = False) -> bool:
    """Extract a boolean value from a dict or object attribute."""
    if isinstance(obj, dict):
        return bool(obj.get(key, default))
    return bool(getattr(obj, key, default))


def _listval(obj: Any, key: str) -> List[Any]:
    """Extract a list value, always returning a list."""
    if isinstance(obj, dict):
        val = obj.get(key)
    else:
        val = getattr(obj, key, None)

    if val is None:
        return []
    return list(val)


def _dictval(obj: Any, key: str) -> Dict[str, Any]:
    """Extract a dict value, always returning a dict."""
    if isinstance(obj, dict):
        val = obj.get(key)
    else:
        val = getattr(obj, key, None)

    if val is None:
        return {}
    if isinstance(val, dict):
        return dict(val)
    return {}


# ══════════════════════════════════════════════════════════════════════════════
# Display status derivation
# ══════════════════════════════════════════════════════════════════════════════

def _derive_display_status(
    resolution_status: str,
    renderer_gate: str,
    safety_blocked: bool = False,
) -> str:
    """Derive UI display_status from resolution_status and safety state.

    Mapping (Blueprint §4 Status-Behavior Matrix):
      resolved_exact  + not blocked  → verified
      resolved_fuzzy  + not blocked  → needs_confirmation
      ambiguous       + not blocked  → ambiguous
      unresolved      + not blocked  → unresolved
      any             + blocked      → blocked
    """
    if safety_blocked or renderer_gate == "block":
        return "blocked"

    status_map = {
        "resolved_exact": "verified",
        "resolved_fuzzy": "needs_confirmation",
        "ambiguous": "ambiguous",
        "unresolved": "unresolved",
    }

    return status_map.get(resolution_status, "unresolved")


# ══════════════════════════════════════════════════════════════════════════════
# Warning derivation
# ══════════════════════════════════════════════════════════════════════════════

def _derive_warnings(
    resolution_status: str,
    risk_flags: List[str],
    evidence_level: str,
    fallback_mode: str,
) -> List[str]:
    """Derive human-readable warnings from resolution metadata.

    C6.2D: Differentiates timeout vs miss vs unavailable in warnings.
    """
    warnings: List[str] = []

    if resolution_status == "resolved_fuzzy":
        if "typo_corrected" in risk_flags:
            warnings.append("typo_corrected")
        else:
            warnings.append("fuzzy_match")

    if resolution_status == "ambiguous":
        warnings.append("multiple_candidates_require_selection")

    if resolution_status == "unresolved":
        warnings.append("character_not_found")

        # C6.2D: Provider status differentiation
        if "live_timeout" in risk_flags:
            warnings.append("live_provider_timeout")
        if "snapshot_miss" in risk_flags or "site_tags_snapshot_miss" in risk_flags or "all_providers_miss" in risk_flags:
            warnings.append("provider_confirmed_miss")
        if "gchar_unavailable" in risk_flags:
            warnings.append("name_lookup_unavailable")
        if "provider_infrastructure_incomplete" in risk_flags:
            warnings.append("provider_infrastructure_incomplete")

        if fallback_mode == "descriptive_english_mention":
            warnings.append("descriptive_fallback_active")
        elif fallback_mode == "no_character_token":
            warnings.append("no_fallback_available")

    if evidence_level in ("E0_no_evidence", "E1_name_only"):
        warnings.append("token_unverified")

    return warnings


# ══════════════════════════════════════════════════════════════════════════════
# Provenance summary
# ══════════════════════════════════════════════════════════════════════════════

def _build_provenance_summary(
    anchor: Any,
) -> Dict[str, str]:
    """Build a concise provenance summary from a resolved anchor.

    Accepts both ResolvedAssetAnchor objects and dict representations.
    Never exposes raw provider internals — only summary-level attribution.
    """
    summary: Dict[str, str] = {}

    evidence_level = _strval(anchor, "evidence_level", "E0_no_evidence")

    if isinstance(anchor, dict):
        provenance = anchor.get("provenance", {}) or {}
        profile = anchor.get("profile", {}) or {}
        display_name = str(profile.get("display_name", "") if isinstance(profile, dict) else getattr(profile, "display_name", ""))
    else:
        provenance = getattr(anchor, "provenance", {}) or {}
        display_name = str(getattr(getattr(anchor, "profile", None), "display_name", ""))

    # Evidence level → human-readable
    evidence_labels = {
        "E0_no_evidence": "unverified",
        "E1_name_only": "name_match_only",
        "E2_snapshot_token_verified": "snapshot_token_verified",
        "E3_live_token_verified": "live_token_verified",
        "E4_multi_source_verified": "multi_source_verified",
    }
    summary["evidence"] = evidence_labels.get(evidence_level, evidence_level)

    # Provider sources
    if isinstance(provenance, dict):
        token_sources = provenance.get("token_resolved_by", provenance.get("source", ""))
        name_sources = provenance.get("name_resolved_by", "")
        appearance_sources = provenance.get("appearance_from", "")
    else:
        token_sources = ""
        name_sources = ""
        appearance_sources = ""

    if token_sources:
        summary["token_resolved_by"] = str(token_sources)
    if name_sources:
        summary["name_resolved_by"] = str(name_sources)
    if appearance_sources:
        summary["appearance_from"] = str(appearance_sources)

    if display_name:
        summary["display_name"] = display_name

    summary["not_lport_owned_data"] = "true"

    return summary


# ══════════════════════════════════════════════════════════════════════════════
# Candidate extraction
# ══════════════════════════════════════════════════════════════════════════════

def _extract_candidates(anchor: Any) -> List[Dict[str, Any]]:
    """Extract candidates list from a resolved anchor.

    Each candidate dict contains:
      - asset_token, display_name, series_tag
      - token_verified, confidence
      - evidence_level, match_type, provider_id
      - candidate_id (index-based stable identifier)
    """
    if isinstance(anchor, dict):
        raw_candidates = anchor.get("candidates", []) or []
    else:
        raw_candidates = list(getattr(anchor, "candidates", []) or [])

    result: List[Dict[str, Any]] = []
    for i, c in enumerate(raw_candidates):
        if isinstance(c, dict):
            candidate = dict(c)
        else:
            candidate = {
                "asset_token": getattr(c, "canonical_token", getattr(c, "asset_token", "")),
                "display_name": getattr(c, "display_name", ""),
                "series_tag": getattr(c, "series_tag", ""),
                "post_count": getattr(c, "post_count", 0),
                "name_score": getattr(c, "name_score", 0.0),
                "match_type": getattr(c, "match_type", ""),
                "provider_id": getattr(c, "provider_id", ""),
                "evidence_level": str(getattr(c, "evidence_level", "E0_no_evidence")),
                "token_verified": False,
            }

        # Normalize keys
        normalized = {
            "candidate_id": f"candidate_{i}",
            "asset_token": candidate.get("asset_token", candidate.get("canonical_token", "")),
            "display_name": candidate.get("display_name", ""),
            "series_tag": candidate.get("series_tag", ""),
            "token_verified": bool(candidate.get("token_verified", False)),
            "confidence": float(candidate.get("confidence", candidate.get("name_score", 0.0))),
            "evidence_level": str(candidate.get("evidence_level", "E0_no_evidence")),
            "match_type": str(candidate.get("match_type", "")),
            "provider_id": str(candidate.get("provider_id", "")),
        }
        result.append(normalized)

    return result


def _extract_selected_candidate(
    anchor: Any,
    candidates: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Extract the top/recommended candidate from a resolved anchor.

    Only returns a candidate if token_verified=true and anchor is resolved.
    """
    if isinstance(anchor, dict):
        token_verified = bool(anchor.get("token_verified", False))
        resolution_status = str(anchor.get("resolution_status", "unresolved"))
    else:
        token_verified = bool(getattr(anchor, "token_verified", False))
        resolution_status = str(getattr(anchor, "resolution_status", "unresolved"))

    if not token_verified or resolution_status not in ("resolved_exact", "resolved_fuzzy"):
        return None

    if not candidates:
        return None

    return candidates[0]


# ══════════════════════════════════════════════════════════════════════════════
# Main builders
# ══════════════════════════════════════════════════════════════════════════════

def build_resolution_ui_state(
    resolved_anchor: Any,
    c3_report: Optional[Any] = None,
    fidelity_pin: Optional[Any] = None,
) -> CharacterResolutionUIState:
    """Build UI state for a single resolved anchor.

    Blueprint ref: §4 Status-Behavior Matrix, §5.1 CharacterResolutionUIState

    Args:
        resolved_anchor: ResolvedAssetAnchor (object or dict) from Node R.
        c3_report: Optional IdentityCreativeConflictReport (object or dict) from C3.
        fidelity_pin: Optional FidelityPin (object or dict) from C2.

    Returns:
        CharacterResolutionUIState ready for frontend/Copilot/batch consumption.

    Hard constraints:
      - Never modifies the input objects.
      - ambiguous is never shown as resolved.
      - unresolved is never shown as "已识别".
    """
    # ── Extract fields from anchor (handle both object and dict, enum-safe) ──
    anchor_id = _strval(resolved_anchor, "anchor_id")
    raw_user_mention = _strval(resolved_anchor, "raw_user_mention")
    resolution_status = _strval(resolved_anchor, "resolution_status", "unresolved")
    evidence_level = _strval(resolved_anchor, "evidence_level", "E0_no_evidence")
    fallback_mode = _strval(resolved_anchor, "fallback_mode", "none")
    renderer_gate = _strval(resolved_anchor, "renderer_gate", "restrict")
    token_verified = _boolval(resolved_anchor, "token_verified")
    risk_flags = _listval(resolved_anchor, "risk_flags")
    confidence = float(_strval(resolved_anchor, "confidence", "0.0") or "0.0")
    diagnostics = _dictval(resolved_anchor, "diagnostics")

    # ── Derive safety blocked state ──
    safety_blocked = renderer_gate == "block"

    # Also check C3 report for safety block
    if c3_report is not None:
        c3_safety_gate = _strval(c3_report, "safety_gate", "pass")
        c3_status = _strval(c3_report, "conflict_status", "none")

        if c3_safety_gate == "block" or c3_status == "blocked_by_safety":
            safety_blocked = True

    # ── Derive display status ──
    display_status = _derive_display_status(resolution_status, renderer_gate, safety_blocked)

    # ── Derive warnings ──
    warnings = _derive_warnings(resolution_status, risk_flags, evidence_level, fallback_mode)

    # ── Extract candidates ──
    candidates = _extract_candidates(resolved_anchor)
    selected_candidate = _extract_selected_candidate(resolved_anchor, candidates)

    # ── Build provenance summary ──
    provenance_summary = _build_provenance_summary(resolved_anchor)

    # ── Build safety dict ──
    safety: Dict[str, Any] = {
        "renderer_gate": renderer_gate,
        "safety_flags": [],
    }

    # Merge C3 safety flags if available
    if c3_report is not None:
        c3_safety_flags = _listval(c3_report, "safety_flags")
        safety["safety_flags"] = c3_safety_flags

    # ── Build fidelity dict ──
    fidelity: Optional[Dict[str, Any]] = None
    if fidelity_pin is not None:
        fidelity = {
            "asset_token": _strval(fidelity_pin, "asset_token"),
            "token_verified": _boolval(fidelity_pin, "token_verified"),
            "required": _boolval(fidelity_pin, "required"),
            "evidence_level": _strval(fidelity_pin, "evidence_level", "E0_no_evidence"),
            "typo_corrected": _boolval(fidelity_pin, "typo_corrected"),
        }

    # ── Build conflict dict ──
    conflict: Optional[Dict[str, Any]] = None
    if c3_report is not None:
        conflict = {
            "conflict_status": _strval(c3_report, "conflict_status", "none"),
            "conflict_regions": _listval(c3_report, "conflict_regions"),
            "suppressed_default_outfit_tags": _dictval(c3_report, "suppressed_default_outfit_tags"),
            "applied_creative_tags": _listval(c3_report, "applied_creative_tags"),
            "support_tags": _listval(c3_report, "support_tags"),
            "character_token": _strval(c3_report, "character_token"),
        }

    # ── C6.2D: Extract fallback fields ──
    fallback_text = _strval(resolved_anchor, "fallback_text")
    fallback_render_marker = _strval(resolved_anchor, "fallback_render_marker")
    fallback = None
    if fallback_mode not in ("none", ""):
        fallback = {
            "mode": fallback_mode,
            "text": fallback_text or "",
            "render_marker": fallback_render_marker or "",
            "canonical_slot_injection": False,
            "generates_required_fidelity_pin": False,
            "source": "ir_text_en_cleaned",
        }

    # ── Build diagnostics ──
    merged_diagnostics = dict(diagnostics)
    merged_diagnostics["display_status"] = display_status
    merged_diagnostics["warnings"] = list(warnings)
    # C6.2D: Provider trace for frontend display
    if isinstance(resolved_anchor, dict):
        provider_trace = resolved_anchor.get("provenance", {}).get("provider_trace", {})
    else:
        provenance_obj = getattr(resolved_anchor, "provenance", {}) or {}
        provider_trace = provenance_obj.get("provider_trace", {}) if isinstance(provenance_obj, dict) else {}
    merged_diagnostics["provider_trace"] = provider_trace if isinstance(provider_trace, dict) else {}

    return CharacterResolutionUIState(
        anchor_id=anchor_id,
        raw_user_mention=raw_user_mention,
        display_status=display_status,
        resolution_status=resolution_status,
        selected_candidate=selected_candidate,
        candidates=candidates,
        warnings=warnings,
        provenance_summary=provenance_summary,
        safety=safety,
        fidelity=fidelity,
        conflict=conflict,
        diagnostics=merged_diagnostics,
    )


def build_all_ui_states(
    resolver_output: Any,
    c3_reports: Optional[List[Any]] = None,
    fidelity_report: Optional[Any] = None,
) -> List[CharacterResolutionUIState]:
    """Build UI states for all anchors in a resolver output.

    Blueprint ref: §6 C4.0 Acceptance

    Args:
        resolver_output: ResolverOutput (object or dict) from Node R.
        c3_reports: Optional list of IdentityCreativeConflictReport from C3.
        fidelity_report: Optional FidelityReport from C2.

    Returns:
        List of CharacterResolutionUIState, one per resolved anchor.
    """
    # ── Extract anchors ──
    if isinstance(resolver_output, dict):
        anchors = list(resolver_output.get("resolved_anchors", []) or [])
    else:
        anchors = list(getattr(resolver_output, "resolved_anchors", []) or [])

    # ── Build lookup maps ──
    c3_by_anchor: Dict[str, Any] = {}
    if c3_reports:
        for r in c3_reports:
            aid = r.get("anchor_id", "") if isinstance(r, dict) else getattr(r, "anchor_id", "")
            if aid:
                c3_by_anchor[aid] = r

    fidelity_by_anchor: Dict[str, Any] = {}
    if fidelity_report is not None:
        if isinstance(fidelity_report, dict):
            pins = fidelity_report.get("pins", []) or []
        else:
            pins = list(getattr(fidelity_report, "pins", []) or [])
        for p in pins:
            if isinstance(p, dict):
                aid = str(p.get("anchor_id", ""))
            else:
                aid = str(getattr(p, "anchor_id", ""))
            if aid:
                fidelity_by_anchor[aid] = p

    # ── Build UI states ──
    ui_states: List[CharacterResolutionUIState] = []
    for anchor in anchors:
        if isinstance(anchor, dict):
            anchor_id = str(anchor.get("anchor_id", ""))
        else:
            anchor_id = str(getattr(anchor, "anchor_id", ""))

        ui_state = build_resolution_ui_state(
            resolved_anchor=anchor,
            c3_report=c3_by_anchor.get(anchor_id),
            fidelity_pin=fidelity_by_anchor.get(anchor_id),
        )
        ui_states.append(ui_state)

    return ui_states
