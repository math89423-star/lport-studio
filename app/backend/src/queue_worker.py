"""独立任务队列 worker 入口。

用法（容器内）：

    python -m src.queue_worker

worker 只消费 ``task_logs`` 中的 pending/queued 任务；API 进程不启动任何
执行线程。这样 ``POST /api/generate`` 可以立即返回，队列页也能看到真实的
排队/运行/完成状态。
"""

from __future__ import annotations

from src import create_app
from src.core import extensions
from src.utils.logger import global_logger


def main() -> None:
    app = create_app(role='queue_worker')
    queue = extensions.task_queue
    if queue is None:
        raise RuntimeError('持久任务队列未初始化')
    global_logger.info("🚀 独立队列 worker 启动完成")
    queue.run_forever(app)


if __name__ == '__main__':
    main()
