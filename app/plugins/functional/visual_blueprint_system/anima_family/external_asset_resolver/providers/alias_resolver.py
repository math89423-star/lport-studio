"""
Node R — AliasResolver.

Resolves old/deprecated Danbooru tag aliases to current canonical tokens.
Uses the deepghs/site_tags tag_aliases.parquet snapshot.

Alias chain support: A → B → C → D resolves to D.
Circular chain detection prevents infinite loops.

THIS MODULE IS READ-ONLY. It never modifies third-party data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


# ── Alias entry ──────────────────────────────────────────────────────────────

@dataclass
class AliasRecord:
    """A single alias → canonical mapping."""
    alias: str = ""
    canonical: str = ""


# ── Resolver ─────────────────────────────────────────────────────────────────

class AliasResolver:
    """Read-only alias chain resolver for Danbooru tag aliases.

    Builds a dict mapping alias → canonical target.
    Supports chain resolution (A→B→C → C as final canonical).
    """

    def __init__(self):
        self._alias_to_canonical: Dict[str, str] = {}
        self._loaded: bool = False
        self._total_aliases: int = 0
        # Reverse map: canonical → list of aliases pointing to it
        self._canonical_to_aliases: Dict[str, List[str]] = {}

    # ── Properties ────────────────────────────────────────────────────────

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def total_aliases(self) -> int:
        return self._total_aliases

    # ── Load ──────────────────────────────────────────────────────────────

    def load_parquet(self, parquet_path: str) -> None:
        """Load aliases from a tag_aliases.parquet file.

        The parquet must have columns: alias, tag.
        """
        import pandas as pd

        df = pd.read_parquet(parquet_path)
        self._build_from_records(
            (row["alias"], row["tag"]) for _, row in df.iterrows()
        )
        self._loaded = True

    def load_from_dict(self, alias_map: Dict[str, str]) -> None:
        """Load aliases from a prepared dict (for testing with fixture data).

        Args:
            alias_map: Dict mapping alias_name → canonical_tag.
        """
        self._build_from_records(alias_map.items())
        self._loaded = True

    def load_from_records(self, records: List[Dict[str, str]]) -> None:
        """Load aliases from a list of {alias, tag} dicts."""
        self._build_from_records((r["alias"], r["tag"]) for r in records)
        self._loaded = True

    def _build_from_records(self, pairs) -> None:
        """Build the alias → canonical map, resolving chains."""
        self._alias_to_canonical.clear()
        self._canonical_to_aliases.clear()

        raw_map: Dict[str, str] = {}
        for alias, canonical in pairs:
            raw_map[alias] = canonical

        # Resolve chains: A→B, B→C ⇒ A→C
        for alias in raw_map:
            self._alias_to_canonical[alias] = self._resolve_chain(alias, raw_map)

        self._total_aliases = len(self._alias_to_canonical)

        # Build reverse map
        for alias, canonical in self._alias_to_canonical.items():
            if canonical not in self._canonical_to_aliases:
                self._canonical_to_aliases[canonical] = []
            self._canonical_to_aliases[canonical].append(alias)

    def _resolve_chain(self, start: str, raw_map: Dict[str, str], max_depth: int = 20) -> str:
        """Follow alias chain to find the final canonical target.

        Detects and breaks circular chains.
        """
        seen: Set[str] = {start}
        current = start
        for _ in range(max_depth):
            next_tag = raw_map.get(current)
            if next_tag is None:
                # current is the final canonical (or start itself if not an alias)
                return current
            if next_tag in seen:
                # Circular chain detected — return current as-is
                return current
            seen.add(next_tag)
            current = next_tag
        # Max depth exceeded — return last known
        return current

    # ── Queries ───────────────────────────────────────────────────────────

    def resolve(self, token: str) -> Tuple[str, bool]:
        """Resolve a token through the alias chain.

        Returns (canonical_token, is_alias).
        - If token is a known alias: returns (canonical, True)
        - If token is NOT an alias: returns (token, False)
        """
        canonical = self._alias_to_canonical.get(token)
        if canonical is not None:
            return (canonical, True)
        return (token, False)

    def get_canonical(self, alias: str) -> Optional[str]:
        """Get the canonical target for an alias, or None if not an alias."""
        return self._alias_to_canonical.get(alias)

    def is_alias(self, token: str) -> bool:
        """Check if a token is a known alias."""
        return token in self._alias_to_canonical

    def get_aliases_for(self, canonical: str) -> List[str]:
        """Get all known aliases pointing to a canonical tag."""
        return list(self._canonical_to_aliases.get(canonical, []))

    def check_staleness(
        self, snapshot_token: str, live_canonical: str
    ) -> Tuple[bool, List[str]]:
        """Check if the snapshot token is stale relative to the live canonical.

        Returns (is_stale, risk_flags).

        Scenarios:
        - snapshot_token == live_canonical → fresh, no flags
        - snapshot_token is an alias of live_canonical → stale_alias
        - snapshot_token has alias live_canonical pointing to it → live is alias of snapshot
        - no relationship found → no_alias_evidence
        """
        if snapshot_token == live_canonical:
            return False, []

        # Check if snapshot is an alias of live
        snapshot_canonical = self._alias_to_canonical.get(snapshot_token)
        if snapshot_canonical == live_canonical:
            return True, ["snapshot_stale_alias"]

        # Check if live is an alias of snapshot
        live_canonical_resolved = self._alias_to_canonical.get(live_canonical)
        if live_canonical_resolved == snapshot_token:
            # Live's canonical target IS the snapshot — snapshot is actually the canonical
            return False, []

        # No relationship found
        return False, ["no_alias_evidence"]
