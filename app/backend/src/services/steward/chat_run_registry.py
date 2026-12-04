"""Steward 聊天运行注册表。

一轮 SSE 对话可能运行几分钟。用户点“立即发送”时，需要按 run_id 取消
当前轮，并确认后台子进程已经退出后再开始下一轮，避免同一会话的 DSH
写句柄冲突。注册表只存在于当前进程，不持久化。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from src.services.ai.streaming_service import StreamCallback


@dataclass
class ChatRun:
    run_id: str
    session_id: Optional[str]
    callback: StreamCallback
    started_at: float = field(default_factory=time.monotonic)
    finished: threading.Event = field(default_factory=threading.Event)


class StewardChatRunRegistry:
    """进程内 in-flight run 表；负责协作取消和结束确认。"""

    _lock = threading.Lock()
    _runs: dict[str, ChatRun] = {}

    @classmethod
    def register(
        cls,
        run_id: str,
        session_id: Optional[str],
        callback: StreamCallback,
    ) -> bool:
        """登记一轮对话；同一 run_id 仍在执行时拒绝覆盖。"""
        with cls._lock:
            current = cls._runs.get(run_id)
            if current is not None and not current.finished.is_set():
                return False
            cls._runs[run_id] = ChatRun(
                run_id=run_id,
                session_id=session_id,
                callback=callback,
            )
            return True

    @classmethod
    def finish(cls, run_id: str) -> None:
        """后台线程结束时注销，并唤醒正在等待的取消请求。"""
        with cls._lock:
            run = cls._runs.pop(run_id, None)
        if run is not None:
            run.finished.set()

    @classmethod
    def cancel(
        cls,
        run_id: str,
        *,
        session_id: Optional[str] = None,
        wait_timeout: float = 25.0,
    ) -> dict[str, Any]:
        """取消指定 run，等待后台线程真正结束（最多 wait_timeout 秒）。"""
        with cls._lock:
            run = cls._runs.get(run_id)
        if run is None:
            return {'run_id': run_id, 'status': 'not_found', 'finished': True}
        if session_id and run.session_id and session_id != run.session_id:
            return {'run_id': run_id, 'status': 'not_found', 'finished': True}
        if run.finished.is_set():
            return {'run_id': run_id, 'status': 'finished', 'finished': True}

        run.callback.cancel(notify=True)
        finished = run.finished.wait(max(0.0, wait_timeout))
        return {
            'run_id': run_id,
            'status': 'cancelled' if finished else 'cancelling',
            'finished': finished,
        }

    @classmethod
    def active_count(cls) -> int:
        with cls._lock:
            return sum(1 for run in cls._runs.values() if not run.finished.is_set())
