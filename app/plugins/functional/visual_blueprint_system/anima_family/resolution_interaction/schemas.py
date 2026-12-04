"""
C4.0 — Resolution interaction schemas.

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §5

These schemas form the API contract between backend resolution state
and frontend/Copilot/batch-diagnostics consumers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


# ══════════════════════════════════════════════════════════════════════════════
# CharacterResolutionUIState
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class CharacterResolutionUIState:
    """Per-character resolution UI state for frontend consumption.

    Blueprint ref: §5.1

    Consumes ResolvedAssetAnchor + C2 FidelityPin + C3 IdentityCreativeConflictReport.
    Never modifies Node R / C2 / C3 original objects.
    """

    # ── Identity ──
    anchor_id: str = ""
    raw_user_mention: str = ""

    # ── Display status for UI rendering ──
    # verified | needs_confirmation | ambiguous | unresolved | blocked
    display_status: str = "unresolved"

    # ── Original resolution status from Node R ──
    # resolved_exact | resolved_fuzzy | ambiguous | unresolved
    resolution_status: str = "unresolved"

    # ── Selected / top candidate ──
    selected_candidate: Optional[Dict[str, Any]] = None

    # ── All candidates from Node R ──
    candidates: List[Dict[str, Any]] = field(default_factory=list)

    # ── UI warnings (typo_corrected, fuzzy_match, etc.) ──
    warnings: List[str] = field(default_factory=list)

    # ── Provenance summary for UI expand/collapse ──
    provenance_summary: Dict[str, str] = field(default_factory=dict)

    # ── Safety state ──
    safety: Dict[str, Any] = field(default_factory=dict)

    # ── C2 fidelity (optional, attached when available) ──
    fidelity: Optional[Dict[str, Any]] = None

    # ── C3 conflict report (optional, attached when available) ──
    conflict: Optional[Dict[str, Any]] = None

    # ── Diagnostics for Agent inspection ──
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "raw_user_mention": self.raw_user_mention,
            "display_status": self.display_status,
            "resolution_status": self.resolution_status,
            "selected_candidate": dict(self.selected_candidate) if self.selected_candidate else None,
            "candidates": [dict(c) for c in self.candidates],
            "warnings": list(self.warnings),
            "provenance_summary": dict(self.provenance_summary),
            "safety": dict(self.safety),
            "fidelity": dict(self.fidelity) if self.fidelity else None,
            "conflict": dict(self.conflict) if self.conflict else None,
            "diagnostics": dict(self.diagnostics),
        }


# ══════════════════════════════════════════════════════════════════════════════
# UserResolutionDecision
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class UserResolutionDecision:
    """User confirmation or selection decision.

    Blueprint ref: §5.2

    Hard rules:
      - If decision_type produces a new token, it MUST be re-verified via resolver exact check.
      - User can only choose a candidate that has token_verified=true.
      - edit_query decisions always require re-verification.
    """

    anchor_id: str = ""
    decision_type: str = ""  # confirm_candidate | choose_candidate | reject_all | render_as_text | edit_query
    chosen_asset_token: Optional[str] = None
    chosen_candidate_id: Optional[str] = None
    user_visible_label: str = ""
    requires_reverify: bool = False
    created_at: str = ""
    source: str = ""  # frontend_character_selector | copilot_clarification

    # ── For edit_query: the new raw query text ──
    new_query_text: Optional[str] = None

    # ── For reject_all: user explicitly chooses descriptive fallback ──
    fallback_description: Optional[str] = None

    # ── Audit trail ──
    provenance: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "decision_type": self.decision_type,
            "chosen_asset_token": self.chosen_asset_token,
            "chosen_candidate_id": self.chosen_candidate_id,
            "user_visible_label": self.user_visible_label,
            "requires_reverify": self.requires_reverify,
            "created_at": self.created_at,
            "source": self.source,
            "new_query_text": self.new_query_text,
            "fallback_description": self.fallback_description,
            "provenance": dict(self.provenance),
        }


# ══════════════════════════════════════════════════════════════════════════════
# BatchResolutionDiagnostics
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class BatchResolutionDiagnostics:
    """Batch/unattended mode diagnostics report.

    Blueprint ref: §5.3

    Generated when mode=batch — never blocks the pipeline, but records
    all resolution risk states for Agent inspection and user audit.
    """

    mode: str = "batch"

    # ── Mentions grouped by resolution status ──
    unresolved_mentions: List[str] = field(default_factory=list)
    ambiguous_mentions: List[str] = field(default_factory=list)
    fuzzy_mentions: List[str] = field(default_factory=list)

    # ── Fallback state ──
    fallback_used: bool = False

    # ── Unknown query log ──
    unknown_character_query_log_written: bool = False

    # ── Pipeline safety ──
    safe_to_continue: bool = True

    # ── Agent-readable summary ──
    agent_summary: str = ""

    # ── Per-anchor detail for deep inspection ──
    per_anchor_details: List[Dict[str, Any]] = field(default_factory=list)

    # ── Audit metadata ──
    generated_at: str = ""
    run_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "unresolved_mentions": list(self.unresolved_mentions),
            "ambiguous_mentions": list(self.ambiguous_mentions),
            "fuzzy_mentions": list(self.fuzzy_mentions),
            "fallback_used": self.fallback_used,
            "unknown_character_query_log_written": self.unknown_character_query_log_written,
            "safe_to_continue": self.safe_to_continue,
            "agent_summary": self.agent_summary,
            "per_anchor_details": [dict(d) for d in self.per_anchor_details],
            "generated_at": self.generated_at,
            "run_id": self.run_id,
        }
