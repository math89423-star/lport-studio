"""兼容入口：旧的 ``SerialExecutor`` 名称指向持久任务队列。

实际实现见 ``src.core.persistent_task_queue``。保留本文件是为了不打断既有
import 路径与测试；新代码应直接使用 ``PersistentTaskQueue``。
"""

from src.core.persistent_task_queue import PersistentTaskQueue

SerialExecutor = PersistentTaskQueue
