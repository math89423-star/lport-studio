"""Steward 日志读取。

只允许读 Config.STEWARD_LOG_PATH 和同目录下固定命名的 L-Port 日志文件；
不接受用户传入任意路径。返回尾部 N 行，避免大日志灌进 LLM。
"""

from __future__ import annotations

import os
from collections import deque
from typing import Any

from src.core.config import Config


_ALLOWED_NAMES = {'lport.log', 'backend.log', 'queue_worker.log', 'error.log'}


class StewardLogService:
    @staticmethod
    def tail(name: str = 'lport.log', lines: int = 60) -> dict[str, Any]:
        safe_name = (name or 'lport.log').strip()
        if safe_name not in _ALLOWED_NAMES:
            raise ValueError(f'不允许读取日志: {safe_name}')
        log_dir = os.path.dirname(Config.STEWARD_LOG_PATH)
        path = os.path.join(log_dir, safe_name)
        if not os.path.isfile(path):
            return {'file': safe_name, 'path': path, 'exists': False, 'lines': [], 'note': '日志文件不存在'}
        limit = max(1, min(int(lines or 60), 200))
        with open(path, 'r', encoding='utf-8', errors='replace') as handle:
            tail = list(deque(handle, maxlen=limit))
        return {
            'file': safe_name,
            'path': path,
            'exists': True,
            'lines': [line.rstrip('\n') for line in tail],
            'line_count': len(tail),
        }
