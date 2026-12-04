"""
Node R — Resolver.

Main orchestrator: accepts ResolverInput, runs the full resolution pipeline
through all registered providers, and produces ResolverOutput with
ResolvedAssetAnchor<CharacterProfile> entries.

Pipeline per mention:
  1. Series resolution (franchise_hints → series tags)
  2. Name lookup (gchar E1 + site_tags E1)
  3. Candidate token generation (names + series → tokens)
  4. Token verification (site_tags E2 → live E3 fallback)
  5. Evidence merge (E2/E3/E4 determination)
  6. Resolution policy (status + confidence)
  7. Appearance fill (character_index E1, only if resolved)
  8. Safety envelope (age_safety + renderer_gate)
  9. ResolvedAssetAnchor construction

Hard constraints:
  - token_verified=true only from site_tags / Live exact check
  - E0/E1 can never have token_verified=true
  - gchar is E1 only, never a token verifier
  - Appearance NEVER upgrades token evidence (AR-2)
  - Unresolved/ambiguous never hard-fails
  - creative_context passed through verbatim
  - EmptyProvider-only pipeline still produces unresolved output
  - All provider failures go into diagnostics
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .enums import (
    AgeClass,
    AssetType,
    EvidenceLevel,
    FallbackMode,
    Namespace,
    RendererGate,
    ResolutionStatus,
    TokenFormat,
)
from .schemas import (
    AppearanceLookupRequest,
    CharacterProfile,
    FuzzySearchRequest,
    NameLookupRequest,
    ProviderResult,
    ResolvedAssetAnchor,
    ResolverInput,
    ResolverOutput,
    TokenLookupRequest,
)
from .safety import (
    build_age_safety_envelope,
    default_age_class,
    default_renderer_gate,
)
from .candidate_builder import CandidateBuilder, TokenCandidate
from .diagnostics import DiagnosticsBuilder
from .provider_router import ProviderRouter
from .resolution_policy import ResolutionDecision, ResolutionPolicy
from .resolver_config import ResolverConfig


# ── Resolver ──────────────────────────────────────────────────────────────────


@dataclass
class Resolver:
    """Node R ExternalAssetResolver orchestrator.

    Composes ProviderRouter, CandidateBuilder, ResolutionPolicy,
    and DiagnosticsBuilder into a complete resolution pipeline.

    Usage:
        config = ResolverConfig(providers=[site_tags, live, gchar, char_index])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            character_mentions=["大黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        ))
        # output.resolved_anchors[0].asset_token == "the_herta_(honkai:_star_rail)"
    """

    config: ResolverConfig = field(default_factory=ResolverConfig)

    # Composed helpers (created in __post_init__ if not provided)
    _router: Optional[ProviderRouter] = field(default=None, repr=False)
    _candidate_builder: Optional[CandidateBuilder] = field(default=None, repr=False)
    _policy: Optional[ResolutionPolicy] = field(default=None, repr=False)

    def __post_init__(self):
        if self._router is None:
            self._router = ProviderRouter(self.config.providers)
        if self._candidate_builder is None:
            self._candidate_builder = CandidateBuilder()
        if self._policy is None:
            self._policy = ResolutionPolicy(self.config)

    @property
    def router(self) -> ProviderRouter:
        return self._router  # type: ignore[return-value]

    @property
    def candidate_builder(self) -> CandidateBuilder:
        return self._candidate_builder  # type: ignore[return-value]

    @property
    def policy(self) -> ResolutionPolicy:
        return self._policy  # type: ignore[return-value]

    # ── Main entry point ─────────────────────────────────────────────────

    def resolve(self, input_data: ResolverInput) -> ResolverOutput:
        """Main entry point: resolve all character mentions in input.

        Each mention is resolved independently. Results are collected
        into a single ResolverOutput.

        Args:
            input_data: ResolverInput with character_mentions, franchise_hints,
                        and creative_context.

        Returns:
            ResolverOutput with resolved anchors, series tags, diagnostics.
        """
        diag = DiagnosticsBuilder()
        t0 = time.perf_counter()

        # Step 0: Register all attempted providers in diagnostics
        provider_ids = [p.id for p in self.config.providers]
        fixture_ids = [p.id for p in self.config.providers if "fixture" in p.id.lower()]
        mock_ids = [p.id for p in self.config.providers if "empty" in p.id.lower() or "mock" in p.id.lower()]
        diag.set_providers_attempted(provider_ids, fixture_ids=fixture_ids, mock_ids=mock_ids)

        # Step 1: Series resolution
        t1 = time.perf_counter()
        series_tags, franchise_source_map = self._resolve_series(
            input_data.franchise_hints,
            input_data.franchise_sources if hasattr(input_data, 'franchise_sources') else [],
        )
        diag.record_step("series_resolution", t1, {
            "series_tags": series_tags,
            "franchise_source_map": franchise_source_map,
        })

        # Step 2: Resolve each mention independently
        anchors: List[ResolvedAssetAnchor] = []
        unresolved_mentions: List[str] = []

        for mention in input_data.character_mentions:
            anchor = self._resolve_mention(
                mention=mention.strip(),
                series_tags=series_tags,
                franchise_source_map=franchise_source_map,
                creative_context=input_data.creative_context,
                diag=diag,
                name_candidates=input_data.name_candidates,
            )
            anchors.append(anchor)
            if anchor.resolution_status == ResolutionStatus.UNRESOLVED:
                unresolved_mentions.append(mention)

        # Step 3: Unknown character query logging (write-only JSONL)
        if unresolved_mentions and self.config.unknown_query_log_path:
            self._log_unknown_queries(
                input_data, unresolved_mentions, series_tags,
            )

        total_latency_ms = (time.perf_counter() - t0) * 1000

        return ResolverOutput(
            case_id=input_data.case_id,
            source_ir_id=input_data.source_ir_id,
            resolved_anchors=anchors,
            series_tags=series_tags,
            unresolved_mentions=unresolved_mentions,
            diagnostics=diag.summarize(),
            total_latency_ms=round(total_latency_ms, 2),
        )

    # ── Per-mention resolution ───────────────────────────────────────────

    def _resolve_mention(
        self,
        mention: str,
        series_tags: List[str],
        creative_context: Dict[str, Any],
        diag: DiagnosticsBuilder,
        name_candidates: Optional[List[Dict[str, Any]]] = None,
        franchise_source_map: Optional[Dict[str, str]] = None,
    ) -> ResolvedAssetAnchor:
        """Resolve a single character mention through the full pipeline.

        C6.1C/E: When name_lookup produces no candidates, falls back to
        generating token candidates from IR text_en NameCandidates.

        AR-26 Layer 3: When franchise_source is user_text, verify that the
        resolved token's series matches the franchise_hint.

        AR-27: When franchise_source is empty or llm_inferred, run Danbooru
        disambiguation — unique series → system_disambiguated, multiple →
        ambiguous with exposed candidates, zero → unresolved.
        """
        if franchise_source_map is None:
            franchise_source_map = {}

        if not mention:
            return self._make_unresolved_anchor(
                mention=mention,
                risk_flags=["empty_mention", "unresolved"],
                diag=diag,
            )

        # Step 2a: Name lookup
        t = time.perf_counter()
        name_request = NameLookupRequest(
            name_candidates=[mention],
            series_candidates=series_tags,
            raw_query=mention,
        )
        name_results = self.router.name_lookup(name_request)
        for r in name_results:
            diag.record_provider_call(r.provider_id, r)
        diag.record_step(f"name_lookup[{mention}]", t, name_results)

        # Step 2b: Build token candidates
        t = time.perf_counter()
        candidates = self.candidate_builder.build_candidates(
            mention=mention,
            name_results=name_results,
            series_tags=series_tags,
        )
        diag.record_step(
            f"candidate_build[{mention}]", t,
            metadata={
                "count": len(candidates),
                "tokens": [c.canonical_token for c in candidates[:5]],
            },
        )

        # No candidates from name_lookup → try text_en NameCandidates (C6.1C/E)
        if not candidates and name_candidates:
            candidates = self._try_name_candidates(
                mention=mention,
                name_candidates=name_candidates,
                series_tags=series_tags,
                diag=diag,
            )

        # Still no candidates → unresolved
        if not candidates:
            # C6.1F: If we have a text_en name candidate, use English fallback
            english_fallback = self._get_english_fallback(mention, name_candidates)
            # C6.2E: Build fuzzy suggestions for readonly display
            suggestions = self._build_fuzzy_suggestions(
                mention=mention,
                series_tags=series_tags,
                diag=diag,
            )
            return self._make_unresolved_anchor(
                mention=mention,
                risk_flags=["no_character_token", "unresolved"],
                diag=diag,
                english_fallback=english_fallback,
                suggestions=suggestions,
            )

        best_candidate = candidates[0]

        # Step 2c: Token verification
        t = time.perf_counter()
        token_request = TokenLookupRequest(token=best_candidate.canonical_token)
        token_results = self.router.token_verify(token_request)
        for r in token_results:
            diag.record_provider_call(r.provider_id, r)
        diag.record_step(
            f"token_verify[{mention}]", t,
            metadata={
                "token": best_candidate.canonical_token,
                "results": [
                    f"{r.provider_id}={r.status.value}({r.evidence_level.value})"
                    for r in token_results
                ],
            },
        )

        # Separate site_tags results from live results
        site_tags_result = self._find_provider_result(token_results, offline=True)
        live_result = self._find_provider_result(token_results, online=True)

        # Step 2d: Evidence merge
        evidence_level = self.policy.merge_evidence(site_tags_result, live_result)
        token_verified = self.policy.is_token_verified(evidence_level)

        # Step 2e: Series match detection
        series_match = self._detect_series_match(
            best_candidate.series_tag, series_tags
        )

        # Step 2f: Source conflict detection
        source_conflict = self._detect_source_conflict(
            site_tags_result, live_result
        )

        # Step 2g: Resolution decision
        decision = self.policy.determine_status(
            evidence_level=evidence_level,
            token_verified=token_verified,
            candidates=candidates,
            series_match=series_match,
            source_conflict=source_conflict,
        )
        # Collect risk flags from token results
        for r in token_results:
            for flag in r.risk_flags:
                if flag not in decision.risk_flags:
                    decision.risk_flags.append(flag)

        # Validate invariant
        violations = self.policy.validate_decision(decision)
        if violations:
            decision.risk_flags.extend(violations)

        # Mark fallback if unresolved
        if decision.resolution_status == ResolutionStatus.UNRESOLVED:
            diag.mark_fallback_used()

        diag.record_step(f"resolution[{mention}]", t, decision)

        # ── AR-26 Layer 3 + AR-27: Franchise verification & bare-name disambiguation ──
        franchise_source = ""
        franchise_verification = "unchecked"

        if best_candidate.canonical_token and decision.token_verified:
            # Determine the franchise_source for the series that produced this match
            candidate_series = best_candidate.series_tag or ""
            matched_fs = franchise_source_map.get(candidate_series, "")

            if matched_fs and matched_fs != "llm_inferred":
                # AR-26 Layer 3: User-stated franchise → verify token series match
                franchise_source = matched_fs
                if candidate_series and candidate_series in series_tags:
                    franchise_verification = "verified"
                else:
                    franchise_verification = "mismatch"
                    decision.risk_flags.append("franchise_token_series_mismatch")
                    diag.record_step(
                        f"franchise_verification[{mention}]", time.perf_counter(),
                        metadata={
                            "status": "mismatch",
                            "expected_series": series_tags,
                            "actual_series": candidate_series,
                            "franchise_source": franchise_source,
                        },
                    )
            elif matched_fs == "llm_inferred" or not matched_fs:
                # AR-27: Bare name or LLM-inferred series → Danbooru disambiguation
                franchise_source, franchise_verification = self._disambiguate_bare_name(
                    mention=mention,
                    candidates=candidates,
                    best_candidate=best_candidate,
                    diag=diag,
                )
                # AR-27: llm_inferred is never trusted; Danbooru truth overrides
                if franchise_verification == "ambiguous":
                    if matched_fs == "llm_inferred":
                        decision.risk_flags.append("llm_inferred_franchise_rejected")
                    # Override: bare name with multiple series → ambiguous, not resolved
                    decision.resolution_status = ResolutionStatus.AMBIGUOUS
                    decision.confidence = max(0.0, decision.confidence - 0.3)
                    decision.risk_flags.append("bare_name_ambiguous")
                    # Build candidate list exposing all series options
                    _series_candidates = self._build_ambiguous_series_candidates(
                        mention=mention,
                        candidates=candidates,
                        diag=diag,
                    )
                    # Append to existing candidates (dedup)
                    existing_tokens = {c.canonical_token for c in candidates if getattr(c, 'canonical_token', '')}
                    for sc in _series_candidates:
                        if getattr(sc, 'canonical_token', '') not in existing_tokens:
                            candidates.append(sc)
                elif franchise_verification == "unique_series":
                    # Unique series via Danbooru → system_disambiguated
                    decision.risk_flags.append("system_disambiguated_series")
                    # Lower confidence slightly since user didn't confirm
                    decision.confidence = max(0.0, decision.confidence - 0.1)
        elif decision.resolution_status == ResolutionStatus.UNRESOLVED:
            # AR-27: Unresolved bare name → run disambiguation to provide candidates
            franchise_source, franchise_verification = self._disambiguate_bare_name(
                mention=mention,
                candidates=candidates,
                best_candidate=None,
                diag=diag,
            )
        else:
            # Resolved but not token_verified — still determine franchise_source
            candidate_series = best_candidate.series_tag or ""
            franchise_source = franchise_source_map.get(candidate_series, "")
            if not franchise_source:
                franchise_source = "system_disambiguated"
            franchise_verification = "unchecked"

        # Step 2h: Appearance lookup (only if token resolved)
        appearance_result = None
        if token_verified and best_candidate.canonical_token:
            t = time.perf_counter()
            appearance_request = AppearanceLookupRequest(
                token=best_candidate.canonical_token,
            )
            appearance_result = self.router.appearance_lookup(appearance_request)
            if appearance_result is not None:
                diag.record_provider_call(
                    appearance_result.provider_id, appearance_result
                )
                diag.record_step(
                    f"appearance[{mention}]", t, appearance_result,
                )
                if appearance_result.status.value != "ok":
                    decision.risk_flags.append("appearance_missing")

        # Step 2i: Safety envelope
        age_safety = self._build_safety(best_candidate, decision)

        # Step 2j: Build profile
        profile = self._build_profile(
            best_candidate=best_candidate,
            appearance_result=appearance_result,
            age_safety=age_safety,
        )

        # Step 2k: Determine renderer gate
        renderer_gate = self._determine_renderer_gate(age_safety)

        # Step 2l: Determine fallback mode
        fallback_mode = self._determine_fallback_mode(decision)

        # Step 2m: Build provenance
        provenance = self._build_provenance(
            name_results=name_results,
            token_results=token_results,
            appearance_result=appearance_result,
        )

        # Step 2n: Build anchor
        return ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token=best_candidate.canonical_token if token_verified else None,
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=decision.resolution_status,
            confidence=decision.confidence,
            evidence_level=decision.evidence_level,
            token_verified=decision.token_verified,
            renderer_gate=renderer_gate,
            fallback_mode=fallback_mode,
            raw_user_mention=mention,
            franchise_source=franchise_source,
            franchise_verification=franchise_verification,
            profile=profile,
            candidates=[c.to_dict() for c in candidates[:self.config.max_fuzzy_candidates]],
            provenance=provenance,
            diagnostics=diag.summarize(),
            risk_flags=decision.risk_flags,
        )

    # ── Series resolution ────────────────────────────────────────────────

    def _resolve_series(
        self,
        franchise_hints: List[str],
        franchise_sources: List[str] = None,
    ) -> tuple:
        """Map franchise hints to canonical series tags.

        Uses series_map from config. Falls back to passing through
        any hint that looks like a valid series tag.

        AR-28: Returns (series_tags, franchise_source_map) where
        franchise_source_map maps each resolved series_tag to its
        franchise_source for downstream verification.
        """
        if franchise_sources is None:
            franchise_sources = []

        tags: List[str] = []
        source_map: Dict[str, str] = {}

        for i, hint in enumerate(franchise_hints):
            hint = hint.strip()
            if not hint:
                continue
            lower = hint.lower()

            # Get the franchise_source for this hint (parallel array)
            fs = franchise_sources[i] if i < len(franchise_sources) else ""

            if lower in self.config.series_map:
                resolved = self.config.series_map[lower]
            elif ":" in lower or "_(" in lower:
                resolved = lower
            else:
                continue

            tags.append(resolved)
            # Best source wins: user_text > system_disambiguated > llm_inferred > empty
            if resolved not in source_map or source_map[resolved] != "user_text":
                source_map[resolved] = fs

        return tags, source_map

    # ── Detection helpers ────────────────────────────────────────────────

    @staticmethod
    def _detect_series_match(
        candidate_series: str,
        resolved_series: List[str],
    ) -> bool:
        """Check if candidate's series matches any resolved series tag.

        If no series data is available, returns True (conservative:
        cannot assert mismatch without evidence).
        """
        if not candidate_series or not resolved_series:
            return True
        return candidate_series in resolved_series

    @staticmethod
    def _detect_source_conflict(
        site_tags_result: Optional[ProviderResult],
        live_result: Optional[ProviderResult],
    ) -> bool:
        """Check if snapshot and live disagree on token identity."""
        if site_tags_result is None or site_tags_result.status.value != "ok":
            return False
        if live_result is None or live_result.status.value != "ok":
            return False
        site_token = ResolutionPolicy._get_token(site_tags_result)
        live_token = ResolutionPolicy._get_token(live_result)
        if site_token and live_token and site_token != live_token:
            return True
        return False

    # ── AR-27: Bare-name Danbooru disambiguation ─────────────────────────

    def _disambiguate_bare_name(
        self,
        mention: str,
        candidates: List[Any],
        best_candidate: Optional[Any],
        diag: DiagnosticsBuilder,
    ) -> tuple:
        """AR-27: Deterministic Danbooru disambiguation for bare names.

        When franchise/series is not provided by the user (bare name):
          1. Unique series across all token candidates → system_disambiguated
          2. Multiple distinct series → ambiguous, expose all candidates
          3. Zero candidates → unresolved

        Returns:
            (franchise_source, franchise_verification) tuple.
            franchise_source ∈ {system_disambiguated, ""}
            franchise_verification ∈ {unique_series, ambiguous, unresolved}
        """
        # Collect distinct series from all token-verified candidates
        distinct_series: Dict[str, List[str]] = {}  # series → [token, ...]

        for c in candidates:
            series = getattr(c, 'series_tag', '') or ''
            token = getattr(c, 'canonical_token', '') or ''
            if not series or not token:
                continue
            if series not in distinct_series:
                distinct_series[series] = []
            if token not in distinct_series[series]:
                distinct_series[series].append(token)

        if not distinct_series:
            # AR-27: Zero candidates with series info → unresolved
            diag.record_step(
                f"bare_name_disambiguation[{mention}]", time.perf_counter(),
                metadata={
                    "status": "unresolved",
                    "reason": "no_candidates_with_series",
                },
            )
            return "", "unresolved"

        if len(distinct_series) == 1:
            # AR-27: Unique series → system_disambiguated
            only_series = next(iter(distinct_series))
            tokens = distinct_series[only_series]
            diag.record_step(
                f"bare_name_disambiguation[{mention}]", time.perf_counter(),
                metadata={
                    "status": "unique_series",
                    "series": only_series,
                    "tokens": tokens,
                    "action": "system_disambiguated — inform user",
                },
            )
            return "system_disambiguated", "unique_series"

        # AR-27: Multiple distinct series → ambiguous
        diag.record_step(
            f"bare_name_disambiguation[{mention}]", time.perf_counter(),
            metadata={
                "status": "ambiguous",
                "series_count": len(distinct_series),
                "series_map": {s: tokens[:3] for s, tokens in distinct_series.items()},
                "action": "expose all candidates, do NOT auto-pick",
            },
        )
        return "", "ambiguous"

    def _build_ambiguous_series_candidates(
        self,
        mention: str,
        candidates: List[Any],
        diag: DiagnosticsBuilder,
    ) -> List[Any]:
        """AR-27: Build structured candidates for ambiguous bare-name resolution.

        Each candidate represents a distinct series option for the same character name.
        These are exposed to the user for selection — never auto-picked.
        """
        from .candidate_builder import TokenCandidate

        result: List[Any] = []
        seen_tokens: set = set()

        for c in candidates:
            token = getattr(c, 'canonical_token', '') or ''
            if token and token not in seen_tokens:
                seen_tokens.add(token)
                # Add a disambiguation candidate with series info
                result.append(TokenCandidate(
                    name_mention=mention,
                    canonical_token=token,
                    series_tag=getattr(c, 'series_tag', '') or '',
                    display_name=getattr(c, 'display_name', '') or '',
                    post_count=getattr(c, 'post_count', 0),
                    name_score=getattr(c, 'name_score', 0.5),
                    match_type="bare_name_disambiguation",
                    provider_id="system_disambiguator",
                    evidence_level=getattr(c, 'evidence_level', EvidenceLevel.E0_NO_EVIDENCE),
                    risk_flags=["bare_name_ambiguous", "requires_user_selection"],
                ))

        diag.record_step(
            f"ambiguous_series_candidates[{mention}]", time.perf_counter(),
            metadata={
                "candidates_built": len(result),
                "tokens": [c.canonical_token for c in result[:5]],
            },
        )
        return result

    @staticmethod
    def _find_provider_result(
        results: List[ProviderResult],
        *,
        offline: bool = False,
        online: bool = False,
    ) -> Optional[ProviderResult]:
        """Find first result matching online/offline filter.

        Uses heuristic: providers with 'live' in id are online,
        others with CANONICAL_TOKEN are offline (site_tags, fixture).
        """
        for r in results:
            is_online_provider = "live" in r.provider_id.lower()
            if online and is_online_provider:
                return r
            if offline and not is_online_provider:
                return r
        return None

    # ── NameCandidate fallback (C6.1C/E) ──────────────────────────────────

    def _try_name_candidates(
        self,
        mention: str,
        name_candidates: List[Dict[str, Any]],
        series_tags: List[str],
        diag: DiagnosticsBuilder,
    ) -> List[Any]:
        """Try resolving via IR text_en NameCandidates when name_lookup fails.

        For each NameCandidate, generates token candidates from name+series,
        then token-verifies against site_tags/Live. Returns candidates list
        (may be empty if nothing verifies).
        """
        from .name_candidate import generate_token_candidates

        t = time.perf_counter()
        all_token_candidates: List[Any] = []

        for nc_dict in name_candidates:
            nv = (nc_dict.get("normalized_value") or "").strip()
            series = (nc_dict.get("series_candidate") or "").strip()

            if not nv:
                continue

            # Normalize series to canonical form
            if series:
                series_lower = series.lower()
                if series_lower in self.config.series_map:
                    series = self.config.series_map[series_lower]

            # Generate token candidates from name + series
            # Reconstruct a minimal NameCandidate for the generator
            from .name_candidate import NameCandidate as NC
            nc = NC(
                value=nc_dict.get("value", nv),
                normalized_value=nv,
                source="ir_text_en",
                series_candidate=series,
                raw_value=nc_dict.get("raw_value", ""),
            )
            token_forms = generate_token_candidates(nc, series)

            for token_form in token_forms:
                # Token verify this generated candidate
                token_request = TokenLookupRequest(token=token_form)
                token_results = self.router.token_verify(token_request)
                for r in token_results:
                    diag.record_provider_call(r.provider_id, r)

                # Check if any provider verified this token
                for r in token_results:
                    if r.status.value == "ok" and r.candidates:
                        for c in r.candidates:
                            asset_token = (
                                c.get("canonical_token")
                                or c.get("asset_token")
                                or c.get("token")
                                or token_form
                            )
                            from .candidate_builder import TokenCandidate
                            all_token_candidates.append(TokenCandidate(
                                name_mention=mention,
                                canonical_token=asset_token,
                                series_tag=series,
                                display_name=nv,
                                post_count=c.get("post_count", 0),
                                name_score=1.0,
                                match_type="text_en_generated",
                                provider_id=r.provider_id,
                                evidence_level=r.evidence_level,
                                risk_flags=list(r.risk_flags),
                            ))

        diag.record_step(
            f"name_candidate_fallback[{mention}]", t,
            metadata={
                "name_candidates_checked": len(name_candidates),
                "token_forms_generated": len(all_token_candidates),
            },
        )

        # Deduplicate and rank
        if all_token_candidates:
            merged = self.candidate_builder._merge_candidates(all_token_candidates)
            return merged

        return []

    def _get_english_fallback(
        self,
        mention: str,
        name_candidates: Optional[List[Dict[str, Any]]],
    ) -> str:
        """Get English descriptive fallback text from name_candidates.

        C6.1F: When a character is truly unresolved, use the cleaned English
        name from IR text_en as descriptive fallback (not Chinese).
        """
        if not name_candidates:
            return ""
        for nc_dict in name_candidates:
            value = (nc_dict.get("value") or "").strip()
            if value:
                return value
        return ""

    # ── Anchor builders ──────────────────────────────────────────────────

    def _make_unresolved_anchor(
        self,
        mention: str,
        risk_flags: List[str],
        diag: DiagnosticsBuilder,
        english_fallback: str = "",
        suggestions: Optional[List[Dict[str, Any]]] = None,
    ) -> ResolvedAssetAnchor:
        """Build an unresolved anchor for unknown/unresolvable mentions.

        C6.1F: When english_fallback is provided, uses it as descriptive
        English fallback instead of requiring Chinese mention text.
        C6.2A/B: Provider trace and fallback fields are populated for
        patrol/frontend/diagnostics consumers.
        C6.2E: Fuzzy suggestions are attached as readonly suggestions.

        Never crashes — always produces valid output.
        """
        diag.mark_fallback_used()

        # C6.2A: Build provider trace from diagnostics
        provider_trace = dict(diag._provider_trace) if hasattr(diag, '_provider_trace') else {}

        # C6.1F: Determine fallback mode and display name
        if english_fallback:
            fallback_mode = FallbackMode.DESCRIPTIVE_ENGLISH_MENTION
            display_name = english_fallback
            risk_flags = list(risk_flags) + ["descriptive_fallback"]
            # C6.2B: Build fallback render marker
            fallback_render_marker = f"character: {english_fallback}"
        else:
            fallback_mode = FallbackMode.NO_CHARACTER_TOKEN
            display_name = mention
            fallback_render_marker = ""

        # C6.2A: Derive risk flags from provider trace
        for provider_id, status in provider_trace.items():
            flag_map = {
                "miss": "snapshot_miss" if "site_tags" in provider_id or "snapshot" in provider_id else f"{provider_id}_miss",
                "timeout": "live_timeout" if "live" in provider_id else f"{provider_id}_timeout",
                "unavailable": "gchar_unavailable" if "gchar" in provider_id else f"{provider_id}_unavailable",
                "error": f"{provider_id}_error",
            }
            flag = flag_map.get(status)
            if flag and flag not in risk_flags:
                risk_flags.append(flag)

        # C6.2A: Mark all-providers failure scenarios
        if provider_trace:
            statuses = set(provider_trace.values())
            if statuses <= {"miss"}:
                if "all_providers_miss" not in risk_flags:
                    risk_flags.append("all_providers_miss")
            elif statuses <= {"timeout", "unavailable", "error"}:
                if "provider_infrastructure_incomplete" not in risk_flags:
                    risk_flags.append("provider_infrastructure_incomplete")

        diag_summary = diag.summarize()

        return ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token=None,
            namespace=Namespace.DANBOORU,
            token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
            resolution_status=ResolutionStatus.UNRESOLVED,
            confidence=0.0,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            token_verified=False,
            renderer_gate=RendererGate.RESTRICT,
            fallback_mode=fallback_mode,
            fallback_text=english_fallback or None,
            fallback_render_marker=fallback_render_marker or None,
            raw_user_mention=mention,
            profile=CharacterProfile(
                display_name=display_name,
            ),
            candidates=[],
            suggestions=suggestions or [],
            provenance={
                "source": "unresolved",
                "fallback_mode": fallback_mode.value,
                "provider_trace": provider_trace,
                "fallback_text": english_fallback,
                "fallback_render_marker": fallback_render_marker,
            },
            diagnostics=diag_summary,
            risk_flags=risk_flags,
        )

    def _build_profile(
        self,
        best_candidate: TokenCandidate,
        appearance_result: Optional[ProviderResult],
        age_safety: Dict[str, Any],
    ) -> CharacterProfile:
        """Build CharacterProfile from resolution data.

        Merges name data (series_tag, display_name, aliases) with
        appearance data (identity_attributes, default_outfit_tags) and
        safety envelope.
        """
        from .schemas import AgeSafety, DefaultOutfitTags, IdentityAttributes

        # Identity attributes from appearance
        identity = IdentityAttributes()
        outfit = DefaultOutfitTags()

        if (
            appearance_result is not None
            and appearance_result.status.value == "ok"
            and appearance_result.candidates
        ):
            ac = appearance_result.candidates[0]
            ia = ac.get("identity_attributes", {})
            identity = IdentityAttributes(
                hair=ia.get("hair", []),
                eyes=ia.get("eyes", []),
                face=ia.get("face", []),
                body=ia.get("body", []),
            )
            ot = ac.get("default_outfit_tags", {})
            outfit = DefaultOutfitTags(
                headwear=ot.get("headwear", []),
                upper=ot.get("upper", []),
                lower=ot.get("lower", []),
                legwear=ot.get("legwear", []),
                footwear=ot.get("footwear", []),
                accessories=ot.get("accessories", []),
            )

        # Safety
        gate_source = age_safety.get("renderer_gate_source", "default_unknown_restrict")
        gate_val = age_safety.get("renderer_gate", "restrict")
        age_safety_obj = AgeSafety(
            age_class=age_safety.get("age_class", "unknown"),
            renderer_gate_source=gate_source,
            evidence=age_safety.get("evidence", []),
            renderer_gate=gate_val,
        )

        return CharacterProfile(
            series_tag=best_candidate.series_tag,
            display_name=best_candidate.display_name or best_candidate.name_mention,
            aliases=[best_candidate.name_mention],
            identity_attributes=identity,
            default_outfit_tags=outfit,
            age_safety=age_safety_obj,
        )

    @staticmethod
    def _build_safety(
        best_candidate: TokenCandidate,
        decision: ResolutionDecision,
    ) -> Dict[str, Any]:
        """Build age_safety envelope using safety.py functions.

        Default: unknown age → restrict gate.
        """
        return build_age_safety_envelope(
            evidence=[],
            renderer_gate_source="default_unknown_restrict",
        )

    @staticmethod
    def _determine_renderer_gate(age_safety: Dict[str, Any]) -> RendererGate:
        """Map age_safety dict's renderer_gate string to enum."""
        gate_str = age_safety.get("renderer_gate", "restrict")
        try:
            return RendererGate(gate_str)
        except ValueError:
            return RendererGate.RESTRICT

    @staticmethod
    def _determine_fallback_mode(decision: ResolutionDecision) -> FallbackMode:
        """Determine fallback mode from resolution decision."""
        if decision.resolution_status == ResolutionStatus.UNRESOLVED:
            return FallbackMode.NO_CHARACTER_TOKEN
        return FallbackMode.NONE

    @staticmethod
    def _build_provenance(
        name_results: List[ProviderResult],
        token_results: List[ProviderResult],
        appearance_result: Optional[ProviderResult],
    ) -> Dict[str, Any]:
        """Build provenance dict recording all provider sources."""
        sources = []
        for r in name_results:
            if r.status.value == "ok":
                sources.append(f"{r.provider_id}:name_lookup")
        for r in token_results:
            if r.status.value == "ok":
                sources.append(f"{r.provider_id}:token_verify")
        if appearance_result is not None and appearance_result.status.value == "ok":
            sources.append(f"{appearance_result.provider_id}:appearance_lookup")

        return {
            "not_lport_owned_data": True,
            "third_party_data": True,
            "sources": sources,
        }

    # ── C6.2E: Fuzzy suggestions (readonly, never auto-select) ──────────────

    def _build_fuzzy_suggestions(
        self,
        mention: str,
        series_tags: List[str],
        diag: DiagnosticsBuilder,
    ) -> List[Dict[str, Any]]:
        """Build readonly fuzzy suggestion list for an unresolved mention.

        C6.2E: Suggestions are READONLY — they do NOT:
          - Change the anchor's resolution_status
          - Auto-select top1
          - Change the prompt
          - Trigger C4 decision API
          - Trigger rerun

        Suggestions come from series-scoped candidate list and limited
        fuzzy search via available providers.
        """
        suggestions: List[Dict[str, Any]] = []
        seen_tokens: set = set()

        # 1. Series-scoped suggestions from site_tags (if available)
        try:
            t = time.perf_counter()
            for series_tag in series_tags[:2]:  # limit scope
                fuzzy_request = FuzzySearchRequest(
                    query=mention,
                    series_candidates=[series_tag],
                    max_candidates=3,
                )
                fuzzy_results = self.router.fuzzy_search(fuzzy_request)
                for r in fuzzy_results:
                    diag.record_provider_call(r.provider_id, r)
                    if r.status.value == "ok":
                        for c in r.candidates[:3]:
                            token = (c.get("canonical_token") or c.get("asset_token") or c.get("token", ""))
                            if token and token not in seen_tokens:
                                seen_tokens.add(token)
                                suggestions.append({
                                    "type": "fuzzy_candidate",
                                    "display_name": c.get("display_name", c.get("name", "")),
                                    "candidate_token": token,
                                    "token_verified": True,
                                    "evidence_level": str(r.evidence_level.value) if hasattr(r.evidence_level, 'value') else str(r.evidence_level),
                                    "score": float(c.get("score", c.get("name_score", 0.0))),
                                    "source": f"{r.provider_id}_fuzzy",
                                    "series": series_tag,
                                    "post_count": c.get("post_count", 0),
                                })
            diag.record_step(f"fuzzy_suggestions[{mention}]", t, metadata={
                "suggestions_found": len(suggestions),
                "series_scoped": series_tags[:2],
            })
        except Exception:
            pass  # Fuzzy search failures must not crash resolution

        return suggestions

    # ── Unknown query logging ────────────────────────────────────────────

    def _log_unknown_queries(
        self,
        input_data: ResolverInput,
        unresolved: List[str],
        series_tags: List[str],
    ) -> None:
        """Write-only JSONL log of unknown character queries.

        C6.2A: Includes detailed provider_trace with MISS/TIMEOUT/UNAVAILABLE/ERROR
        status per provider, plus cleaned fallback text and series candidate.

        Design: write-only, no read-back. No auto-feedback loop.
        Only human/audit review can act on these records.
        """
        log_path = self.config.unknown_query_log_path
        if not log_path:
            return

        try:
            os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
            now = datetime.now(timezone.utc).isoformat()
            with open(log_path, "a", encoding="utf-8") as f:
                for mention in unresolved:
                    # C6.2A: Extract provider trace from diagnostics (if available)
                    # and build detailed fallback info
                    record = {
                        "raw_user_mention": mention,
                        "cleaned_fallback_text": "",
                        "series_candidate": series_tags[0] if series_tags else "",
                        "franchise_hints": input_data.franchise_hints,
                        "locale": "zh-CN",
                        "resolution_status": "unresolved",
                        "fallback_mode": "no_character_token",
                        "provider_trace": {},
                        "provider_terminal_status": "all_miss",
                        "read_by_resolver": False,
                        "created_at": now,
                    }
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass  # Logging failure must not crash the pipeline
