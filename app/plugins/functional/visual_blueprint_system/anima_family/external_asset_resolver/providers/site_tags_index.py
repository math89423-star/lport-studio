"""
Node R — SiteTagsIndex.

Read-only index over the site_tags snapshot (deepghs/site_tags).
Loads tags.json into a hash map for O(1) exact token lookup.

Category mapping (Danbooru convention):
  0 = general    (not a character)
  1 = artist     (not a character)
  3 = copyright  (series/franchise)
  4 = character  (target category)
  5 = meta       (not a character)

Series extraction: Danbooru convention is `character_name_(series_name)`.
The last `_(...)` group is treated as the series qualifier.

THIS MODULE IS READ-ONLY. It never modifies third-party data.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


# ── Tag entry dataclass ──────────────────────────────────────────────────────

@dataclass
class TagEntry:
    """A single entry from the site_tags snapshot."""
    name: str = ""
    category: int = 0
    post_count: int = 0
    is_deprecated: bool = False
    # extracted series (from `_(series)` suffix)
    extracted_series: str = ""


# ── Series extraction ────────────────────────────────────────────────────────

# Matches the last `_(...)` group in a Danbooru tag name.
# e.g. "the_herta_(honkai:_star_rail)" → "honkai:_star_rail"
#      "herta_(puppet)_(honkai:_star_rail)" → "honkai:_star_rail"
_SERIES_PATTERN = re.compile(r"_\(([^)]+)\)$")


def extract_series_from_token(token: str) -> str:
    """Extract the series/copyright qualifier from a Danbooru token name.

    Returns empty string if no parenthesized suffix is found.
    """
    m = _SERIES_PATTERN.search(token)
    return m.group(1) if m else ""


def extract_base_name(token: str) -> str:
    """Remove the last `_(...)` suffix to get the character base name.

    "the_herta_(honkai:_star_rail)" → "the_herta"
    "herta_(puppet)_(honkai:_star_rail)" → "herta_(puppet)"
    """
    m = _SERIES_PATTERN.search(token)
    return token[:m.start()] if m else token


# ── Index ────────────────────────────────────────────────────────────────────

class SiteTagsIndex:
    """Read-only index over the deepghs/site_tags tags.json snapshot.

    Builds an O(1) hash map from token name to TagEntry.
    Supports exact lookup, category validation, and series inference.
    """

    def __init__(self):
        self._index: Dict[str, TagEntry] = {}
        self._loaded: bool = False
        self._source_path: str = ""
        self._total_tags: int = 0
        self._character_tags: int = 0
        self._snapshot_version: Optional[str] = None

    # ── Properties ────────────────────────────────────────────────────────

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def total_tags(self) -> int:
        return self._total_tags

    @property
    def character_count(self) -> int:
        return self._character_tags

    @property
    def snapshot_version(self) -> Optional[str]:
        return self._snapshot_version

    # ── Load ──────────────────────────────────────────────────────────────

    def load(self, data_path: str) -> None:
        """Load and index a site_tags tags.json file.

        Args:
            data_path: Absolute path to tags.json (or a directory containing it).

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the file is not a valid tags.json list.
        """
        # Resolve path — accept directory or file
        if os.path.isdir(data_path):
            file_path = os.path.join(data_path, "tags.json")
        else:
            file_path = data_path

        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"site_tags tags.json not found: {file_path}")

        self._source_path = file_path

        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, list):
            raise ValueError(f"tags.json must be a list, got {type(data).__name__}")

        self._total_tags = len(data)
        self._index.clear()
        char_count = 0

        for entry in data:
            name = entry.get("name", "")
            if not name:
                continue
            category = entry.get("category", 0)
            series = extract_series_from_token(name) if category == 4 else ""

            tag = TagEntry(
                name=name,
                category=category,
                post_count=entry.get("post_count", 0),
                is_deprecated=entry.get("is_deprecated", False),
                extracted_series=series,
            )
            self._index[name] = tag
            if category == 4:
                char_count += 1

        self._character_tags = char_count
        self._loaded = True

    def load_from_dict(self, data: Dict[str, Dict[str, Any]]) -> None:
        """Load index from a prepared dict (for testing with fixture data).

        Args:
            data: Dict mapping token_name → {category, post_count, is_deprecated, ...}
        """
        self._index.clear()
        char_count = 0

        for name, entry in data.items():
            category = entry.get("category", 0)
            series = extract_series_from_token(name) if category == 4 else ""

            tag = TagEntry(
                name=name,
                category=category,
                post_count=entry.get("post_count", 0),
                is_deprecated=entry.get("is_deprecated", False),
                extracted_series=series,
            )
            self._index[name] = tag
            if category == 4:
                char_count += 1

        self._total_tags = len(data)
        self._character_tags = char_count
        self._loaded = True
        self._source_path = "<fixture>"

    # ── Queries ───────────────────────────────────────────────────────────

    def exact_lookup(self, token: str) -> Optional[TagEntry]:
        """Exact token lookup. O(1).

        Returns TagEntry or None.
        """
        return self._index.get(token)

    def exists(self, token: str) -> bool:
        """Check if token exists in the snapshot."""
        return token in self._index

    def get_category(self, token: str) -> Optional[int]:
        """Get the category of a token, or None if not found."""
        entry = self._index.get(token)
        return entry.category if entry else None

    def is_character(self, token: str) -> bool:
        """Check if token is a character tag (category == 4)."""
        entry = self._index.get(token)
        return entry is not None and entry.category == 4

    def get_series(self, token: str) -> str:
        """Get the extracted series for a token, or empty string."""
        entry = self._index.get(token)
        return entry.extracted_series if entry else ""

    def get_post_count(self, token: str) -> int:
        """Get post count for a token, or 0 if not found."""
        entry = self._index.get(token)
        return entry.post_count if entry else 0

    # ── Validation ────────────────────────────────────────────────────────

    def validate_token(
        self,
        token: str,
        *,
        expected_category: int = 4,
        expected_series: Optional[str] = None,
    ) -> Tuple[bool, List[str]]:
        """Validate a token against category and series constraints.

        Returns (is_valid, risk_flags).
        """
        entry = self._index.get(token)
        risk_flags: List[str] = []

        if entry is None:
            return False, ["snapshot_miss"]

        # Category check
        if entry.category != expected_category:
            risk_flags.append("category_mismatch")
            return False, risk_flags

        # Series check (only when caller provides expectation)
        if expected_series and entry.extracted_series:
            if entry.extracted_series != expected_series:
                risk_flags.append("series_mismatch")
                return False, risk_flags

        # Deprecated check — deprecated tags are stale
        if entry.is_deprecated:
            risk_flags.append("snapshot_stale_alias")

        return True, risk_flags

    # ── Search ────────────────────────────────────────────────────────────

    def search_by_prefix(self, prefix: str, max_results: int = 10) -> List[TagEntry]:
        """Search for tags starting with the given prefix (case-insensitive)."""
        results = []
        prefix_lower = prefix.lower()
        for name, entry in self._index.items():
            if name.lower().startswith(prefix_lower):
                results.append(entry)
                if len(results) >= max_results:
                    break
        return results

    def search_by_substring(
        self, substring: str, *, max_results: int = 10, character_only: bool = True
    ) -> List[TagEntry]:
        """Search for tags containing the substring (case-insensitive)."""
        results = []
        sub_lower = substring.lower()
        for name, entry in self._index.items():
            if sub_lower in name.lower():
                if not character_only or entry.category == 4:
                    results.append(entry)
                if len(results) >= max_results:
                    break
        return results

    def find_characters_by_series(self, series: str) -> List[TagEntry]:
        """Find all character tags with the given extracted series."""
        results = []
        for entry in self._index.values():
            if entry.category == 4 and entry.extracted_series == series:
                results.append(entry)
        return results
