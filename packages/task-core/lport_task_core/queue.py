"""Small public API around the SQLite task store."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from .models import QueueStats, TaskRecord, TaskSpec, TaskStatus
from .store import TaskStore


class TaskQueue:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.store = TaskStore(path)

    def close(self) -> None:
        self.store.close()

    def submit(
        self,
        kind: str,
        payload: Mapping[str, Any] | None = None,
        *,
        priority: int = 5,
        max_attempts: int = 3,
        depends_on: Sequence[str] = (),
        task_id: str | None = None,
    ) -> TaskRecord:
        return self.store.insert(
            TaskSpec(
                kind=kind,
                payload=payload or {},
                priority=priority,
                max_attempts=max_attempts,
                depends_on=depends_on,
                task_id=task_id,
            )
        )

    def claim(self, worker_id: str, *, lease_seconds: float = 30.0) -> TaskRecord | None:
        return self.store.claim(worker_id, lease_seconds=lease_seconds)

    def heartbeat(self, task_id: str, *, lease_seconds: float = 30.0) -> bool:
        return self.store.heartbeat(task_id, lease_seconds=lease_seconds)

    def complete(self, task_id: str, *, result: Mapping[str, Any] | None = None) -> bool:
        return self.store.complete(task_id, result=result)

    def fail(self, task_id: str, error: str, *, retry_backoff: float = 0.0) -> TaskStatus | None:
        return self.store.fail(task_id, error, retry_backoff=retry_backoff)

    def cancel(self, task_id: str, reason: str = "") -> bool:
        return self.store.cancel(task_id, reason)

    def recover_expired(self) -> int:
        return self.store.recover_expired()

    def get(self, task_id: str) -> TaskRecord | None:
        return self.store.get(task_id)

    def list(self, *, limit: int = 100) -> list[TaskRecord]:
        return self.store.list(limit=limit)

    def stats(self) -> QueueStats:
        return self.store.stats()
