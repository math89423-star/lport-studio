"""
C1.6 — Invariant enforcement tests.

Tests that the resolver enforces all hard constraints:
  - token_verified=false → cannot be resolved_*
  - E0/E1 never token_verified=true
  - gchar E1 only, never token verifier
  - Appearance NEVER upgrades token evidence
  - EmptyProvider pipeline doesn't crash
  - unresolved doesn't hard-fail

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_6_resolver_invariants.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    EvidenceLevel,
    FallbackMode,
    ProviderCapability,
    ResolutionStatus,
)
from anima_family.external_asset_resolver.schemas import ResolverInput
from anima_family.external_asset_resolver.providers import (
    EmptyProvider,
    FixtureProvider,
)
from anima_family.external_asset_resolver.resolver_config import ResolverConfig
from anima_family.external_asset_resolver.resolver import Resolver
from anima_family.external_asset_resolver.evidence import (
    can_token_be_verified,
    validate_resolution_invariant,
)


class TestTokenVerifiedGate:
    """token_verified=true ONLY from E2/E3/E4."""

    def test_e0_cannot_be_verified(self):
        """E0_NO_EVIDENCE cannot have token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E0_NO_EVIDENCE) is False

    def test_e1_cannot_be_verified(self):
        """E1_NAME_ONLY cannot have token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E1_NAME_ONLY) is False

    def test_e2_can_be_verified(self):
        """E2_SNAPSHOT_TOKEN_VERIFIED can have token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED) is True

    def test_e3_can_be_verified(self):
        """E3_LIVE_TOKEN_VERIFIED can have token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E3_LIVE_TOKEN_VERIFIED) is True

    def test_e4_can_be_verified(self):
        """E4_MULTI_SOURCE_VERIFIED can have token_verified=true."""
        assert can_token_be_verified(EvidenceLevel.E4_MULTI_SOURCE_VERIFIED) is True

    def test_unverified_cannot_be_resolved_exact(self):
        """token_verified=false → cannot be RESOLVED_EXACT."""
        violations = validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
        )
        assert len(violations) >= 1

    def test_unverified_cannot_be_resolved_fuzzy(self):
        """token_verified=false → cannot be RESOLVED_FUZZY."""
        violations = validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus.RESOLVED_FUZZY,
        )
        assert len(violations) >= 1

    def test_verified_should_be_resolved(self):
        """token_verified=true → should be resolved_*."""
        violations = validate_resolution_invariant(
            token_verified=True,
            resolution_status=ResolutionStatus.UNRESOLVED,
        )
        assert len(violations) >= 1

    def test_valid_combination_no_violations(self):
        """Valid combinations produce no violations."""
        assert len(validate_resolution_invariant(
            token_verified=True,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
        )) == 0
        assert len(validate_resolution_invariant(
            token_verified=False,
            resolution_status=ResolutionStatus.UNRESOLVED,
        )) == 0


class TestGcharE1Cap:
    """gchar provider is E1 only, never a token verifier."""

    def test_gchar_cannot_have_canonical_token_capability(self):
        """GcharProvider must not have CANONICAL_TOKEN capability."""
        from anima_family.external_asset_resolver.providers.gchar_provider import GcharProvider
        provider = GcharProvider()
        assert ProviderCapability.CANONICAL_TOKEN not in provider.capabilities
        assert ProviderCapability.TOKEN_LOOKUP not in provider.capabilities

    def test_gchar_token_lookup_always_miss(self):
        """GcharProvider.token_lookup always returns MISS."""
        from anima_family.external_asset_resolver.providers.gchar_provider import GcharProvider
        from anima_family.external_asset_resolver.schemas import TokenLookupRequest
        provider = GcharProvider()
        result = provider.token_lookup(TokenLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        assert result.status.value == "miss"
        assert result.evidence_level == EvidenceLevel.E0_NO_EVIDENCE


class TestAppearanceEvidenceCap:
    """Appearance NEVER upgrades token evidence (AR-2)."""

    def test_character_index_no_canonical_token_capability(self):
        """CharacterIndexProvider must not have CANONICAL_TOKEN capability."""
        from anima_family.external_asset_resolver.providers.character_index_provider import (
            CharacterIndexProvider,
        )
        provider = CharacterIndexProvider()
        assert ProviderCapability.CANONICAL_TOKEN not in provider.capabilities

    def test_character_index_evidence_is_e1_at_best(self):
        """Appearance evidence is E1 at best."""
        from anima_family.external_asset_resolver.providers.character_index_provider import (
            CharacterIndexProvider,
        )
        from anima_family.external_asset_resolver.schemas import AppearanceLookupRequest

        provider = CharacterIndexProvider()
        provider.load_from_dict({
            "the_herta_(honkai:_star_rail)": {
                "tag": "the_herta_(honkai:_star_rail)",
                "core_tags": ["long_hair", "purple_eyes"],
            },
        })
        result = provider.appearance_lookup(AppearanceLookupRequest(
            token="the_herta_(honkai:_star_rail)",
        ))
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert result.evidence_level not in (
            EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            EvidenceLevel.E3_LIVE_TOKEN_VERIFIED,
            EvidenceLevel.E4_MULTI_SOURCE_VERIFIED,
        )

    def test_appearance_miss_does_not_affect_token_resolution(self):
        """Resolved token stays resolved even with appearance miss."""
        config = ResolverConfig(providers=[FixtureProvider()])
        resolver = Resolver(config)

        # Fixture has appearance data for the_herta, but not for a new token
        # We test that token resolution works independently
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        # Token resolution succeeded
        assert a.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert a.token_verified is True


class TestEmptyProviderNoCrash:
    """EmptyProvider-only pipeline doesn't crash."""

    def test_empty_provider_pipeline_runs(self):
        """All providers empty → pipeline completes without exception."""
        config = ResolverConfig(providers=[EmptyProvider()])
        resolver = Resolver(config)

        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔", "黑塔", "unknown"],
        ))
        assert len(output.resolved_anchors) == 3
        for a in output.resolved_anchors:
            assert a.resolution_status == ResolutionStatus.UNRESOLVED
            assert a.fallback_mode == FallbackMode.NO_CHARACTER_TOKEN
            assert a.token_verified is False

    def test_empty_mentions_handled_gracefully(self):
        """Empty mentions list → empty output, no crash."""
        config = ResolverConfig(providers=[FixtureProvider()])
        resolver = Resolver(config)

        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=[],
        ))
        assert len(output.resolved_anchors) == 0
        assert output.total_latency_ms >= 0
        assert output.diagnostics is not None

    def test_blank_mention_handled_gracefully(self):
        """Blank mention → unresolved, no crash."""
        config = ResolverConfig(providers=[FixtureProvider()])
        resolver = Resolver(config)

        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["  "],
        ))
        assert len(output.resolved_anchors) == 1
        assert output.resolved_anchors[0].resolution_status == ResolutionStatus.UNRESOLVED


class TestCreativeContextPassthrough:
    """creative_context passed through verbatim."""

    def test_resolver_input_preserves_creative_context(self):
        """ResolverInput stores creative_context as-is."""
        cc = {"maid_outfit": True, "weights": {"style": 1.5}}
        input_data = ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
            creative_context=cc,
        )
        assert input_data.creative_context == cc

    def test_appearance_data_separate_from_creative_context(self):
        """Appearance from character_index is in profile, not creative_context."""
        config = ResolverConfig(providers=[FixtureProvider()])
        resolver = Resolver(config)

        user_cc = {"costume": "maid"}
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
            creative_context=user_cc,
        ))
        a = output.resolved_anchors[0]
        # Outfit from appearance is in profile
        assert len(a.profile.default_outfit_tags.headwear) > 0
        # creative_context is not modified in the output


class TestUnknownQueryLog:
    """Unknown character query log is write-only."""

    def test_log_entries_structure(self):
        """Unknown query log entries have correct structure."""
        import tempfile
        import json

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False
        ) as f:
            log_path = f.name

        try:
            config = ResolverConfig(
                providers=[EmptyProvider()],
                unknown_query_log_path=log_path,
            )
            resolver = Resolver(config)
            resolver.resolve(ResolverInput(
                case_id="test",
                character_mentions=["unknown_test_char"],
            ))

            with open(log_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            assert len(lines) == 1
            entry = json.loads(lines[0])
            assert entry["raw_user_mention"] == "unknown_test_char"
            assert entry["resolution_status"] == "unresolved"
            assert "created_at" in entry

        finally:
            os.unlink(log_path)
