"""
Node R — Evidence ceiling validation.

AR-2: Appearance similarity is NOT token evidence.
Token_verified=false means resolution_status cannot be resolved_*.
Confidence ceiling is applied based on evidence level.
"""

from __future__ import annotations

from typing import List, Optional

from .enums import EvidenceLevel, ResolutionStatus


# ── Evidence level ordering ────────────────────────────────────────────────

_EVIDENCE_ORDER = {
    EvidenceLevel.E0_NO_EVIDENCE: 0,
    EvidenceLevel.E1_NAME_ONLY: 1,
    EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED: 2,
    EvidenceLevel.E3_LIVE_TOKEN_VERIFIED: 3,
    EvidenceLevel.E4_MULTI_SOURCE_VERIFIED: 4,
}


def evidence_level_value(level: EvidenceLevel) -> int:
    """Return numeric ordering for comparing evidence levels."""
    return _EVIDENCE_ORDER.get(level, -1)


# ── token_verified gate ────────────────────────────────────────────────────

# Only these evidence levels can have token_verified=true
_TOKEN_VERIFIABLE: set[EvidenceLevel] = {
    EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    EvidenceLevel.E3_LIVE_TOKEN_VERIFIED,
    EvidenceLevel.E4_MULTI_SOURCE_VERIFIED,
}


def can_token_be_verified(level: EvidenceLevel) -> bool:
    """E0/E1 can NEVER have token_verified=true."""
    return level in _TOKEN_VERIFIABLE


# ── resolution status gate ─────────────────────────────────────────────────

# token_verified=true required for these statuses
_RESOLVED_STATUSES: set[ResolutionStatus] = {
    ResolutionStatus.RESOLVED_EXACT,
    ResolutionStatus.RESOLVED_FUZZY,
}


def is_resolved_status(status: ResolutionStatus) -> bool:
    """Check if status is a 'resolved' variant (exact or fuzzy)."""
    return status in _RESOLVED_STATUSES


def validate_resolution_invariant(
    *,
    token_verified: bool,
    resolution_status: ResolutionStatus,
) -> List[str]:
    """Return violation messages if the invariant is broken.

    Invariant: token_verified=false => status cannot be resolved_*
    """
    violations: List[str] = []
    if not token_verified and resolution_status in _RESOLVED_STATUSES:
        violations.append(
            f"INVARIANT VIOLATION: token_verified=false but "
            f"resolution_status={resolution_status.value}. "
            f"Must be ambiguous or unresolved."
        )
    if token_verified and resolution_status not in _RESOLVED_STATUSES:
        violations.append(
            f"INVARIANT VIOLATION: token_verified=true but "
            f"resolution_status={resolution_status.value}. "
            f"Should be resolved_exact or resolved_fuzzy."
        )
    return violations


# ── confidence ceiling ─────────────────────────────────────────────────────

def confidence_ceiling(
    *,
    token_verified: bool,
    series_match: bool,
    source_conflict: bool,
) -> float:
    """Compute the maximum confidence ceiling given resolution conditions.

    token_verified=false  → <= 0.49, status cannot be resolved_*
    series_match=false     → <= 0.69
    source_conflict=true   → <= 0.59, status=ambiguous

    Returns the ceiling value (0.0–1.0).
    """
    ceilings: List[float] = []

    if not token_verified:
        ceilings.append(0.49)
    if not series_match:
        ceilings.append(0.69)
    if source_conflict:
        ceilings.append(0.59)

    if not ceilings:
        return 1.0
    return min(ceilings)


# ── raw confidence ─────────────────────────────────────────────────────────

def compute_raw_confidence(
    *,
    name_match_score: float,
    token_evidence_score: float,
    series_match_score: float,
    disambiguation_score: float,
    post_count_signal: float,
) -> float:
    """Weighted confidence formula (seeds for AR-11 calibration).

    Weights:
      0.35 name_match_score
      0.30 token_evidence_score
      0.20 series_match_score
      0.10 disambiguation_score
      0.05 post_count_signal
    """
    raw = (
        0.35 * name_match_score
        + 0.30 * token_evidence_score
        + 0.20 * series_match_score
        + 0.10 * disambiguation_score
        + 0.05 * post_count_signal
    )
    return max(0.0, min(1.0, raw))


# ── Cap confidence using ceiling ───────────────────────────────────────────

def cap_confidence(raw_confidence: float, ceiling: float) -> float:
    """Apply ceiling to raw confidence."""
    return min(raw_confidence, ceiling)


# ── Fuzzy resolution thresholds (seeds) ────────────────────────────────────

def determine_fuzzy_resolution(
    *,
    name_score: float,
    top1_minus_top2_margin: float,
    series_match: bool,
    token_verified: bool,
) -> ResolutionStatus:
    """Determine resolution status from fuzzy thresholds.

    resolved_fuzzy:
      name_score >= 90
      top1-top2 >= 8
      series_match=true
      token_verified=true

    ambiguous:
      80 <= name_score < 90
      or top1-top2 < 8
      or series unclear with multiple candidates

    unresolved:
      name_score < 80
      or no token_verified candidate
    """
    if name_score >= 90 and top1_minus_top2_margin >= 8 and series_match and token_verified:
        return ResolutionStatus.RESOLVED_FUZZY

    if name_score < 80 or not token_verified:
        return ResolutionStatus.UNRESOLVED

    # 80 <= name_score < 90, or margin < 8, or no series match
    return ResolutionStatus.AMBIGUOUS
