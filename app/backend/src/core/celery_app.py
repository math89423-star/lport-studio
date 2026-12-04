# backend/app/core/celery_app.py
# 单机串行执行入口。
# 本文件仅保留工厂函数（兼容既有 import 路径）；实现见 serial_executor.py。
from src.core.persistent_task_queue import PersistentTaskQueue
from src.utils.logger import global_logger


def create_task_queue(config, app=None):
    """持久任务队列工厂。

    API 进程只负责入队；独立 worker 进程调用 ``run_forever()`` 串行消费。
    """
    q = PersistentTaskQueue(config, app=app)
    q.start()
    global_logger.info("🚀 持久任务队列已就绪（API 提交入队，worker 独立消费）")
    return q
