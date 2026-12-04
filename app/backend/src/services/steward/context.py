"""Steward 运行上下文：把当前会话与 SSE 回调传给 LangChain 工具。

工具函数由 LLMService 在后台线程中调用；ContextVar 比线程局部变量更适合
Flask/Gunicorn 的请求线程模型，也避免把 session_id 拼进 LLM 可见的参数面。
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
from typing import Any, Iterator, Optional

_session_id: contextvars.ContextVar[str] = contextvars.ContextVar('steward_session_id', default='')
_callback: contextvars.ContextVar[Optional[Any]] = contextvars.ContextVar('steward_callback', default=None)


def current_session_id() -> str:
    return _session_id.get()


def current_callback() -> Optional[Any]:
    return _callback.get()


@contextmanager
def steward_tool_context(session_id: str, callback: Optional[Any] = None) -> Iterator[None]:
    token_session = _session_id.set(session_id or '')
    token_callback = _callback.set(callback)
    try:
        yield
    finally:
        _callback.reset(token_callback)
        _session_id.reset(token_session)
