"""任务聚合根"""
from .entities import Task
from .value_objects import (
    TaskStatus,
    EngineType,
    TaskParams,
    TaskOutput,
    TaskError,
    AssetUsage,
)
from .repositories import TaskRepository
from .events import (
    TaskEvent,
    TaskCreated,
    TaskStarted,
    TaskCompleted,
    TaskFailed,
    TaskCancelled,
)

__all__ = [
    # 实体
    "Task",
    # 值对象
    "TaskStatus",
    "EngineType",
    "TaskParams",
    "TaskOutput",
    "TaskError",
    "AssetUsage",
    # 仓储
    "TaskRepository",
    # 事件
    "TaskEvent",
    "TaskCreated",
    "TaskStarted",
    "TaskCompleted",
    "TaskFailed",
    "TaskCancelled",
]
