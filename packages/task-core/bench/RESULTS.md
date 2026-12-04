# Queue benchmark — 2026-11-30

Reproduce:

```bash
cd packages/task-core
python bench/queue_bench.py
```

Environment:

- WSL2 / Linux 6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.41
- Python 3.13.16
- SQLite 3.46.1
- Single process, single worker, temporary SQLite file
- No GPU, model, network or Redis/MySQL

## Results

| Workload | Total | Per-task p50 | Per-task p95 | Other |
|---|---:|---:|---:|---|
| 1,000 tasks, enqueue | 76.86 ms | 0.031 ms | 0.065 ms | — |
| 1,000 tasks, drain + complete | 207.42 ms | 0.024 ms | 0.041 ms | 4,821 tasks/s |
| 100-task dependency chain, root fails | 12.94 ms | — | — | 1 failed, 99 skipped |
| 100 leased tasks, lease expires | 0.64 ms | — | — | 100 requeued |

## What is being measured

- `submit()` writes one row; it does not call a handler.
- drain loop: `claim()` -> no-op handler -> `complete()`, repeated until empty.
- failure chain: 100 tasks, each depends on the previous one; the root is
  configured with `max_attempts=1` and is failed after claim.
- lease recovery: 100 tasks are claimed with a 10 ms lease; after expiry,
  `recover_expired()` returns them to `queued`.

## Boundary

These numbers measure the queue in a single local process with SQLite. They
are not a claim about production L-Port throughput (MySQL, separate worker
process, real model/GPU handlers). The purpose is reproducibility: anyone can
run the same command on the same code and get the same shape of result.
