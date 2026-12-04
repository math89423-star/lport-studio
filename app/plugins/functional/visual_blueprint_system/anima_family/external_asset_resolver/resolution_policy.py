"""
Node R — ResolutionPolicy.

Central decision engine wrapping evidence.py functions.
Determines evidence level, token_verified flag, resolution status,
and confidence for each character mention.

All thresholds delegate to evidence.py — this module adds
provider-specific context and the decision tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .enums import EvidenceLevel, ResolutionStatus
from .evidence import (
    can_token_be_verified,
    cap_confidence,
    compute_raw_confidence,
    confidence_ceiling,
    determine_fuzzy_resolution,
    validate_resolution_invariant,
)
from .schemas import ProviderResult
from .candidate_builder import TokenCandidate
from .resolver_config import ResolverConfig


# ── Resolution decision ───────────────────────────────────────────────────────


@dataclass
class ResolutionDecision:
    """Complete resolution decision for one character mention."""
    resolution_status: ResolutionStatus = ResolutionStatus.UNRESOLVED
    confidence: float = 0.0
    evidence_level: EvidenceLevel = EvidenceLevel.E0_NO_EVIDENCE
    token_verified: bool = False
    risk_flags: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)


# ── Resolution policy ─────────────────────────────────────────────────────────


@dataclass
class ResolutionPolicy:
    """Evidence merge and resolution policy decisions.

    Wraps evidence.py functions with provider-specific context.
    All thresholds are configurable via ResolverConfig.
    """

    config: ResolverConfig = field(default_factory=ResolverConfig)

    # ── Evidence level merge ─────────────────────────────────────────────

    def merge_evidence(
        self,
        site_tags_result: Optional[ProviderResult],
        live_result: Optional[ProviderResult],
    ) -> EvidenceLevel:
        """Determine final evidence level from token verification results.

        Rules:
        - Both site_tags E2 hit + live E3 hit, same token → E4 (multi-source)
        - Only site_tags hit → E2
        - Only live hit → E3
        - Neither hit → E1 (name-only, no token verification)
        """
        site_ok = (
            site_tags_result is not None
            and site_tags_result.status.value == "ok"
        )
        live_ok = (
            live_result is not None
            and live_result.status.value == "ok"
        )

        if site_ok and live_ok:
            # Both hit: check if they agree on the token
            site_token = self._get_token(site_tags_result)
            live_token = self._get_token(live_result)
            if site_token and live_token and site_token == live_token:
                return EvidenceLevel.E4_MULTI_SOURCE_VERIFIED
            # Conflict: use site_tags as primary (offline authoritative)
            return EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

        if site_ok:
            return EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

        if live_ok:
            return EvidenceLevel.E3_LIVE_TOKEN_VERIFIED

        return EvidenceLevel.E1_NAME_ONLY

    # ── Token verified ───────────────────────────────────────────────────

    def is_token_verified(self, evidence_level: EvidenceLevel) -> bool:
        """Delegate to evidence.can_token_be_verified().

        E0/E1 → False, E2/E3/E4 → True.
        """
        return can_token_be_verified(evidence_level)

    # ── Resolution status ────────────────────────────────────────────────

    def determine_status(
        self,
        *,
        evidence_level: EvidenceLevel,
        token_verified: bool,
        candidates: List[TokenCandidate],
        series_match: bool,
        source_conflict: bool,
    ) -> ResolutionDecision:
        """Determine full resolution decision.

        Decision tree:
        1. No candidates → UNRESOLVED
        2. Only E0/E1, no token_verified → UNRESOLVED
        3. E2+ with token_verified, single candidate → RESOLVED_EXACT
        4. E2+ with token_verified, multiple candidates → fuzzy evaluation
        5. Source conflict → AMBIGUOUS
        """
        risk_flags: List[str] = []
        details: Dict[str, Any] = {
            "candidate_count": len(candidates),
            "series_match": series_match,
            "source_conflict": source_conflict,
        }

        # No candidates at all
        if not candidates:
            return ResolutionDecision(
                resolution_status=ResolutionStatus.UNRESOLVED,
                confidence=0.0,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                token_verified=False,
                risk_flags=["no_character_token", "unresolved"],
                details=details,
            )

        # Not token verified → cannot be resolved
        if not token_verified:
            # Collect risk flags from all candidates
            for c in candidates:
                for flag in c.risk_flags:
                    if flag not in risk_flags:
                        risk_flags.append(flag)

            return ResolutionDecision(
                resolution_status=ResolutionStatus.UNRESOLVED,
                confidence=0.0,
                evidence_level=evidence_level,
                token_verified=False,
                risk_flags=risk_flags,
                details=details,
            )

        # Source conflict → ambiguous regardless of other signals
        if source_conflict:
            risk_flags.append("source_conflict")
            return ResolutionDecision(
                resolution_status=ResolutionStatus.AMBIGUOUS,
                confidence=0.45,
                evidence_level=evidence_level,
                token_verified=True,
                risk_flags=risk_flags,
                details=details,
            )

        best = candidates[0]

        # Single candidate → resolved_exact
        if len(candidates) == 1:
            # Check series match for exact
            if not series_match:
                risk_flags.append("series_mismatch")
            confidence = self.compute_confidence(
                evidence_level=evidence_level,
                token_verified=True,
                series_match=series_match,
                source_conflict=False,
                name_match_score=best.name_score,
                token_evidence_score=0.95,
                series_match_score=1.0 if series_match else 0.3,
                disambiguation_score=1.0,
                post_count_signal=min(1.0, best.post_count / 5000.0),
            )
            return ResolutionDecision(
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
                confidence=round(confidence, 4),
                evidence_level=evidence_level,
                token_verified=True,
                risk_flags=risk_flags,
                details=details,
            )

        # Multiple candidates → fuzzy evaluation
        top1_score = best.name_score
        top2_score = candidates[1].name_score if len(candidates) > 1 else 0.0
        margin = top1_score - top2_score

        fuzzy_status = determine_fuzzy_resolution(
            name_score=top1_score * 100.0,
            top1_minus_top2_margin=margin * 100.0,
            series_match=series_match,
            token_verified=token_verified,
        )

        if fuzzy_status == ResolutionStatus.RESOLVED_FUZZY:
            risk_flags.append("fuzzy_resolution")
            confidence = self.compute_confidence(
                evidence_level=evidence_level,
                token_verified=True,
                series_match=series_match,
                source_conflict=False,
                name_match_score=best.name_score,
                token_evidence_score=0.85,
                series_match_score=1.0 if series_match else 0.5,
                disambiguation_score=0.7,
                post_count_signal=min(1.0, best.post_count / 5000.0),
            )
            return ResolutionDecision(
                resolution_status=ResolutionStatus.RESOLVED_FUZZY,
                confidence=round(confidence, 4),
                evidence_level=evidence_level,
                token_verified=True,
                risk_flags=risk_flags,
                details=details,
            )

        # AMBIGUOUS or UNRESOLVED from fuzzy evaluation
        if fuzzy_status == ResolutionStatus.AMBIGUOUS:
            risk_flags.append("ambiguous_candidates")
        return ResolutionDecision(
            resolution_status=fuzzy_status,
            confidence=0.0,
            evidence_level=evidence_level,
            token_verified=token_verified,
            risk_flags=risk_flags,
            details=details,
        )

    # ── Confidence ───────────────────────────────────────────────────────

    def compute_confidence(
        self,
        *,
        evidence_level: EvidenceLevel,
        token_verified: bool,
        series_match: bool,
        source_conflict: bool,
        name_match_score: float = 0.0,
        token_evidence_score: float = 0.0,
        series_match_score: float = 0.0,
        disambiguation_score: float = 0.0,
        post_count_signal: float = 0.0,
    ) -> float:
        """Compute capped confidence using evidence.py functions.

        1. Compute raw confidence (weighted formula)
        2. Compute ceiling (from conditions)
        3. Cap raw to ceiling
        """
        raw = compute_raw_confidence(
            name_match_score=name_match_score,
            token_evidence_score=token_evidence_score,
            series_match_score=series_match_score,
            disambiguation_score=disambiguation_score,
            post_count_signal=post_count_signal,
        )
        ceiling = confidence_ceiling(
            token_verified=token_verified,
            series_match=series_match,
            source_conflict=source_conflict,
        )
        return cap_confidence(raw, ceiling)

    # ── Validation ───────────────────────────────────────────────────────

    def validate_decision(self, decision: ResolutionDecision) -> List[str]:
        """Validate invariant: token_verified ↔ resolution_status.

        Returns list of violation messages (empty = valid).
        """
        return validate_resolution_invariant(
            token_verified=decision.token_verified,
            resolution_status=decision.resolution_status,
        )

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _get_token(result: Optional[ProviderResult]) -> Optional[str]:
        """Extract canonical token string from a provider result's first candidate."""
        if result is None or not result.candidates:
            return None
        c = result.candidates[0]
        return (
            c.get("asset_token")
            or c.get("token")
            or c.get("canonical_token")
        )

    @staticmethod
    def get_token_from_candidate(result: Optional[ProviderResult]) -> Optional[str]:
        """Public alias for _get_token."""
        return ResolutionPolicy._get_token(result)
