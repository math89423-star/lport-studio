"""任务领域事件"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class TaskEvent:
    """任务事件基类"""
    task_id: str
    occurred_at: datetime


@dataclass(frozen=True)
class TaskCreated(TaskEvent):
    """任务创建事件"""
    task_type: str
    engine_type: str


@dataclass(frozen=True)
class TaskStarted(TaskEvent):
    """任务开始执行事件"""
    gpu_id: Optional[int]


@dataclass(frozen=True)
class TaskCompleted(TaskEvent):
    """任务完成事件"""
    execution_time_ms: Optional[int]


@dataclass(frozen=True)
class TaskFailed(TaskEvent):
    """任务失败事件"""
    error_message: str
    healing_attempts: int


@dataclass(frozen=True)
class TaskCancelled(TaskEvent):
    """任务取消事件"""
    pass
