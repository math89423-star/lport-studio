"""
Node R — FreshnessPolicy.

Determines when to query Live Danbooru vs. rely on snapshot alone.

Modes:
  offline          — No network; snapshot miss → unresolved. No live queries.
  hybrid           — Snapshot first; live only on miss or stale. (DEFAULT)
  strict_fresh     — Always live-check for high-change IP / P0 queries.

Input signals:
  - is_high_change_ip: active copyright (e.g., new HSR/Genshin patch)
  - is_p0_query: critical character resolution
  - snapshot_freshness: how old is the snapshot vs. live data
  - network_available: can we reach Danbooru
"""

from __future__ import annotations

from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class FreshnessMode(str, Enum):
    OFFLINE = "offline"
    HYBRID = "hybrid"
    STRICT_FRESH = "strict_fresh"


@dataclass
class FreshnessInput:
    """Signals used to determine freshness mode."""
    network_available: bool = True
    is_high_change_ip: bool = False
    is_p0_query: bool = False
    snapshot_stale: bool = False  # snapshot token is known to be stale/outdated
    user_requested_fresh: bool = False  # caller explicitly wants live check


@dataclass
class FreshnessDecision:
    """Result of freshness policy evaluation."""
    mode: FreshnessMode = FreshnessMode.HYBRID
    should_query_live: bool = False
    reason: str = ""


class FreshnessPolicy:
    """Determines when to hit Live Danbooru for token verification.

    Pure logic — no I/O, no side effects.
    """

    # ── Core decision ────────────────────────────────────────────────────

    def evaluate(self, input_: FreshnessInput) -> FreshnessDecision:
        """Evaluate whether to query Live Danbooru.

        Decision tree:
          1. No network → OFFLINE (never query live)
          2. User requested fresh → STRICT_FRESH (always query live)
          3. High-change IP or P0 → STRICT_FRESH
          4. Snapshot miss or stale → HYBRID (query live as fallback)
          5. Default → HYBRID (snapshot suffices, live optional for E4)
        """
        # Rule 1: Offline
        if not input_.network_available:
            return FreshnessDecision(
                mode=FreshnessMode.OFFLINE,
                should_query_live=False,
                reason="network unavailable — offline mode",
            )

        # Rule 2: Explicit user request
        if input_.user_requested_fresh:
            return FreshnessDecision(
                mode=FreshnessMode.STRICT_FRESH,
                should_query_live=True,
                reason="user requested live freshness check",
            )

        # Rule 3: High-change IP or P0
        if input_.is_high_change_ip or input_.is_p0_query:
            return FreshnessDecision(
                mode=FreshnessMode.STRICT_FRESH,
                should_query_live=True,
                reason="high-change IP or P0 query — strict fresh mode",
            )

        # Rule 4: Snapshot stale or miss
        if input_.snapshot_stale:
            return FreshnessDecision(
                mode=FreshnessMode.HYBRID,
                should_query_live=True,
                reason="snapshot stale or miss — live fallback needed",
            )

        # Rule 5: Default — hybrid, live optional (for E4 upgrade)
        return FreshnessDecision(
            mode=FreshnessMode.HYBRID,
            should_query_live=True,
            reason="hybrid mode — live check for E4 multi-source confirmation",
        )

    def should_retry_on_timeout(self, mode: FreshnessMode) -> bool:
        """Whether to retry a timed-out live query.

        Only retry in strict_fresh mode (1 retry max).
        Hybrid mode: timeout is acceptable, skip retry.
        """
        return mode == FreshnessMode.STRICT_FRESH

    def max_retries(self, mode: FreshnessMode) -> int:
        """Max retry count for live queries."""
        return 1 if mode == FreshnessMode.STRICT_FRESH else 0
