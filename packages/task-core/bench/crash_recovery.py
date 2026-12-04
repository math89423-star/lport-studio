#!/usr/bin/env python3
"""Process-level crash injection for the public task core.

One worker is killed with SIGKILL while its handler is in flight. A second
worker recovers the expired lease and completes the same task.

This is an at-least-once demonstration, not an exactly-once claim. The point
is to show what happens to the task row and the handler side effect when a
worker disappears, including the duplicate side effect that is normally
hidden by happy-path tests.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lport_task_core import TaskQueue, Worker  # noqa: E402

DB = Path(os.environ.get("LPORT_CRASH_DB", "/tmp/lport_task_core_crash.db"))
MARKER = Path(os.environ.get("LPORT_CRASH_MARKER", "/tmp/lport_task_core_crash.marker"))
LEASE_SECONDS = float(os.environ.get("LPORT_CRASH_LEASE", "2"))
OUT = Path(os.environ.get("LPORT_CRASH_OUT", "fault_injection_results.json"))


def _append_marker(note: str) -> None:
    with MARKER.open("a", encoding="utf-8") as handle:
        handle.write(note + "\n")


def crash_worker(db_path: str, marker_path: str, lease_seconds: float) -> None:
    """Child process: claim, write a side effect, then sleep until killed."""
    queue = TaskQueue(db_path)
    marker = Path(marker_path)

    def handler(task):
        with marker.open("a", encoding="utf-8") as handle:
            handle.write(f"attempt={task.attempts} worker=crash pid={os.getpid()}\n")
        time.sleep(10)
        return {"should_not_finish": True}

    Worker(queue, handler, worker_id="crash-worker", lease_seconds=lease_seconds).run_once()
    queue.close()


def wait_for_marker(timeout_s: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if MARKER.exists() and MARKER.read_text(encoding="utf-8").strip():
            return True
        time.sleep(0.05)
    return False


def main() -> None:
    for path in (DB, MARKER):
        try:
            path.unlink()
        except FileNotFoundError:
            pass

    queue = TaskQueue(DB)
    task = queue.submit(
        "fault_injection",
        {"case": "worker_sigkill"},
        max_attempts=3,
        task_id="crash-case-1",
    )
    print(f"submitted {task.id} status={task.status.value}")

    ctx = mp.get_context("spawn")
    proc = ctx.Process(target=crash_worker, args=(str(DB), str(MARKER), LEASE_SECONDS))
    proc.start()
    if not wait_for_marker():
        proc.kill()
        proc.join(timeout=2)
        raise SystemExit("worker did not claim the task within 3s")

    before = queue.get(task.id)
    assert before is not None and before.status.value == "running"
    killed_at = time.monotonic()
    os.kill(proc.pid, signal.SIGKILL)
    proc.join(timeout=5)

    after_kill = queue.get(task.id)
    assert after_kill is not None
    lease_remaining = max(0.0, (after_kill.lease_until or 0) - time.time())
    time.sleep(lease_remaining + 0.1)

    recovered = queue.recover_expired()
    queued = queue.get(task.id)
    recovered_at = time.monotonic()

    def recovery_handler(task):
        _append_marker(f"attempt={task.attempts} worker=recovery pid={os.getpid()}")
        return {"ok": True, "attempts": task.attempts}

    Worker(queue, recovery_handler, worker_id="recovery-worker", lease_seconds=LEASE_SECONDS).run_once()
    final = queue.get(task.id)
    assert final is not None
    print(f"recovered={recovered} final={final.status.value} attempts={final.attempts}")

    side_effects = [line for line in MARKER.read_text(encoding="utf-8").splitlines() if line]
    result = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "case": "worker_sigkill_mid_handler",
        "task_id": final.id,
        "lease_seconds": LEASE_SECONDS,
        "status_after_kill": after_kill.status.value,
        "recovered_rows": recovered,
        "status_after_recover": queued.status.value if queued else None,
        "status_final": final.status.value,
        "attempts": final.attempts,
        "max_attempts": final.max_attempts,
        "recovery_ms": round((recovered_at - killed_at) * 1000, 1),
        "handler_attempts": len(side_effects),
        "side_effects_log": side_effects,
        "same_task_id": final.id == task.id,
        "result": final.result,
        "note": (
            "At-least-once: the task row is recovered and completes, but the handler "
            "side effect runs twice unless the handler supplies its own idempotency key."
        ),
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"written: {OUT}")
    queue.close()


if __name__ == "__main__":
    main()
