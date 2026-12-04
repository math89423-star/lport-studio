"""任务仓储接口（领域层）"""
from abc import ABC, abstractmethod
from typing import Optional, List
from datetime import datetime


class TaskRepository(ABC):
    """任务仓储接口

    定义任务持久化的契约，由基础设施层实现。
    遵循依赖倒置原则：领域层定义接口，基础设施层实现。
    """

    @abstractmethod
    def save(self, task: "Task") -> None:
        """保存任务（新增或更新）"""
        pass

    @abstractmethod
    def find_by_id(self, task_id: str) -> Optional["Task"]:
        """根据 ID 查找任务"""
        pass

    @abstractmethod
    def find_by_status(self, status: str, limit: int = 100) -> List["Task"]:
        """根据状态查找任务"""
        pass

    @abstractmethod
    def find_pending_tasks(self, limit: int = 100) -> List["Task"]:
        """查找待执行任务"""
        pass

    @abstractmethod
    def find_by_intent_id(self, intent_id: str) -> List["Task"]:
        """根据意图 ID 查找任务"""
        pass

    @abstractmethod
    def delete(self, task_id: str) -> None:
        """删除任务（软删除）"""
        pass

    @abstractmethod
    def count_by_status(self, status: str) -> int:
        """统计指定状态的任务数量"""
        pass

    @abstractmethod
    def find_active_tasks_by_gpu(self, gpu_id: int) -> List["Task"]:
        """查找指定 GPU 上的活跃任务"""
        pass
