#!/usr/bin/env python3
"""queue-worker 容器健康检查：确认镜像里有 worker 进程在跑。"""
from __future__ import annotations

import pathlib
import sys

_WORKER_NEEDLE = b'src.queue_worker'
_PROC_ROOT = pathlib.Path('/proc')


def main() -> int:
    for cmdline_path in _PROC_ROOT.glob('[0-9]*/cmdline'):
        try:
            cmdline = cmdline_path.read_bytes()
        except OSError:
            continue
        if _WORKER_NEEDLE in cmdline:
            return 0
    return 1


if __name__ == '__main__':
    sys.exit(main())
