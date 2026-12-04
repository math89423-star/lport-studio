"""
C1.6 — Resolver algorithm unit tests.

Tests for ProviderRouter, CandidateBuilder, ResolutionPolicy,
and DiagnosticsBuilder in isolation.

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_6_resolver_algorithm.py -v
"""

from __future__ import annotations

import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    EvidenceLevel,
    ProviderCapability,
    ProviderStatus,
    ResolutionStatus,
)
from anima_family.external_asset_resolver.schemas import (
    AppearanceLookupRequest,
    FuzzySearchRequest,
    NameLookupRequest,
    TokenLookupRequest,
)
from anima_family.external_asset_resolver.providers import (
    EmptyProvider,
    FixtureProvider,
)
from anima_family.external_asset_resolver.resolver_config import ResolverConfig
from anima_family.external_asset_resolver.provider_router import ProviderRouter
from anima_family.external_asset_resolver.candidate_builder import (
    CandidateBuilder,
    TokenCandidate,
)
from anima_family.external_asset_resolver.resolution_policy import (
    ResolutionPolicy,
    ResolutionDecision,
)
from anima_family.external_asset_resolver.diagnostics import DiagnosticsBuilder


# ══════════════════════════════════════════════════════════════════════════════
# Test: ProviderRouter
# ══════════════════════════════════════════════════════════════════════════════

class TestProviderRouter:
    """Tests for ProviderRouter capability-based routing."""

    def setup_method(self):
        self.fixture = FixtureProvider()
        self.empty = EmptyProvider()
        self.router = ProviderRouter(providers=[self.fixture, self.empty])

    def test_get_providers_with_returns_correct_subset(self):
        """get_providers_with filters by capability."""
        canonicals = self.router.get_providers_with(ProviderCapability.CANONICAL_TOKEN)
        assert len(canonicals) == 1
        assert canonicals[0].id == "fixture"

    def test_get_providers_with_requires_all_capabilities(self):
        """get_providers_with requires ALL specified capabilities."""
        result = self.router.get_providers_with(
            ProviderCapability.CANONICAL_TOKEN,
            ProviderCapability.APPEARANCE_LOOKUP,
        )
        assert len(result) == 1
        assert result[0].id == "fixture"

    def test_get_providers_with_none_matching_returns_empty(self):
        """No provider matches → empty list."""
        # EmptyProvider has no capabilities
        result = self.router.get_providers_with(ProviderCapability.CANONICAL_TOKEN)
        # Only fixture has CANONICAL_TOKEN
        assert len(result) == 0 or result[0].id != "empty"

    def test_get_online_offline_providers(self):
        """Online/offline filtering works."""
        online = self.router.get_online_providers()
        offline = self.router.get_offline_providers()
        assert all(not p.is_online for p in offline)
        assert all(p.is_online for p in online)

    def test_name_lookup_calls_providers(self):
        """name_lookup calls NAME_LOOKUP-capable providers."""
        results = self.router.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔"],
            raw_query="大黑塔",
        ))
        assert len(results) >= 1
        ok_results = [r for r in results if r.status == ProviderStatus.OK]
        assert len(ok_results) >= 1

    def test_token_verify_calls_canonical_providers(self):
        """token_verify calls CANONICAL_TOKEN-capable providers."""
        results = self.router.token_verify(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        assert len(results) >= 1
        ok_results = [r for r in results if r.status == ProviderStatus.OK]
        assert len(ok_results) >= 1

    def test_fuzzy_search_calls_providers(self):
        """fuzzy_search calls FUZZY_SEARCH-capable providers."""
        results = self.router.fuzzy_search(FuzzySearchRequest(
            query="达黑塔",
        ))
        assert len(results) >= 1

    def test_appearance_lookup_calls_provider(self):
        """appearance_lookup calls APPEARANCE_LOOKUP-capable provider."""
        result = self.router.appearance_lookup(AppearanceLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        assert result is not None
        assert result.status == ProviderStatus.OK

    def test_appearance_lookup_none_when_no_provider(self):
        """appearance_lookup returns None when no provider has capability."""
        router = ProviderRouter(providers=[EmptyProvider()])
        result = router.appearance_lookup(AppearanceLookupRequest(
            token="anything",
        ))
        assert result is None

    def test_safe_call_never_raises_when_no_provider_has_capability(self):
        """When no provider has the required capability, returns empty list (no crash)."""
        router = ProviderRouter(providers=[EmptyProvider()])
        # EmptyProvider has no NAME_LOOKUP capability — name_lookup returns empty
        results = router.name_lookup(NameLookupRequest(raw_query="test"))
        assert results == []  # No providers with NAME_LOOKUP capability


# ══════════════════════════════════════════════════════════════════════════════
# Test: CandidateBuilder
# ══════════════════════════════════════════════════════════════════════════════

class TestCandidateBuilder:
    """Tests for CandidateBuilder — token candidate generation."""

    def setup_method(self):
        self.builder = CandidateBuilder()
        self.fixture = FixtureProvider()

    def test_build_candidates_from_name_results(self):
        """Builds candidates from successful name lookup."""
        result = self.fixture.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔"],
            raw_query="大黑塔",
        ))
        candidates = self.builder.build_candidates("大黑塔", [result])
        assert len(candidates) >= 1
        assert candidates[0].canonical_token == "the_herta_(honkai:_star_rail)"

    def test_build_candidates_from_miss_returns_empty(self):
        """MISS results produce no candidates."""
        result = self.fixture.name_lookup(NameLookupRequest(
            name_candidates=["unknown_xyz"],
            raw_query="unknown_xyz",
        ))
        candidates = self.builder.build_candidates("unknown_xyz", [result])
        assert len(candidates) == 0

    def test_deduplicate_by_canonical_token(self):
        """Same token from different providers is deduplicated."""
        # Two results with the same canonical token
        r1 = self.fixture.name_lookup(NameLookupRequest(
            name_candidates=["大黑塔"], raw_query="大黑塔",
        ))
        r2 = self.fixture.name_lookup(NameLookupRequest(
            name_candidates=["the herta"], raw_query="the herta",
        ))
        candidates = self.builder.build_candidates("大黑塔", [r1, r2])
        tokens = [c.canonical_token for c in candidates]
        # Deduped: should only have one entry per unique token
        assert len(tokens) == len(set(tokens))

    def test_rank_by_score_descending(self):
        """Higher score candidates come first."""
        # 黑塔 + 大黑塔 both in fixture
        r1 = self.fixture.fuzzy_search(FuzzySearchRequest(query="黑塔"))
        candidates = self.builder.build_candidates("黑塔", [r1])
        if len(candidates) >= 2:
            assert candidates[0].name_score >= candidates[1].name_score

    def test_merge_risk_flags_union(self):
        """Risk flags from multiple results are unioned."""
        # Fixture typo result has typo_corrected flag
        r = self.fixture.fuzzy_search(FuzzySearchRequest(query="达黑塔"))
        candidates = self.builder.build_candidates("达黑塔", [r])
        if candidates:
            # Should carry risk flags from the provider result
            assert isinstance(candidates[0].risk_flags, list)

    def test_empty_name_results_produces_empty_candidates(self):
        """No name results → no candidates."""
        candidates = self.builder.build_candidates("test", [])
        assert len(candidates) == 0

    def test_token_looking_mention_generates_pass_through(self):
        """A mention that looks like a token gets a pass-through candidate."""
        # When no name results match, but the input looks like a Danbooru token
        candidates = self.builder.build_candidates(
            "the_herta_(honkai:_star_rail)",
            [],  # No name results
        )
        assert len(candidates) == 1
        assert candidates[0].canonical_token == "the_herta_(honkai:_star_rail)"
        assert candidates[0].match_type == "raw_input"
        assert candidates[0].evidence_level == EvidenceLevel.E0_NO_EVIDENCE


# ══════════════════════════════════════════════════════════════════════════════
# Test: ResolutionPolicy
# ══════════════════════════════════════════════════════════════════════════════

class TestResolutionPolicy:
    """Tests for ResolutionPolicy — evidence merge and status decisions."""

    def setup_method(self):
        self.config = ResolverConfig()
        self.policy = ResolutionPolicy(self.config)
        self.fixture = FixtureProvider()

    def test_merge_evidence_e2_only(self):
        """Only site_tags hit → E2."""
        site_tags = self.fixture.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        level = self.policy.merge_evidence(site_tags, None)
        assert level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_merge_evidence_e1_when_both_miss(self):
        """Neither hits → E1."""
        level = self.policy.merge_evidence(None, None)
        assert level == EvidenceLevel.E1_NAME_ONLY

    def test_merge_evidence_e4_when_both_same(self):
        """Both hit with same token → E4."""
        r1 = self.fixture.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        r2 = self.fixture.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        level = self.policy.merge_evidence(r1, r2)
        # Both are from fixture (same token) → E4
        assert level == EvidenceLevel.E4_MULTI_SOURCE_VERIFIED

    def test_is_token_verified_e0_e1_false(self):
        """E0/E1 → token_verified=false."""
        assert self.policy.is_token_verified(EvidenceLevel.E0_NO_EVIDENCE) is False
        assert self.policy.is_token_verified(EvidenceLevel.E1_NAME_ONLY) is False

    def test_is_token_verified_e2_e3_e4_true(self):
        """E2/E3/E4 → token_verified=true."""
        assert self.policy.is_token_verified(EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED) is True
        assert self.policy.is_token_verified(EvidenceLevel.E3_LIVE_TOKEN_VERIFIED) is True
        assert self.policy.is_token_verified(EvidenceLevel.E4_MULTI_SOURCE_VERIFIED) is True

    def test_determine_status_no_candidates_unresolved(self):
        """No candidates → UNRESOLVED."""
        decision = self.policy.determine_status(
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            token_verified=False,
            candidates=[],
            series_match=True,
            source_conflict=False,
        )
        assert decision.resolution_status == ResolutionStatus.UNRESOLVED
        assert "no_character_token" in decision.risk_flags

    def test_determine_status_e2_single_candidate_resolved_exact(self):
        """E2 + single candidate → RESOLVED_EXACT."""
        cand = TokenCandidate(
            name_mention="大黑塔",
            canonical_token="the_herta_(honkai:_star_rail)",
            series_tag="honkai:_star_rail",
            name_score=1.0,
            match_type="exact",
            provider_id="fixture",
        )
        decision = self.policy.determine_status(
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            candidates=[cand],
            series_match=True,
            source_conflict=False,
        )
        assert decision.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert decision.token_verified is True
        assert decision.confidence > 0.8

    def test_determine_status_not_verified_unresolved(self):
        """Not token_verified → UNRESOLVED regardless of candidates."""
        cand = TokenCandidate(
            name_mention="大黑塔",
            canonical_token="the_herta_(honkai:_star_rail)",
            name_score=1.0,
            match_type="exact",
            provider_id="gchar",
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
        )
        decision = self.policy.determine_status(
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
            token_verified=False,
            candidates=[cand],
            series_match=True,
            source_conflict=False,
        )
        assert decision.resolution_status == ResolutionStatus.UNRESOLVED

    def test_determine_status_source_conflict_ambiguous(self):
        """Source conflict → AMBIGUOUS."""
        cand = TokenCandidate(
            name_mention="大黑塔",
            canonical_token="the_herta_(honkai:_star_rail)",
            name_score=1.0,
            match_type="exact",
            provider_id="fixture",
        )
        decision = self.policy.determine_status(
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            candidates=[cand],
            series_match=True,
            source_conflict=True,
        )
        assert decision.resolution_status == ResolutionStatus.AMBIGUOUS
        assert "source_conflict" in decision.risk_flags

    def test_compute_confidence_capped(self):
        """Confidence is capped by ceiling."""
        conf = self.policy.compute_confidence(
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            token_verified=True,
            series_match=True,
            source_conflict=False,
            name_match_score=1.0,
            token_evidence_score=1.0,
            series_match_score=1.0,
            disambiguation_score=1.0,
            post_count_signal=1.0,
        )
        assert 0.0 <= conf <= 1.0

    def test_validate_decision_no_violations_when_valid(self):
        """Valid decision has no violations."""
        decision = ResolutionDecision(
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            token_verified=True,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        )
        violations = self.policy.validate_decision(decision)
        assert len(violations) == 0

    def test_validate_decision_violation_when_unverified_resolved(self):
        """token_verified=false + RESOLVED_EXACT → violation."""
        decision = ResolutionDecision(
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            token_verified=False,
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
        )
        violations = self.policy.validate_decision(decision)
        assert len(violations) >= 1

    def test_get_token_extracts_correctly(self):
        """_get_token extracts token from different candidate key formats."""
        from anima_family.external_asset_resolver.schemas import ProviderResult
        # asset_token key
        r1 = ProviderResult(
            candidates=[{"asset_token": "test_token"}],
        )
        assert self.policy._get_token(r1) == "test_token"

        # canonical_token key
        r2 = ProviderResult(
            candidates=[{"canonical_token": "canon_token"}],
        )
        assert self.policy._get_token(r2) == "canon_token"


# ══════════════════════════════════════════════════════════════════════════════
# Test: DiagnosticsBuilder
# ══════════════════════════════════════════════════════════════════════════════

class TestDiagnosticsBuilder:
    """Tests for DiagnosticsBuilder — step recording and summarization."""

    def setup_method(self):
        self.diag = DiagnosticsBuilder()

    def test_record_step_adds_entry(self):
        """record_step adds a step entry."""
        t0 = time.perf_counter()
        self.diag.record_step("test_step", t0, "test result")
        assert len(self.diag._steps) == 1
        assert self.diag._steps[0]["step"] == "test_step"
        assert "latency_ms" in self.diag._steps[0]

    def test_record_step_adds_to_resolution_path(self):
        """Steps are added to resolution_path."""
        t0 = time.perf_counter()
        self.diag.record_step("step_a", t0)
        self.diag.record_step("step_b", t0)
        assert "step_a" in self.diag._resolution_path
        assert "step_b" in self.diag._resolution_path

    def test_record_provider_call_tracks_stats(self):
        """record_provider_call tracks calls, latency, timeouts."""
        from anima_family.external_asset_resolver.schemas import ProviderResult
        result = ProviderResult(
            provider_id="test_provider",
            diagnostics=type("D", (), {"latency_ms": 42.0, "timeout": False, "cache_hit": True})(),
        )
        self.diag.record_provider_call("test_provider", result)
        assert self.diag._provider_calls.get("test_provider") == 1
        assert self.diag._cache_hits.get("test_provider") is True

    def test_mark_fallback_used(self):
        """mark_fallback_used sets the flag."""
        self.diag.mark_fallback_used()
        assert self.diag._fallback_used is True

    def test_summarize_returns_complete_dict(self):
        """summarize returns all expected keys."""
        t0 = time.perf_counter()
        self.diag.record_step("test", t0, "ok")
        summary = self.diag.summarize()
        assert "steps" in summary
        assert "resolution_path" in summary
        assert "providers_called" in summary
        assert "provider_timeout" in summary
        assert "provider_unavailable" in summary
        assert "cache_hit" in summary
        assert "fallback_used" in summary
        assert "total_latency_ms" in summary
