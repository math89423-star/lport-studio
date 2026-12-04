"""
C4.0 — User resolution decision handler.

Validates and applies UserResolutionDecision objects.
Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §5.2

Hard rules:
  - User choosing a candidate MUST pick a token_verified=true candidate.
  - edit_query decisions ALWAYS require re-verification.
  - No decision can override token_verified hard gate.
  - User hand-typed tokens MUST be re-verified via resolver exact check.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .schemas import UserResolutionDecision

_logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# Decision type validation
# ══════════════════════════════════════════════════════════════════════════════

_VALID_DECISION_TYPES = {
    "confirm_candidate",
    "choose_candidate",
    "reject_all",
    "render_as_text",
    "edit_query",
}

_VALID_SOURCES = {
    "frontend_character_selector",
    "copilot_clarification",
}


def _validate_decision_schema(decision: UserResolutionDecision) -> Tuple[bool, str]:
    """Validate the decision object structure itself."""
    if not decision.anchor_id:
        return False, "anchor_id is required"

    if decision.decision_type not in _VALID_DECISION_TYPES:
        return False, f"Invalid decision_type: {decision.decision_type}. Must be one of {_VALID_DECISION_TYPES}"

    if decision.source not in _VALID_SOURCES:
        return False, f"Invalid source: {decision.source}. Must be one of {_VALID_SOURCES}"

    # ── decision_type-specific validation ──
    if decision.decision_type in ("confirm_candidate", "choose_candidate"):
        if not decision.chosen_asset_token:
            return False, f"chosen_asset_token is required for decision_type={decision.decision_type}"
        if not decision.chosen_candidate_id:
            return False, f"chosen_candidate_id is required for decision_type={decision.decision_type}"

    if decision.decision_type == "edit_query":
        if not decision.new_query_text:
            return False, "new_query_text is required for decision_type=edit_query"
        decision.requires_reverify = True

    return True, ""


# ══════════════════════════════════════════════════════════════════════════════
# Candidate validation
# ══════════════════════════════════════════════════════════════════════════════

def _find_candidate_in_anchor(
    anchor: Any,
    candidate_id: Optional[str],
    asset_token: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Find a candidate in the anchor by candidate_id or asset_token."""
    if isinstance(anchor, dict):
        raw_candidates = list(anchor.get("candidates", []) or [])
    else:
        raw_candidates = list(getattr(anchor, "candidates", []) or [])

    for i, c in enumerate(raw_candidates):
        if isinstance(c, dict):
            c_id = f"candidate_{i}"
            c_token = str(c.get("asset_token", c.get("canonical_token", "")))
            c_verified = bool(c.get("token_verified", False))
        else:
            c_id = f"candidate_{i}"
            c_token = str(getattr(c, "canonical_token", getattr(c, "asset_token", "")))
            c_verified = bool(getattr(c, "token_verified", False))

        if candidate_id and c_id == candidate_id:
            return {"candidate_id": c_id, "asset_token": c_token, "token_verified": c_verified}
        if asset_token and c_token == asset_token:
            return {"candidate_id": c_id, "asset_token": c_token, "token_verified": c_verified}

    return None


# ══════════════════════════════════════════════════════════════════════════════
# Main validation
# ══════════════════════════════════════════════════════════════════════════════

def validate_user_decision(
    decision: UserResolutionDecision,
    resolver_output: Any,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate a user resolution decision.

    Blueprint ref: §5.2 Hard Rules, §6 C4.2 Acceptance

    Args:
        decision: The UserResolutionDecision to validate.
        resolver_output: The ResolverOutput (object or dict) containing anchors.

    Returns:
        (accepted, reason, updated_anchor_dict_or_None)

    Validation rules:
      1. Schema validity check.
      2. Anchor must exist in resolver output.
      3. confirm_candidate / choose_candidate: chosen candidate must exist
         and have token_verified=true.
      4. edit_query: always requires_reverify=true (set automatically).
      5. No decision can bypass blocked_by_safety.
    """
    # ── Step 1: Schema validation ──
    valid, reason = _validate_decision_schema(decision)
    if not valid:
        return False, reason, None

    # ── Step 2: Find anchor ──
    if isinstance(resolver_output, dict):
        anchors = list(resolver_output.get("resolved_anchors", []) or [])
    else:
        anchors = list(getattr(resolver_output, "resolved_anchors", []) or [])

    target_anchor: Optional[Any] = None
    for a in anchors:
        aid = str(a.get("anchor_id", "")) if isinstance(a, dict) else str(getattr(a, "anchor_id", ""))
        if aid == decision.anchor_id:
            target_anchor = a
            break

    if target_anchor is None:
        return False, f"Anchor {decision.anchor_id} not found in resolver output", None

    # ── Step 3: Safety block check ──
    if isinstance(target_anchor, dict):
        renderer_gate = str(target_anchor.get("renderer_gate", "restrict"))
    else:
        renderer_gate = str(getattr(target_anchor, "renderer_gate", "restrict"))

    if renderer_gate == "block":
        return False, "Cannot make decision on blocked anchor", None

    # ── Step 4: Decision-type-specific validation ──
    if decision.decision_type in ("confirm_candidate", "choose_candidate"):
        candidate = _find_candidate_in_anchor(
            target_anchor,
            decision.chosen_candidate_id,
            decision.chosen_asset_token,
        )

        if candidate is None:
            return False, (
                f"Candidate {decision.chosen_candidate_id or decision.chosen_asset_token} "
                f"not found in anchor {decision.anchor_id}"
            ), None

        if not candidate["token_verified"]:
            return False, (
                f"Candidate {candidate['candidate_id']} is not token_verified. "
                f"Cannot select unverified candidate."
            ), None

        # Build updated anchor dict
        updated = _build_accepted_anchor_dict(target_anchor, decision, candidate)
        return True, "accepted", updated

    if decision.decision_type in ("reject_all", "render_as_text"):
        # These are always valid — user chooses descriptive fallback
        updated = _build_fallback_anchor_dict(target_anchor, decision)
        return True, "accepted_fallback", updated

    if decision.decision_type == "edit_query":
        # Always requires re-verification
        return True, "requires_reverify", {
            "anchor_id": decision.anchor_id,
            "new_query_text": decision.new_query_text,
            "requires_reverify": True,
            "action": "re_resolve",
            "decision": decision.to_dict(),
        }

    return False, f"Unknown decision_type: {decision.decision_type}", None


# ══════════════════════════════════════════════════════════════════════════════
# Anchor update helpers
# ══════════════════════════════════════════════════════════════════════════════

def _build_accepted_anchor_dict(
    anchor: Any,
    decision: UserResolutionDecision,
    candidate: Dict[str, Any],
) -> Dict[str, Any]:
    """Build an updated anchor dict reflecting the user's candidate confirmation."""
    if isinstance(anchor, dict):
        result = dict(anchor)
    else:
        result = {
            "anchor_id": str(getattr(anchor, "anchor_id", "")),
            "asset_token": str(getattr(anchor, "asset_token", "")),
            "asset_type": str(getattr(anchor, "asset_type", "character")),
            "namespace": str(getattr(anchor, "namespace", "danbooru")),
            "token_format": str(getattr(anchor, "token_format", "canonical_danbooru_tag")),
            "resolution_status": str(getattr(anchor, "resolution_status", "unresolved")),
            "confidence": float(getattr(anchor, "confidence", 0.0)),
            "evidence_level": str(getattr(anchor, "evidence_level", "E0_no_evidence")),
            "token_verified": bool(getattr(anchor, "token_verified", False)),
            "renderer_gate": str(getattr(anchor, "renderer_gate", "restrict")),
            "fallback_mode": str(getattr(anchor, "fallback_mode", "none")),
            "raw_user_mention": str(getattr(anchor, "raw_user_mention", "")),
            "profile": {},
            "candidates": [],
            "provenance": {},
            "diagnostics": {},
            "risk_flags": [],
        }

    # Update with user choice
    result["asset_token"] = candidate["asset_token"]
    result["user_decision"] = decision.to_dict()
    result["user_confirmed_candidate"] = candidate["candidate_id"]
    result["diagnostics"]["user_decision_applied"] = True
    result["diagnostics"]["decision_source"] = decision.source

    return result


def _build_fallback_anchor_dict(
    anchor: Any,
    decision: UserResolutionDecision,
) -> Dict[str, Any]:
    """Build an updated anchor dict for descriptive fallback."""
    if isinstance(anchor, dict):
        result = dict(anchor)
    else:
        result = {
            "anchor_id": str(getattr(anchor, "anchor_id", "")),
            "asset_token": str(getattr(anchor, "asset_token", "")),
            "raw_user_mention": str(getattr(anchor, "raw_user_mention", "")),
            "resolution_status": "unresolved",
            "fallback_mode": "no_character_token",
            "token_verified": False,
            "profile": {},
            "provenance": {},
            "diagnostics": {},
            "risk_flags": [],
        }

    result["fallback_mode"] = "no_character_token"
    result["user_decision"] = decision.to_dict()
    result["diagnostics"]["user_chose_fallback"] = True
    result["diagnostics"]["decision_source"] = decision.source

    if decision.fallback_description:
        result["diagnostics"]["fallback_description"] = decision.fallback_description

    return result


# ══════════════════════════════════════════════════════════════════════════════
# Apply user decision (mutates anchor)
# ══════════════════════════════════════════════════════════════════════════════

def apply_user_decision(
    decision: UserResolutionDecision,
    resolved_anchor: Any,
) -> Any:
    """Apply a validated user decision to a resolved anchor.

    Blueprint ref: §6 C4.2 Acceptance

    Args:
        decision: Validated UserResolutionDecision.
        resolved_anchor: ResolvedAssetAnchor object to mutate.

    Returns:
        The mutated anchor (same object).

    Note:
        This mutates the anchor in place. Call validate_user_decision() first.
        edit_query decisions set requires_reverify=true and do NOT mutate the token.
    """
    if decision.decision_type == "edit_query":
        # Never mutate token for edit_query — requires re-resolution
        decision.requires_reverify = True
        return resolved_anchor

    if decision.decision_type in ("confirm_candidate", "choose_candidate"):
        if decision.chosen_asset_token:
            if hasattr(resolved_anchor, 'asset_token'):
                resolved_anchor.asset_token = decision.chosen_asset_token
            # Don't change token_verified — the candidate must already be verified

    if decision.decision_type in ("reject_all", "render_as_text"):
        if hasattr(resolved_anchor, 'fallback_mode'):
            resolved_anchor.fallback_mode = "no_character_token"

    # Attach decision provenance
    if hasattr(resolved_anchor, 'diagnostics'):
        if isinstance(resolved_anchor.diagnostics, dict):
            resolved_anchor.diagnostics['user_decision'] = decision.to_dict()
            resolved_anchor.diagnostics['decision_source'] = decision.source

    return resolved_anchor
