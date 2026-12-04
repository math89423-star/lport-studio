# Fault injection: SIGKILL a worker mid-handler

This is a process-level test of the public task core, not a unit test with a
mocked clock. One worker is killed with `SIGKILL` after it has claimed a task
and written a side effect, then a second worker recovers the expired lease.

## Method

1. Submit `crash-case-1` with `max_attempts=3`.
2. Start a worker in a child process with a handler that writes a marker and
   sleeps for 10 s; lease is 2 s.
3. Wait until the marker proves the handler started, then `SIGKILL` the worker.
4. Wait for the lease to expire, call `recover_expired()`, then run a recovery
   worker.
5. Record task status, attempts, recovery time, and the number of handler
   side effects.

## Result

| Field | Value |
|---|---|
| Task id | `crash-case-1` |
| Status immediately after kill | `running` |
| Recovered rows | 1 |
| Status after recovery | `queued` |
| Final status | `completed` |
| Attempts | 2 / 3 |
| Recovery from kill to requeue | **2.08 s** (2 s lease + 80 ms) |
| Handler executions | **2** |
| Same task id | yes |

Handler log:

```
attempt=1 worker=crash pid=656968
attempt=2 worker=recovery pid=656946
```

Raw JSON: [`fault_injection_results.json`](fault_injection_results.json).
Reproduce: [`crash_recovery.py`](crash_recovery.py).

## What this proves, and what it does not

**Proves**

- A worker crash does not leave the task row stuck forever: the lease expires,
  the row returns to `queued`, and the same task id completes.
- The retry budget is respected: the second attempt is attempt 2 of 3.
- Recovery is observable; the timing is measured, not asserted.

**Does not prove**

- **Not exactly-once.** The handler ran twice and wrote two side effects. This
  package guarantees at-most-once claiming, not exactly-once external effects.
  A handler that charges a card or uploads a file must supply its own
  idempotency key.
- **Not production queue recovery.** This exercises the standalone SQLite
  core. L-Port's production queue uses MySQL and its own worker lifecycle.
- **Not zero-downtime.** There is a 2 s lease window in this run; a longer
  lease means a longer window.
