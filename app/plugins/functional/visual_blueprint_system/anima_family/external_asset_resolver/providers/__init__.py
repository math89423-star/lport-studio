"""
Node R — Provider implementations.

All providers are read-only adapters over external third-party data.
L-Port core never directly imports third-party libraries.
"""

from .base import ResolverProvider
from .empty_provider import EmptyProvider
from .fixture_provider import FixtureProvider
from .site_tags_provider import SiteTagsSnapshotProvider
from .site_tags_index import SiteTagsIndex
from .alias_resolver import AliasResolver
from .live_danbooru_provider import LiveDanbooruProvider
from .freshness_policy import FreshnessPolicy, FreshnessMode, FreshnessInput
from .live_cache import LiveCache
from .gchar_provider import GcharProvider
from .character_index_provider import CharacterIndexProvider
from .artist_dictionary_provider import ArtistDictionaryProvider
from .tag_region_classifier import classify_tags
from .appearance_normalizer import normalize_appearance

__all__ = [
    "ResolverProvider",
    "EmptyProvider",
    "FixtureProvider",
    "SiteTagsSnapshotProvider",
    "SiteTagsIndex",
    "AliasResolver",
    "LiveDanbooruProvider",
    "FreshnessPolicy",
    "FreshnessMode",
    "FreshnessInput",
    "LiveCache",
    "GcharProvider",
    "CharacterIndexProvider",
    "ArtistDictionaryProvider",
    "classify_tags",
    "normalize_appearance",
]
