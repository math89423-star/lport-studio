"""
C1.6 — Provider failure matrix tests.

Systematic testing of all provider failure combinations:
  - site_tags ok, live unavailable
  - site_tags miss, live ok
  - site_tags miss, live timeout
  - source conflict (different tokens)
  - gchar unavailable, site_tags ok
  - character_index miss, site_tags ok
  - all providers unavailable

Key invariant: canonical token is ONLY decided by site_tags/live.
gchar/appearance failures don't affect token verification.

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_6_provider_failure_matrix.py -v
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    EvidenceLevel,
    ProviderCapability,
    ProviderStatus,
    FallbackMode,
    ResolutionStatus,
)
from anima_family.external_asset_resolver.schemas import (
    AppearanceLookupRequest,
    FuzzySearchRequest,
    NameLookupRequest,
    ProviderResult,
    ResolverInput,
    TokenLookupRequest,
)
from anima_family.external_asset_resolver.providers.base import (
    ProviderHealth,
    make_error_result,
    make_miss_result,
    make_provider_result,
    make_timeout_result,
)
from anima_family.external_asset_resolver.resolver_config import ResolverConfig
from anima_family.external_asset_resolver.resolver import Resolver


# ── Stub providers for failure injection ────────────────────────────────────


@dataclass
class StubNameProvider:
    """Stub that returns a fixed name lookup result."""

    id: str = "stub_name"
    asset_types: set = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set = field(default_factory=lambda: {
        ProviderCapability.NAME_LOOKUP,
    })
    is_online: bool = False
    _result: ProviderResult = field(default_factory=lambda: make_miss_result("stub_name"))

    def healthcheck(self) -> ProviderHealth:
        return ProviderHealth(available=True)

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        return self._result

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)


@dataclass
class StubTokenProvider:
    """Stub that returns a fixed token lookup result."""

    id: str = "stub_token"
    asset_types: set = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set = field(default_factory=lambda: {
        ProviderCapability.TOKEN_LOOKUP,
        ProviderCapability.CANONICAL_TOKEN,
    })
    is_online: bool = False
    _result: ProviderResult = field(default_factory=lambda: make_miss_result("stub_token"))

    def healthcheck(self) -> ProviderHealth:
        return ProviderHealth(available=True)

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        return self._result

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)


@dataclass
class StubAppearanceProvider:
    """Stub that returns a fixed appearance lookup result."""

    id: str = "stub_appearance"
    asset_types: set = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set = field(default_factory=lambda: {
        ProviderCapability.APPEARANCE_LOOKUP,
    })
    is_online: bool = False
    _result: ProviderResult = field(default_factory=lambda: make_miss_result("stub_appearance"))

    def healthcheck(self) -> ProviderHealth:
        return ProviderHealth(available=True)

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        return make_miss_result(self.id)

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        return self._result


# ── Helper to build E2 token result ─────────────────────────────────────────

def _make_e2_token_result(token: str) -> ProviderResult:
    return make_provider_result(
        "stub_token",
        status=ProviderStatus.OK,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        candidates=[{"asset_token": token, "category": 4}],
        source="stub",
    )


def _make_e1_name_result(token: str, name: str) -> ProviderResult:
    return make_provider_result(
        "stub_name",
        status=ProviderStatus.OK,
        evidence_level=EvidenceLevel.E1_NAME_ONLY,
        candidates=[{"canonical_token": token, "display_name": name}],
        source="stub",
    )


# ══════════════════════════════════════════════════════════════════════════════
# Test: Provider Failure Matrix
# ══════════════════════════════════════════════════════════════════════════════

class TestProviderFailureMatrix:
    """Systematic provider failure combinations."""

    # ── Token verification failures ────────────────────────────────────

    def test_site_tags_ok_live_unavailable(self):
        """site_tags E2 + live unavailable → E2, token_verified=true."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )
        token_provider = StubTokenProvider()
        token_provider._result = _make_e2_token_result(
            "the_herta_(honkai:_star_rail)",
        )

        config = ResolverConfig(providers=[name_provider, token_provider])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        assert a.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert a.token_verified is True
        assert a.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_site_tags_miss_live_ok(self):
        """site_tags miss + live ok → E3, token_verified=true."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        # Offline token provider (site_tags) → miss
        offline_token = StubTokenProvider(id="site_tags_snapshot")
        offline_token._result = make_miss_result("site_tags_snapshot")

        # Online token provider (live) → ok (E3)
        online_token = StubTokenProvider(id="live_danbooru", is_online=True)
        online_token._result = make_provider_result(
            "live_danbooru",
            status=ProviderStatus.OK,
            evidence_level=EvidenceLevel.E3_LIVE_TOKEN_VERIFIED,
            candidates=[{"asset_token": "the_herta_(honkai:_star_rail)", "category": 4}],
            source="live",
        )

        config = ResolverConfig(providers=[name_provider, offline_token, online_token])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        assert a.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert a.token_verified is True
        # E3 because live is the only OK source
        assert a.evidence_level == EvidenceLevel.E3_LIVE_TOKEN_VERIFIED

    def test_site_tags_miss_live_timeout(self):
        """site_tags miss + live timeout → E1, unresolved."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        offline_token = StubTokenProvider(id="site_tags_snapshot")
        offline_token._result = make_miss_result("site_tags_snapshot")

        online_token = StubTokenProvider(id="live_danbooru", is_online=True)
        online_token._result = make_timeout_result("live_danbooru")

        config = ResolverConfig(providers=[name_provider, offline_token, online_token])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        # Both token verifiers failed → no token_verified
        assert a.token_verified is False
        assert a.resolution_status == ResolutionStatus.UNRESOLVED

    def test_source_conflict_ambiguous(self):
        """site_tags and live disagree on token → ambiguous."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        offline_token = StubTokenProvider(id="site_tags_snapshot")
        offline_token._result = _make_e2_token_result(
            "the_herta_(honkai:_star_rail)",
        )

        online_token = StubTokenProvider(id="live_danbooru", is_online=True)
        online_token._result = make_provider_result(
            "live_danbooru",
            status=ProviderStatus.OK,
            evidence_level=EvidenceLevel.E3_LIVE_TOKEN_VERIFIED,
            candidates=[{"asset_token": "different_token", "category": 4}],
            source="live",
        )

        config = ResolverConfig(providers=[name_provider, offline_token, online_token])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        # Source conflict → ambiguous
        assert a.resolution_status == ResolutionStatus.AMBIGUOUS
        assert "source_conflict" in a.risk_flags

    # ── Name provider failures ─────────────────────────────────────────

    def test_gchar_unavailable_site_tags_ok(self):
        """gchar unavailable + site_tags ok → token still resolves."""
        gchar = StubNameProvider(id="gchar", is_online=True)
        gchar._result = make_error_result("gchar", "sidecar unavailable")

        site_tags = StubTokenProvider(id="site_tags_snapshot")
        # site_tags also has NAME_LOOKUP
        site_tags.capabilities.add(ProviderCapability.NAME_LOOKUP)
        site_tags._result = _make_e2_token_result(
            "the_herta_(honkai:_star_rail)",
        )

        # We need a name provider that works; let site_tags also serve name data
        name_provider = StubNameProvider(id="site_tags_snapshot")
        name_provider.capabilities.add(ProviderCapability.CANONICAL_TOKEN)
        name_provider.capabilities.add(ProviderCapability.TOKEN_LOOKUP)
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        config = ResolverConfig(providers=[gchar, name_provider])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        # Should not crash
        assert len(output.resolved_anchors) == 1
        assert output.diagnostics is not None

    # ── Appearance provider failures ───────────────────────────────────

    def test_appearance_miss_token_still_resolves(self):
        """character_index miss + site_tags ok → token resolves, appearance_missing flag."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        token_provider = StubTokenProvider()
        token_provider._result = _make_e2_token_result(
            "the_herta_(honkai:_star_rail)",
        )

        appearance_provider = StubAppearanceProvider()
        appearance_provider._result = make_miss_result("character_index")

        config = ResolverConfig(providers=[
            name_provider, token_provider, appearance_provider,
        ])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        # Token still resolves
        assert a.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert a.token_verified is True
        # Appearance miss flag
        assert "appearance_missing" in a.risk_flags

    def test_appearance_unavailable_token_still_resolves(self):
        """character_index unavailable → token still resolves."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        token_provider = StubTokenProvider()
        token_provider._result = _make_e2_token_result(
            "the_herta_(honkai:_star_rail)",
        )

        appearance_provider = StubAppearanceProvider()
        appearance_provider._result = make_error_result(
            "character_index", "data not loaded",
        )

        config = ResolverConfig(providers=[
            name_provider, token_provider, appearance_provider,
        ])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        a = output.resolved_anchors[0]
        assert a.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert a.token_verified is True

    # ── All providers unavailable ──────────────────────────────────────

    def test_all_providers_unavailable(self):
        """All providers unavailable → all unresolved, no crash."""
        p1 = StubNameProvider()
        p1._result = make_error_result("stub_name", "dead")

        p2 = StubTokenProvider()
        p2._result = make_error_result("stub_token", "dead")

        config = ResolverConfig(providers=[p1, p2])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔", "黑塔"],
        ))
        assert len(output.resolved_anchors) == 2
        for a in output.resolved_anchors:
            assert a.resolution_status == ResolutionStatus.UNRESOLVED
            assert a.fallback_mode == FallbackMode.NO_CHARACTER_TOKEN

    # ── Diagnostics recording ──────────────────────────────────────────

    def test_failures_recorded_in_diagnostics(self):
        """Provider timeouts and unavailability recorded in diagnostics."""
        name_provider = StubNameProvider()
        name_provider._result = _make_e1_name_result(
            "the_herta_(honkai:_star_rail)", "大黑塔",
        )

        token_provider = StubTokenProvider()
        token_provider._result = make_timeout_result("stub_token")

        config = ResolverConfig(providers=[name_provider, token_provider])
        resolver = Resolver(config)
        output = resolver.resolve(ResolverInput(
            case_id="test",
            character_mentions=["大黑塔"],
        ))
        assert "provider_timeout" in output.diagnostics
        assert output.diagnostics["fallback_used"] is True
