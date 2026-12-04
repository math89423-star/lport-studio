from __future__ import annotations

import time

import pytest

from lport_task_core import TaskQueue, TaskStatus, Worker


@pytest.fixture()
def queue(tmp_path):
    q = TaskQueue(tmp_path / "tasks.db")
    yield q
    q.close()


def test_fifo_and_priority(queue):
    low = queue.submit("low", {"n": 1}, priority=1)
    high = queue.submit("high", {"n": 2}, priority=9)

    first = queue.claim("w1")
    assert first is not None
    assert first.id == high.id
    assert queue.complete(high.id) is True

    second = queue.claim("w1")
    assert second is not None
    assert second.id == low.id


def test_claim_is_single_consumer(queue):
    task = queue.submit("one", {"x": 1})
    first = queue.claim("w1")
    second = queue.claim("w2")

    assert first is not None and first.id == task.id
    assert first.status is TaskStatus.RUNNING
    assert first.attempts == 1
    assert second is None


def test_complete_is_idempotent(queue):
    task = queue.submit("once")
    assert queue.claim("w1") is not None

    assert queue.complete(task.id, result={"ok": True}) is True
    assert queue.complete(task.id) is False
    record = queue.get(task.id)
    assert record is not None
    assert record.status is TaskStatus.COMPLETED
    assert record.result == {"ok": True}


def test_retry_then_fail(queue):
    task = queue.submit("flaky", max_attempts=2)
    assert queue.claim("w1") is not None
    assert queue.fail(task.id, "boom") is TaskStatus.QUEUED

    assert queue.claim("w1") is not None
    assert queue.fail(task.id, "boom again") is TaskStatus.FAILED

    record = queue.get(task.id)
    assert record is not None
    assert record.status is TaskStatus.FAILED
    assert record.attempts == 2


def test_expired_lease_is_recovered(queue):
    task = queue.submit("lease")
    claimed = queue.claim("w1", lease_seconds=0.01)
    assert claimed is not None
    time.sleep(0.02)

    assert queue.recover_expired() == 1
    record = queue.get(task.id)
    assert record is not None
    assert record.status is TaskStatus.QUEUED
    assert record.lease_until is None

    again = queue.claim("w2")
    assert again is not None and again.id == task.id


def test_dependency_promotes_only_after_completion(queue):
    a = queue.submit("a")
    b = queue.submit("b", depends_on=[a.id])

    assert queue.get(b.id).status is TaskStatus.PENDING
    assert queue.claim("w1").id == a.id
    assert queue.complete(a.id) is True
    assert queue.get(b.id).status is TaskStatus.QUEUED


def test_failure_propagates_through_chain(queue):
    a = queue.submit("a", max_attempts=1)
    b = queue.submit("b", depends_on=[a.id])
    c = queue.submit("c", depends_on=[b.id])

    assert queue.claim("w1").id == a.id
    assert queue.fail(a.id, "upstream failed") is TaskStatus.FAILED
    assert queue.get(b.id).status is TaskStatus.SKIPPED
    assert queue.get(c.id).status is TaskStatus.SKIPPED


def test_cancel_prevents_execution(queue):
    task = queue.submit("cancel-me")
    assert queue.cancel(task.id, "user cancelled") is True
    assert queue.claim("w1") is None

    record = queue.get(task.id)
    assert record is not None
    assert record.status is TaskStatus.CANCELLED


def test_heartbeat_keeps_lease_alive(queue):
    task = queue.submit("heartbeat")
    assert queue.claim("w1", lease_seconds=0.01) is not None
    time.sleep(0.02)
    assert queue.heartbeat(task.id, lease_seconds=1.0) is True

    assert queue.recover_expired() == 0


def test_stats_counts_all_states(queue):
    completed = queue.submit("ok")
    assert queue.claim("w1").id == completed.id
    assert queue.complete(completed.id)

    failed = queue.submit("bad", max_attempts=1)
    assert queue.claim("w1").id == failed.id
    assert queue.fail(failed.id, "boom") is TaskStatus.FAILED

    stats = queue.stats()
    assert stats.completed == 1
    assert stats.failed == 1
    assert stats.total == 2


def test_worker_completes_and_fails(queue):
    ok = queue.submit("ok")
    bad = queue.submit("bad", max_attempts=1)

    def handler(task):
        if task.kind == "bad":
            raise RuntimeError("handler exploded")
        return {"task": task.id}

    worker = Worker(queue, handler, worker_id="w1")
    assert worker.run_once().id == ok.id
    assert queue.get(ok.id).status is TaskStatus.COMPLETED

    assert worker.run_once().id == bad.id
    assert queue.get(bad.id).status is TaskStatus.FAILED
