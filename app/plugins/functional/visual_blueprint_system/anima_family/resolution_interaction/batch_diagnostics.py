"""
C4.3 — Batch diagnostics and unknown character query log.

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §6, §8 Gate C4-D

Hard rules:
  - Batch ambiguous: never auto-select top1.
  - Batch unresolved: never fabricate token.
  - unknown_character_query_log: WRITE ONLY. Never read back, never auto-feed
    into alias/overlay/resolution library.
  - Batch fallback must be traceable.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .schemas import BatchResolutionDiagnostics, CharacterResolutionUIState

_logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# Batch diagnostics generator
# ══════════════════════════════════════════════════════════════════════════════

def generate_batch_diagnostics(
    ui_states: List[CharacterResolutionUIState],
    unknown_query_log_path: Optional[str] = None,
    run_id: str = "",
) -> BatchResolutionDiagnostics:
    """Generate batch diagnostics from all UI states.

    Blueprint ref: §5.3, §6 C4.3 Acceptance

    Batch mode behavior:
      - resolved_exact: continue silently.
      - resolved_fuzzy: continue + diagnostics mark fuzzy_resolved.
      - ambiguous: do NOT inject top1 token. raw_user_mention fallback.
      - unresolved: raw_user_mention fallback. write unknown log.
      - blocked: terminate that route.

    Args:
        ui_states: List of CharacterResolutionUIState from build_all_ui_states().
        unknown_query_log_path: Optional path to the unknown query JSONL log file.
        run_id: Optional run identifier for audit correlation.

    Returns:
        BatchResolutionDiagnostics with full agent-readable summary.
    """
    unresolved_mentions: List[str] = []
    ambiguous_mentions: List[str] = []
    fuzzy_mentions: List[str] = []
    per_anchor_details: List[Dict[str, Any]] = []
    fallback_used = False
    has_blocked = False

    for state in ui_states:
        detail: Dict[str, Any] = {
            "anchor_id": state.anchor_id,
            "raw_user_mention": state.raw_user_mention,
            "display_status": state.display_status,
            "resolution_status": state.resolution_status,
        }

        if state.display_status == "unresolved":
            unresolved_mentions.append(state.raw_user_mention)
            fallback_used = True
            detail["batch_action"] = "fallback_descriptive"

        elif state.display_status == "ambiguous":
            ambiguous_mentions.append(state.raw_user_mention)
            fallback_used = True
            detail["batch_action"] = "fallback_raw_mention_no_top1"
            detail["candidates_available"] = len(state.candidates)
            # CRITICAL: Do NOT inject top1. Blueprint §8 Gate C4-D.

        elif state.display_status == "needs_confirmation":
            fuzzy_mentions.append(state.raw_user_mention)
            detail["batch_action"] = "continue_with_diagnostics"
            detail["warnings"] = list(state.warnings)

        elif state.display_status == "blocked":
            has_blocked = True
            detail["batch_action"] = "route_terminated"

        elif state.display_status == "verified":
            detail["batch_action"] = "continue"

        per_anchor_details.append(detail)

    # ── Build agent summary ──
    parts: List[str] = []
    if fuzzy_mentions:
        parts.append(f"{len(fuzzy_mentions)} fuzzy resolved")
    if ambiguous_mentions:
        parts.append(f"{len(ambiguous_mentions)} ambiguous (top1 NOT auto-selected)")
    if unresolved_mentions:
        parts.append(f"{len(unresolved_mentions)} unresolved fallback")
    if has_blocked:
        parts.append("safety block(s) applied")
    if not parts:
        parts.append("all verified")

    agent_summary = ", ".join(parts)
    safe_to_continue = not has_blocked

    # ── Write unknown query log (WRITE ONLY) ──
    log_written = False
    if unknown_query_log_path and unresolved_mentions:
        for mention in unresolved_mentions:
            try:
                write_unknown_character_query_log(
                    mention=mention,
                    diagnostics={"batch_run_id": run_id, "mode": "batch"},
                    log_path=unknown_query_log_path,
                )
                log_written = True
            except Exception:
                _logger.warning(f"Failed to write unknown query log for: {mention}", exc_info=True)

    return BatchResolutionDiagnostics(
        mode="batch",
        unresolved_mentions=unresolved_mentions,
        ambiguous_mentions=ambiguous_mentions,
        fuzzy_mentions=fuzzy_mentions,
        fallback_used=fallback_used,
        unknown_character_query_log_written=log_written,
        safe_to_continue=safe_to_continue,
        agent_summary=agent_summary,
        per_anchor_details=per_anchor_details,
        generated_at=datetime.now(timezone.utc).isoformat(),
        run_id=run_id,
    )


# ══════════════════════════════════════════════════════════════════════════════
# Unknown character query log — WRITE ONLY
# ══════════════════════════════════════════════════════════════════════════════

def write_unknown_character_query_log(
    mention: str,
    diagnostics: Dict[str, Any],
    log_path: str,
) -> None:
    """Write an unresolved character mention to the unknown query log.

    Blueprint ref: §6 C4.3 Acceptance, §8 Gate C4-D

    CRITICAL: This is a WRITE-ONLY log. The resolver MUST NOT read it back.
    It exists for human/Agent audit only. Never auto-feed into alias, overlay,
    or resolution library.

    Each line is a JSON object:
      {
        "timestamp": "2026-06-04T12:00:00Z",
        "mention": "未知角色",
        "diagnostics": {...}
      }
    """
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mention": mention,
        "diagnostics": dict(diagnostics),
    }

    log_dir = os.path.dirname(log_path)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    _logger.info(f"Unknown character query logged (write-only): {mention}")


def read_unknown_character_query_log(
    log_path: str,
) -> List[Dict[str, Any]]:
    """Read the unknown character query log for AUDIT PURPOSES ONLY.

    This function exists ONLY for Agent inspection and human audit.
    It is NEVER called by the resolver or any automated resolution pipeline.
    The resolver MUST NOT use this data to influence token_verified or resolution_status.

    Blueprint ref: §8 Gate C4-D
    """
    if not os.path.exists(log_path):
        return []

    entries: List[Dict[str, Any]] = []
    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

    return entries
