"""
Node R — CandidateBuilder.

Transforms name lookup results into ranked, deduplicated token candidates
suitable for token verification.

Handles the different candidate dict structures from different providers
(fixture uses canonical_token, site_tags uses asset_token, gchar uses display_name).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .enums import EvidenceLevel
from .schemas import ProviderResult


# ── Token candidate ────────────────────────────────────────────────────────────


@dataclass
class TokenCandidate:
    """A candidate token for verification.

    Built from name lookup results, enriched with series info.
    """
    name_mention: str                          # Original user mention
    canonical_token: str                       # Candidate token for verification
    series_tag: str = ""                       # Associated series
    display_name: str = ""                     # Display name from provider
    post_count: int = 0                        # Post count signal
    name_score: float = 0.0                    # Name match confidence (0.0–1.0)
    match_type: str = ""                       # "exact", "fuzzy_typo_correction", "substring"
    provider_id: str = ""                      # Source provider
    evidence_level: EvidenceLevel = EvidenceLevel.E1_NAME_ONLY
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name_mention": self.name_mention,
            "canonical_token": self.canonical_token,
            "series_tag": self.series_tag,
            "display_name": self.display_name,
            "post_count": self.post_count,
            "name_score": self.name_score,
            "match_type": self.match_type,
            "provider_id": self.provider_id,
            "evidence_level": self.evidence_level.value,
            "risk_flags": self.risk_flags,
        }


# ── Candidate builder ─────────────────────────────────────────────────────────


@dataclass
class CandidateBuilder:
    """Builds ranked, deduplicated token candidates from name lookup results."""

    # ── Main entry ───────────────────────────────────────────────────────

    def build_candidates(
        self,
        mention: str,
        name_results: List[ProviderResult],
        series_tags: Optional[List[str]] = None,
    ) -> List[TokenCandidate]:
        """Merge name lookup results into ranked token candidates.

        Strategy:
        1. Extract candidates from all successful name lookups
        2. Deduplicate by canonical_token (keep highest score)
        3. Rank by score descending
        4. Filter/mark by series match if series_tags provided
        5. Return deduplicated, ranked list

        Args:
            mention: Original user mention text.
            name_results: Results from name_lookup providers.
            series_tags: Resolved series tags for filtering.

        Returns:
            Ranked list of unique TokenCandidates (may be empty).
        """
        series_tags = series_tags or []
        all_candidates: List[TokenCandidate] = []

        for result in name_results:
            if result.status.value == "ok" and result.candidates:
                extracted = self._extract_from_result(
                    result, mention, series_tags
                )
                all_candidates.extend(extracted)

        # Also try to generate a pass-through candidate if mention looks like a token
        if not all_candidates and self._looks_like_token(mention):
            all_candidates.append(TokenCandidate(
                name_mention=mention,
                canonical_token=mention,
                name_score=0.5,
                match_type="raw_input",
                provider_id="pass_through",
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            ))

        # Deduplicate and rank
        merged = self._merge_candidates(all_candidates)
        return merged

    # ── Extraction ───────────────────────────────────────────────────────

    def _extract_from_result(
        self,
        result: ProviderResult,
        mention: str,
        series_tags: List[str],
    ) -> List[TokenCandidate]:
        """Extract TokenCandidates from a single provider result.

        Handles different candidate dict structures across providers.
        """
        candidates: List[TokenCandidate] = []

        for c in result.candidates:
            # Extract token — providers use different keys
            token = (
                c.get("canonical_token")
                or c.get("asset_token")
                or c.get("token")
                or ""
            )
            if not token:
                continue

            # Extract display name
            display_name = (
                c.get("display_name")
                or c.get("name")
                or mention
            )

            # Extract series
            series_tag = c.get("series_tag", "")

            # Score — providers use different keys or omit it
            name_score = c.get("match_score", c.get("score"))
            if name_score is None:
                # Default: exact=1.0, fuzzy=0.9, substring=0.7, raw=0.5
                mt = c.get("match_type", "exact")
                name_score = {"exact": 1.0, "fuzzy_typo_correction": 0.9,
                              "substring": 0.7}.get(mt, 0.5)
            elif isinstance(name_score, (int, float)):
                name_score = name_score / 100.0 if name_score > 1.0 else name_score
            else:
                name_score = 0.5

            # Match type
            match_type = c.get("match_type", "exact")

            # Post count
            post_count = c.get("post_count", 0)

            # Risk flags from provider result
            risk_flags = list(result.risk_flags)

            # Series bonus/penalty
            if series_tags and series_tag:
                if series_tag in series_tags:
                    name_score = min(1.0, name_score + 0.05)
                else:
                    risk_flags.append("series_mismatch")

            candidates.append(TokenCandidate(
                name_mention=mention,
                canonical_token=token,
                series_tag=series_tag,
                display_name=display_name,
                post_count=post_count,
                name_score=name_score,
                match_type=match_type,
                provider_id=result.provider_id,
                evidence_level=result.evidence_level,
                risk_flags=risk_flags,
            ))

        return candidates

    # ── Merge / deduplicate ──────────────────────────────────────────────

    def _merge_candidates(
        self,
        candidates: List[TokenCandidate],
    ) -> List[TokenCandidate]:
        """Merge candidates from multiple providers.

        Deduplication: same canonical_token keeps the higher score.
        Risk flags are unioned. Provider IDs are recorded.

        Ranking: by name_score descending, then post_count descending.
        """
        if not candidates:
            return []

        merged: Dict[str, TokenCandidate] = {}

        for c in candidates:
            key = c.canonical_token
            if key in merged:
                existing = merged[key]
                # Keep higher score
                if c.name_score > existing.name_score:
                    existing.name_score = c.name_score
                    existing.match_type = c.match_type
                    existing.provider_id = c.provider_id
                # Union risk flags
                for flag in c.risk_flags:
                    if flag not in existing.risk_flags:
                        existing.risk_flags.append(flag)
                # Sum post counts from multiple providers
                existing.post_count = max(existing.post_count, c.post_count)
            else:
                merged[key] = c

        # Sort: score desc, then post_count desc
        result = sorted(
            merged.values(),
            key=lambda c: (c.name_score, c.post_count),
            reverse=True,
        )
        return result

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _looks_like_token(text: str) -> bool:
        """Check if text looks like a Danbooru-style character token.

        Heuristic: must have a _(series) suffix pattern, e.g.
        the_herta_(honkai:_star_rail). Plain underscored text
        like unknown_xyz does NOT qualify.
        """
        text = text.strip()
        # Must have the _(...) suffix pattern for a Danbooru character tag
        import re
        return bool(re.search(r"_\([^)]+\)$", text))
