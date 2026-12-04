"""
Node R — LiveCache.

TTL-based in-memory cache for Live Danbooru query results.

Cache tiers:
  - Unresolved cache: TTL 1 hour. Prevents spamming live API for known-miss tokens.
  - Token cache: TTL 24 hours. Caches successful live token lookups.

On live success for a previously unresolved token:
  - The unresolved entry MUST be cleared so subsequent queries can resolve.

Cache eviction:
  - Lazy: entries are checked for expiry on access.
  - Explicit: cleanup() removes all expired entries.

Thread-safety: NOT thread-safe. Single-threaded pipeline by design.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


# ── TTL constants ────────────────────────────────────────────────────────────

UNRESOLVED_CACHE_TTL_SECONDS = 3600   # 1 hour
LIVE_TOKEN_CACHE_TTL_SECONDS = 86400  # 24 hours


# ── Cache entry ──────────────────────────────────────────────────────────────

@dataclass
class CacheEntry:
    """A single cache entry with expiry timestamp."""
    value: Any
    expires_at: float  # monotonic timestamp (time.monotonic())


# ── Cache ────────────────────────────────────────────────────────────────────

class LiveCache:
    """In-memory TTL cache for Live Danbooru results.

    Two tiers:
      - _unresolved: token → CacheEntry  (1h TTL)
      - _token_results: token → CacheEntry (24h TTL)
    """

    def __init__(self):
        self._unresolved: Dict[str, CacheEntry] = {}
        self._token_results: Dict[str, CacheEntry] = {}

    # ── Unresolved cache (1h TTL) ────────────────────────────────────────

    def get_unresolved(self, token: str) -> Optional[Any]:
        """Check if a token is in the unresolved cache (still valid).

        Returns the cached value if present and not expired, None otherwise.
        """
        entry = self._unresolved.get(token)
        if entry is None:
            return None
        if time.monotonic() > entry.expires_at:
            del self._unresolved[token]
            return None
        return entry.value

    def set_unresolved(self, token: str, value: Any = True) -> None:
        """Mark a token as unresolved (cached miss)."""
        self._unresolved[token] = CacheEntry(
            value=value,
            expires_at=time.monotonic() + UNRESOLVED_CACHE_TTL_SECONDS,
        )

    def clear_unresolved(self, token: str) -> None:
        """Clear unresolved cache entry for a token.

        MUST be called when a previously-unresolved token gets a live hit.
        """
        self._unresolved.pop(token, None)

    def is_unresolved(self, token: str) -> bool:
        """Quick check: is this token in the unresolved cache?"""
        return self.get_unresolved(token) is not None

    # ── Token result cache (24h TTL) ─────────────────────────────────────

    def get_token_result(self, token: str) -> Optional[Any]:
        """Get a cached live token result.

        Returns the cached ProviderResult-like dict if valid, None otherwise.
        """
        entry = self._token_results.get(token)
        if entry is None:
            return None
        if time.monotonic() > entry.expires_at:
            del self._token_results[token]
            return None
        return entry.value

    def set_token_result(self, token: str, result: Any) -> None:
        """Cache a successful live token lookup result."""
        self._token_results[token] = CacheEntry(
            value=result,
            expires_at=time.monotonic() + LIVE_TOKEN_CACHE_TTL_SECONDS,
        )

    def clear_token_result(self, token: str) -> None:
        """Remove a cached token result."""
        self._token_results.pop(token, None)

    # ── Maintenance ──────────────────────────────────────────────────────

    def cleanup(self) -> int:
        """Remove all expired entries from both caches.

        Returns the number of entries removed.
        """
        now = time.monotonic()
        removed = 0

        for cache in (self._unresolved, self._token_results):
            expired = [
                key for key, entry in cache.items()
                if now > entry.expires_at
            ]
            for key in expired:
                del cache[key]
                removed += 1

        return removed

    def clear_all(self) -> None:
        """Clear all cache entries (both tiers)."""
        self._unresolved.clear()
        self._token_results.clear()

    # ── Stats ────────────────────────────────────────────────────────────

    @property
    def stats(self) -> Dict[str, int]:
        """Return current cache sizes."""
        return {
            "unresolved_entries": len(self._unresolved),
            "token_result_entries": len(self._token_results),
        }
