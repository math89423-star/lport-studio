"""
Node R — ArtistDictionaryProvider.

Reads the Anima-Style-Explorer artist_anchor.jsonl registry and serves
artist lookups via the standard ResolverProvider protocol.

Capabilities:
  NAME_LOOKUP    — find artist by display name / romanized / alias
  TOKEN_LOOKUP   — verify @artist token exists in registry
  FUZZY_SEARCH   — substring search across names and aliases
  CANONICAL_TOKEN — artist @token is the canonical form

Evidence rules:
  User selection / manual @artist → E0 (not from this provider)
  External artist dictionary exact match → E2 (snapshot token verified)
  Dictionary miss → unresolved_artist

C5.1: Artist resolver reuse — this provider plugs into the same
ProviderRouter as character providers. The ResolvedAssetAnchor envelope
is unchanged.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..enums import (
    AssetType,
    ProviderCapability,
    EvidenceLevel,
    ProviderStatus,
    RendererGate,
)
from ..schemas import (
    NameLookupRequest,
    TokenLookupRequest,
    FuzzySearchRequest,
    AppearanceLookupRequest,
    ProviderResult,
    ArtistProfile,
    ArtistSafetySignals,
)
from .base import (
    ResolverProvider,
    ProviderHealth,
    make_provider_result,
    make_miss_result,
)


# ── Safety mapping ──────────────────────────────────────────────────────────

def _nsfw_risk_from_entry(entry: Dict[str, Any]) -> str:
    """Derive nsfw_risk from artist registry entry risks."""
    risks = entry.get("risks", {})
    if not isinstance(risks, dict):
        return "unknown"
    if risks.get("nsfw_association", False):
        return "nsfw"
    # Check if unsuitable_for contains adult content signals
    unsuitable = entry.get("unsuitable_for", {})
    if isinstance(unsuitable, dict):
        genres = unsuitable.get("genres", [])
        if any("nsfw" in g.lower() or "adult" in g.lower() for g in genres):
            return "nsfw"
    return "safe"


def _renderer_gate_from_nsfw_risk(nsfw_risk: str) -> RendererGate:
    """Map nsfw_risk to renderer_gate per AR-19."""
    mapping = {
        "safe": RendererGate.ALLOW,
        "mixed": RendererGate.RESTRICT,
        "nsfw": RendererGate.RESTRICT,
        "forbidden": RendererGate.BLOCK,
        "unknown": RendererGate.RESTRICT,
    }
    return mapping.get(nsfw_risk, RendererGate.RESTRICT)


# ── Provider implementation ──────────────────────────────────────────────────

@dataclass
class ArtistDictionaryProvider:
    """Artist resolver provider backed by the Anima-Style-Explorer registry.

    Loads artist_anchor.jsonl at init time and builds in-memory indexes
    for name lookup, token verification, and fuzzy search.

    No network dependency — the JSONL file is a local snapshot.
    """

    id: str = "artist_dictionary"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.ARTIST})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.NAME_LOOKUP,
        ProviderCapability.TOKEN_LOOKUP,
        ProviderCapability.FUZZY_SEARCH,
        ProviderCapability.CANONICAL_TOKEN,
    })
    is_online: bool = False

    # ── Config ────────────────────────────────────────────────────────────

    registry_path: str = ""
    _entries: List[Dict[str, Any]] = field(default_factory=list, repr=False)
    _name_index: Dict[str, Dict[str, Any]] = field(default_factory=dict, repr=False)
    _token_index: Dict[str, Dict[str, Any]] = field(default_factory=dict, repr=False)
    _loaded: bool = False

    def __post_init__(self):
        """Auto-load registry if path is provided."""
        if self.registry_path and os.path.isfile(self.registry_path):
            self._load_registry()

    def _load_registry(self) -> None:
        """Load and index the artist_anchor.jsonl file."""
        entries: List[Dict[str, Any]] = []
        name_index: Dict[str, Dict[str, Any]] = {}
        token_index: Dict[str, Dict[str, Any]] = {}

        try:
            with open(self.registry_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if entry.get("asset_type") != "artist_anchor":
                        continue

                    entries.append(entry)

                    # Index by display names
                    names = entry.get("names", {})
                    for key in ("display_zh", "display_en", "display_jp", "romanized"):
                        name = names.get(key, "")
                        if name:
                            name_lower = name.strip().lower()
                            if name_lower not in name_index:
                                name_index[name_lower] = entry

                    # Index by aliases
                    aliases = entry.get("aliases", {})
                    for lang_aliases in aliases.values():
                        if isinstance(lang_aliases, list):
                            for alias in lang_aliases:
                                alias_lower = alias.strip().lower()
                                if alias_lower and alias_lower not in name_index:
                                    name_index[alias_lower] = entry

                    # Index by tokens
                    tokens = entry.get("prompt_tokens", {})
                    anima_token = tokens.get("anima_preferred", "")
                    if anima_token:
                        token_index[anima_token.strip()] = entry
                        # Also index without @ prefix
                        if anima_token.startswith("@"):
                            token_index[anima_token[1:].strip()] = entry

                    danbooru_token = tokens.get("danbooru_current", "")
                    if danbooru_token:
                        token_index[danbooru_token.strip()] = entry

                    # Index by asset_id suffix
                    asset_id = entry.get("asset_id", "")
                    if asset_id.startswith("artist."):
                        short_id = asset_id[len("artist."):]
                        if short_id not in name_index:
                            name_index[short_id.lower()] = entry

        except Exception:
            pass

        self._entries = entries
        self._name_index = name_index
        self._token_index = token_index
        self._loaded = True

    # ── Provider Protocol ──────────────────────────────────────────────────

    def healthcheck(self) -> ProviderHealth:
        if not self._loaded:
            return ProviderHealth(
                available=False,
                latency_ms=0.0,
                error_message="registry not loaded",
                details={"entry_count": 0},
            )
        return ProviderHealth(
            available=True,
            latency_ms=0.0,
            details={"entry_count": len(self._entries)},
        )

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Look up artist by name from the registry.

        Matches against display names, romanized names, aliases.
        """
        if not self._loaded:
            return make_miss_result(self.id, source="artist_dictionary_not_loaded")

        candidates: List[Dict[str, Any]] = []
        seen: set[str] = set()

        for name in request.name_candidates:
            name_lower = name.strip().lower()
            entry = self._name_index.get(name_lower)
            if entry and entry.get("asset_id") not in seen:
                seen.add(entry["asset_id"])
                candidates.append(self._entry_to_candidate(entry, match_type="exact"))

        # Also try raw_query
        if not candidates and request.raw_query:
            raw_lower = request.raw_query.strip().lower()
            entry = self._name_index.get(raw_lower)
            if entry:
                candidates.append(self._entry_to_candidate(entry, match_type="exact"))

        if candidates:
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="artist_dictionary",
            )

        return make_miss_result(self.id, source="artist_dictionary")

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Verify @artist token exists in the registry.

        This produces E2_SNAPSHOT_TOKEN_VERIFIED for exact matches.
        """
        if not self._loaded:
            return make_miss_result(self.id, source="artist_dictionary_not_loaded")

        token = request.token.strip()
        entry = self._token_index.get(token)

        # Also try without @ prefix
        if not entry and token.startswith("@"):
            entry = self._token_index.get(token[1:])

        if entry:
            candidate = self._entry_to_candidate(entry, match_type="exact")
            candidate["token"] = self._preferred_token(entry)
            candidate["category"] = "artist"
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                candidates=[candidate],
                source="artist_dictionary",
                snapshot_version="anima_asset_registry_v0.1.1",
            )

        return make_miss_result(self.id, source="artist_dictionary")

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search for artist by name substring.

        Searches across all indexed names and aliases.
        """
        if not self._loaded:
            return make_miss_result(self.id, source="artist_dictionary_not_loaded")

        query = request.query.strip().lower()
        if not query:
            return make_miss_result(self.id, source="artist_dictionary")

        candidates: List[Dict[str, Any]] = []
        seen: set[str] = set()
        max_c = request.max_candidates or 5

        # Exact match first
        exact_entry = self._name_index.get(query)
        if exact_entry:
            seen.add(exact_entry["asset_id"])
            candidates.append(self._entry_to_candidate(exact_entry, match_type="exact"))

        # Substring match on names and aliases
        for name_lower, entry in self._name_index.items():
            if entry["asset_id"] in seen:
                continue
            if len(candidates) >= max_c:
                break
            if query in name_lower:
                seen.add(entry["asset_id"])
                candidates.append(self._entry_to_candidate(entry, match_type="substring"))

        if candidates:
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="artist_dictionary",
            )

        return make_miss_result(self.id, source="artist_dictionary")

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Artist appearance lookup — not applicable, returns miss."""
        return make_miss_result(self.id, source="artist_dictionary")

    # ── Helpers ────────────────────────────────────────────────────────────

    def _preferred_token(self, entry: Dict[str, Any]) -> str:
        """Extract the preferred @artist token from an entry."""
        tokens = entry.get("prompt_tokens", {})
        if isinstance(tokens, dict):
            return tokens.get("anima_preferred", "") or ""
        return ""

    def _display_name(self, entry: Dict[str, Any]) -> str:
        """Extract the best display name from an entry."""
        names = entry.get("names", {})
        if isinstance(names, dict):
            return names.get("display_en", "") or names.get("display_zh", "") or ""
        return ""

    def _entry_to_candidate(
        self, entry: Dict[str, Any], match_type: str = "exact"
    ) -> Dict[str, Any]:
        """Convert a registry entry to a provider candidate dict."""
        nsfw_risk = _nsfw_risk_from_entry(entry)
        return {
            "asset_id": entry.get("asset_id", ""),
            "name": self._display_name(entry),
            "display_name": self._display_name(entry),
            "canonical_token": self._preferred_token(entry),
            "asset_token": self._preferred_token(entry),
            "match_type": match_type,
            "post_count": entry.get("benchmark", {}).get("sample_count", 0) if isinstance(entry.get("benchmark"), dict) else 0,
            "nsfw_risk": nsfw_risk,
            "living_artist_sensitive": entry.get("risks", {}).get("living_artist_sensitive", True) if isinstance(entry.get("risks"), dict) else True,
            "source": "artist_dictionary",
        }

    def build_artist_profile(self, entry: Dict[str, Any]) -> ArtistProfile:
        """Build an ArtistProfile from a registry entry for envelope attachment."""
        nsfw_risk = _nsfw_risk_from_entry(entry)
        gate = _renderer_gate_from_nsfw_risk(nsfw_risk)
        tokens = entry.get("prompt_tokens", {})
        anima_token = tokens.get("anima_preferred", "") if isinstance(tokens, dict) else ""

        return ArtistProfile(
            display_name=self._display_name(entry),
            artist_token=anima_token,
            post_count=entry.get("benchmark", {}).get("sample_count", 0) if isinstance(entry.get("benchmark"), dict) else 0,
            uniqueness_score=None,
            safety_signals=ArtistSafetySignals(
                nsfw_risk=nsfw_risk,
                renderer_gate=gate,
            ),
            source_refs=[entry.get("asset_id", "")],
        )
