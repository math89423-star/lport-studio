"""请求级会话上下文 — 让工具能读取当前画布/参数单状态。

chat_service 在每轮对话前写入, 工具函数按需读取。
使用 thread-local 存储, 兼容多线程并发请求。
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

_local = threading.local()


def set_current_context(ctx: Dict[str, Any], session_id: str, domain: str) -> None:
    """设置当前请求的上下文 (chat_service 每轮对话前调用)。"""
    _local.ctx = ctx
    _local.session_id = session_id
    _local.domain = domain


def get_current_context() -> Optional[Dict[str, Any]]:
    """获取当前请求的上下文。无请求上下文时返回 None。"""
    return getattr(_local, "ctx", None)


def get_current_session_id() -> Optional[str]:
    """获取当前请求的 session_id。"""
    return getattr(_local, "session_id", None)


def get_current_domain() -> str:
    """获取当前请求的 domain。"""
    return getattr(_local, "domain", "pipeline")


def clear_current_context() -> None:
    """清除当前请求上下文 (请求结束时调用)。"""
    _local.ctx = None
    _local.session_id = None
    _local.domain = None
