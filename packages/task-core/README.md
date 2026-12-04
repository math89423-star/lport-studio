# lport-task-core

A small, runnable persistent task queue distilled from L-Port Studio.

It is deliberately **not** a full workflow engine. It exists to make one part of
L-Port independently inspectable: the queue that accepts work, leases it to a
worker, retries failures, and propagates an upstream failure downstream.

- No Flask, SQLAlchemy, Redis, MySQL, GPU, model API or network dependency.
- One SQLite file, one process, one worker loop — enough to run on a laptop.
- Tests and a benchmark are included; both are reproducible from a clean checkout.
- A real GPU end-to-end run is recorded separately in `bench/GPU-E2E.md`;
  it is evidence that the contract survives a real model, not a production SLA.

## What it guarantees

| Guarantee | How |
|---|---|
| `submit` only persists; it never executes | API and worker are separate objects |
| One task is claimed once | `BEGIN IMMEDIATE` + `status = 'queued'` guard |
| A crashed worker does not lose work | `lease_until` + `recover_expired()` |
| Retries are bounded | `attempts` / `max_attempts`; expired or failed task requeues until budget is exhausted |
| Completion is idempotent | `complete()` only accepts `running`; second call returns `False` |
| Upstream failure does not run downstream | dependency states are checked on submit and on every terminal transition |
| Downstream is skipped, not silently run | `failed` / `cancelled` / `skipped` upstream => downstream `skipped` |

State machine:

```
pending -> queued -> running -> completed
   |          |         |  -> failed
   |          |         |  -> cancelled
   |          |         -> cancelled
   |          -> cancelled
   -> skipped (dependency failed / cancelled / skipped)
```

## Run

```bash
cd packages/task-core
python -m pytest tests -q
python bench/queue_bench.py
```

No GPU is needed. The benchmark uses no-op handlers and a temporary SQLite file.

## Measured result

Environment: WSL2 / Linux 6.18 / Python 3.13.16 / SQLite 3.46.1, single worker.
Generated: 2026-11-30. See [`bench/RESULTS.md`](bench/RESULTS.md) for the full table
and [`bench/RESULTS.json`](bench/RESULTS.json) for raw numbers.

| Workload | Result |
|---|---|
| 1,000 tasks: enqueue | 76.86 ms total; p95 0.065 ms/task |
| 1,000 tasks: drain + complete | 207.42 ms; 4,821 tasks/s; p95 0.041 ms/task |
| 100-task dependency chain, root fails | 12.94 ms; 1 failed, 99 skipped |
| 100 leased tasks, lease expires | 0.64 ms to requeue all 100 |

These are local engineering numbers, not production throughput claims. The
production L-Port queue runs on MySQL with a separate worker process.

## Real GPU end-to-end

The queue is also exercised in front of a real ComfyUI instance through the
L-Port HTTP API (not a mock): RTX 4070 Ti, `Illustrious-XL v2.0`, 1024×1024,
28 steps, one worker, serial.

| Metric | Value |
|---|---:|
| Warm runs | 7 / 7 completed |
| End-to-end P50 | **9.19 s** |
| End-to-end P95 | **9.77 s** |
| Execution-only P50 | 8.315 s |
| Cold start (checkpoint load) | 16.39 s |
| Serial ceiling | 391.7 images/hour (end-to-end P50) |
| Cost at ¥2 / GPU-hour | ¥0.0051 / image, before storage/network/idle |

Full environment, raw rows and the boundary of the claim:
[`bench/GPU-E2E.md`](bench/GPU-E2E.md) · [`bench/GPU-E2E.json`](bench/GPU-E2E.json).
The visual page is [Task Core Lab](https://math89423-star.github.io/lport-studio/task-core/).

## Fault injection: SIGKILL mid-handler

A process-level test kills a worker after it claims a task and writes a side
effect. The lease expires, the same task id returns to `queued`, and a second
worker completes it.

| Metric | Value |
|---|---:|
| Status after kill | `running` |
| Status after recovery | `queued` |
| Final status | `completed` |
| Recovery from kill to requeue | **2.08 s** (2 s lease + 80 ms) |
| Attempts | 2 / 3 |
| Handler side effects | **2** |

This is **at-least-once**, not exactly-once: the row is recovered, but the
handler runs twice. External side effects still need an idempotency key.
Raw data: [`bench/fault_injection_results.json`](bench/fault_injection_results.json);
method and boundary: [`bench/FAULT-INJECTION.md`](bench/FAULT-INJECTION.md).

## Cost model

`cost_per_image = GPU_hour_price / 391.7`. At ¥2 / GPU-hour the measured
serial run is about ¥0.0051 per 1024×1024 image; at ¥5 and ¥10 it is ¥0.0128
and ¥0.0255. The formula uses measured GPU time, excludes storage/network/idle
and is not a cloud vendor quote. Details:
[`bench/GPU-E2E.md`](bench/GPU-E2E.md).

## Layout

```
lport_task_core/
  models.py    TaskSpec / TaskRecord / TaskStatus / QueueStats
  store.py     SQLite schema, claim/lease/retry/complete/fail/recover
  queue.py     public facade
  worker.py    claim -> handler -> complete/fail loop
tests/
  test_core.py 11 tests
bench/
  queue_bench.py
  RESULTS.json
  RESULTS.md
  GPU-E2E.md
  GPU-E2E.json
  gpu_e2e.py
  FAULT-INJECTION.md
  fault_injection_results.json
  crash_recovery.py
```

## Scope and non-goals

This package is intentionally narrow:

- **Single writer, single worker.** It does not implement a distributed worker
  pool, fair scheduling, priority aging, or cross-process heartbeats.
- **SQLite only.** The production queue uses MySQL and SQLAlchemy; the state
  transitions and lease concept are the same, the storage adapter is not.
- **No workflow graph execution.** `depends_on` is a dependency gate, not a
  full DAG engine with fan-in/fan-out semantics.
- **No exactly-once side effects.** At-most-once claiming is guaranteed; a
  handler that performs external side effects still needs its own idempotency
  key. This is the same boundary the production system documents.

## Relation to L-Port Studio

L-Port's production queue lives in `app/backend/src/core/persistent_task_queue.py`
and uses MySQL `TaskLog` rows with `TaskStateMachine` transitions. This package
keeps the observable contract (submit-only, single claim, lease recovery, retry
budget, downstream skip) in a standalone form so the queue can be reviewed and
benchmarked without booting the full stack.

MIT, same as the parent repository.
