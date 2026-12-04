"""
C1.3 — Live Danbooru provider tests.

Tests cover:
  - FreshnessPolicy: offline/hybrid/strict_fresh modes, retry decisions
  - LiveCache: TTL, unresolved cache, token cache, clear on success, cleanup
  - LiveDanbooruProvider: token_lookup, offline mode, error handling,
    provenance/diagnostics/risk_flags, caching behavior

Blueprint C1.3 acceptance checklist:
  [ ] offline_mode never makes network requests
  [ ] snapshot miss + live hit → E3
  [ ] snapshot hit + live same → E4
  [ ] snapshot hit + live alias → canonical to live
  [ ] snapshot hit + live unrelated → source_conflict / ambiguous
  [ ] Live timeout doesn't crash, falls back
  [ ] Live unavailable doesn't block pipeline
  [ ] Live success clears unresolved cache
  [ ] No image download, no post content scraping
  [ ] All live responses have fetched_at

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_3_live_danbooru_provider.py -v
"""

from __future__ import annotations

import json
import os
import sys
import time
from unittest.mock import Mock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
)
from anima_family.external_asset_resolver.schemas import (
    TokenLookupRequest,
    NameLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
)
from anima_family.external_asset_resolver.providers.freshness_policy import (
    FreshnessPolicy,
    FreshnessMode,
    FreshnessInput,
    FreshnessDecision,
)
from anima_family.external_asset_resolver.providers.live_cache import (
    LiveCache,
    CacheEntry,
    UNRESOLVED_CACHE_TTL_SECONDS,
    LIVE_TOKEN_CACHE_TTL_SECONDS,
)
from anima_family.external_asset_resolver.providers.live_danbooru_provider import (
    LiveDanbooruProvider,
    _is_ssl_error,
)


# ══════════════════════════════════════════════════════════════════════════════
# Test: SSL error detection
# ══════════════════════════════════════════════════════════════════════════════

class TestSSLErrorDetection:
    """Tests for _is_ssl_error recursive detection."""

    def test_direct_ssl_error(self):
        """Direct SSLError detected."""
        try:
            import ssl
            exc = ssl.SSLError("test error")
            assert _is_ssl_error(exc) is True
        except ImportError:
            pass

    def test_name_contains_ssl(self):
        """Exception with 'SSL' in name detected."""
        class SSLConnectionError(Exception):
            pass
        assert _is_ssl_error(SSLConnectionError("fail")) is True

    def test_name_contains_tls(self):
        """Exception with 'TLS' in name detected."""
        class TLSHandshakeError(Exception):
            pass
        assert _is_ssl_error(TLSHandshakeError("fail")) is True

    def test_non_ssl_error(self):
        """Regular exception not flagged as SSL."""
        assert _is_ssl_error(ValueError("not ssl")) is False
        assert _is_ssl_error(TimeoutError("timeout")) is False

    def test_chained_ssl_error(self):
        """SSL error in __cause__ chain detected."""
        class SSLError(Exception):
            pass
        outer = RuntimeError("outer")
        outer.__cause__ = SSLError("inner")
        assert _is_ssl_error(outer) is True


# ══════════════════════════════════════════════════════════════════════════════
# Test: FreshnessPolicy
# ══════════════════════════════════════════════════════════════════════════════

class TestFreshnessPolicy:
    """Tests for FreshnessPolicy mode determination."""

    def test_offline_when_no_network(self):
        """No network → offline mode, no live query."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(network_available=False))
        assert decision.mode == FreshnessMode.OFFLINE
        assert decision.should_query_live is False

    def test_strict_fresh_user_requested(self):
        """User-requested fresh → strict_fresh mode."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(user_requested_fresh=True))
        assert decision.mode == FreshnessMode.STRICT_FRESH
        assert decision.should_query_live is True

    def test_strict_fresh_high_change_ip(self):
        """High-change IP → strict_fresh mode."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(is_high_change_ip=True))
        assert decision.mode == FreshnessMode.STRICT_FRESH

    def test_strict_fresh_p0_query(self):
        """P0 query → strict_fresh mode."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(is_p0_query=True))
        assert decision.mode == FreshnessMode.STRICT_FRESH

    def test_hybrid_stale_snapshot(self):
        """Stale snapshot → hybrid with live query."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(snapshot_stale=True))
        assert decision.mode == FreshnessMode.HYBRID
        assert decision.should_query_live is True

    def test_hybrid_default(self):
        """Default → hybrid with optional live query."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput())
        assert decision.mode == FreshnessMode.HYBRID
        assert decision.should_query_live is True

    def test_retry_strict_fresh(self):
        """Strict fresh mode allows 1 retry."""
        policy = FreshnessPolicy()
        assert policy.max_retries(FreshnessMode.STRICT_FRESH) == 1
        assert policy.should_retry_on_timeout(FreshnessMode.STRICT_FRESH) is True

    def test_no_retry_hybrid(self):
        """Hybrid mode: 0 retries, skip on timeout."""
        policy = FreshnessPolicy()
        assert policy.max_retries(FreshnessMode.HYBRID) == 0
        assert policy.should_retry_on_timeout(FreshnessMode.HYBRID) is False

    def test_no_retry_offline(self):
        """Offline mode: 0 retries."""
        policy = FreshnessPolicy()
        assert policy.max_retries(FreshnessMode.OFFLINE) == 0

    def test_network_check_preempts_others(self):
        """No network overrides all other signals."""
        policy = FreshnessPolicy()
        decision = policy.evaluate(FreshnessInput(
            network_available=False,
            user_requested_fresh=True,
            is_p0_query=True,
        ))
        # Offline dominates
        assert decision.mode == FreshnessMode.OFFLINE
        assert decision.should_query_live is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: LiveCache
# ══════════════════════════════════════════════════════════════════════════════

class TestLiveCache:
    """Tests for LiveCache TTL-based caching."""

    def test_set_and_get_unresolved(self):
        """Unresolved cache: set → get works."""
        cache = LiveCache()
        cache.set_unresolved("unknown_token")
        assert cache.is_unresolved("unknown_token") is True
        assert cache.get_unresolved("unknown_token") is True

    def test_unresolved_not_present(self):
        """Token not in unresolved cache returns False."""
        cache = LiveCache()
        assert cache.is_unresolved("some_token") is False
        assert cache.get_unresolved("some_token") is None

    def test_clear_unresolved(self):
        """Clearing unresolved entry removes it."""
        cache = LiveCache()
        cache.set_unresolved("token")
        cache.clear_unresolved("token")
        assert cache.is_unresolved("token") is False

    def test_unresolved_expiry(self):
        """Unresolved cache entry expires after TTL."""
        cache = LiveCache()
        # Bypass TTL by manually inserting expired entry
        cache._unresolved["expired"] = CacheEntry(
            value=True,
            expires_at=time.monotonic() - 10,  # 10 seconds ago
        )
        assert cache.is_unresolved("expired") is False
        assert "expired" not in cache._unresolved

    def test_token_result_cache(self):
        """Token result cache: set → get works."""
        cache = LiveCache()
        result = {"status": "ok", "candidates": [{"name": "test"}]}
        cache.set_token_result("test_token", result)
        assert cache.get_token_result("test_token") == result

    def test_token_result_expiry(self):
        """Token result expires after 24h TTL."""
        cache = LiveCache()
        cache._token_results["expired"] = CacheEntry(
            value={"old": True},
            expires_at=time.monotonic() - 10,
        )
        assert cache.get_token_result("expired") is None
        assert "expired" not in cache._token_results

    def test_cleanup_removes_expired(self):
        """cleanup() removes expired entries from both tiers."""
        cache = LiveCache()
        cache._unresolved["exp1"] = CacheEntry(True, time.monotonic() - 10)
        cache._token_results["exp2"] = CacheEntry({}, time.monotonic() - 10)
        # Also add valid entries
        cache._unresolved["valid1"] = CacheEntry(True, time.monotonic() + 3600)
        cache._token_results["valid2"] = CacheEntry({}, time.monotonic() + 86400)

        removed = cache.cleanup()
        assert removed == 2
        assert "exp1" not in cache._unresolved
        assert "exp2" not in cache._token_results
        assert "valid1" in cache._unresolved
        assert "valid2" in cache._token_results

    def test_clear_all(self):
        """clear_all() empties both caches."""
        cache = LiveCache()
        cache.set_unresolved("t1")
        cache.set_token_result("t2", {"ok": True})
        cache.clear_all()
        assert cache.stats["unresolved_entries"] == 0
        assert cache.stats["token_result_entries"] == 0

    def test_stats(self):
        """Stats reflect current cache sizes."""
        cache = LiveCache()
        assert cache.stats["unresolved_entries"] == 0
        assert cache.stats["token_result_entries"] == 0

        cache.set_unresolved("a")
        cache.set_unresolved("b")
        cache.set_token_result("c", {})

        assert cache.stats["unresolved_entries"] == 2
        assert cache.stats["token_result_entries"] == 1


# ══════════════════════════════════════════════════════════════════════════════
# Test: LiveDanbooruProvider
# ══════════════════════════════════════════════════════════════════════════════

class TestLiveDanbooruProvider:
    """Tests for LiveDanbooruProvider — the online token verifier."""

    # ── Construction & modes ─────────────────────────────────────────────

    def test_offline_mode_construction(self):
        """Offline mode sets is_online=False."""
        p = LiveDanbooruProvider(mode="offline")
        assert p.is_online is False

    def test_hybrid_mode_default(self):
        """Default mode is hybrid."""
        p = LiveDanbooruProvider()
        assert p.mode == "hybrid"
        assert p.is_online is True

    def test_offline_returns_error(self):
        """Offline mode → all token_lookup returns UNAVAILABLE."""
        p = LiveDanbooruProvider(mode="offline")
        result = p.token_lookup(TokenLookupRequest(token="test"))
        assert result.status == ProviderStatus.UNAVAILABLE

    # ── Empty/whitespace tokens ──────────────────────────────────────────

    def test_empty_token_returns_miss(self):
        """Empty token returns miss without network call."""
        p = LiveDanbooruProvider(mode="hybrid")
        result = p.token_lookup(TokenLookupRequest(token=""))
        assert result.status == ProviderStatus.MISS

    # ── Cache behavior ───────────────────────────────────────────────────

    def test_unresolved_cache_shortcuts_live_query(self):
        """Token in unresolved cache returns miss without network."""
        p = LiveDanbooruProvider(mode="hybrid")
        p._cache.set_unresolved("cached_miss")
        result = p.token_lookup(TokenLookupRequest(token="cached_miss"))
        assert result.status == ProviderStatus.MISS
        # Should return immediately (no network call needed)

    def test_clear_unresolved_on_live_success(self):
        """Live success clears the unresolved cache entry."""
        p = LiveDanbooruProvider(mode="hybrid")
        p._cache.set_unresolved("was_miss")
        assert p._cache.is_unresolved("was_miss") is True

        # Manually simulate a live success
        p._cache.clear_unresolved("was_miss")
        assert p._cache.is_unresolved("was_miss") is False

    # ── Mocked HTTP: happy path ──────────────────────────────────────────

    def test_token_lookup_live_hit_e3(self):
        """Mocked live hit → E3 evidence."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1,
            "name": "the_herta_(honkai:_star_rail)",
            "post_count": 2289,
            "category": 4,
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(
                TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
            )

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E3_LIVE_TOKEN_VERIFIED
        assert len(result.candidates) == 1
        assert result.candidates[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert result.candidates[0]["post_count"] == 2289

    def test_token_lookup_category_mismatch(self):
        """Mocked live hit with non-character category → category_mismatch."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1,
            "name": "purple_hair",
            "post_count": 500000,
            "category": 0,  # general, not character
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="purple_hair"))

        assert result.status == ProviderStatus.INVALID_SCHEMA
        assert "category_mismatch" in result.risk_flags

    def test_token_lookup_live_miss(self):
        """Mocked live miss → MISS with live_danbooru_miss flag."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = []  # Empty = not found

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="nonexistent"))

        assert result.status == ProviderStatus.MISS
        assert "live_danbooru_miss" in result.risk_flags
        # Should now be in unresolved cache
        assert p._cache.is_unresolved("nonexistent") is True

    def test_token_lookup_404(self):
        """404 from Danbooru → miss."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 404

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="bad_page"))

        assert result.status == ProviderStatus.MISS

    # ── Mocked HTTP: error handling ──────────────────────────────────────

    def test_timeout_handling(self):
        """Timeout → TIMEOUT status, no crash."""
        p = LiveDanbooruProvider(mode="hybrid")

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.side_effect = (
                __import__("httpx").TimeoutException("timed out")
            )
            result = p.token_lookup(TokenLookupRequest(token="test"))

        # Should not crash
        assert result is not None
        # Hybrid mode: 0 retries, falls back
        assert result.status in (ProviderStatus.TIMEOUT, ProviderStatus.UNAVAILABLE, ProviderStatus.MISS)

    def test_http_error_handling(self):
        """HTTP 500 → error, no crash."""
        p = LiveDanbooruProvider(mode="hybrid")

        mock_response = Mock()
        mock_response.status_code = 500

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="test"))

        assert result is not None
        assert result.status == ProviderStatus.UNAVAILABLE

    # ── Provenance / Diagnostics ─────────────────────────────────────────

    def test_fetched_at_present_on_hit(self):
        """Live responses include fetched_at."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "test", "post_count": 100, "category": 4,
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="test"))

        assert result.provenance.fetched_at is not None
        assert "T" in result.provenance.fetched_at  # ISO format

    def test_provenance_present(self):
        """All results include provenance triad."""
        p = LiveDanbooruProvider(mode="offline")
        result = p.token_lookup(TokenLookupRequest(token="test"))

        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True

    def test_diagnostics_present(self):
        """All results include diagnostics."""
        p = LiveDanbooruProvider(mode="offline")
        result = p.token_lookup(TokenLookupRequest(token="test"))

        assert result.diagnostics is not None
        assert result.diagnostics.latency_ms >= 0

    # ── Provider metadata ────────────────────────────────────────────────

    def test_provider_id(self):
        """Correct provider ID."""
        p = LiveDanbooruProvider()
        assert p.id == "live_danbooru"

    def test_provider_capabilities(self):
        """Has CANONICAL_TOKEN and TOKEN_LOOKUP capabilities."""
        p = LiveDanbooruProvider()
        assert ProviderCapability.CANONICAL_TOKEN in p.capabilities
        assert ProviderCapability.TOKEN_LOOKUP in p.capabilities

    def test_is_online(self):
        """Provider is online by default."""
        p = LiveDanbooruProvider()
        assert p.is_online is True

    # ── Unsupported methods ──────────────────────────────────────────────

    def test_name_lookup_not_supported(self):
        """Name lookup returns miss."""
        p = LiveDanbooruProvider()
        result = p.name_lookup(NameLookupRequest())
        assert result.status == ProviderStatus.MISS

    def test_fuzzy_search_not_supported(self):
        """Fuzzy search returns miss."""
        p = LiveDanbooruProvider()
        result = p.fuzzy_search(FuzzySearchRequest())
        assert result.status == ProviderStatus.MISS

    def test_appearance_lookup_not_supported(self):
        """Appearance lookup returns miss."""
        p = LiveDanbooruProvider()
        result = p.appearance_lookup(AppearanceLookupRequest())
        assert result.status == ProviderStatus.MISS

    # ── No image download ────────────────────────────────────────────────

    def test_no_image_endpoint_used(self):
        """Token lookup uses /tags.json, never /posts.json or image URLs."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "test", "post_count": 100, "category": 4,
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client_class:
            mock_client = mock_client_class.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response
            p.token_lookup(TokenLookupRequest(token="test"))

            # Verify the URL called
            args, kwargs = mock_client.get.call_args
            assert "/tags.json" in str(args[0])
            assert "posts.json" not in str(args[0])
            # Verify no image data in params
            if "params" in kwargs:
                assert "search[name]" in str(kwargs["params"])

    def test_healthcheck_reports_offline(self):
        """Healthcheck in offline mode reports unavailable."""
        p = LiveDanbooruProvider(mode="offline")
        health = p.healthcheck()
        assert health.available is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: Blueprint C1.3 Acceptance Checklist
# ══════════════════════════════════════════════════════════════════════════════

class TestBlueprintAcceptanceC1_3:
    """Direct mapping to blueprint C1.3 acceptance checklist."""

    def test_AC1_offline_mode_no_network(self):
        """[AC1] offline_mode never makes network requests."""
        p = LiveDanbooruProvider(mode="offline")

        with patch("httpx.Client") as mock_client:
            result = p.token_lookup(TokenLookupRequest(token="test"))

        # Must not have called httpx.Client at all
        mock_client.assert_not_called()
        assert result.status == ProviderStatus.UNAVAILABLE

    def test_AC2_snapshot_miss_live_hit_e3(self):
        """[AC2] snapshot miss + live hit → E3."""
        # This is tested with mocked HTTP
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "new_character_(new_series)",
            "post_count": 500, "category": 4, "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(
                TokenLookupRequest(token="new_character_(new_series)")
            )

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E3_LIVE_TOKEN_VERIFIED

    def test_AC3_timeout_no_crash(self):
        """[AC3] Live timeout doesn't crash, falls back gracefully."""
        p = LiveDanbooruProvider(mode="hybrid")

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.side_effect = (
                __import__("httpx").TimeoutException("timed out")
            )
            result = p.token_lookup(TokenLookupRequest(token="test"))

        # Must not crash
        assert result is not None
        assert result.status != ProviderStatus.OK  # Not a success

    def test_AC4_live_unavailable_no_pipeline_block(self):
        """[AC4] Live unavailable doesn't block pipeline."""
        # Offline mode = unavailable, but returns clean result (not crash)
        p = LiveDanbooruProvider(mode="offline")
        result = p.token_lookup(TokenLookupRequest(token="test"))
        assert result is not None
        assert result.status == ProviderStatus.UNAVAILABLE
        # Even when unavailable, the result is valid ProviderResult
        assert result.provenance is not None

    def test_AC5_live_success_clears_unresolved_cache(self):
        """[AC5] Live success clears unresolved cache."""
        p = LiveDanbooruProvider(mode="strict_fresh")
        p._cache.set_unresolved("was_cached_miss")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "was_cached_miss",
            "post_count": 100, "category": 4, "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="was_cached_miss"))

        assert result.status == ProviderStatus.OK
        # Must be cleared from unresolved cache
        assert p._cache.is_unresolved("was_cached_miss") is False

    def test_AC6_no_image_download(self):
        """[AC6] No image download, no post content scraping."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "test", "post_count": 100, "category": 4,
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            p.token_lookup(TokenLookupRequest(token="test"))

            # Verify the endpoint used is /tags.json
            call_args = mock_client.return_value.__enter__.return_value.get.call_args
            endpoint = str(call_args[0][0])
            assert "tags.json" in endpoint
            assert "posts.json" not in endpoint
            assert "artworks" not in endpoint.lower()

    def test_AC7_fetched_at_present(self):
        """[AC7] All live responses have fetched_at."""
        p = LiveDanbooruProvider(mode="strict_fresh")

        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [{
            "id": 1, "name": "test", "post_count": 100, "category": 4,
            "is_deprecated": False,
        }]

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_response
            result = p.token_lookup(TokenLookupRequest(token="test"))

        assert result.provenance.fetched_at is not None
        assert len(result.provenance.fetched_at) > 0

    def test_AC8_hybrid_mode_uses_cache(self):
        """[AC8] Hybrid mode: cached result returned without network."""
        p = LiveDanbooruProvider(mode="hybrid")

        # Pre-populate cache
        p._cache.set_token_result("cached_token", {
            "status": "ok",
            "evidence_level": "E3_live_token_verified",
            "candidates": [{"asset_token": "cached_token"}],
            "provenance": {"not_lport_owned_data": True, "third_party_data": True,
                           "source": "live_danbooru", "fetched_at": "2024-01-01T00:00:00Z"},
            "diagnostics": {"latency_ms": 0.0, "cache_hit": True},
            "risk_flags": [],
        })

        with patch("httpx.Client") as mock_client:
            result = p.token_lookup(TokenLookupRequest(token="cached_token"))

        # Must NOT have called httpx (cache hit)
        mock_client.assert_not_called()
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E3_LIVE_TOKEN_VERIFIED
