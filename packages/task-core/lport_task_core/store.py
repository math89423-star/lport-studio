"""SQLite-backed task store.

Why SQLite here: the public core is meant to be runnable by a reviewer with no
MySQL, Redis, GPU or model service.  The production L-Port queue uses MySQL +
SQLAlchemy; this package keeps the same state machine and lease semantics in a
small, inspectable form.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from .models import QueueStats, TaskRecord, TaskSpec, TaskStatus, TERMINAL_STATUSES


_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id              TEXT PRIMARY KEY,
    kind            TEXT NOT NULL,
    payload         TEXT NOT NULL DEFAULT '{}',
    status          TEXT NOT NULL,
    priority        INTEGER NOT NULL DEFAULT 5,
    created_at      REAL NOT NULL,
    available_at    REAL NOT NULL,
    lease_until     REAL,
    attempts        INTEGER NOT NULL DEFAULT 0,
    max_attempts    INTEGER NOT NULL DEFAULT 3,
    last_error      TEXT,
    result          TEXT,
    depends_on      TEXT NOT NULL DEFAULT '[]',
    started_at      REAL,
    finished_at     REAL,
    worker_id       TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_claim
    ON tasks(status, available_at, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_lease
    ON tasks(status, lease_until);
"""


class TaskStore:
    def __init__(self, path: str | Path = ":memory:", *, timeout: float = 5.0) -> None:
        self.path = str(path)
        self._conn = sqlite3.connect(
            self.path,
            isolation_level=None,
            timeout=timeout,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(_SCHEMA)

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
        except Exception:
            self._conn.rollback()
            raise
        else:
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _dumps(value: Mapping[str, Any] | Sequence[Any] | None) -> str:
        return json.dumps(value if value is not None else {}, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _loads(value: str | None) -> Any:
        if value in (None, ""):
            return None
        return json.loads(value)

    @classmethod
    def _record(cls, row: sqlite3.Row) -> TaskRecord:
        return TaskRecord(
            id=row["id"],
            kind=row["kind"],
            payload=cls._loads(row["payload"]) or {},
            status=TaskStatus(row["status"]),
            priority=int(row["priority"]),
            created_at=float(row["created_at"]),
            available_at=float(row["available_at"]),
            lease_until=float(row["lease_until"]) if row["lease_until"] is not None else None,
            attempts=int(row["attempts"]),
            max_attempts=int(row["max_attempts"]),
            last_error=row["last_error"],
            result=cls._loads(row["result"]),
            depends_on=tuple(cls._loads(row["depends_on"]) or ()),
            started_at=float(row["started_at"]) if row["started_at"] is not None else None,
            finished_at=float(row["finished_at"]) if row["finished_at"] is not None else None,
            worker_id=row["worker_id"],
        )

    def get(self, task_id: str) -> TaskRecord | None:
        row = self._conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._record(row) if row else None

    def list(self, *, limit: int = 100) -> list[TaskRecord]:
        rows = self._conn.execute(
            "SELECT * FROM tasks ORDER BY created_at ASC, id ASC LIMIT ?", (int(limit),)
        ).fetchall()
        return [self._record(row) for row in rows]

    def stats(self) -> QueueStats:
        counts = {s.value: 0 for s in TaskStatus}
        for row in self._conn.execute(
            "SELECT status, COUNT(*) AS n FROM tasks GROUP BY status"
        ).fetchall():
            counts[row["status"]] = int(row["n"])
        return QueueStats(**counts)

    def insert(self, spec: TaskSpec, *, now: float | None = None) -> TaskRecord:
        now = time.time() if now is None else float(now)
        task_id = spec.task_id or uuid.uuid4().hex
        deps = tuple(spec.depends_on)

        with self.transaction() as conn:
            if conn.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
                raise ValueError(f"task id already exists: {task_id}")

            dep_rows = {
                row["id"]: TaskStatus(row["status"])
                for row in conn.execute(
                    "SELECT id, status FROM tasks WHERE id IN (%s)" % ",".join("?" for _ in deps),
                    deps,
                ).fetchall()
            } if deps else {}
            missing = [d for d in deps if d not in dep_rows]
            if missing:
                raise ValueError(f"unknown dependency: {missing[0]}")

            if not deps:
                status = TaskStatus.QUEUED
                available_at = now
            elif any(dep_rows[d] in {TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.SKIPPED} for d in deps):
                status = TaskStatus.SKIPPED
                available_at = now
            elif all(dep_rows[d] is TaskStatus.COMPLETED for d in deps):
                status = TaskStatus.QUEUED
                available_at = now
            else:
                status = TaskStatus.PENDING
                available_at = now

            conn.execute(
                """
                INSERT INTO tasks
                    (id, kind, payload, status, priority, created_at, available_at,
                     attempts, max_attempts, depends_on, finished_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    task_id,
                    spec.kind,
                    self._dumps(spec.payload),
                    status.value,
                    int(spec.priority),
                    now,
                    available_at,
                    int(spec.max_attempts),
                    self._dumps(deps),
                    now if status in TERMINAL_STATUSES else None,
                ),
            )
        return self.get(task_id)  # type: ignore[return-value]

    def claim(self, worker_id: str, *, lease_seconds: float = 30.0, now: float | None = None) -> TaskRecord | None:
        now = time.time() if now is None else float(now)
        with self.transaction() as conn:
            row = conn.execute(
                """
                SELECT * FROM tasks
                WHERE status = ? AND available_at <= ?
                ORDER BY priority DESC, created_at ASC, id ASC
                LIMIT 1
                """,
                (TaskStatus.QUEUED.value, now),
            ).fetchone()
            if row is None:
                return None

            conn.execute(
                """
                UPDATE tasks
                SET status = ?, attempts = attempts + 1, lease_until = ?,
                    worker_id = ?, started_at = COALESCE(started_at, ?)
                WHERE id = ? AND status = ?
                """,
                (
                    TaskStatus.RUNNING.value,
                    now + float(lease_seconds),
                    worker_id,
                    now,
                    row["id"],
                    TaskStatus.QUEUED.value,
                ),
            )
            updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (row["id"],)).fetchone()
        return self._record(updated) if updated else None

    def heartbeat(self, task_id: str, *, lease_seconds: float = 30.0, now: float | None = None) -> bool:
        now = time.time() if now is None else float(now)
        with self.transaction() as conn:
            cur = conn.execute(
                "UPDATE tasks SET lease_until = ? WHERE id = ? AND status = ?",
                (now + float(lease_seconds), task_id, TaskStatus.RUNNING.value),
            )
            return cur.rowcount == 1

    def complete(
        self,
        task_id: str,
        *,
        result: Mapping[str, Any] | None = None,
        now: float | None = None,
    ) -> bool:
        now = time.time() if now is None else float(now)
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None or row["status"] != TaskStatus.RUNNING.value:
                return False
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, finished_at = ?, result = ?, lease_until = NULL
                WHERE id = ?
                """,
                (TaskStatus.COMPLETED.value, now, self._dumps(result), task_id),
            )
            self._propagate_dependents(conn, task_id, now)
        return True

    def fail(
        self,
        task_id: str,
        error: str,
        *,
        now: float | None = None,
        retry_backoff: float = 0.0,
    ) -> TaskStatus | None:
        """Mark a running task failed, or requeue it when attempts remain.

        Returns the resulting status, or ``None`` when the task was not running.
        """
        now = time.time() if now is None else float(now)
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None or row["status"] != TaskStatus.RUNNING.value:
                return None

            attempts = int(row["attempts"])
            max_attempts = int(row["max_attempts"])
            if attempts < max_attempts:
                status = TaskStatus.QUEUED
                conn.execute(
                    """
                    UPDATE tasks
                    SET status = ?, available_at = ?, lease_until = NULL,
                        worker_id = NULL, last_error = ?
                    WHERE id = ?
                    """,
                    (status.value, now + float(retry_backoff), str(error), task_id),
                )
            else:
                status = TaskStatus.FAILED
                conn.execute(
                    """
                    UPDATE tasks
                    SET status = ?, finished_at = ?, lease_until = NULL,
                        worker_id = NULL, last_error = ?
                    WHERE id = ?
                    """,
                    (status.value, now, str(error), task_id),
                )
                self._propagate_dependents(conn, task_id, now)
        return status

    def cancel(self, task_id: str, reason: str = "", *, now: float | None = None) -> bool:
        now = time.time() if now is None else float(now)
        with self.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None or row["status"] in TERMINAL_STATUSES:
                return False
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, finished_at = ?, lease_until = NULL,
                    worker_id = NULL, last_error = ?
                WHERE id = ?
                """,
                (TaskStatus.CANCELLED.value, now, str(reason or row["last_error"] or ""), task_id),
            )
            self._propagate_dependents(conn, task_id, now)
        return True

    def recover_expired(self, *, now: float | None = None) -> int:
        """Return expired running tasks to the queue, or fail them if retries are exhausted."""
        now = time.time() if now is None else float(now)
        recovered = 0
        with self.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE status = ? AND lease_until IS NOT NULL AND lease_until < ?
                ORDER BY lease_until ASC
                """,
                (TaskStatus.RUNNING.value, now),
            ).fetchall()
            for row in rows:
                task_id = row["id"]
                attempts = int(row["attempts"])
                max_attempts = int(row["max_attempts"])
                if attempts < max_attempts:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET status = ?, available_at = ?, lease_until = NULL,
                            worker_id = NULL, last_error = ?
                        WHERE id = ?
                        """,
                        (
                            TaskStatus.QUEUED.value,
                            now,
                            "lease expired; requeued",
                            task_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET status = ?, finished_at = ?, lease_until = NULL,
                            worker_id = NULL, last_error = ?
                        WHERE id = ?
                        """,
                        (
                            TaskStatus.FAILED.value,
                            now,
                            "lease expired; retry budget exhausted",
                            task_id,
                        ),
                    )
                    self._propagate_dependents(conn, task_id, now)
                recovered += 1
        return recovered

    def _propagate_dependents(self, conn: sqlite3.Connection, task_id: str, now: float) -> None:
        """Promote or skip pending tasks whose dependency set changed.

        The traversal is iterative so a chain ``A -> B -> C`` is handled in one
        transaction without unbounded recursion.
        """
        queue = [task_id]
        visited: set[str] = set()
        while queue:
            changed_id = queue.pop()
            if changed_id in visited:
                continue
            visited.add(changed_id)

            pending = conn.execute(
                "SELECT * FROM tasks WHERE status = ?", (TaskStatus.PENDING.value,)
            ).fetchall()
            for row in pending:
                deps = tuple(self._loads(row["depends_on"]) or ())
                if changed_id not in deps:
                    continue
                dep_rows = {
                    dep["id"]: TaskStatus(dep["status"])
                    for dep in conn.execute(
                        "SELECT id, status FROM tasks WHERE id IN (%s)" % ",".join("?" for _ in deps),
                        deps,
                    ).fetchall()
                }
                missing = [d for d in deps if d not in dep_rows]
                if missing:
                    continue
                if any(dep_rows[d] in {TaskStatus.FAILED, TaskStatus.CANCELLED, TaskStatus.SKIPPED} for d in deps):
                    conn.execute(
                        "UPDATE tasks SET status = ?, finished_at = ?, last_error = ? WHERE id = ?",
                        (TaskStatus.SKIPPED.value, now, f"upstream {changed_id} did not complete", row["id"]),
                    )
                    queue.append(row["id"])
                elif all(dep_rows[d] is TaskStatus.COMPLETED for d in deps):
                    conn.execute(
                        "UPDATE tasks SET status = ?, available_at = ? WHERE id = ?",
                        (TaskStatus.QUEUED.value, now, row["id"]),
                    )
