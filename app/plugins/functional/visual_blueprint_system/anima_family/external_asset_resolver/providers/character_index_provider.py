"""
Node R — CharacterIndexProvider.

Appearance provider backed by deepghs/character_index snapshot.

Provides:
  - identity_attributes (hair, eyes, face, body)
  - default_outfit_tags (headwear, upper, lower, legwear, footwear, accessories)
  - appearance_from provenance

Does NOT:
  - Participate in token verification (AR-2: appearance is NEVER token evidence)
  - Translate / curate / rate external content
  - Auto-correct appearance tags
  - Handle creative costume conflicts (maid vs default)
  - Download images

Appearance miss:
  - Token resolution is UNAFFECTED
  - identity_attributes = {}, default_outfit_tags = {}
  - risk_flags = ["appearance_missing"]
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..enums import (
    AssetType,
    ProviderCapability,
    ProviderStatus,
    EvidenceLevel,
    Namespace,
)
from ..schemas import (
    ProviderResult,
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
)
from .base import (
    ProviderHealth,
    make_provider_result,
    make_miss_result,
    make_error_result,
)
from .appearance_normalizer import normalize_appearance, appearance_is_empty


# ── Provider ─────────────────────────────────────────────────────────────────

@dataclass
class CharacterIndexProvider:
    """Appearance provider backed by deepghs/character_index.

    Looks up identity_attributes and default_outfit_tags for verified tokens.
    Does NOT do token verification — only appearance lookup.

    Usage:
        provider = CharacterIndexProvider(characters_path="/path/to/characters.json")
        result = provider.appearance_lookup(
            AppearanceLookupRequest(token="the_herta_(honkai:_star_rail)")
        )
        # → identity_attributes + default_outfit_tags with appearance_from provenance
    """

    id: str = "character_index"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.APPEARANCE_LOOKUP,
    })
    is_online: bool = False

    # Path to characters.json (external, NOT in app assets)
    characters_path: str = ""
    snapshot_version: str = "character_index@unknown"

    # Internal
    _index: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    _loaded: bool = False

    def __post_init__(self):
        if self.characters_path and os.path.exists(self.characters_path):
            self._load()

    # ── Load ─────────────────────────────────────────────────────────────

    def _load(self) -> None:
        """Load characters.json into a tag→entry index."""
        if not os.path.isfile(self.characters_path):
            return

        with open(self.characters_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            for entry in data:
                tag = entry.get("tag", "")
                if tag:
                    self._index[tag] = entry
        elif isinstance(data, dict):
            self._index = data

        self._loaded = True

    def load_from_dict(self, data: Dict[str, Dict[str, Any]]) -> None:
        """Load from an in-memory dict (for testing with fixture data).

        Args:
            data: Dict mapping token_name → {core_tags: [...], copyright: ..., ...}
        """
        self._index = dict(data)
        self._loaded = True

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    # ── Health ────────────────────────────────────────────────────────────

    def healthcheck(self) -> ProviderHealth:
        t0 = time.perf_counter()
        return ProviderHealth(
            available=self._loaded,
            latency_ms=(time.perf_counter() - t0) * 1000,
            details={
                "entries": len(self._index),
                "snapshot_version": self.snapshot_version,
            },
        )

    # ── Appearance lookup ─────────────────────────────────────────────────

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Look up appearance attributes for a verified token.

        Returns identity_attributes and default_outfit_tags.
        Appearance is NOT token evidence (AR-2).
        """
        t0 = time.perf_counter()
        token = request.token.strip()

        if not token:
            return make_miss_result(
                self.id, source="character_index",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        if not self._loaded:
            return make_error_result(
                self.id, "character_index not loaded",
                source="character_index",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        entry = self._index.get(token)
        if entry is None:
            return make_provider_result(
                self.id,
                status=ProviderStatus.MISS,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                source="deepghs/character_index",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=["appearance_missing"],
            )

        core_tags = entry.get("core_tags", [])
        if not core_tags:
            return make_provider_result(
                self.id,
                status=ProviderStatus.MISS,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                source="deepghs/character_index",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=["appearance_missing"],
            )

        # Normalize
        appearance = normalize_appearance(core_tags)

        risk_flags: List[str] = []
        if appearance_is_empty(appearance):
            risk_flags.append("appearance_missing")

        return make_provider_result(
            self.id,
            status=ProviderStatus.OK,
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
            candidates=[{
                "token": token,
                "identity_attributes": appearance["identity_attributes"],
                "default_outfit_tags": appearance["default_outfit_tags"],
            }],
            source="deepghs/character_index",
            snapshot_version=self.snapshot_version,
            latency_ms=(time.perf_counter() - t0) * 1000,
            risk_flags=risk_flags,
        )

    # ── Other methods not supported ───────────────────────────────────────

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Name lookup not supported — use site_tags or gchar."""
        return make_miss_result(self.id, source="character_index")

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Token lookup NOT supported — character_index does NOT verify tokens."""
        return make_miss_result(self.id, source="character_index")

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search not supported."""
        return make_miss_result(self.id, source="character_index")
