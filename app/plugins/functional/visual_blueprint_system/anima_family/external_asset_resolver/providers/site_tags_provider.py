"""
Node R — SiteTagsSnapshotProvider.

Offline canonical token verifier using the deepghs/site_tags snapshot.

This is the PRIMARY token verifier for Node R. It produces E2 evidence.
Only this provider (and Live Danbooru) can set token_verified=true.

Features:
  - Exact token existence check (must exist in snapshot)
  - Category validation (must be category 4 = character)
  - Series/copyright validation (must match expected series)
  - Alias chain resolution (old → canonical token)
  - Post count metadata

Does NOT:
  - Call LLM
  - Fabricate tokens
  - Download images
  - Assess character appearance
  - Make age judgments

Path convention:
  Real data: third/external_sources/character_provider_probe/deepghs_site_tags/danbooru.donmai.us/
  Test data: anima_family/tests/fixtures/ (minimal synthetic data)
"""

from __future__ import annotations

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
    TokenFormat,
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
from .site_tags_index import SiteTagsIndex, TagEntry
from .alias_resolver import AliasResolver


# ── Provider ─────────────────────────────────────────────────────────────────

@dataclass
class SiteTagsSnapshotProvider:
    """Offline token verifier backed by deepghs/site_tags snapshot.

    The canonical source for E2 token verification in Node R.
    All token_verified=true must pass through this provider or Live Danbooru.

    Usage:
        provider = SiteTagsSnapshotProvider(
            tags_path="/path/to/tags.json",
            aliases_path="/path/to/tag_aliases.parquet",  # optional
            snapshot_version="site_tags@2025-03-15",
        )
    """

    id: str = "site_tags_snapshot"
    asset_types: set[AssetType] = field(default_factory=lambda: {AssetType.CHARACTER})
    capabilities: set[ProviderCapability] = field(default_factory=lambda: {
        ProviderCapability.NAME_LOOKUP,
        ProviderCapability.TOKEN_LOOKUP,
        ProviderCapability.FUZZY_SEARCH,
        ProviderCapability.CANONICAL_TOKEN,
        ProviderCapability.DISAMBIGUATION,
    })
    is_online: bool = False

    # Paths to external data (NOT in app assets)
    tags_path: str = ""
    aliases_path: str = ""
    snapshot_version: str = "site_tags@unknown"

    # Internal state
    _index: SiteTagsIndex = field(default_factory=SiteTagsIndex)
    _aliases: AliasResolver = field(default_factory=AliasResolver)
    _initialized: bool = False

    def __post_init__(self):
        # Auto-initialize if paths were provided at construction time
        if self.tags_path and not self._initialized:
            self._init_from_paths()

    # ── Initialization ────────────────────────────────────────────────────

    def _init_from_paths(self) -> None:
        """Load index and optional aliases from filesystem paths."""
        if os.path.exists(self.tags_path):
            self._index.load(self.tags_path)

        if self.aliases_path and os.path.exists(self.aliases_path):
            self._aliases.load_parquet(self.aliases_path)

        self._initialized = True

    def initialize_with_dicts(
        self,
        tags: Dict[str, Dict[str, Any]],
        aliases: Optional[Dict[str, str]] = None,
    ) -> None:
        """Initialize with in-memory dicts (for testing with fixture data).

        Args:
            tags: Dict mapping token_name → {category, post_count, ...}
            aliases: Optional dict mapping alias → canonical_tag.
        """
        self._index.load_from_dict(tags)
        if aliases:
            self._aliases.load_from_dict(aliases)
        self._initialized = True

    def ensure_initialized(self) -> None:
        """Lazy initialization if not yet loaded."""
        if not self._initialized:
            self._init_from_paths()

    # ── Health ────────────────────────────────────────────────────────────

    def healthcheck(self) -> ProviderHealth:
        t0 = time.perf_counter()
        self.ensure_initialized()
        latency_ms = (time.perf_counter() - t0) * 1000

        if not self._index.is_loaded:
            return ProviderHealth(
                available=False,
                latency_ms=latency_ms,
                error_message="site_tags index not loaded",
                details={"initialized": self._initialized},
            )

        return ProviderHealth(
            available=True,
            latency_ms=latency_ms,
            details={
                "total_tags": self._index.total_tags,
                "character_tags": self._index.character_count,
                "aliases_loaded": self._aliases.is_loaded,
                "total_aliases": self._aliases.total_aliases,
                "snapshot_version": self.snapshot_version,
            },
        )

    # ── Token lookup (E2) ─────────────────────────────────────────────────

    def token_lookup(self, request: TokenLookupRequest) -> ProviderResult:
        """Verify a canonical token via exact snapshot check.

        This is the ONLY provider method that can produce E2 evidence.

        Validation chain:
          1. Exact token exists in tags.json → pass
          2. Category == 4 (character) → pass
          3. Series/copyright matches (if provided) → pass
          4. Alias resolution for stale/deprecated tokens

        Returns E2 on success, miss on failure.
        """
        t0 = time.perf_counter()
        self.ensure_initialized()

        token = request.token.strip()
        if not token:
            return make_miss_result(
                self.id, source="site_tags_snapshot",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        risk_flags: List[str] = []
        final_token = token
        candidates: List[Dict[str, Any]] = []

        # Step 1: Exact lookup
        entry = self._index.exact_lookup(token)

        if entry is None:
            # Step 1b: Try alias resolution
            resolved, is_alias = self._aliases.resolve(token)
            if is_alias:
                risk_flags.append("snapshot_stale_alias")
                final_token = resolved
                entry = self._index.exact_lookup(resolved)

        if entry is None:
            # Still not found — genuine miss
            return make_provider_result(
                self.id,
                status=ProviderStatus.MISS,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=["snapshot_miss"],
            )

        # Step 2: Category validation
        if entry.category != 4:
            candidates.append({
                "token": entry.name,
                "category": entry.category,
                "post_count": entry.post_count,
                "match_type": "exact",
            })
            return make_provider_result(
                self.id,
                status=ProviderStatus.INVALID_SCHEMA,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=risk_flags + ["category_mismatch"],
            )

        # Build candidate
        candidate = {
            "asset_token": entry.name,
            "category": "character",
            "series_tag": entry.extracted_series,
            "post_count": entry.post_count,
            "score": 1.0,
            "risk_flags": list(risk_flags),
        }
        candidates.append(candidate)

        # Step 3: Series validation (if caller provides expected series)
        # This is checked in fuzzy_search/name_lookup context, not in bare token_lookup.
        # Bare token_lookup only validates category. Series validation happens
        # when the caller combines name_lookup + token_lookup results.

        # Determine evidence level
        evidence_level = EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

        return make_provider_result(
            self.id,
            status=ProviderStatus.OK,
            evidence_level=evidence_level,
            candidates=candidates,
            source="site_tags_snapshot",
            snapshot_version=self.snapshot_version,
            latency_ms=(time.perf_counter() - t0) * 1000,
            risk_flags=risk_flags,
        )

    def token_lookup_with_series(
        self, token: str, expected_series: Optional[str] = None
    ) -> ProviderResult:
        """Variant of token_lookup that also validates series/copyright.

        Used when the resolver has a series hint from name_lookup.
        """
        t0 = time.perf_counter()
        self.ensure_initialized()

        token = token.strip()
        if not token:
            return make_miss_result(
                self.id, source="site_tags_snapshot",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        risk_flags: List[str] = []
        final_token = token

        # Exact lookup or alias
        entry = self._index.exact_lookup(token)
        if entry is None:
            resolved, is_alias = self._aliases.resolve(token)
            if is_alias:
                risk_flags.append("snapshot_stale_alias")
                final_token = resolved
                entry = self._index.exact_lookup(resolved)

        if entry is None:
            return make_provider_result(
                self.id,
                status=ProviderStatus.MISS,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=["snapshot_miss"],
            )

        # Category check
        if entry.category != 4:
            return make_provider_result(
                self.id,
                status=ProviderStatus.INVALID_SCHEMA,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=[{
                    "asset_token": entry.name,
                    "category": entry.category,
                    "post_count": entry.post_count,
                }],
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=risk_flags + ["category_mismatch"],
            )

        # Series check
        if expected_series and entry.extracted_series:
            if entry.extracted_series != expected_series:
                risk_flags.append("series_mismatch")
                return make_provider_result(
                    self.id,
                    status=ProviderStatus.OK,
                    evidence_level=EvidenceLevel.E1_NAME_ONLY,
                    candidates=[{
                        "asset_token": entry.name,
                        "category": "character",
                        "series_tag": entry.extracted_series,
                        "post_count": entry.post_count,
                        "score": 0.5,
                        "risk_flags": list(risk_flags),
                    }],
                    source="site_tags_snapshot",
                    snapshot_version=self.snapshot_version,
                    latency_ms=(time.perf_counter() - t0) * 1000,
                    risk_flags=risk_flags,
                )

        # All validations passed → E2
        evidence_level = EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED

        return make_provider_result(
            self.id,
            status=ProviderStatus.OK,
            evidence_level=evidence_level,
            candidates=[{
                "asset_token": final_token,
                "category": "character",
                "series_tag": entry.extracted_series,
                "post_count": entry.post_count,
                "score": 1.0,
                "risk_flags": list(risk_flags),
            }],
            source="site_tags_snapshot",
            snapshot_version=self.snapshot_version,
            latency_ms=(time.perf_counter() - t0) * 1000,
            risk_flags=risk_flags,
        )

    # ── Name lookup (E1) ──────────────────────────────────────────────────

    def name_lookup(self, request: NameLookupRequest) -> ProviderResult:
        """Look up character candidates by name in the site_tags index.

        Returns E1 at best — name matching is NOT token verification.
        """
        t0 = time.perf_counter()
        self.ensure_initialized()

        candidates: List[Dict[str, Any]] = []
        seen: set = set()

        for name in request.name_candidates:
            # Try exact match first
            entry = self._index.exact_lookup(name)
            if entry and entry.category == 4 and entry.name not in seen:
                seen.add(entry.name)
                candidates.append({
                    "name": name,
                    "asset_token": entry.name,
                    "series_tag": entry.extracted_series,
                    "post_count": entry.post_count,
                    "match_type": "exact",
                    "score": 1.0,
                })

            # Try substring match for names not found exactly
            if not entry:
                matches = self._index.search_by_substring(
                    name, max_results=3, character_only=True
                )
                for m in matches:
                    if m.name not in seen:
                        seen.add(m.name)
                        candidates.append({
                            "name": name,
                            "asset_token": m.name,
                            "series_tag": m.extracted_series,
                            "post_count": m.post_count,
                            "match_type": "substring",
                            "score": 0.7,
                        })

        # Also try raw_query
        if not candidates and request.raw_query:
            entry = self._index.exact_lookup(request.raw_query)
            if entry and entry.category == 4 and entry.name not in seen:
                seen.add(entry.name)
                candidates.append({
                    "name": request.raw_query,
                    "asset_token": entry.name,
                    "series_tag": entry.extracted_series,
                    "post_count": entry.post_count,
                    "match_type": "exact",
                    "score": 1.0,
                })

            # Substring search on raw_query
            if not candidates:
                matches = self._index.search_by_substring(
                    request.raw_query, max_results=5, character_only=True
                )
                for m in matches:
                    if m.name not in seen:
                        seen.add(m.name)
                        candidates.append({
                            "name": request.raw_query,
                            "asset_token": m.name,
                            "series_tag": m.extracted_series,
                            "post_count": m.post_count,
                            "match_type": "substring",
                            "score": 0.6,
                        })

        if candidates:
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates,
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        return make_miss_result(
            self.id,
            source="site_tags_snapshot",
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    # ── Fuzzy search (E1) ─────────────────────────────────────────────────

    def fuzzy_search(self, request: FuzzySearchRequest) -> ProviderResult:
        """Fuzzy search for character disambiguation / typo correction.

        Returns E1 at best. Never produces token_verified=true.
        """
        t0 = time.perf_counter()
        self.ensure_initialized()

        query = request.query.strip()
        if not query:
            return make_miss_result(
                self.id, source="site_tags_snapshot",
                latency_ms=(time.perf_counter() - t0) * 1000,
            )

        candidates: List[Dict[str, Any]] = []
        seen: set = set()

        # Exact match
        entry = self._index.exact_lookup(query)
        if entry and entry.category == 4 and entry.name not in seen:
            seen.add(entry.name)
            candidates.append({
                "name": query,
                "asset_token": entry.name,
                "series_tag": entry.extracted_series,
                "post_count": entry.post_count,
                "match_score": 100,
                "match_type": "exact",
                "risk_flags": [],
            })

        # Alias match
        resolved, is_alias = self._aliases.resolve(query)
        if is_alias:
            alias_entry = self._index.exact_lookup(resolved)
            if alias_entry and alias_entry.category == 4 and alias_entry.name not in seen:
                seen.add(alias_entry.name)
                candidates.append({
                    "name": query,
                    "original_query": query,
                    "asset_token": alias_entry.name,
                    "series_tag": alias_entry.extracted_series,
                    "post_count": alias_entry.post_count,
                    "match_score": 95,
                    "match_type": "alias_resolved",
                    "risk_flags": ["snapshot_stale_alias"],
                })

        # Substring search
        substring_matches = self._index.search_by_substring(
            query, max_results=request.max_candidates, character_only=True
        )
        for m in substring_matches:
            if m.name not in seen:
                seen.add(m.name)
                candidates.append({
                    "name": query,
                    "asset_token": m.name,
                    "series_tag": m.extracted_series,
                    "post_count": m.post_count,
                    "match_score": 60,
                    "match_type": "substring",
                    "risk_flags": [],
                })

        if candidates:
            risk_flags = []
            if len(candidates) > 1:
                risk_flags.append("multiple_candidates")
            return make_provider_result(
                self.id,
                status=ProviderStatus.OK,
                evidence_level=EvidenceLevel.E1_NAME_ONLY,
                candidates=candidates[:request.max_candidates],
                source="site_tags_snapshot",
                snapshot_version=self.snapshot_version,
                latency_ms=(time.perf_counter() - t0) * 1000,
                risk_flags=risk_flags,
            )

        return make_miss_result(
            self.id,
            source="site_tags_snapshot",
            latency_ms=(time.perf_counter() - t0) * 1000,
        )

    # ── Appearance lookup ─────────────────────────────────────────────────

    def appearance_lookup(self, request: AppearanceLookupRequest) -> ProviderResult:
        """Appearance lookup is NOT supported by site_tags provider.

        site_tags has no appearance data — only token/category/post_count.
        """
        return make_miss_result(
            self.id,
            source="site_tags_snapshot",
        )
