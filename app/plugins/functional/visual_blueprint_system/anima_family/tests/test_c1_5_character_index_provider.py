"""
C1.5 — character_index appearance provider tests.

Tests cover:
  - TagRegionClassifier: hair/eyes/face/body + headwear/upper/lower/legwear/footwear/accessories
  - AppearanceNormalizer: dedup, empty detection
  - CharacterIndexProvider: appearance_lookup, miss, appearance_missing flag
  - appearance is NEVER token evidence
  - token_verified unaffected by appearance miss

Blueprint C1.5 acceptance checklist:
  [ ] verified token + appearance miss still resolved_exact
  [ ] appearance_missing risk flag recorded
  [ ] appearance_from provenance present
  [ ] default_outfit_tags only for C3 use
  [ ] Node R doesn't delete creative_context (maid outfit etc.)
  [ ] Appearance match doesn't upgrade E2 to E4
  [ ] No image download, no bundled big data

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c1_5_character_index_provider.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
)
from anima_family.external_asset_resolver.schemas import (
    AppearanceLookupRequest,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
)
from anima_family.external_asset_resolver.providers.tag_region_classifier import (
    classify_tags,
    _match_any,
)
from anima_family.external_asset_resolver.providers.appearance_normalizer import (
    normalize_appearance,
    appearance_is_empty,
)
from anima_family.external_asset_resolver.providers.character_index_provider import (
    CharacterIndexProvider,
)


# ── Test fixture data ────────────────────────────────────────────────────────

CHARACTER_INDEX_FIXTURE = {
    "the_herta_(honkai:_star_rail)": {
        "tag": "the_herta_(honkai:_star_rail)",
        "copyright": "honkai:_star_rail",
        "core_tags": [
            "hat", "long_hair", "purple_eyes", "black_headwear",
            "witch_hat", "brown_hair", "very_long_hair", "breasts",
        ],
        "gender": {"boy": 0.0, "girl": 1.0},
        "post_count": 318,
    },
    "herta_(honkai:_star_rail)": {
        "tag": "herta_(honkai:_star_rail)",
        "copyright": "honkai:_star_rail",
        "core_tags": [
            "long_hair", "purple_eyes", "brown_hair",
            "hair_flower", "hat", "beret", "black_headwear",
            "hair_ornament", "very_long_hair", "hair_intakes",
        ],
        "gender": {"boy": 0.0, "girl": 0.99},
        "post_count": 501,
    },
    "hatsune_miku": {
        "tag": "hatsune_miku",
        "copyright": "vocaloid",
        "core_tags": [
            "long_hair", "twintails", "very_long_hair",
            "aqua_hair", "aqua_eyes",
        ],
        "gender": {"boy": 0.0, "girl": 0.9974},
        "post_count": 90398,
    },
    # Entry with no core_tags (edge case)
    "empty_character": {
        "tag": "empty_character",
        "copyright": "test",
        "core_tags": [],
        "post_count": 0,
    },
    # Entry with outfit-heavy tags
    "school_girl_example": {
        "tag": "school_girl_example",
        "copyright": "original",
        "core_tags": [
            "long_hair", "brown_eyes",
            "school_uniform", "pleated_skirt", "thighhighs",
            "loafers", "ribbon", "necktie",
        ],
        "post_count": 100,
    },
}


# ══════════════════════════════════════════════════════════════════════════════
# Test: Tag Region Classifier
# ══════════════════════════════════════════════════════════════════════════════

class TestTagRegionClassifier:
    """Tests for classify_tags — deterministic tag classification."""

    def test_classify_hair_tags(self):
        """Hair-related tags classified into identity.hair."""
        identity, outfit = classify_tags(["brown_hair", "long_hair", "twintails", "ahoge"])
        assert "brown_hair" in identity["hair"]
        assert "long_hair" in identity["hair"]
        assert "twintails" in identity["hair"]
        assert "ahoge" in identity["hair"]

    def test_classify_eye_tags(self):
        """Eye-related tags classified into identity.eyes."""
        identity, outfit = classify_tags(["purple_eyes", "blue_eyes", "heterochromia"])
        assert "purple_eyes" in identity["eyes"]
        assert "blue_eyes" in identity["eyes"]
        assert "heterochromia" in identity["eyes"]

    def test_classify_face_tags(self):
        """Face-related tags classified into identity.face."""
        identity, outfit = classify_tags(["fang", "glasses", "blush", "freckles"])
        assert "fang" in identity["face"]
        assert "glasses" in identity["face"]
        assert "blush" in identity["face"]

    def test_classify_body_tags(self):
        """Body-related tags classified into identity.body."""
        identity, outfit = classify_tags(["breasts", "cat_ears", "horns", "halo"])
        assert "breasts" in identity["body"]
        assert "cat_ears" in identity["body"]
        assert "horns" in identity["body"]
        assert "halo" in identity["body"]

    def test_classify_headwear_tags(self):
        """Headwear tags classified into outfit."""
        identity, outfit = classify_tags(["witch_hat", "beret", "ribbon", "crown"])
        assert "witch_hat" in outfit["headwear"]
        assert "beret" in outfit["headwear"]
        assert "ribbon" in outfit["headwear"]
        assert "crown" in outfit["headwear"]

    def test_classify_upper_tags(self):
        """Upper body outfit tags classified."""
        identity, outfit = classify_tags(["school_uniform", "dress", "jacket"])
        assert "school_uniform" in outfit["upper"]
        assert "dress" in outfit["upper"]
        assert "jacket" in outfit["upper"]

    def test_classify_lower_tags(self):
        """Lower body outfit tags classified."""
        identity, outfit = classify_tags(["pleated_skirt", "shorts", "jeans"])
        assert "pleated_skirt" in outfit["lower"]
        assert "shorts" in outfit["lower"]

    def test_classify_legwear_tags(self):
        """Legwear tags classified."""
        identity, outfit = classify_tags(["thighhighs", "pantyhose", "socks"])
        assert "thighhighs" in outfit["legwear"]
        assert "pantyhose" in outfit["legwear"]
        assert "socks" in outfit["legwear"]

    def test_classify_footwear_tags(self):
        """Footwear tags classified."""
        identity, outfit = classify_tags(["boots", "loafers", "high_heels"])
        assert "boots" in outfit["footwear"]
        assert "loafers" in outfit["footwear"]

    def test_classify_accessories_tags(self):
        """Accessory tags classified."""
        identity, outfit = classify_tags(["necklace", "bracelet", "earrings"])
        assert "necklace" in outfit["accessories"]
        assert "bracelet" in outfit["accessories"]
        assert "earrings" in outfit["accessories"]

    def test_empty_tags(self):
        """Empty tag list produces empty classifications."""
        identity, outfit = classify_tags([])
        for cat in identity.values():
            assert cat == []
        for cat in outfit.values():
            assert cat == []

    def test_unclassified_tags_silently_dropped(self):
        """Tags that don't match any category are silently dropped."""
        identity, outfit = classify_tags(["solo", "simple_background", "looking_at_viewer"])
        # All categories should be empty
        all_cats = list(identity.values()) + list(outfit.values())
        assert all(len(c) == 0 for c in all_cats)


# ══════════════════════════════════════════════════════════════════════════════
# Test: Appearance Normalizer
# ══════════════════════════════════════════════════════════════════════════════

class TestAppearanceNormalizer:
    """Tests for normalize_appearance and appearance_is_empty."""

    def test_normalize_herta(self):
        """Normalize the_herta core_tags into structured appearance."""
        tags = ["hat", "long_hair", "purple_eyes", "witch_hat",
                "brown_hair", "very_long_hair", "breasts"]
        result = normalize_appearance(tags)

        identity = result["identity_attributes"]
        assert "long_hair" in identity["hair"]
        assert "brown_hair" in identity["hair"]
        assert "purple_eyes" in identity["eyes"]
        assert "breasts" in identity["body"]

        outfit = result["default_outfit_tags"]
        assert "hat" in outfit["headwear"]
        assert "witch_hat" in outfit["headwear"]

    def test_deduplication(self):
        """Duplicate tags within same category are removed."""
        identity, outfit = classify_tags(["brown_hair", "brown_hair", "purple_eyes", "purple_eyes"])
        result = normalize_appearance(["brown_hair", "brown_hair", "purple_eyes", "purple_eyes"])
        assert len(result["identity_attributes"]["hair"]) == 1

    def test_appearance_is_empty_true(self):
        """Empty appearance detected."""
        assert appearance_is_empty({
            "identity_attributes": {"hair": [], "eyes": [], "face": [], "body": []},
            "default_outfit_tags": {"headwear": [], "upper": [], "lower": [],
                                     "legwear": [], "footwear": [], "accessories": []},
        }) is True

    def test_appearance_is_empty_false(self):
        """Non-empty appearance detected."""
        appearance = normalize_appearance(["brown_hair"])
        assert appearance_is_empty(appearance) is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: CharacterIndexProvider
# ══════════════════════════════════════════════════════════════════════════════

class TestCharacterIndexProvider:
    """Tests for CharacterIndexProvider — appearance lookup."""

    @pytest.fixture
    def provider(self):
        """Provider initialized with fixture data."""
        p = CharacterIndexProvider(snapshot_version="character_index@test-fixture")
        p.load_from_dict(CHARACTER_INDEX_FIXTURE)
        return p

    def test_loaded(self, provider):
        """Provider loads fixture data."""
        assert provider.is_loaded

    def test_appearance_lookup_hit(self, provider):
        """Appearance lookup returns identity + outfit for known token."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.status == ProviderStatus.OK
        assert len(result.candidates) == 1

        identity = result.candidates[0]["identity_attributes"]
        assert len(identity["hair"]) > 0
        assert len(identity["eyes"]) > 0

        outfit = result.candidates[0]["default_outfit_tags"]
        assert len(outfit["headwear"]) > 0

    def test_appearance_lookup_miss(self, provider):
        """Unknown token returns miss with appearance_missing flag."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="nonexistent_character")
        )
        assert result.status == ProviderStatus.MISS
        assert "appearance_missing" in result.risk_flags

    def test_appearance_lookup_empty_token(self, provider):
        """Empty token returns miss."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="")
        )
        assert result.status == ProviderStatus.MISS

    def test_appearance_lookup_empty_core_tags(self, provider):
        """Character with no core_tags returns miss."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="empty_character")
        )
        assert result.status == ProviderStatus.MISS
        assert "appearance_missing" in result.risk_flags

    def test_appearance_evidence_is_e1_at_best(self, provider):
        """Appearance data is E1 at best — NEVER E2+."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert result.evidence_level != EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

    def test_token_lookup_not_supported(self, provider):
        """CharacterIndexProvider does NOT verify tokens."""
        result = provider.token_lookup(
            TokenLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        assert result.status == ProviderStatus.MISS

    def test_name_lookup_not_supported(self, provider):
        """Name lookup not supported."""
        result = provider.name_lookup(NameLookupRequest())
        assert result.status == ProviderStatus.MISS

    def test_fuzzy_search_not_supported(self, provider):
        """Fuzzy search not supported."""
        result = provider.fuzzy_search(FuzzySearchRequest())
        assert result.status == ProviderStatus.MISS

    def test_capabilities_appearance_only(self, provider):
        """Only APPEARANCE_LOOKUP capability."""
        assert ProviderCapability.APPEARANCE_LOOKUP in provider.capabilities
        assert ProviderCapability.CANONICAL_TOKEN not in provider.capabilities
        assert ProviderCapability.TOKEN_LOOKUP not in provider.capabilities

    def test_provenance_appearance_from(self, provider):
        """Provenance records source as deepghs/character_index."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="hatsune_miku")
        )
        assert result.provenance.source == "deepghs/character_index"
        assert result.provenance.not_lport_owned_data is True
        assert result.provenance.third_party_data is True
        assert result.provenance.snapshot_version == "character_index@test-fixture"

    def test_diagnostics_present(self, provider):
        """Diagnostics include latency."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="hatsune_miku")
        )
        assert result.diagnostics is not None
        assert result.diagnostics.latency_ms >= 0

    # ── Outfit tags for C3 ──────────────────────────────────────────────

    def test_school_girl_outfit_classified(self, provider):
        """Outfit tags from character_index properly classified for C3 use."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="school_girl_example")
        )
        assert result.status == ProviderStatus.OK

        outfit = result.candidates[0]["default_outfit_tags"]
        assert "school_uniform" in outfit["upper"]
        assert "pleated_skirt" in outfit["lower"]
        assert "thighhighs" in outfit["legwear"]
        assert "loafers" in outfit["footwear"]

    # ── No image download ────────────────────────────────────────────────

    def test_no_image_urls_in_provider(self):
        """Provider code contains no image download logic."""
        import inspect
        src = inspect.getsource(CharacterIndexProvider)
        assert "download" not in src.lower()
        assert "image" not in src.lower()
        assert "fetch" not in src.lower()


# ══════════════════════════════════════════════════════════════════════════════
# Test: Blueprint C1.5 Acceptance Checklist
# ══════════════════════════════════════════════════════════════════════════════

class TestBlueprintAcceptanceC1_5:
    """Direct mapping to blueprint C1.5 acceptance checklist."""

    @pytest.fixture
    def provider(self):
        p = CharacterIndexProvider(snapshot_version="character_index@test-fixture")
        p.load_from_dict(CHARACTER_INDEX_FIXTURE)
        return p

    def test_AC1_verified_token_appearance_miss_still_resolved(self):
        """[AC1] verified token + appearance miss still resolved_exact.

        Appearance miss does NOT change token resolution status.
        The resolver decides resolution_status — this provider just returns data.
        """
        # Appearance miss for a verified token
        p = CharacterIndexProvider(snapshot_version="test")
        p.load_from_dict(CHARACTER_INDEX_FIXTURE)
        result = p.appearance_lookup(
            AppearanceLookupRequest(token="nonexistent_character")
        )
        # Provider reports miss — resolver still proceeds with verified token
        assert result.status == ProviderStatus.MISS
        assert "appearance_missing" in result.risk_flags

    def test_AC2_appearance_missing_recorded(self, provider):
        """[AC2] appearance_missing risk flag recorded."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="nonexistent")
        )
        assert "appearance_missing" in result.risk_flags

    def test_AC3_appearance_from_provenance(self, provider):
        """[AC3] appearance_from provenance exists."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="hatsune_miku")
        )
        assert result.provenance.source == "deepghs/character_index"
        assert result.provenance.not_lport_owned_data is True

    def test_AC4_default_outfit_for_c3(self, provider):
        """[AC4] default_outfit_tags only for C3 stage — provider doesn't consume them."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        outfit = result.candidates[0]["default_outfit_tags"]
        # Outfit data is present and structured — C3 will consume it
        assert isinstance(outfit, dict)
        assert set(outfit.keys()) == {
            "headwear", "upper", "lower", "legwear", "footwear", "accessories"
        }

    def test_AC5_provider_no_creative_removal(self, provider):
        """[AC5] Provider doesn't delete creative context.

        The appearance provider doesn't handle creative_context at all.
        It only returns raw tags — no filtering, no deletion.
        """
        # Verify provider code doesn't contain any tag filtering/removal logic
        import inspect
        src = inspect.getsource(CharacterIndexProvider)
        assert "delete" not in src.lower()
        assert "remove" not in src.lower()
        assert "filter" not in src.lower()
        assert "creative_context" not in src.lower()

    def test_AC6_appearance_no_evidence_upgrade(self, provider):
        """[AC6] Appearance match doesn't upgrade E2 to E4."""
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        # Evidence is E1 at best — appearance NEVER upgrades token evidence
        assert result.evidence_level == EvidenceLevel.E1_NAME_ONLY
        assert result.evidence_level != EvidenceLevel.E4_MULTI_SOURCE_VERIFIED

    def test_AC7_no_bundled_big_data(self):
        """[AC7] No big data bundled in app assets.

        Provider accepts characters_path at construction — no hardcoded path.
        """
        p = CharacterIndexProvider()
        assert p.characters_path == ""
        assert p._loaded is False
