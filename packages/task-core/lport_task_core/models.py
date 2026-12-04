"""Data types for the task core.

The public API is intentionally small: a task is a row with a state, a payload,
and a retry budget.  Dependencies are plain task ids; there is no hidden
in-process queue.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence


class TaskStatus(str, Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"

    @property
    def terminal(self) -> bool:
        return self in {
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.SKIPPED,
        }


TERMINAL_STATUSES = frozenset(
    {
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.SKIPPED,
    }
)


@dataclass(frozen=True)
class TaskSpec:
    """Input for :meth:`TaskQueue.submit`.

    ``depends_on`` is optional.  When supplied, the task stays pending until
    every dependency is completed; if any dependency ends failed / cancelled /
    skipped, the task is skipped instead of run.
    """

    kind: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    priority: int = 5
    max_attempts: int = 3
    depends_on: Sequence[str] = field(default_factory=tuple)
    task_id: str | None = None

    def __post_init__(self) -> None:
        if not str(self.kind).strip():
            raise ValueError("kind must not be empty")
        if int(self.max_attempts) < 1:
            raise ValueError("max_attempts must be >= 1")
        object.__setattr__(self, "depends_on", tuple(str(x) for x in self.depends_on))


@dataclass(frozen=True)
class TaskRecord:
    id: str
    kind: str
    payload: Mapping[str, Any]
    status: TaskStatus
    priority: int
    created_at: float
    available_at: float
    lease_until: float | None
    attempts: int
    max_attempts: int
    last_error: str | None
    result: Mapping[str, Any] | None
    depends_on: tuple[str, ...]
    started_at: float | None
    finished_at: float | None
    worker_id: str | None = None

    @property
    def terminal(self) -> bool:
        return self.status.terminal


@dataclass(frozen=True)
class QueueStats:
    pending: int = 0
    queued: int = 0
    running: int = 0
    completed: int = 0
    failed: int = 0
    cancelled: int = 0
    skipped: int = 0

    @property
    def total(self) -> int:
        return (
            self.pending
            + self.queued
            + self.running
            + self.completed
            + self.failed
            + self.cancelled
            + self.skipped
        )
