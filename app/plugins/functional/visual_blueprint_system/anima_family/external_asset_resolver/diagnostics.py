"""
Node R — DiagnosticsBuilder.

Step-by-step resolution diagnostics accumulator.
Records timing, results, and provider call stats for C5 agent inspection.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .schemas import ProviderResult


@dataclass
class DiagnosticsBuilder:
    """Accumulates step-by-step resolution diagnostics.

    Every major pipeline step records timing + result summary.
    Used by C5 agent for inspection and debugging — NOT ordinary logs.
    """

    _steps: List[Dict[str, Any]] = field(default_factory=list)
    _provider_calls: Dict[str, int] = field(default_factory=dict)
    _provider_successful: Dict[str, int] = field(default_factory=dict)
    _provider_latency_ms: Dict[str, float] = field(default_factory=dict)
    _provider_timeouts: List[str] = field(default_factory=list)
    _provider_unavailable: List[str] = field(default_factory=list)
    _provider_errors: List[str] = field(default_factory=list)
    _provider_miss: List[str] = field(default_factory=list)
    _cache_hits: Dict[str, bool] = field(default_factory=dict)
    _fallback_used: bool = False
    _resolution_path: List[str] = field(default_factory=list)
    _providers_attempted: List[str] = field(default_factory=list)
    _providers_fixture: List[str] = field(default_factory=list)
    _providers_mock: List[str] = field(default_factory=list)
    # C6.2A: Structured provider terminal status trace per mention
    _provider_trace: Dict[str, str] = field(default_factory=dict)

    # ── Step recording ───────────────────────────────────────────────────

    def record_step(
        self,
        step_name: str,
        start_time: float,
        result: Any = None,
        *,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a resolution step with timing.

        Args:
            step_name: Human-readable step identifier (e.g. "name_lookup[大黑塔]").
            start_time: time.perf_counter() from step start.
            result: The result object (ProviderResult, list, etc.) for summarization.
            metadata: Optional additional context.
        """
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        step: Dict[str, Any] = {
            "step": step_name,
            "latency_ms": round(elapsed_ms, 2),
        }
        if result is not None:
            step["result"] = self._summarize_result(result)
        if metadata:
            step["metadata"] = metadata
        self._steps.append(step)
        self._resolution_path.append(step_name)

    def set_providers_attempted(
        self,
        provider_ids: List[str],
        *,
        fixture_ids: Optional[List[str]] = None,
        mock_ids: Optional[List[str]] = None,
    ) -> None:
        """Register all providers that were available for this resolution run.

        Called by Resolver at the start of resolve() to record the full
        provider inventory, regardless of which ones were eventually called.
        """
        self._providers_attempted = list(provider_ids)
        self._providers_fixture = list(fixture_ids or [])
        self._providers_mock = list(mock_ids or [])

    def record_provider_call(
        self,
        provider_id: str,
        result: ProviderResult,
    ) -> None:
        """Record a provider call for aggregation.

        C6.2A: Tracks miss/timeout/unavailable/error separately.
        """
        self._provider_calls[provider_id] = (
            self._provider_calls.get(provider_id, 0) + 1
        )
        self._provider_latency_ms[provider_id] = (
            self._provider_latency_ms.get(provider_id, 0.0)
            + result.diagnostics.latency_ms
        )
        if result.diagnostics.timeout:
            self._provider_timeouts.append(provider_id)
        # C6.2A: Split by terminal status
        status_val = result.status.value if hasattr(result.status, 'value') else str(result.status)
        if status_val == "unavailable":
            self._provider_unavailable.append(provider_id)
        elif status_val == "timeout":
            self._provider_timeouts.append(provider_id)
        elif status_val == "miss":
            self._provider_miss.append(provider_id)
        elif status_val == "error":
            self._provider_errors.append(provider_id)
        elif status_val == "ok":
            self._provider_successful[provider_id] = (
                self._provider_successful.get(provider_id, 0) + 1
            )
        if result.diagnostics.cache_hit:
            self._cache_hits[provider_id] = True
        # C6.2A: Update provider trace for terminal status recording
        self._provider_trace[provider_id] = status_val

    def mark_fallback_used(self) -> None:
        """Mark that a fallback path was used."""
        self._fallback_used = True

    # ── Summarization ────────────────────────────────────────────────────

    def summarize(self) -> Dict[str, Any]:
        """Build final diagnostics dict for ResolverOutput.

        Returns a structured dict suitable for C5 agent inspection.
        """
        # C6.2A: Build provider terminal status summary
        provider_terminal_status = self._derive_terminal_status()
        verification_conclusion = self._derive_verification_conclusion(provider_terminal_status)

        return {
            "steps": self._steps,
            "total_steps": len(self._steps),
            "resolution_path": self._resolution_path,
            # C6.1 split provider diagnostics
            "providers_attempted": list(self._providers_attempted),
            "providers_called": list(self._provider_calls.keys()),
            "providers_successful": list(self._provider_successful.keys()),
            "providers_miss": list(self._provider_miss),
            "providers_timeout": list(self._provider_timeouts),
            "providers_unavailable": list(self._provider_unavailable),
            "providers_error": list(self._provider_errors),
            "fixture_providers_used": list(self._providers_fixture),
            "mock_providers_used": list(self._providers_mock),
            # C6.2A: Structured provider trace + terminal status
            "provider_trace": dict(self._provider_trace),
            "provider_terminal_status": provider_terminal_status,
            "verification_conclusion": verification_conclusion,
            # Legacy compatibility keys
            "provider_call_counts": dict(self._provider_calls),
            "provider_latency_ms": {
                k: round(v, 2)
                for k, v in self._provider_latency_ms.items()
            },
            "provider_timeout": list(self._provider_timeouts),
            "cache_hit": self._cache_hits,
            "fallback_used": self._fallback_used,
            "total_latency_ms": round(
                sum(s.get("latency_ms", 0) for s in self._steps), 2
            ),
        }

    # ── C6.2A: Terminal status derivation ──────────────────────────────────

    def _derive_terminal_status(self) -> str:
        """Derive a single terminal status for the current resolution attempt.

        C6.2A: Aggregates per-provider traces into a concise status for
        patrol and diagnostics consumers.
        """
        trace = self._provider_trace
        attempted = set(self._providers_attempted)
        called = set(self._provider_calls.keys())

        if not attempted and not called:
            return "no_providers"

        if any(v == "ok" for v in trace.values()):
            # At least one provider succeeded — determine coverage
            has_miss = any(v == "miss" for v in trace.values())
            has_timeout = any(v == "timeout" for v in trace.values())
            has_unavailable = any(v == "unavailable" for v in trace.values())
            if has_miss or has_timeout or has_unavailable:
                return "partial_verified"
            return "all_verified"

        # No provider succeeded
        all_timeout = all(v == "timeout" for v in trace.values()) if trace else False
        all_unavailable = all(v in ("unavailable", "error") for v in trace.values()) if trace else False
        all_miss = all(v == "miss" for v in trace.values()) if trace else False

        if all_timeout:
            return "all_timeout"
        if all_unavailable:
            return "all_unavailable"
        if all_miss:
            return "all_miss"
        return "partial_unverified"

    def _derive_verification_conclusion(self, terminal_status: str) -> str:
        """Derive human-readable verification conclusion from terminal status.

        C6.2A: Used by patrol and frontend to display correct conclusion.
        """
        mapping = {
            "no_providers": "no_providers_available_to_verify",
            "all_verified": "verified_by_all_providers",
            "partial_verified": "partially_verified_some_providers_miss_or_timeout",
            "all_timeout": "not_verified_due_to_all_providers_timeout",
            "all_unavailable": "not_verified_due_to_all_providers_unavailable",
            "all_miss": "confirmed_not_found_by_all_providers",
            "partial_unverified": "not_verified_due_to_timeout_or_miss",
        }
        return mapping.get(terminal_status, terminal_status)

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _summarize_result(result: Any) -> str:
        """Brief human-readable summary of a step result."""
        if result is None:
            return "none"
        if isinstance(result, ProviderResult):
            n = len(result.candidates)
            return f"{result.provider_id}={result.status.value}({n} candidates, {result.evidence_level.value})"
        if isinstance(result, list):
            if not result:
                return "[]"
            if isinstance(result[0], ProviderResult):
                parts = []
                for r in result:
                    parts.append(
                        f"{r.provider_id}={r.status.value}"
                    )
                return ", ".join(parts)
            return f"[{len(result)} items]"
        if isinstance(result, dict):
            status = result.get("resolution_status", result.get("status", "?"))
            return f"dict(status={status})"
        return str(type(result).__name__)
