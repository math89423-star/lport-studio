"""任务状态值对象"""
from enum import Enum
from typing import Set


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    def can_transition_to(self, target: "TaskStatus") -> bool:
        """检查是否可以转换到目标状态"""
        valid_transitions = {
            TaskStatus.PENDING: {TaskStatus.QUEUED, TaskStatus.RUNNING, TaskStatus.CANCELLED},
            TaskStatus.QUEUED: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
            TaskStatus.RUNNING: {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED},
            TaskStatus.COMPLETED: set(),  # 终态
            TaskStatus.FAILED: {TaskStatus.PENDING},  # 允许重试
            TaskStatus.CANCELLED: set(),  # 终态
        }
        return target in valid_transitions.get(self, set())

    def is_terminal(self) -> bool:
        """是否为终态"""
        return self in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}

    def is_active(self) -> bool:
        """是否为活跃状态"""
        return self in {TaskStatus.PENDING, TaskStatus.QUEUED, TaskStatus.RUNNING}
