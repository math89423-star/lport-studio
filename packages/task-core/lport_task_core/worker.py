"""A deliberately small single-process worker.

It is not a scheduler or a distributed worker pool.  It demonstrates the
contract the queue depends on: claim -> handler -> complete/fail.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Mapping

from .models import TaskRecord
from .queue import TaskQueue

Handler = Callable[[TaskRecord], Mapping[str, Any] | None]


class Worker:
    def __init__(
        self,
        queue: TaskQueue,
        handler: Handler,
        *,
        worker_id: str = "worker-1",
        lease_seconds: float = 30.0,
    ) -> None:
        self.queue = queue
        self.handler = handler
        self.worker_id = worker_id
        self.lease_seconds = float(lease_seconds)

    def run_once(self) -> TaskRecord | None:
        task = self.queue.claim(self.worker_id, lease_seconds=self.lease_seconds)
        if task is None:
            return None
        try:
            result = self.handler(task)
        except Exception as exc:  # keep the exact exception text for operators
            self.queue.fail(task.id, f"{type(exc).__name__}: {exc}")
            return task
        self.queue.complete(task.id, result=result)
        return task

    def run_forever(self, stop_event: threading.Event, *, poll_interval: float = 0.1) -> None:
        while not stop_event.is_set():
            task = self.run_once()
            if task is None:
                stop_event.wait(max(0.0, float(poll_interval)))
