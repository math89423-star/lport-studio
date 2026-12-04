"""Reproducible queue benchmark; no GPU, model or network required.

Run from packages/task-core:
    python bench/queue_bench.py
"""

from __future__ import annotations

import json
import platform
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

from lport_task_core import TaskQueue


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * p))))
    return ordered[idx]


def drain_benchmark(n: int = 1000) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        q = TaskQueue(Path(tmp) / "bench.db")
        enqueue_times: list[float] = []
        t0 = time.perf_counter()
        for i in range(n):
            start = time.perf_counter()
            q.submit("noop", {"i": i})
            enqueue_times.append((time.perf_counter() - start) * 1000)
        enqueue_ms = (time.perf_counter() - t0) * 1000

        run_times: list[float] = []
        t1 = time.perf_counter()
        while True:
            task = q.claim("bench")
            if task is None:
                break
            start = time.perf_counter()
            q.complete(task.id)
            run_times.append((time.perf_counter() - start) * 1000)
        drain_ms = (time.perf_counter() - t1) * 1000
        stats = q.stats()
        q.close()

    return {
        "tasks": n,
        "enqueue_ms": round(enqueue_ms, 2),
        "enqueue_p50_ms": round(_pct(enqueue_times, 0.50), 3),
        "enqueue_p95_ms": round(_pct(enqueue_times, 0.95), 3),
        "drain_ms": round(drain_ms, 2),
        "complete_p50_ms": round(_pct(run_times, 0.50), 3),
        "complete_p95_ms": round(_pct(run_times, 0.95), 3),
        "throughput_tasks_s": round(n / (drain_ms / 1000), 1),
        "completed": stats.completed,
    }


def failure_chain_benchmark(n: int = 100) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        q = TaskQueue(Path(tmp) / "bench.db")
        first = q.submit("root", max_attempts=1)
        previous = first.id
        for i in range(n - 1):
            previous = q.submit(f"down-{i}", depends_on=[previous]).id

        t0 = time.perf_counter()
        q.claim("bench")
        q.fail(first.id, "injected upstream failure")
        elapsed_ms = (time.perf_counter() - t0) * 1000
        stats = q.stats()
        q.close()

    return {
        "chain_tasks": n,
        "propagate_ms": round(elapsed_ms, 2),
        "failed": stats.failed,
        "skipped": stats.skipped,
    }


def lease_recovery_benchmark(n: int = 100) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        q = TaskQueue(Path(tmp) / "bench.db")
        for i in range(n):
            q.submit(f"lease-{i}")
        for _ in range(n):
            q.claim("bench", lease_seconds=0.01)
        time.sleep(0.02)

        t0 = time.perf_counter()
        recovered = q.recover_expired()
        elapsed_ms = (time.perf_counter() - t0) * 1000
        stats = q.stats()
        q.close()

    return {
        "tasks": n,
        "recovered": recovered,
        "recovery_ms": round(elapsed_ms, 2),
        "queued_after": stats.queued,
    }


def main() -> None:
    result = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "sqlite": sqlite3.sqlite_version,
        "drain": drain_benchmark(),
        "failure_chain": failure_chain_benchmark(),
        "lease_recovery": lease_recovery_benchmark(),
    }
    out = Path(__file__).with_name("RESULTS.json")
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
