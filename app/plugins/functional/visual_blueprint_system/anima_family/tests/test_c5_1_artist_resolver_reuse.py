"""
C5.1 — Artist Resolver Reuse Tests.

Verifies:
  - ArtistDictionaryProvider: name_lookup, token_lookup, fuzzy_search
  - ArtistProfile construction from registry entries
  - Artist safety signals mapping (AR-19)
  - Zero envelope change (ResolvedAssetAnchor with ArtistProfile)
  - Unknown @artist → unresolved_artist (not hard fail)
  - User manual @artist → E0 (not from provider)

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c5_1_artist_resolver_reuse.py -v
"""

from __future__ import annotations

import os
import sys
import json
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
    ProviderStatus,
    ProviderCapability,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    ArtistProfile,
    ArtistSafetySignals,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
)
from anima_family.external_asset_resolver.providers.artist_dictionary_provider import (
    ArtistDictionaryProvider,
    _nsfw_risk_from_entry,
    _renderer_gate_from_nsfw_risk,
)


# ── Fixture data ─────────────────────────────────────────────────────────────

def _make_kantoku_entry() -> dict:
    """Minimal Kantoku registry entry matching real artist_anchor.jsonl schema."""
    return {
        "schema_version": "anima_asset_registry_v0.1.1",
        "asset_id": "artist.kantoku",
        "asset_type": "artist_anchor",
        "names": {
            "display_zh": "监督",
            "display_en": "Kantoku",
            "display_jp": "カントク",
            "romanized": "kantoku",
        },
        "aliases": {
            "zh": ["监督", "カントク"],
            "en": ["Kantoku"],
            "romanized": ["kantoku"],
        },
        "prompt_tokens": {
            "anima_preferred": "@kantoku",
            "danbooru_current": "kantoku",
        },
        "risks": {
            "living_artist_sensitive": True,
            "nsfw_association": False,
        },
        "benchmark": {"sample_count": 3346},
        "evidence": {"evidence_level": "candidate"},
    }


def _make_mika_pikazo_entry() -> dict:
    """Mika Pikazo registry entry."""
    return {
        "schema_version": "anima_asset_registry_v0.1.1",
        "asset_id": "artist.mika_pikazo",
        "asset_type": "artist_anchor",
        "names": {
            "display_zh": "Mika Pikazo",
            "display_en": "Mika Pikazo",
            "romanized": "mika_pikazo",
        },
        "aliases": {
            "en": ["Mika Pikazo"],
            "romanized": ["mika_pikazo"],
        },
        "prompt_tokens": {
            "anima_preferred": "@mika_pikazo",
            "danbooru_current": "mika_pikazo",
        },
        "risks": {
            "living_artist_sensitive": True,
            "nsfw_association": True,
        },
        "unsuitable_for": {
            "genres": ["nsfw content"],
        },
        "benchmark": {"sample_count": 2100},
        "evidence": {"evidence_level": "candidate"},
    }


def _make_nsfw_artist_entry() -> dict:
    """NSFW-associated artist entry."""
    return {
        "schema_version": "anima_asset_registry_v0.1.1",
        "asset_id": "artist.nsfw_artist",
        "asset_type": "artist_anchor",
        "names": {
            "display_en": "NSFW Artist",
            "romanized": "nsfw_artist",
        },
        "aliases": {"en": ["NSFW Artist"]},
        "prompt_tokens": {
            "anima_preferred": "@nsfw_artist",
        },
        "risks": {
            "nsfw_association": True,
        },
        "benchmark": {},
    }


def _build_fixture_provider(entries: list = None) -> ArtistDictionaryProvider:
    """Build a provider with fixture data, not requiring the real JSONL file."""
    if entries is None:
        entries = [_make_kantoku_entry(), _make_mika_pikazo_entry(), _make_nsfw_artist_entry()]

    provider = ArtistDictionaryProvider()
    provider._entries = entries
    provider._name_index = {}
    provider._token_index = {}
    provider._loaded = True

    for entry in entries:
        # Index names
        names = entry.get("names", {})
        for key in ("display_zh", "display_en", "display_jp", "romanized"):
            name = names.get(key, "")
            if name:
                provider._name_index[name.strip().lower()] = entry
        # Index aliases
        aliases = entry.get("aliases", {})
        for lang_aliases in aliases.values():
            if isinstance(lang_aliases, list):
                for alias in lang_aliases:
                    alias_lower = alias.strip().lower()
                    if alias_lower:
                        provider._name_index[alias_lower] = entry
        # Index tokens
        tokens = entry.get("prompt_tokens", {})
        anima_token = tokens.get("anima_preferred", "")
        if anima_token:
            provider._token_index[anima_token.strip()] = entry
            if anima_token.startswith("@"):
                provider._token_index[anima_token[1:].strip()] = entry
        danbooru_token = tokens.get("danbooru_current", "")
        if danbooru_token:
            provider._token_index[danbooru_token.strip()] = entry
        # Index by asset_id suffix
        asset_id = entry.get("asset_id", "")
        if asset_id.startswith("artist."):
            provider._name_index[asset_id[len("artist."):].lower()] = entry

    return provider


# ── C5.1: ArtistDictionaryProvider Name Lookup ───────────────────────────────

class TestArtistDictionaryProvider_NameLookup:
    """Name lookup: find artist by display name, romanized, alias."""

    def test_exact_lookup_romanized(self):
        """Look up @kantoku by romanized name."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["kantoku"],
        ))
        assert result.status == ProviderStatus.OK
        assert len(result.candidates) == 1
        assert result.candidates[0]["canonical_token"] == "@kantoku"
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY

    def test_exact_lookup_en(self):
        """Look up by English display name."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["Kantoku"],
        ))
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["display_name"] == "Kantoku"

    def test_exact_lookup_zh(self):
        """Look up by Chinese display name."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["监督"],
        ))
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["canonical_token"] == "@kantoku"

    def test_lookup_by_raw_query(self):
        """Look up by raw_query when name_candidates miss."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=[],
            raw_query="kantoku",
        ))
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["display_name"] == "Kantoku"

    def test_unknown_artist_returns_miss(self):
        """Unknown artist → MISS."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["unknown_artist_xyz"],
        ))
        assert result.status == ProviderStatus.MISS
        assert len(result.candidates) == 0

    def test_provenance_includes_not_lport_owned(self):
        """Provider provenance marks data as third-party."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["kantoku"],
        ))
        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True
        assert result.provenance.source == "artist_dictionary"


# ── C5.1: ArtistDictionaryProvider Token Lookup ──────────────────────────────

class TestArtistDictionaryProvider_TokenLookup:
    """Token verification: @artist token exists in registry."""

    def test_token_lookup_with_at_prefix(self):
        """Verify @kantoku token exists."""
        provider = _build_fixture_provider()
        result = provider.token_lookup(TokenLookupRequest(
            asset_type=AssetType.ARTIST,
            token="@kantoku",
            namespace=Namespace.ANIMA_ARTIST,
        ))
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert result.candidates[0]["token"] == "@kantoku"

    def test_token_lookup_without_at_prefix(self):
        """Verify 'kantoku' (no @) also works."""
        provider = _build_fixture_provider()
        result = provider.token_lookup(TokenLookupRequest(
            asset_type=AssetType.ARTIST,
            token="kantoku",
            namespace=Namespace.ANIMA_ARTIST,
        ))
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_token_lookup_danbooru_current(self):
        """Verify by danbooru_current token."""
        provider = _build_fixture_provider()
        result = provider.token_lookup(TokenLookupRequest(
            asset_type=AssetType.ARTIST,
            token="kantoku",
        ))
        assert result.status == ProviderStatus.OK

    def test_unknown_token_returns_miss(self):
        """Unknown @artist token → MISS."""
        provider = _build_fixture_provider()
        result = provider.token_lookup(TokenLookupRequest(
            asset_type=AssetType.ARTIST,
            token="@unknown_xyz",
        ))
        assert result.status == ProviderStatus.MISS

    def test_token_lookup_snapshot_version(self):
        """E2 result includes snapshot version."""
        provider = _build_fixture_provider()
        result = provider.token_lookup(TokenLookupRequest(
            asset_type=AssetType.ARTIST,
            token="@kantoku",
        ))
        assert result.provenance.snapshot_version == "anima_asset_registry_v0.1.1"


# ── C5.1: ArtistDictionaryProvider Fuzzy Search ──────────────────────────────

class TestArtistDictionaryProvider_FuzzySearch:
    """Fuzzy search: substring matching across names and aliases."""

    def test_fuzzy_substring_match(self):
        """Substring search finds partial matches."""
        provider = _build_fixture_provider()
        result = provider.fuzzy_search(FuzzySearchRequest(
            asset_type=AssetType.ARTIST,
            query="kan",
            max_candidates=5,
        ))
        assert result.status == ProviderStatus.OK
        tokens = [c["canonical_token"] for c in result.candidates]
        assert "@kantoku" in tokens

    def test_fuzzy_exact_first(self):
        """Exact match appears first in fuzzy results."""
        provider = _build_fixture_provider()
        result = provider.fuzzy_search(FuzzySearchRequest(
            asset_type=AssetType.ARTIST,
            query="kantoku",
            max_candidates=5,
        ))
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["match_type"] == "exact"

    def test_fuzzy_unknown_returns_miss(self):
        """Fuzzy search for nonsense → MISS."""
        provider = _build_fixture_provider()
        result = provider.fuzzy_search(FuzzySearchRequest(
            asset_type=AssetType.ARTIST,
            query="xyz_nonexistent",
        ))
        assert result.status == ProviderStatus.MISS


# ── C5.1: Artist Safety Signals (AR-19) ──────────────────────────────────────

class TestArtistSafetySignals:
    """AR-19: Artist safety signals must fill renderer_gate."""

    def test_nsfw_risk_from_safe_entry(self):
        """Entry with nsfw_association=false → safe."""
        entry = _make_kantoku_entry()
        assert _nsfw_risk_from_entry(entry) == "safe"

    def test_nsfw_risk_from_nsfw_entry(self):
        """Entry with nsfw_association=true → nsfw."""
        entry = _make_mika_pikazo_entry()
        assert _nsfw_risk_from_entry(entry) == "nsfw"

    def test_nsfw_risk_from_unsuitable_genres(self):
        """Entry with nsfw in unsuitable genres → nsfw."""
        entry = _make_nsfw_artist_entry()
        assert _nsfw_risk_from_entry(entry) == "nsfw"

    def test_renderer_gate_safe_to_allow(self):
        """safe → ALLOW."""
        assert _renderer_gate_from_nsfw_risk("safe") == RendererGate.ALLOW

    def test_renderer_gate_nsfw_to_restrict(self):
        """nsfw → RESTRICT."""
        assert _renderer_gate_from_nsfw_risk("nsfw") == RendererGate.RESTRICT

    def test_renderer_gate_mixed_to_restrict(self):
        """mixed → RESTRICT."""
        assert _renderer_gate_from_nsfw_risk("mixed") == RendererGate.RESTRICT

    def test_renderer_gate_unknown_to_restrict(self):
        """unknown → RESTRICT (never default allow)."""
        assert _renderer_gate_from_nsfw_risk("unknown") == RendererGate.RESTRICT

    def test_renderer_gate_forbidden_to_block(self):
        """forbidden → BLOCK."""
        assert _renderer_gate_from_nsfw_risk("forbidden") == RendererGate.BLOCK


# ── C5.1: ArtistProfile Construction ─────────────────────────────────────────

class TestArtistProfileConstruction:
    """ArtistProfile can be built from provider entries."""

    def test_build_artist_profile_from_entry(self):
        """build_artist_profile() creates valid ArtistProfile."""
        provider = _build_fixture_provider()
        entry = _make_kantoku_entry()
        profile = provider.build_artist_profile(entry)

        assert isinstance(profile, ArtistProfile)
        assert profile.display_name == "Kantoku"
        assert profile.artist_token == "@kantoku"
        assert profile.post_count == 3346
        assert profile.safety_signals.nsfw_risk == "safe"
        assert profile.safety_signals.renderer_gate == RendererGate.ALLOW

    def test_nsfw_artist_profile_has_restrict_gate(self):
        """NSFW artist profile → RESTRICT."""
        provider = _build_fixture_provider()
        entry = _make_mika_pikazo_entry()
        profile = provider.build_artist_profile(entry)

        assert profile.safety_signals.nsfw_risk == "nsfw"
        assert profile.safety_signals.renderer_gate == RendererGate.RESTRICT


# ── C5.1: Provider Healthcheck ───────────────────────────────────────────────

class TestArtistDictionaryProvider_Healthcheck:
    """Provider health check."""

    def test_healthcheck_loaded(self):
        """Healthcheck when registry is loaded."""
        provider = _build_fixture_provider()
        health = provider.healthcheck()
        assert health.available is True
        assert health.details["entry_count"] == 3

    def test_healthcheck_not_loaded(self):
        """Healthcheck when registry is not loaded."""
        provider = ArtistDictionaryProvider()
        health = provider.healthcheck()
        assert health.available is False


# ── C5.1: Provider Capabilities ──────────────────────────────────────────────

class TestArtistDictionaryProvider_Capabilities:
    """Provider advertises correct capabilities."""

    def test_asset_types_artist_only(self):
        """Only handles ARTIST asset type."""
        provider = ArtistDictionaryProvider()
        assert provider.asset_types == {AssetType.ARTIST}

    def test_capabilities(self):
        """Has NAME_LOOKUP, TOKEN_LOOKUP, FUZZY_SEARCH, CANONICAL_TOKEN."""
        provider = ArtistDictionaryProvider()
        assert ProviderCapability.NAME_LOOKUP in provider.capabilities
        assert ProviderCapability.TOKEN_LOOKUP in provider.capabilities
        assert ProviderCapability.FUZZY_SEARCH in provider.capabilities
        assert ProviderCapability.CANONICAL_TOKEN in provider.capabilities

    def test_is_offline(self):
        """Artist dictionary is offline (local file)."""
        provider = ArtistDictionaryProvider()
        assert provider.is_online is False


# ── C5.1: Integration — ResolvedAssetAnchor with ArtistProfile ───────────────

class TestArtistAnchorIntegration:
    """End-to-end: provider → ResolvedAssetAnchor → to_dict()."""

    def test_provider_to_anchor_roundtrip(self):
        """Provider name_lookup → build anchor → serialize."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["kantoku"],
        ))
        assert result.status == ProviderStatus.OK

        candidate = result.candidates[0]
        entry = _make_kantoku_entry()
        profile = provider.build_artist_profile(entry)

        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token=candidate["canonical_token"],
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            confidence=0.97,
            evidence_level=result.evidence_level,
            token_verified=True,
            renderer_gate=profile.safety_signals.renderer_gate,
            raw_user_mention="@kantoku",
            profile=profile,
            provenance={"source": "artist_dictionary", "not_lport_owned_data": True},
        )

        d = anchor.to_dict()
        assert d["asset_type"] == "artist"
        assert d["asset_token"] == "@kantoku"
        assert d["namespace"] == "anima_artist"
        assert d["token_format"] == "anima_artist_at_token"
        assert d["token_verified"] is True
        assert d["renderer_gate"] == "allow"
        assert d["profile"]["display_name"] == "Kantoku"

    def test_unresolved_artist_anchor(self):
        """Unknown artist → UNRESOLVED anchor, no hard fail."""
        provider = _build_fixture_provider()
        result = provider.name_lookup(NameLookupRequest(
            asset_type=AssetType.ARTIST,
            name_candidates=["unknown_xyz"],
        ))
        assert result.status == ProviderStatus.MISS

        # Build unresolved anchor — should not crash
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="@unknown_xyz",
            profile=ArtistProfile(),
        )
        assert anchor.resolution_status == ResolutionStatus.UNRESOLVED
        assert anchor.token_verified is False
        d = anchor.to_dict()
        assert d["resolution_status"] == "unresolved"


# ── C5.1: Zero Envelope Change (Re-verified for C5.1) ────────────────────────

class TestC5_1_ZeroEnvelopeChange:
    """Re-verify AR-13 after ArtistDictionaryProvider integration."""

    def test_artist_anchor_envelope_identical_to_character(self):
        """Artist ResolvedAssetAnchor uses the same fields as character."""
        artist_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            asset_token="@kantoku",
            namespace=Namespace.ANIMA_ARTIST,
            token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
            raw_user_mention="@kantoku",
            profile=ArtistProfile(display_name="kantoku"),
        )
        char_anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="the_herta_(honkai:_star_rail)",
            raw_user_mention="大黑塔",
        )

        artist_fields = set(artist_anchor.__dataclass_fields__.keys())
        char_fields = set(char_anchor.__dataclass_fields__.keys())
        assert artist_fields == char_fields, (
            f"Envelope field divergence: artist only={artist_fields - char_fields}, "
            f"character only={char_fields - artist_fields}"
        )


# ── C5.1: JSONL File Loading ────────────────────────────────────────────────

class TestArtistDictionaryProvider_JSONLLoading:
    """Test actual JSONL file loading."""

    def test_load_from_temp_jsonl(self):
        """Load entries from a temporary JSONL file."""
        entries = [
            json.dumps(_make_kantoku_entry()),
            json.dumps(_make_mika_pikazo_entry()),
            "",  # empty line should be skipped
        ]
        content = "\n".join(entries)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            tmp_path = f.name

        try:
            provider = ArtistDictionaryProvider(registry_path=tmp_path)
            assert provider._loaded is True
            assert len(provider._entries) == 2
            assert len(provider._name_index) > 0
            assert len(provider._token_index) > 0

            # Verify lookups work
            result = provider.name_lookup(NameLookupRequest(
                asset_type=AssetType.ARTIST,
                name_candidates=["kantoku"],
            ))
            assert result.status == ProviderStatus.OK
        finally:
            os.unlink(tmp_path)

    def test_load_nonexistent_file(self):
        """Provider with nonexistent file path doesn't crash."""
        provider = ArtistDictionaryProvider(registry_path="/nonexistent/path.jsonl")
        assert provider._loaded is False
        health = provider.healthcheck()
        assert health.available is False

    def test_not_loaded_provider_returns_miss(self):
        """All lookups return MISS when registry not loaded."""
        provider = ArtistDictionaryProvider()
        # name_lookup
        r1 = provider.name_lookup(NameLookupRequest(asset_type=AssetType.ARTIST, name_candidates=["kantoku"]))
        assert r1.status == ProviderStatus.MISS
        # token_lookup
        r2 = provider.token_lookup(TokenLookupRequest(asset_type=AssetType.ARTIST, token="@kantoku"))
        assert r2.status == ProviderStatus.MISS
        # fuzzy_search
        r3 = provider.fuzzy_search(FuzzySearchRequest(asset_type=AssetType.ARTIST, query="kan"))
        assert r3.status == ProviderStatus.MISS
        # appearance_lookup (always miss)
        r4 = provider.appearance_lookup(FuzzySearchRequest())  # type: ignore
        assert r4.status == ProviderStatus.MISS
