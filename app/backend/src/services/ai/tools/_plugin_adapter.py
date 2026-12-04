"""Plugin → 同步桥接

提供 run_async_in_sync: 在同步 @tool 函数中安全调用异步 plugin.execute()。
"""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable

# ── 常量 ──
_PLUGIN_EXEC_TIMEOUT = 120  # 秒: 插件异步执行的最大等待时间


def run_async_in_sync(coro: Awaitable[Any]) -> Any:
    """在同步上下文中运行异步协程。

    兼容已有 event loop (如 Flask + gevent) 和无 event loop 场景。
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        # 已有运行中的 loop — 使用线程池避免冲突
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(asyncio.run, coro)
            return future.result(timeout=_PLUGIN_EXEC_TIMEOUT)
    else:
        return asyncio.run(coro)
