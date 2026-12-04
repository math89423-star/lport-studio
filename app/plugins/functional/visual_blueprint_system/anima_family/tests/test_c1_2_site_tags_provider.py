"""
C1.2 — site_tags snapshot token provider tests.

Tests cover:
  - SiteTagsIndex: load, exact lookup, category, series extraction, validation
  - AliasResolver: load, resolve, chain, staleness check
  - SiteTagsSnapshotProvider: token_lookup, token_lookup_with_series,
    name_lookup, fuzzy_search, provenance/diagnostics/risk_flags

Blueprint acceptance checklist:
  [ ] the_herta_(honkai:_star_rail) exact check passes via fixture
  [ ] herta_(honkai:_star_rail) doesn't get mixed with the_herta_(...)
  [ ] category mismatch → token_verified=false
  [ ] series mismatch → token_verified=false
  [ ] alias chain normalizes old token
  [ ] no alias evidence → no forced normalization
  [ ] snapshot miss → no LLM call, no fabricated token
  [ ] provider output has provenance/diagnostics/risk_flags
  [ ] real site_tags data NOT in release

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_2_site_tags_provider.py -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

import pytest

# Ensure anima_family is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
    Namespace,
)
from anima_family.external_asset_resolver.schemas import (
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
    ProviderResult,
)
from anima_family.external_asset_resolver.providers.site_tags_index import (
    SiteTagsIndex,
    TagEntry,
    extract_series_from_token,
    extract_base_name,
)
from anima_family.external_asset_resolver.providers.alias_resolver import (
    AliasResolver,
)
from anima_family.external_asset_resolver.providers.site_tags_provider import (
    SiteTagsSnapshotProvider,
)

# Import fixture data
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "fixtures"))
from site_tags_minimal import (
    SITE_TAGS_FIXTURE,
    SITE_TAGS_ALIASES_FIXTURE,
    EXPECTED_VALIDATIONS,
)


# ══════════════════════════════════════════════════════════════════════════════
# Helpers: build minimal .json tags file for testing index.load()
# ══════════════════════════════════════════════════════════════════════════════

def _make_tags_json_data(fixture: dict = None) -> list:
    """Build tags.json-like list from fixture dict."""
    if fixture is None:
        fixture = SITE_TAGS_FIXTURE
    entries = []
    for name, info in fixture.items():
        entries.append({
            "id": hash(name) % 1000000,
            "name": name,
            "post_count": info.get("post_count", 0),
            "category": info.get("category", 0),
            "created_at": "2024-01-01T00:00:00.000Z",
            "updated_at": "2024-01-01T00:00:00.000Z",
            "is_deprecated": info.get("is_deprecated", False),
            "words": name.split("_"),
        })
    return entries


def _write_minimal_tags_json(path: str, fixture: dict = None) -> str:
    """Write a minimal tags.json for testing index.load()."""
    data = _make_tags_json_data(fixture)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


# ══════════════════════════════════════════════════════════════════════════════
# Test: Series Extraction
# ══════════════════════════════════════════════════════════════════════════════

class TestSeriesExtraction:
    """Tests for extract_series_from_token and extract_base_name."""

    def test_extract_standard_series(self):
        """Standard Danbooru convention: character_(series)."""
        assert extract_series_from_token("the_herta_(honkai:_star_rail)") == "honkai:_star_rail"
        assert extract_series_from_token("nahida_(genshin_impact)") == "genshin_impact"

    def test_extract_nested_parentheses(self):
        """Nested variant: character_(variant)_(series)."""
        assert extract_series_from_token("herta_(puppet)_(honkai:_star_rail)") == "honkai:_star_rail"

    def test_extract_no_series(self):
        """Tag without series qualifier."""
        assert extract_series_from_token("hatsune_miku") == ""
        assert extract_series_from_token("purple_hair") == ""

    def test_extract_base_name(self):
        """Strip series to get character base name."""
        assert extract_base_name("the_herta_(honkai:_star_rail)") == "the_herta"
        assert extract_base_name("herta_(puppet)_(honkai:_star_rail)") == "herta_(puppet)"
        assert extract_base_name("hatsune_miku") == "hatsune_miku"


# ══════════════════════════════════════════════════════════════════════════════
# Test: SiteTagsIndex
# ══════════════════════════════════════════════════════════════════════════════

class TestSiteTagsIndex:
    """Tests for SiteTagsIndex — loading, lookup, validation."""

    def test_load_from_dict(self):
        """Index loads fixture data correctly."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.is_loaded
        assert idx.total_tags == len(SITE_TAGS_FIXTURE)
        assert idx.character_count > 0

    def test_load_from_json_file(self):
        """Index loads from a real tags.json file on disk."""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            _write_minimal_tags_json(f.name)

        try:
            idx = SiteTagsIndex()
            idx.load(f.name)

            assert idx.is_loaded
            assert idx.total_tags == len(SITE_TAGS_FIXTURE)
        finally:
            os.unlink(f.name)

    def test_load_directory_path(self):
        """load() accepts a directory containing tags.json."""
        import tempfile
        tmpdir = tempfile.mkdtemp()
        json_path = os.path.join(tmpdir, "tags.json")
        _write_minimal_tags_json(json_path)

        try:
            idx = SiteTagsIndex()
            idx.load(tmpdir)
            assert idx.is_loaded
        finally:
            os.unlink(json_path)
            os.rmdir(tmpdir)

    def test_load_nonexistent_file(self):
        """load() raises FileNotFoundError for missing file."""
        idx = SiteTagsIndex()
        with pytest.raises(FileNotFoundError):
            idx.load("/nonexistent/path/tags.json")

    def test_exact_lookup_hit(self):
        """Exact lookup finds existing character tag."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        entry = idx.exact_lookup("the_herta_(honkai:_star_rail)")
        assert entry is not None
        assert entry.name == "the_herta_(honkai:_star_rail)"
        assert entry.category == 4
        assert entry.post_count == 2289

    def test_exact_lookup_miss(self):
        """Exact lookup returns None for non-existent tag."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.exact_lookup("unknown_character") is None

    def test_exists(self):
        """exists() correctly reports presence/absence."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.exists("the_herta_(honkai:_star_rail)") is True
        assert idx.exists("nonexistent") is False

    def test_get_category(self):
        """get_category() returns correct category int."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.get_category("the_herta_(honkai:_star_rail)") == 4
        assert idx.get_category("purple_hair") == 0
        assert idx.get_category("highres") == 5
        assert idx.get_category("nonexistent") is None

    def test_is_character(self):
        """is_character() only returns True for category==4."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.is_character("the_herta_(honkai:_star_rail)") is True
        assert idx.is_character("herta_(honkai:_star_rail)") is True
        assert idx.is_character("purple_hair") is False
        assert idx.is_character("honkai:_star_rail") is False  # category 3
        assert idx.is_character("wada_arco") is False  # category 1

    def test_get_series(self):
        """get_series() extracts series from token name."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.get_series("the_herta_(honkai:_star_rail)") == "honkai:_star_rail"
        assert idx.get_series("herta_(puppet)_(honkai:_star_rail)") == "honkai:_star_rail"
        assert idx.get_series("nahida_(genshin_impact)") == "genshin_impact"
        assert idx.get_series("purple_hair") == ""  # not a character
        assert idx.get_series("nonexistent") == ""

    def test_get_post_count(self):
        """get_post_count() returns correct count."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        assert idx.get_post_count("the_herta_(honkai:_star_rail)") == 2289
        assert idx.get_post_count("herta_(honkai:_star_rail)") == 3364
        assert idx.get_post_count("nonexistent") == 0

    # ── Validation ────────────────────────────────────────────────────────

    def test_validate_valid_character(self):
        """Valid character token passes all validation."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token(
            "the_herta_(honkai:_star_rail)",
            expected_category=4,
            expected_series="honkai:_star_rail",
        )
        assert valid is True
        assert flags == []

    def test_validate_missing_token(self):
        """Missing token fails validation with snapshot_miss."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token("nonexistent")
        assert valid is False
        assert "snapshot_miss" in flags

    def test_validate_category_mismatch(self):
        """Non-character token fails category validation."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token(
            "purple_hair", expected_category=4
        )
        assert valid is False
        assert "category_mismatch" in flags

    def test_validate_series_mismatch(self):
        """Character from wrong series fails series validation."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token(
            "nahida_(genshin_impact)",
            expected_category=4,
            expected_series="honkai:_star_rail",  # wrong series!
        )
        assert valid is False
        assert "series_mismatch" in flags

    def test_validate_no_series_provided(self):
        """Without expected_series, any character passes (series check skipped)."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token(
            "nahida_(genshin_impact)",
            expected_category=4,
            # No expected_series → no series check
        )
        assert valid is True

    def test_validate_deprecated_flag(self):
        """Deprecated tokens get snapshot_stale_alias flag but still pass category."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        valid, flags = idx.validate_token(
            "deprecated_character_(old_series)",
            expected_category=4,
        )
        assert valid is True
        assert "snapshot_stale_alias" in flags

    # ── Herta distinction ─────────────────────────────────────────────────

    def test_herta_not_mixed_with_the_herta(self):
        """herta_(honkai:_star_rail) and the_herta_(honkai:_star_rail) are distinct."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        herta = idx.exact_lookup("herta_(honkai:_star_rail)")
        the_herta = idx.exact_lookup("the_herta_(honkai:_star_rail)")

        assert herta is not None
        assert the_herta is not None
        assert herta.name != the_herta.name
        assert herta.name == "herta_(honkai:_star_rail)"
        assert the_herta.name == "the_herta_(honkai:_star_rail)"

    # ── Search ────────────────────────────────────────────────────────────

    def test_search_by_substring(self):
        """Substring search finds matching character tags."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        results = idx.search_by_substring("herta")
        names = {r.name for r in results}
        assert "the_herta_(honkai:_star_rail)" in names
        assert "herta_(honkai:_star_rail)" in names

    def test_search_by_substring_character_only(self):
        """Substring search with character_only excludes non-character tags."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        results = idx.search_by_substring("herta", character_only=True)
        for r in results:
            assert r.category == 4

    def test_find_characters_by_series(self):
        """Find all characters in a given series."""
        idx = SiteTagsIndex()
        idx.load_from_dict(SITE_TAGS_FIXTURE)

        hsr_chars = idx.find_characters_by_series("honkai:_star_rail")
        names = {c.name for c in hsr_chars}
        assert "the_herta_(honkai:_star_rail)" in names
        assert "herta_(honkai:_star_rail)" in names
        assert "march_7th_(honkai:_star_rail)" in names


# ══════════════════════════════════════════════════════════════════════════════
# Test: AliasResolver
# ══════════════════════════════════════════════════════════════════════════════

class TestAliasResolver:
    """Tests for AliasResolver — loading, resolution, chains, staleness."""

    def test_load_from_dict(self):
        """Alias resolver loads from fixture dict."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        assert ar.is_loaded
        assert ar.total_aliases == len(SITE_TAGS_ALIASES_FIXTURE)

    def test_resolve_known_alias(self):
        """Known alias resolves to canonical token."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        canonical, is_alias = ar.resolve(
            "herta_(unknowable_domain)_(honkai:_star_rail)"
        )
        assert canonical == "the_herta_(honkai:_star_rail)"
        assert is_alias is True

    def test_resolve_non_alias(self):
        """Non-alias token returns itself unchanged."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        canonical, is_alias = ar.resolve("the_herta_(honkai:_star_rail)")
        assert canonical == "the_herta_(honkai:_star_rail)"
        assert is_alias is False

    def test_resolve_unknown(self):
        """Unknown token returns itself."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        canonical, is_alias = ar.resolve("completely_unknown")
        assert canonical == "completely_unknown"
        assert is_alias is False

    def test_get_canonical(self):
        """get_canonical returns canonical for known alias, None for non-alias."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        assert ar.get_canonical("old_herta_alias") == "herta_(honkai:_star_rail)"
        assert ar.get_canonical("the_herta_(honkai:_star_rail)") is None

    def test_is_alias(self):
        """is_alias correctly distinguishes aliases from canonicals."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        assert ar.is_alias("old_herta_alias") is True
        assert ar.is_alias("the_herta_(honkai:_star_rail)") is False

    def test_get_aliases_for(self):
        """get_aliases_for returns all aliases pointing to a canonical."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        aliases = ar.get_aliases_for("the_herta_(honkai:_star_rail)")
        assert "herta_(unknowable_domain)_(honkai:_star_rail)" in aliases

    def test_alias_chain_resolution(self):
        """A → B → C chains resolve to the final canonical C."""
        ar = AliasResolver()
        ar.load_from_dict({"a": "b", "b": "c"})

        canonical, is_alias = ar.resolve("a")
        assert canonical == "c"
        assert is_alias is True

    def test_circular_chain_breaks(self):
        """Circular chains don't infinite-loop."""
        ar = AliasResolver()
        ar.load_from_dict({"a": "b", "b": "a"})

        # Should not loop forever — just break at some point
        canonical, is_alias = ar.resolve("a")
        assert is_alias is True

    # ── Staleness check ──────────────────────────────────────────────────

    def test_staleness_same_token(self):
        """Same snapshot and live token → not stale."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        is_stale, flags = ar.check_staleness(
            "the_herta_(honkai:_star_rail)",
            "the_herta_(honkai:_star_rail)",
        )
        assert is_stale is False
        assert flags == []

    def test_staleness_old_alias(self):
        """Snapshot is old alias of live canonical → stale."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        is_stale, flags = ar.check_staleness(
            "herta_(unknowable_domain)_(honkai:_star_rail)",
            "the_herta_(honkai:_star_rail)",
        )
        assert is_stale is True
        assert "snapshot_stale_alias" in flags

    def test_staleness_no_relationship(self):
        """No alias relationship found → no_alias_evidence."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        is_stale, flags = ar.check_staleness(
            "herta_(honkai:_star_rail)",
            "nahida_(genshin_impact)",
        )
        assert is_stale is False
        assert "no_alias_evidence" in flags

    def test_staleness_live_is_snapshot_alias(self):
        """When live is an alias of snapshot, snapshot is canonical → not stale."""
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        # old_herta_alias → herta_(honkai:_star_rail)
        # So if snapshot=herta_(honkai:_star_rail) and live=old_herta_alias
        # The snapshot IS the canonical → not stale
        is_stale, flags = ar.check_staleness(
            "herta_(honkai:_star_rail)",
            "old_herta_alias",
        )
        assert is_stale is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: SiteTagsSnapshotProvider
# ══════════════════════════════════════════════════════════════════════════════

class TestSiteTagsSnapshotProvider:
    """Tests for SiteTagsSnapshotProvider — the actual provider implementation."""

    @pytest.fixture
    def provider(self):
        """Create a provider initialized with fixture data."""
        p = SiteTagsSnapshotProvider(snapshot_version="site_tags@test-fixture")
        p.initialize_with_dicts(
            tags=SITE_TAGS_FIXTURE,
            aliases=SITE_TAGS_ALIASES_FIXTURE,
        )
        return p

    # ── Health ────────────────────────────────────────────────────────────

    def test_healthcheck_available(self, provider):
        """Healthcheck reports available when index is loaded."""
        health = provider.healthcheck()
        assert health.available is True
        assert health.details["total_tags"] == len(SITE_TAGS_FIXTURE)
        assert health.details["aliases_loaded"] is True

    def test_healthcheck_uninitialized(self):
        """Healthcheck reports unavailable when no data loaded."""
        p = SiteTagsSnapshotProvider(snapshot_version="test")
        # Don't initialize — trigger lazy init which will fail
        health = p.healthcheck()
        # With no paths set, index won't load
        assert health.available is False

    # ── Token lookup ──────────────────────────────────────────────────────

    def test_token_lookup_exact_hit_the_herta(self, provider):
        """Exact token lookup for the_herta → E2 verified."""
        req = TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert len(result.candidates) == 1
        assert result.candidates[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert result.candidates[0]["category"] == "character"
        assert result.candidates[0]["score"] == 1.0

    def test_token_lookup_exact_hit_herta(self, provider):
        """herta_(honkai:_star_rail) is found and distinct from the_herta."""
        req = TokenLookupRequest(token="herta_(honkai:_star_rail)")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["asset_token"] == "herta_(honkai:_star_rail)"
        assert result.candidates[0]["asset_token"] != "the_herta_(honkai:_star_rail)"

    def test_token_lookup_miss(self, provider):
        """Unknown token returns miss with snapshot_miss flag."""
        req = TokenLookupRequest(token="unknown_character_xyz")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.MISS
        assert result.evidence_level == EvidenceLevel.E0_NO_EVIDENCE
        assert "snapshot_miss" in result.risk_flags
        assert len(result.candidates) == 0

    def test_token_lookup_empty(self, provider):
        """Empty token returns miss."""
        req = TokenLookupRequest(token="")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.MISS

    def test_token_lookup_category_mismatch(self, provider):
        """Non-character token fails with category_mismatch."""
        req = TokenLookupRequest(token="purple_hair")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.INVALID_SCHEMA
        assert "category_mismatch" in result.risk_flags
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_token_lookup_alias_resolution(self, provider):
        """Old alias resolves to canonical token."""
        req = TokenLookupRequest(
            token="herta_(unknowable_domain)_(honkai:_star_rail)"
        )
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert "snapshot_stale_alias" in result.risk_flags
        assert result.candidates[0]["asset_token"] == "the_herta_(honkai:_star_rail)"

    # ── Token lookup with series ──────────────────────────────────────────

    def test_token_lookup_with_series_match(self, provider):
        """Series match → E2 verified."""
        result = provider.token_lookup_with_series(
            "the_herta_(honkai:_star_rail)",
            expected_series="honkai:_star_rail",
        )
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_token_lookup_with_series_mismatch(self, provider):
        """Wrong series → not E2, series_mismatch flag."""
        result = provider.token_lookup_with_series(
            "nahida_(genshin_impact)",
            expected_series="honkai:_star_rail",
        )
        assert "series_mismatch" in result.risk_flags
        # Falls to E1 — token exists but wrong series
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY

    def test_token_lookup_with_series_no_series_on_token(self, provider):
        """Token without series suffix still passes if series is not required."""
        result = provider.token_lookup_with_series(
            "hatsune_miku",
            expected_series=None,  # No series expectation
        )
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    # ── Name lookup ───────────────────────────────────────────────────────

    def test_name_lookup_exact(self, provider):
        """Name lookup finds character by exact name."""
        req = NameLookupRequest(
            name_candidates=["the_herta"],
            raw_query="the_herta",
        )
        result = provider.name_lookup(req)

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY

    def test_name_lookup_by_token(self, provider):
        """Name lookup can search by full token name."""
        req = NameLookupRequest(
            name_candidates=["the_herta_(honkai:_star_rail)"],
        )
        result = provider.name_lookup(req)

        assert result.status == ProviderStatus.OK
        assert len(result.candidates) >= 1

    def test_name_lookup_substring(self, provider):
        """Name lookup falls back to substring search."""
        req = NameLookupRequest(
            name_candidates=["herta"],
        )
        result = provider.name_lookup(req)

        assert result.status == ProviderStatus.OK
        # Should find both the_herta and herta variants
        tokens_found = {c["asset_token"] for c in result.candidates}
        assert "the_herta_(honkai:_star_rail)" in tokens_found
        assert "herta_(honkai:_star_rail)" in tokens_found

    def test_name_lookup_miss(self, provider):
        """Unknown name returns miss."""
        req = NameLookupRequest(
            name_candidates=["completely_unknown_name"],
        )
        result = provider.name_lookup(req)

        assert result.status == ProviderStatus.MISS

    # ── Fuzzy search ──────────────────────────────────────────────────────

    def test_fuzzy_search_exact(self, provider):
        """Fuzzy search with exact query finds character."""
        req = FuzzySearchRequest(query="the_herta_(honkai:_star_rail)")
        result = provider.fuzzy_search(req)

        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert result.candidates[0]["match_type"] == "exact"

    def test_fuzzy_search_substring(self, provider):
        """Fuzzy search with substring finds candidates."""
        req = FuzzySearchRequest(query="herta")
        result = provider.fuzzy_search(req)

        assert result.status == ProviderStatus.OK
        assert len(result.candidates) >= 2

    def test_fuzzy_search_alias(self, provider):
        """Fuzzy search resolves aliases."""
        req = FuzzySearchRequest(query="herta_(unknowable_domain)_(honkai:_star_rail)")
        result = provider.fuzzy_search(req)

        assert result.status == ProviderStatus.OK
        # Should find the alias and resolve
        alias_candidates = [
            c for c in result.candidates if c.get("match_type") == "alias_resolved"
        ]
        assert len(alias_candidates) >= 1

    def test_fuzzy_search_miss(self, provider):
        """Fuzzy search with unknown query returns miss."""
        req = FuzzySearchRequest(query="zzz_unknown_xyz")
        result = provider.fuzzy_search(req)

        assert result.status == ProviderStatus.MISS

    def test_fuzzy_search_empty(self, provider):
        """Empty query returns miss."""
        req = FuzzySearchRequest(query="")
        result = provider.fuzzy_search(req)

        assert result.status == ProviderStatus.MISS

    # ── Appearance lookup ─────────────────────────────────────────────────

    def test_appearance_lookup_returns_miss(self, provider):
        """site_tags provider does NOT support appearance lookup."""
        req = AppearanceLookupRequest(
            token="the_herta_(honkai:_star_rail)"
        )
        result = provider.appearance_lookup(req)

        assert result.status == ProviderStatus.MISS

    # ── Provenance / Diagnostics / Risk Flags ─────────────────────────────

    def test_provenance_present(self, provider):
        """All results include provenance triads."""
        req = TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        result = provider.token_lookup(req)

        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True
        assert result.provenance.source == "site_tags_snapshot"
        assert result.provenance.snapshot_version == "site_tags@test-fixture"

    def test_diagnostics_present(self, provider):
        """All results include diagnostics."""
        req = TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        result = provider.token_lookup(req)

        assert result.diagnostics.latency_ms >= 0
        assert result.diagnostics.timeout is False
        assert result.diagnostics.error_message is None

    def test_risk_flags_present(self, provider):
        """All results include risk_flags (at least empty list)."""
        req = TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        result = provider.token_lookup(req)

        assert isinstance(result.risk_flags, list)

    # ── No LLM / No fabrication ───────────────────────────────────────────

    def test_miss_does_not_fabricate_token(self, provider):
        """Snapshot miss returns empty candidates — no fabrication."""
        req = TokenLookupRequest(token="unknown_character")
        result = provider.token_lookup(req)

        assert result.status == ProviderStatus.MISS
        assert len(result.candidates) == 0
        assert result.evidence_level == EvidenceLevel.E0_NO_EVIDENCE

    def test_miss_has_snapshot_miss_flag(self, provider):
        """Snapshot miss always has snapshot_miss risk flag."""
        req = TokenLookupRequest(token="nobody")
        result = provider.token_lookup(req)

        assert "snapshot_miss" in result.risk_flags

    # ── Provider metadata ─────────────────────────────────────────────────

    def test_provider_id(self, provider):
        """Provider has correct id."""
        assert provider.id == "site_tags_snapshot"

    def test_provider_capabilities(self, provider):
        """Provider has CANONICAL_TOKEN capability."""
        assert ProviderCapability.CANONICAL_TOKEN in provider.capabilities
        assert ProviderCapability.TOKEN_LOOKUP in provider.capabilities
        assert ProviderCapability.NAME_LOOKUP in provider.capabilities

    def test_provider_is_offline(self, provider):
        """site_tags provider is offline (no network)."""
        assert provider.is_online is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: Blueprint Acceptance Checklist (§C1.2)
# ══════════════════════════════════════════════════════════════════════════════

class TestBlueprintAcceptance:
    """Direct mapping to blueprint C1.2 acceptance checklist."""

    @pytest.fixture
    def provider(self):
        p = SiteTagsSnapshotProvider(snapshot_version="site_tags@test-fixture")
        p.initialize_with_dicts(
            tags=SITE_TAGS_FIXTURE,
            aliases=SITE_TAGS_ALIASES_FIXTURE,
        )
        return p

    def test_AC1_the_herta_exact_check_passes(self, provider):
        """[AC1] the_herta_(honkai:_star_rail) exact check passes via fixture."""
        result = provider.token_lookup(
            TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_AC2_herta_not_mixed_with_the_herta(self, provider):
        """[AC2] herta_(honkai:_star_rail) doesn't get mixed with the_herta."""
        result_herta = provider.token_lookup(
            TokenLookupRequest(token="herta_(honkai:_star_rail)")
        )
        result_the_herta = provider.token_lookup(
            TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        )

        herta_token = result_herta.candidates[0]["asset_token"]
        the_herta_token = result_the_herta.candidates[0]["asset_token"]
        assert herta_token != the_herta_token
        assert herta_token == "herta_(honkai:_star_rail)"
        assert the_herta_token == "the_herta_(honkai:_star_rail)"

    def test_AC3_category_mismatch_no_token_verified(self, provider):
        """[AC3] Category mismatch → token_verified=false."""
        # purple_hair is category 0 (general), not category 4 (character)
        result = provider.token_lookup(
            TokenLookupRequest(token="purple_hair")
        )
        assert result.status != ProviderStatus.OK
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert "category_mismatch" in result.risk_flags

    def test_AC4_series_mismatch_no_token_verified(self, provider):
        """[AC4] Series mismatch → token_verified=false."""
        result = provider.token_lookup_with_series(
            "nahida_(genshin_impact)",
            expected_series="honkai:_star_rail",
        )
        assert "series_mismatch" in result.risk_flags
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_AC5_alias_chain_normalizes_old_token(self, provider):
        """[AC5] Alias chain normalizes old token to canonical."""
        result = provider.token_lookup(
            TokenLookupRequest(
                token="herta_(unknowable_domain)_(honkai:_star_rail)"
            )
        )
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert "snapshot_stale_alias" in result.risk_flags

    def test_AC6_no_alias_evidence_no_forced_normalization(self, provider):
        """[AC6] No alias evidence → no forced normalization."""
        # herta and nahida are unrelated — no alias relationship
        ar = AliasResolver()
        ar.load_from_dict(SITE_TAGS_ALIASES_FIXTURE)

        is_stale, flags = ar.check_staleness(
            "herta_(honkai:_star_rail)",
            "nahida_(genshin_impact)",
        )
        assert is_stale is False
        assert "no_alias_evidence" in flags

    def test_AC7_snapshot_miss_no_fabrication(self, provider):
        """[AC7] Snapshot miss doesn't call LLM or fabricate token."""
        result = provider.token_lookup(
            TokenLookupRequest(token="nonexistent_character")
        )
        assert result.status == ProviderStatus.MISS
        assert len(result.candidates) == 0
        assert result.evidence_level == EvidenceLevel.E0_NO_EVIDENCE
        assert "snapshot_miss" in result.risk_flags

    def test_AC8_provenance_diagnostics_risk_flags_present(self, provider):
        """[AC8] Provider output includes provenance/diagnostics/risk_flags."""
        result = provider.token_lookup(
            TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        )

        # Provenance
        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True
        assert result.provenance.snapshot_version is not None

        # Diagnostics
        assert result.diagnostics is not None

        # Risk flags
        assert isinstance(result.risk_flags, list)

    def test_AC9_real_data_not_in_tests(self):
        """[AC9] Tests use fixture data, not real site_tags data."""
        # Verify fixture file exists and is < 100KB (real is 360MB)
        fixture_path = os.path.join(
            os.path.dirname(__file__), "fixtures", "site_tags_minimal.py"
        )
        size = os.path.getsize(fixture_path)
        assert size < 100_000, f"Fixture too large ({size} bytes) — may contain real data"

        # Verify provider doesn't hardcode real data paths at construction
        from anima_family.external_asset_resolver.providers.site_tags_provider import (
            SiteTagsSnapshotProvider,
        )
        # Default construction — no paths set, must not auto-load real data
        p = SiteTagsSnapshotProvider()
        assert p.tags_path == ""
        assert p.aliases_path == ""
        # Without paths set, index should not be loaded
        assert p._initialized is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: P0 Case Outputs
# ══════════════════════════════════════════════════════════════════════════════

class TestP0CaseOutputs:
    """Validate P0 case outputs produce correct ProviderResult envelopes."""

    @pytest.fixture
    def provider(self):
        p = SiteTagsSnapshotProvider(snapshot_version="site_tags@test-fixture")
        p.initialize_with_dicts(
            tags=SITE_TAGS_FIXTURE,
            aliases=SITE_TAGS_ALIASES_FIXTURE,
        )
        return p

    def test_p0_the_herta_token_verified(self, provider):
        """P0: the_herta_(honkai:_star_rail) → E2, token_verified."""
        result = provider.token_lookup_with_series(
            "the_herta_(honkai:_star_rail)",
            expected_series="honkai:_star_rail",
        )
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert result.candidates[0]["series_tag"] == "honkai:_star_rail"
        assert result.candidates[0]["post_count"] == 2289

    def test_p0_herta_token_verified(self, provider):
        """P0: herta_(honkai:_star_rail) → E2, distinct from the_herta."""
        result = provider.token_lookup_with_series(
            "herta_(honkai:_star_rail)",
            expected_series="honkai:_star_rail",
        )
        assert result.status == ProviderStatus.OK
        assert result.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert result.candidates[0]["post_count"] == 3364

    def test_p0_stale_alias_resolved(self, provider):
        """P0: old alias 达黑塔-concept → resolved to canonical."""
        result = provider.token_lookup(
            TokenLookupRequest(
                token="herta_(unknowable_domain)_(honkai:_star_rail)"
            )
        )
        assert result.status == ProviderStatus.OK
        assert result.candidates[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert "snapshot_stale_alias" in result.risk_flags

    def test_p0_unknown_character_miss(self, provider):
        """P0: unknown character → miss, snapshot_miss flag."""
        result = provider.token_lookup(
            TokenLookupRequest(token="unknown_character_abc")
        )
        assert result.status == ProviderStatus.MISS
        assert "snapshot_miss" in result.risk_flags

    def test_p0_category_mismatch(self, provider):
        """P0: non-character tag → category_mismatch."""
        result = provider.token_lookup(
            TokenLookupRequest(token="wada_arco")  # category 1 = artist
        )
        assert result.status == ProviderStatus.INVALID_SCHEMA
        assert "category_mismatch" in result.risk_flags

    def test_p0_series_mismatch(self, provider):
        """P0: wrong series → series_mismatch."""
        result = provider.token_lookup_with_series(
            "hakurei_reimu_(touhou)",
            expected_series="genshin_impact",
        )
        assert "series_mismatch" in result.risk_flags
