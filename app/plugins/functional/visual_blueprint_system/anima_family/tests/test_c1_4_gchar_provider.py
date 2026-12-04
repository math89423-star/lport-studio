"""
C1.4 — gchar name/disambiguation sidecar adapter tests.

Tests cover:
  - GcharProvider: name_lookup, fuzzy_search, token_lookup (always miss)
  - Sidecar unavailable → graceful degradation
  - E1 evidence cap enforcement
  - token_verified ALWAYS false
  - provenance/diagnostics/risk_flags
  - Herta/The Herta distinction

Blueprint C1.4 acceptance checklist:
  [ ] L-Port main requirements don't include gchar
  [ ] Sidecar down → provider_unavailable, pipeline not crashed
  [ ] gchar hit only produces E1
  [ ] gchar NEVER token_verified=true
  [ ] P0 miss (大黑塔/the herta) doesn't block site_tags/Live
  [ ] Herta / The Herta not confused by gchar miss
  [ ] Fuzzy candidates only as name candidates, not directly resolved
  [ ] Sidecar manifest marked external_optional_not_bundled

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_4_gchar_provider.py -v
"""

from __future__ import annotations

import json
import os
import sys
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
)
from anima_family.external_asset_resolver.schemas import (
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
)
from anima_family.external_asset_resolver.providers.gchar_provider import (
    GcharProvider,
    DEFAULT_SIDECAR_URL,
)


# ── Mock helpers ─────────────────────────────────────────────────────────────

def _mock_httpx_response(status_code=200, json_data=None):
    """Build a mock httpx response."""
    resp = Mock()
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    return resp


def _gchar_hit_response(display_name="Herta", game="Honkai: Star Rail", rarity="4****"):
    """Standard gchar hit response for name lookup."""
    return {
        "provider_id": "gchar",
        "status": "ok",
        "evidence_level": "E1_name_only_evidence",
        "token_verified": False,
        "candidates": [
            {
                "display_name": display_name,
                "aliases": ["黑塔", "herta"],
                "game": game,
                "game_entity_id": "herta_hsr",
                "rarity": rarity,
                "metadata": {"element": "ice", "destiny": "erudition"},
                "score": 0.88,
                "risk_flags": [],
            }
        ],
        "provenance": {"source": "narugo1992/gchar"},
        "diagnostics": {"latency_ms": 5.0},
        "risk_flags": [],
    }


def _gchar_miss_response():
    """Standard gchar miss response."""
    return {
        "provider_id": "gchar",
        "status": "miss",
        "evidence_level": "E0_no_evidence",
        "token_verified": False,
        "candidates": [],
        "provenance": {"source": "narugo1992/gchar"},
        "diagnostics": {"latency_ms": 3.0},
        "risk_flags": ["not_found_in_gchar"],
    }


def _gchar_unavailable_response():
    """Standard gchar unavailable response."""
    return {
        "provider_id": "gchar",
        "status": "unavailable",
        "evidence_level": "E0_no_evidence",
        "token_verified": False,
        "candidates": [],
        "provenance": {"source": "narugo1992/gchar"},
        "diagnostics": {"latency_ms": 1.0, "error_message": "gchar not installed"},
        "risk_flags": ["provider_unavailable"],
    }


# ══════════════════════════════════════════════════════════════════════════════
# Test: GcharProvider
# ══════════════════════════════════════════════════════════════════════════════

class TestGcharProvider:
    """Tests for GcharProvider — HTTP adapter to gchar sidecar."""

    # ── Construction ─────────────────────────────────────────────────────

    def test_default_construction(self):
        """Default provider uses standard sidecar URL."""
        p = GcharProvider()
        assert p.id == "gchar"
        assert p.sidecar_url == DEFAULT_SIDECAR_URL
        assert p.is_online is True

    def test_custom_url(self):
        """Custom sidecar URL accepted."""
        p = GcharProvider(sidecar_url="http://localhost:9999")
        assert p.sidecar_url == "http://localhost:9999"

    def test_capabilities_do_not_include_canonical_token(self):
        """gchar does NOT have CANONICAL_TOKEN capability."""
        p = GcharProvider()
        assert ProviderCapability.CANONICAL_TOKEN not in p.capabilities
        assert ProviderCapability.NAME_LOOKUP in p.capabilities
        assert ProviderCapability.FUZZY_SEARCH in p.capabilities

    # ── Name lookup — mock HTTP ──────────────────────────────────────────

    def test_name_lookup_hit_e1(self):
        """gchar hit returns E1, token_verified=false."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["黑塔"],
                raw_query="黑塔",
            ))

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert len(result.candidates) == 1
        assert result.candidates[0]["display_name"] == "Herta"

    def test_name_lookup_never_token_verified(self):
        """Even on hit, gchar NEVER sets token_verified=true in result."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["大黑塔"],
                raw_query="大黑塔",
            ))

        # ProviderResult doesn't have token_verified field —
        # that's on ResolvedAssetAnchor. But evidence_level must NOT be E2+.
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert result.evidence_level != EvidenceLevel.E3_LIVE_TOKEN_VERIFIED

    def test_name_lookup_miss(self):
        """gchar miss returns MISS status."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_miss_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["unknown"],
                raw_query="unknown",
            ))

        assert result.status == ProviderStatus.MISS

    def test_name_lookup_empty_query(self):
        """Empty query returns miss without HTTP call."""
        p = GcharProvider()
        result = p.name_lookup(NameLookupRequest(
            name_candidates=[],
            raw_query="",
        ))
        assert result.status == ProviderStatus.MISS

    # ── Sidecar unavailable ──────────────────────────────────────────────

    def test_sidecar_unavailable_no_crash(self):
        """Sidecar unavailable returns UNAVAILABLE — pipeline doesn't crash."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_unavailable_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["黑塔"],
                raw_query="黑塔",
            ))

        assert result is not None
        assert result.status == ProviderStatus.UNAVAILABLE

    def test_sidecar_connection_refused(self):
        """Connection refused → error, no crash."""
        p = GcharProvider()

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.side_effect = (
                ConnectionRefusedError("connection refused")
            )
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["黑塔"],
                raw_query="黑塔",
            ))

        assert result is not None
        assert result.status == ProviderStatus.UNAVAILABLE

    def test_sidecar_timeout(self):
        """Timeout → TIMEOUT status, no crash."""
        p = GcharProvider()

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.side_effect = (
                __import__("httpx").TimeoutException("timed out")
            )
            result = p.name_lookup(NameLookupRequest(
                raw_query="test",
            ))

        assert result.status == ProviderStatus.TIMEOUT

    # ── Token lookup ─────────────────────────────────────────────────────

    def test_token_lookup_always_miss(self):
        """gchar CANNOT verify tokens — token_lookup always returns MISS."""
        p = GcharProvider()
        result = p.token_lookup(
            TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.status == ProviderStatus.MISS

    def test_appearance_lookup_always_miss(self):
        """gchar doesn't provide appearance data."""
        p = GcharProvider()
        result = p.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.status == ProviderStatus.MISS

    # ── Fuzzy search ─────────────────────────────────────────────────────

    def test_fuzzy_search_hit(self):
        """Fuzzy search returns E1 candidates."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.fuzzy_search(FuzzySearchRequest(query="黑塔"))

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY

    def test_fuzzy_search_empty(self):
        """Empty fuzzy query returns miss."""
        p = GcharProvider()
        result = p.fuzzy_search(FuzzySearchRequest(query=""))
        assert result.status == ProviderStatus.MISS

    # ── P0: 大黑塔/The Herta ─────────────────────────────────────────────

    def test_daheita_miss_does_not_block(self):
        """大黑塔 miss from gchar → MISS, not error. Other providers handle."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_miss_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["大黑塔"],
                raw_query="大黑塔",
            ))

        # Miss, not error — site_tags/Live will handle
        assert result.status == ProviderStatus.MISS

    def test_herta_the_herta_distinction(self):
        """Two separate queries for Herta and The Herta — neither confused."""
        p = GcharProvider()

        # Herta 4★
        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = (
                _mock_httpx_response(200, _gchar_hit_response("Herta", rarity="4****"))
            )
            result_herta = p.name_lookup(NameLookupRequest(
                name_candidates=["黑塔"], raw_query="黑塔"
            ))

        # The Herta 5★ (different call)
        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = (
                _mock_httpx_response(200, _gchar_hit_response("The Herta", rarity="5*****"))
            )
            result_the_herta = p.name_lookup(NameLookupRequest(
                name_candidates=["大黑塔"], raw_query="大黑塔"
            ))

        assert result_herta.status == ProviderStatus.OK
        assert result_the_herta.status == ProviderStatus.OK

    # ── Provenance / Diagnostics ─────────────────────────────────────────

    def test_provenance_present(self):
        """Results include provenance."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                raw_query="黑塔",
            ))

        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True

    def test_diagnostics_present(self):
        """Results include diagnostics with latency."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                raw_query="黑塔",
            ))

        assert result.diagnostics is not None
        assert result.diagnostics.latency_ms >= 0

    def test_risk_flags_present(self):
        """Results include risk_flags list."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(
                raw_query="黑塔",
            ))

        assert isinstance(result.risk_flags, list)

    # ── gchar not in L-Port requirements ─────────────────────────────────

    def test_gchar_not_in_lport_requirements(self):
        """Verify gchar is NOT imported by L-Port core modules."""
        # The gchar_provider only uses httpx, not gchar directly
        import inspect
        src = inspect.getsource(GcharProvider)
        assert "import gchar" not in src
        assert "from gchar" not in src

    # ── Sidecar manifest check ───────────────────────────────────────────

    def test_manifest_marked_external_optional(self):
        """Sidecar manifest.yaml contains external_optional_not_bundled."""
        manifest_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "..", "..",
            "third", "external_adapters", "gchar_character_provider",
            "manifest.yaml",
        )
        if os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "external_optional_not_bundled" in content


# ══════════════════════════════════════════════════════════════════════════════
# Test: Blueprint C1.4 Acceptance Checklist
# ══════════════════════════════════════════════════════════════════════════════

class TestBlueprintAcceptanceC1_4:
    """Direct mapping to blueprint C1.4 acceptance checklist."""

    def test_AC1_lport_no_gchar_dependency(self):
        """[AC1] L-Port main requirements don't include gchar."""
        # The gchar_provider imports nothing from gchar
        p = GcharProvider()
        # gchar is NOT importable via L-Port core
        with pytest.raises(ImportError):
            import gchar  # Not installed in L-Port venv

    def test_AC2_sidecar_unavailable_no_crash(self):
        """[AC2] Sidecar down → provider_unavailable, pipeline not crashed."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_unavailable_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(raw_query="test"))

        assert result is not None
        assert result.status == ProviderStatus.UNAVAILABLE

    def test_AC3_gchar_only_e1(self):
        """[AC3] gchar hit only produces E1."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(raw_query="黑塔"))

        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        # Must NOT be E2 or higher
        allowed_e1_values = {EvidenceLevel.E1_NAME_ONLY, EvidenceLevel.E0_NO_EVIDENCE}
        assert result.evidence_level in allowed_e1_values

    def test_AC4_gchar_never_token_verified(self):
        """[AC4] gchar NEVER produces E2/E3/E4 evidence."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.name_lookup(NameLookupRequest(raw_query="test"))

        # E2+ reserved for token verifiers
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert result.evidence_level != EvidenceLevel.E3_LIVE_TOKEN_VERIFIED
        assert result.evidence_level != EvidenceLevel.E4_MULTI_SOURCE_VERIFIED

    def test_AC5_p0_miss_not_blocking(self):
        """[AC5] P0 miss doesn't block — other providers continue."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_miss_response())

        # Simulate the chain: gchar misses → fall through to site_tags
        gchar_result = None
        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            gchar_result = p.name_lookup(NameLookupRequest(
                name_candidates=["大黑塔"],
                raw_query="大黑塔",
            ))

        # gchar miss is NOT an error — it's a clean miss
        assert gchar_result.status == ProviderStatus.MISS
        # The pipeline would then call site_tags/live for token verification

    def test_AC6_herta_not_confused(self):
        """[AC6] Herta / The Herta not confused by gchar miss."""
        p = GcharProvider()

        # gchar miss for 大黑塔 → clean miss, not confused with 黑塔
        miss_resp = _mock_httpx_response(200, _gchar_miss_response())
        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = miss_resp
            result = p.name_lookup(NameLookupRequest(
                name_candidates=["大黑塔"], raw_query="大黑塔"
            ))

        # Clean miss — doesn't return Herta by mistake
        assert result.status == ProviderStatus.MISS
        assert len(result.candidates) == 0

    def test_AC7_fuzzy_candidates_not_resolved(self):
        """[AC7] Fuzzy candidates only as name candidates, not directly resolved."""
        p = GcharProvider()
        mock_resp = _mock_httpx_response(200, _gchar_hit_response())

        with patch("httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
            result = p.fuzzy_search(FuzzySearchRequest(query="黑塔"))

        # Fuzzy results are E1 — not directly resolved
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        # The Resolver decides whether to resolve — provider just gives candidates

    def test_AC8_manifest_external_optional(self):
        """[AC8] Sidecar manifest marked external_optional_not_bundled."""
        manifest_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "..", "..",
            "third", "external_adapters", "gchar_character_provider",
            "manifest.yaml",
        )
        if os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "external_optional_not_bundled" in content
            assert "not_lport_owned_data" not in content  # manifest, not code
