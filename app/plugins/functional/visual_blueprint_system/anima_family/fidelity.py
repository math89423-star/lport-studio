"""
C2 — Token Slot Fidelity / 保真链.

FidelityPin builder and post-render fidelity validator.

Builder: converts ResolvedAssetAnchor list into FidelityPin + FidelityTraceItem.
Validator: checks positive_prompt against required pins post-render.

Hard constraints:
  - Only token_verified=true + E2-E4 + RESOLVED_EXACT/FUZZY → required=True
  - E0/E1/UNRESOLVED/AMBIGUOUS → required=False, no hard fail
  - Validator: missing/modified/negative-prompt → HARD_FAIL
  - Non-required pins: silently skipped by validator
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Tuple

from .external_asset_resolver.enums import EvidenceLevel, ResolutionStatus
from .external_asset_resolver.schemas import ResolvedAssetAnchor
from .schemas.anima_schemas import (
    FidelityPin,
    FidelityTraceItem,
    FidelityViolation,
    FidelityReport,
)


# ── Helpers ─────────────────────────────────────────────────────────────────

def _generate_anchor_id(asset_token: str, raw_user_mention: str, index: int) -> str:
    """Generate a stable anchor_id for cross-stage correlation.

    Uses asset_token (canonical tag) if available, falls back to
    raw_user_mention hash. Appends index to ensure uniqueness for
    multi-character scenes with empty tokens.
    """
    base = asset_token.strip() if asset_token and asset_token.strip() else raw_user_mention.strip()
    if not base:
        base = f"unresolved_{index}"
    suffix = hashlib.sha256(base.encode("utf-8")).hexdigest()[:8]
    return f"anchor_{suffix}_{index}"


# ── Fidelity Pin Builder ────────────────────────────────────────────────────

def build_fidelity_pins(
    resolved_anchors: List[ResolvedAssetAnchor],
) -> Tuple[List[FidelityPin], List[FidelityTraceItem]]:
    """Build FidelityPins from resolved anchors.

    Rules:
      - Only token_verified=True + E2/E3/E4 + RESOLVED_EXACT/FUZZY → required=True
      - E0/E1 anchors → required=False
      - UNRESOLVED/AMBIGUOUS anchors → required=False
      - RESOLVED_FUZZY + typo_corrected flag → typo_corrected=True
      - C2.5: anchor_id generated for cross-stage traceability

    Args:
        resolved_anchors: List of ResolvedAssetAnchor from Node R.

    Returns:
        Tuple of (pins, trace_items).
    """
    pins: List[FidelityPin] = []
    trace: List[FidelityTraceItem] = []

    VERIFIABLE_EVIDENCE = {
        EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        EvidenceLevel.E3_LIVE_TOKEN_VERIFIED,
        EvidenceLevel.E4_MULTI_SOURCE_VERIFIED,
    }
    RESOLVED_STATUSES = {
        ResolutionStatus.RESOLVED_EXACT,
        ResolutionStatus.RESOLVED_FUZZY,
    }

    for i, anchor in enumerate(resolved_anchors):
        token = anchor.asset_token or ""

        # ── C2.5: anchor_id — generate if not already set ──
        anchor_id = getattr(anchor, 'anchor_id', '') or ""
        if not anchor_id:
            anchor_id = _generate_anchor_id(token, anchor.raw_user_mention, i)
            anchor.anchor_id = anchor_id

        # Determine required status
        is_verified = (
            anchor.token_verified
            and anchor.evidence_level in VERIFIABLE_EVIDENCE
        )
        is_resolved = anchor.resolution_status in RESOLVED_STATUSES
        required = is_resolved and is_verified

        # Detect typo correction
        typo = (
            anchor.resolution_status == ResolutionStatus.RESOLVED_FUZZY
            or "typo_corrected" in anchor.risk_flags
        )

        # Extract profile data
        profile = anchor.profile
        display_name = ""
        series_tag = ""
        if hasattr(profile, 'display_name'):
            display_name = profile.display_name or ""
        if hasattr(profile, 'series_tag'):
            series_tag = profile.series_tag or ""

        # ── C2.5: namespace / token_format extraction ──
        ns = anchor.namespace
        ns_str = ns.value if hasattr(ns, 'value') else str(ns)
        tf = anchor.token_format
        tf_str = tf.value if hasattr(tf, 'value') else str(tf)

        pin = FidelityPin(
            asset_token=token,
            raw_user_mention=anchor.raw_user_mention,
            display_name=display_name,
            series_tag=series_tag,
            resolution_status=anchor.resolution_status.value,
            evidence_level=anchor.evidence_level.value,
            token_verified=anchor.token_verified,
            required=required,
            typo_corrected=typo,
            original_query=anchor.raw_user_mention,
            anchor_id=anchor_id,
            namespace=ns_str,
            token_format=tf_str,
        )
        pins.append(pin)

        # Build trace
        trace.append(FidelityTraceItem(
            token=token,
            stage="node_r",
            status="pin_created" if required else "skipped",
            detail=(
                f"from '{anchor.raw_user_mention}' "
                f"({anchor.resolution_status.value}, {anchor.evidence_level.value})"
            ),
        ))

    return pins, trace


# ── Post-Render Fidelity Validator ──────────────────────────────────────────

def validate_fidelity(
    positive_prompt: str,
    negative_prompt: str,
    pins: List[FidelityPin],
    trace: List[FidelityTraceItem],
) -> FidelityReport:
    """Validate positive_prompt against all required fidelity pins.

    Checks (for each required=True pin):
      1. Verbatim presence in positive_prompt (exact, case-sensitive)
      2. Token NOT in negative_prompt
      3. Corrupted version detection (lowercased, underscores→spaces)
      4. Modified version detection (partial match, spacing changes)

    Non-required pins are silently skipped (no violation generated).

    Args:
        positive_prompt: Final Anima positive prompt string.
        negative_prompt: Final Anima negative prompt string.
        pins: FidelityPin list from build_fidelity_pins().
        trace: FidelityTraceItem list from build_fidelity_pins().

    Returns:
        FidelityReport with PASS or HARD_FAIL status.
    """
    violations: List[FidelityViolation] = []
    validated_trace: List[FidelityTraceItem] = list(trace)

    for pin in pins:
        if not pin.required:
            continue

        token = pin.asset_token
        if not token:
            continue

        # ── Check 1: Token in negative_prompt → immediate HARD_FAIL ──
        if token in negative_prompt:
            violations.append(FidelityViolation(
                token=token,
                violation_type="negative_prompt_position",
                expected=f"'{token}' in positive_prompt",
                actual=f"'{token}' found in negative_prompt",
                detail=f"Canonical token '{token}' must not appear in negative prompt",
            ))
            validated_trace.append(FidelityTraceItem(
                token=token,
                stage="validator",
                status="corrupted",
                detail="Token found in negative_prompt",
            ))
            continue

        # ── Check 2: Exact verbatim match in positive_prompt ──
        in_pos_exact = token in positive_prompt

        if in_pos_exact:
            validated_trace.append(FidelityTraceItem(
                token=token,
                stage="validator",
                status="verified",
                detail="Exact verbatim match in positive_prompt",
            ))
            continue

        # ── Check 3: Corrupted version detection ──
        # _format_tag corrupts by lowercasing and replacing _ with spaces
        corrupted = token.lower().replace("_", " ")
        pos_lower = positive_prompt.lower()

        if token.lower() in pos_lower:
            # Case-insensitive match found — token was lowercased but underscores preserved
            violations.append(FidelityViolation(
                token=token,
                violation_type="modified",
                expected=token,
                actual=token.lower(),
                detail="Token found but case was changed (expected exact case preservation)",
            ))
            validated_trace.append(FidelityTraceItem(
                token=token,
                stage="validator",
                status="corrupted",
                detail=f"Token case-modified: expected '{token}', found lowercased",
            ))
        elif corrupted in pos_lower:
            # Full _format_tag corruption detected
            violations.append(FidelityViolation(
                token=token,
                violation_type="modified",
                expected=token,
                actual=corrupted,
                detail="Token was corrupted by lowercasing and underscore-to-space replacement",
            ))
            validated_trace.append(FidelityTraceItem(
                token=token,
                stage="validator",
                status="corrupted",
                detail=f"Token corrupted by _format_tag: '{token}' → '{corrupted}'",
            ))
        else:
            # ── Check 4: Partial match detection ──
            # Check if a subset of the token appears (e.g., parentheses stripped)
            token_core = token.split("_(")[0] if "_(" in token else ""
            if token_core and token_core.lower() in pos_lower and "_(" not in pos_lower:
                violations.append(FidelityViolation(
                    token=token,
                    violation_type="modified",
                    expected=token,
                    actual=f"'{token_core}' (series suffix stripped)",
                    detail="Token found but series/parentheses suffix was stripped",
                ))
                validated_trace.append(FidelityTraceItem(
                    token=token,
                    stage="validator",
                    status="corrupted",
                    detail="Token stripped of parentheses suffix",
                ))
            else:
                # ── Token completely missing ──
                violations.append(FidelityViolation(
                    token=token,
                    violation_type="missing",
                    expected=token,
                    actual="(not found)",
                    detail=f"Canonical token '{token}' absent from positive prompt",
                ))
                validated_trace.append(FidelityTraceItem(
                    token=token,
                    stage="validator",
                    status="missing",
                    detail=f"Token '{token}' not found in positive_prompt",
                ))

    status = "HARD_FAIL" if violations else "PASS"

    return FidelityReport(
        status=status,
        pins=pins,
        violations=violations,
        trace=validated_trace,
    )
