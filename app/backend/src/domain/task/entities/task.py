"""任务实体（充血模型）"""
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Optional, Dict, Any
import uuid

from ..value_objects import (
    TaskStatus,
    EngineType,
    TaskParams,
    TaskOutput,
    TaskError,
    AssetUsage,
)
from ..events.task_events import (
    TaskCreated,
    TaskStarted,
    TaskCompleted,
    TaskFailed,
    TaskCancelled,
)


class Task:
    """任务聚合根（充血模型）

    包含任务的核心业务逻辑：
    - 状态转换
    - 执行控制
    - 自愈机制
    - 资源追踪
    """

    def __init__(
        self,
        task_id: str,
        task_type: str,
        engine_type: EngineType,
        original_prompt: str,
        params: TaskParams,
        status: TaskStatus = TaskStatus.PENDING,
        gpu_id: Optional[int] = None,
        source_intent_id: Optional[str] = None,
        asset_usage: Optional[AssetUsage] = None,
        uploaded_image_path: Optional[str] = None,
        created_at: Optional[datetime] = None,
    ):
        # 标识
        self._id = task_id
        self._version = 1  # 乐观锁版本号

        # 基本信息
        self._task_type = task_type
        self._engine_type = engine_type
        self._original_prompt = original_prompt
        self._params = params

        # 状态
        self._status = status
        self._output: Optional[TaskOutput] = None
        self._error: Optional[TaskError] = None

        # 执行控制
        self._gpu_id = gpu_id
        self._healing_attempts = 0
        self._token_used = 0

        # 关联
        self._source_intent_id = source_intent_id
        self._asset_usage = asset_usage or AssetUsage()
        self._uploaded_image_path = uploaded_image_path

        # 时间戳
        self._created_at = created_at or datetime.now(UTC)
        self._updated_at = self._created_at
        self._started_at: Optional[datetime] = None
        self._completed_at: Optional[datetime] = None

        # 用户交互
        self._is_favorite = False
        self._user_rating = 0
        self._notes: Optional[str] = None
        self._tags: Optional[str] = None

        # 领域事件
        self._domain_events = []

    # ==================== 属性访问器 ====================

    @property
    def id(self) -> str:
        return self._id

    @property
    def version(self) -> int:
        return self._version

    @property
    def task_type(self) -> str:
        return self._task_type

    @property
    def engine_type(self) -> EngineType:
        return self._engine_type

    @property
    def status(self) -> TaskStatus:
        return self._status

    @property
    def original_prompt(self) -> str:
        return self._original_prompt

    @property
    def params(self) -> TaskParams:
        return self._params

    @property
    def output(self) -> Optional[TaskOutput]:
        return self._output

    @property
    def error(self) -> Optional[TaskError]:
        return self._error

    @property
    def gpu_id(self) -> Optional[int]:
        return self._gpu_id

    @property
    def healing_attempts(self) -> int:
        return self._healing_attempts

    @property
    def token_used(self) -> int:
        return self._token_used

    @property
    def source_intent_id(self) -> Optional[str]:
        return self._source_intent_id

    @property
    def asset_usage(self) -> AssetUsage:
        return self._asset_usage

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def started_at(self) -> Optional[datetime]:
        return self._started_at

    @property
    def completed_at(self) -> Optional[datetime]:
        return self._completed_at

    @property
    def execution_time_ms(self) -> Optional[int]:
        """计算执行时间（毫秒）"""
        if self._started_at and self._completed_at:
            delta = self._completed_at - self._started_at
            return int(delta.total_seconds() * 1000)
        return None

    @property
    def domain_events(self) -> list:
        """获取领域事件"""
        return self._domain_events

    # ==================== 工厂方法 ====================

    @classmethod
    def create(
        cls,
        task_type: str,
        engine_type: EngineType,
        original_prompt: str,
        params: TaskParams,
        gpu_id: Optional[int] = None,
        source_intent_id: Optional[str] = None,
        asset_usage: Optional[AssetUsage] = None,
        uploaded_image_path: Optional[str] = None,
    ) -> "Task":
        """创建新任务"""
        task_id = str(uuid.uuid4())
        task = cls(
            task_id=task_id,
            task_type=task_type,
            engine_type=engine_type,
            original_prompt=original_prompt,
            params=params,
            gpu_id=gpu_id,
            source_intent_id=source_intent_id,
            asset_usage=asset_usage,
            uploaded_image_path=uploaded_image_path,
        )

        # 发布领域事件
        task._add_domain_event(TaskCreated(
            task_id=task_id,
            task_type=task_type,
            engine_type=engine_type.value,
            occurred_at=task._created_at,
        ))

        return task

    # ==================== 业务逻辑 ====================

    def start(self, gpu_id: Optional[int] = None) -> None:
        """开始执行任务"""
        if not self._status.can_transition_to(TaskStatus.RUNNING):
            raise ValueError(f"任务状态 {self._status.value} 无法转换为 running")

        self._status = TaskStatus.RUNNING
        self._started_at = datetime.now(UTC)
        self._updated_at = self._started_at

        if gpu_id is not None:
            self._gpu_id = gpu_id

        # 发布领域事件
        self._add_domain_event(TaskStarted(
            task_id=self._id,
            gpu_id=self._gpu_id,
            occurred_at=self._started_at,
        ))

    def complete(self, output: TaskOutput) -> None:
        """完成任务"""
        if not self._status.can_transition_to(TaskStatus.COMPLETED):
            raise ValueError(f"任务状态 {self._status.value} 无法转换为 completed")

        self._status = TaskStatus.COMPLETED
        self._output = output
        self._completed_at = datetime.now(UTC)
        self._updated_at = self._completed_at

        # 发布领域事件
        self._add_domain_event(TaskCompleted(
            task_id=self._id,
            execution_time_ms=self.execution_time_ms,
            occurred_at=self._completed_at,
        ))

    def fail(self, error: TaskError) -> None:
        """任务失败"""
        if not self._status.can_transition_to(TaskStatus.FAILED):
            raise ValueError(f"任务状态 {self._status.value} 无法转换为 failed")

        self._status = TaskStatus.FAILED
        self._error = error
        self._completed_at = datetime.now(UTC)
        self._updated_at = self._completed_at

        # 发布领域事件
        self._add_domain_event(TaskFailed(
            task_id=self._id,
            error_message=error.message,
            healing_attempts=self._healing_attempts,
            occurred_at=self._completed_at,
        ))

    def cancel(self) -> None:
        """取消任务"""
        if not self._status.can_transition_to(TaskStatus.CANCELLED):
            raise ValueError(f"任务状态 {self._status.value} 无法转换为 cancelled")

        self._status = TaskStatus.CANCELLED
        self._completed_at = datetime.now(UTC)
        self._updated_at = self._completed_at

        # 发布领域事件
        self._add_domain_event(TaskCancelled(
            task_id=self._id,
            occurred_at=self._completed_at,
        ))

    def retry(self) -> None:
        """重试任务（从失败状态恢复）"""
        if self._status != TaskStatus.FAILED:
            raise ValueError("只有失败的任务才能重试")

        self._status = TaskStatus.PENDING
        self._error = None
        self._started_at = None
        self._completed_at = None
        self._updated_at = datetime.now(UTC)
        self._healing_attempts += 1

    def record_healing_attempt(self) -> None:
        """记录自愈尝试"""
        self._healing_attempts += 1
        self._updated_at = datetime.now(UTC)

    def record_token_usage(self, tokens: int) -> None:
        """记录 Token 使用量"""
        self._token_used += tokens
        self._updated_at = datetime.now(UTC)

    def assign_gpu(self, gpu_id: int) -> None:
        """分配 GPU"""
        self._gpu_id = gpu_id
        self._updated_at = datetime.now(UTC)

    def mark_as_favorite(self) -> None:
        """标记为收藏"""
        self._is_favorite = True
        self._updated_at = datetime.now(UTC)

    def unmark_as_favorite(self) -> None:
        """取消收藏"""
        self._is_favorite = False
        self._updated_at = datetime.now(UTC)

    def rate(self, rating: int) -> None:
        """评分（0-5）"""
        if not 0 <= rating <= 5:
            raise ValueError("评分必须在 0-5 之间")
        self._user_rating = rating
        self._updated_at = datetime.now(UTC)

    def add_notes(self, notes: str) -> None:
        """添加备注"""
        self._notes = notes
        self._updated_at = datetime.now(UTC)

    # ==================== 业务规则 ====================

    def can_be_cancelled(self) -> bool:
        """是否可以取消"""
        return self._status.is_active()

    def can_be_retried(self) -> bool:
        """是否可以重试"""
        return self._status == TaskStatus.FAILED

    def requires_gpu(self) -> bool:
        """是否需要 GPU"""
        return self._engine_type.requires_gpu()

    def is_cloud_task(self) -> bool:
        """是否为云端任务"""
        return self._engine_type.is_cloud()

    def has_exceeded_healing_limit(self, max_attempts: int = 3) -> bool:
        """是否超过自愈次数限制"""
        return self._healing_attempts >= max_attempts

    # ==================== 领域事件 ====================

    def _add_domain_event(self, event) -> None:
        """添加领域事件"""
        self._domain_events.append(event)

    def clear_domain_events(self) -> None:
        """清空领域事件"""
        self._domain_events.clear()
