"""任务聚合值对象"""
from .task_status import TaskStatus
from .engine_type import EngineType
from .task_params import TaskParams, AssetUsage
from .task_output import TaskOutput, TaskError

__all__ = [
    "TaskStatus",
    "EngineType",
    "TaskParams",
    "AssetUsage",
    "TaskOutput",
    "TaskError",
]
