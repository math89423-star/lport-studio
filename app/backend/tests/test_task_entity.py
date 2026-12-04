"""任务实体单元测试"""
import pytest
from datetime import datetime

from src.domain.task import (
    Task,
    TaskStatus,
    EngineType,
    TaskParams,
    TaskOutput,
    TaskError,
    AssetUsage,
)


class TestTaskCreation:
    """测试任务创建"""

    def test_create_task_with_minimal_params(self):
        """测试最小参数创建任务"""
        params = TaskParams(prompt="test prompt")
        task = Task.create(
            task_type="txt2img",
            engine_type=EngineType.COMFYUI,
            original_prompt="test prompt",
            params=params,
        )

        assert task.id is not None
        assert task.status == TaskStatus.PENDING
        assert task.task_type == "txt2img"
        assert task.engine_type == EngineType.COMFYUI
        assert task.healing_attempts == 0
        assert task.token_used == 0
        assert len(task.domain_events) == 1  # TaskCreated 事件

    def test_create_task_with_full_params(self):
        """测试完整参数创建任务"""
        params = TaskParams(prompt="test prompt", negative_prompt="bad quality")
        asset_usage = AssetUsage(checkpoint_name="sd_xl_base.safetensors")

        task = Task.create(
            task_type="txt2img",
            engine_type=EngineType.COMFYUI,
            original_prompt="test prompt",
            params=params,
            gpu_id=0,
            source_intent_id="intent-123",
            asset_usage=asset_usage,
        )

        assert task.gpu_id == 0
        assert task.source_intent_id == "intent-123"
        assert task.asset_usage.checkpoint_name == "sd_xl_base.safetensors"


class TestTaskStatusTransitions:
    """测试任务状态转换"""

    def test_start_task(self):
        """测试开始任务"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.start(gpu_id=0)

        assert task.status == TaskStatus.RUNNING
        assert task.started_at is not None
        assert task.gpu_id == 0
        assert len(task.domain_events) == 2  # TaskCreated + TaskStarted

    def test_complete_task(self):
        """测试完成任务"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task.start()

        output = TaskOutput(image_url="http://example.com/image.png")
        task.complete(output)

        assert task.status == TaskStatus.COMPLETED
        assert task.completed_at is not None
        assert task.output == output
        assert task.execution_time_ms is not None
        assert len(task.domain_events) == 3  # TaskCreated + TaskStarted + TaskCompleted

    def test_fail_task(self):
        """测试任务失败"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task.start()

        error = TaskError(message="GPU out of memory")
        task.fail(error)

        assert task.status == TaskStatus.FAILED
        assert task.completed_at is not None
        assert task.error == error
        assert len(task.domain_events) == 3  # TaskCreated + TaskStarted + TaskFailed

    def test_cancel_task(self):
        """测试取消任务"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.cancel()

        assert task.status == TaskStatus.CANCELLED
        assert task.completed_at is not None
        assert len(task.domain_events) == 2  # TaskCreated + TaskCancelled

    def test_retry_failed_task(self):
        """测试重试失败任务"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task.start()
        task.fail(TaskError(message="error"))

        task.retry()

        assert task.status == TaskStatus.PENDING
        assert task.error is None
        assert task.started_at is None
        assert task.completed_at is None
        assert task.healing_attempts == 1

    def test_invalid_status_transition(self):
        """测试无效状态转换"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task.start()
        task.complete(TaskOutput(image_url="test.png"))

        # 已完成的任务不能再次开始
        with pytest.raises(ValueError, match="无法转换"):
            task.start()


class TestTaskBusinessRules:
    """测试任务业务规则"""

    def test_requires_gpu_for_local_engine(self):
        """测试本地引擎需要 GPU"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert task.requires_gpu() is True

    def test_no_gpu_required_for_cloud_engine(self):
        """测试云端引擎不需要 GPU"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.CLOUD, "test", params)

        assert task.requires_gpu() is False
        assert task.is_cloud_task() is True

    def test_can_be_cancelled_when_active(self):
        """测试活跃任务可以取消"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert task.can_be_cancelled() is True

        task.start()
        assert task.can_be_cancelled() is True

        task.complete(TaskOutput(image_url="test.png"))
        assert task.can_be_cancelled() is False

    def test_can_be_retried_when_failed(self):
        """测试失败任务可以重试"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert task.can_be_retried() is False

        task.start()
        task.fail(TaskError(message="error"))
        assert task.can_be_retried() is True

    def test_healing_attempts_limit(self):
        """测试自愈次数限制"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert task.has_exceeded_healing_limit(max_attempts=3) is False

        task.record_healing_attempt()
        task.record_healing_attempt()
        task.record_healing_attempt()

        assert task.has_exceeded_healing_limit(max_attempts=3) is True


class TestTaskMetrics:
    """测试任务指标"""

    def test_record_token_usage(self):
        """测试记录 Token 使用"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.record_token_usage(100)
        task.record_token_usage(50)

        assert task.token_used == 150

    def test_execution_time_calculation(self):
        """测试执行时间计算"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert task.execution_time_ms is None

        task.start()
        task.complete(TaskOutput(image_url="test.png"))

        assert task.execution_time_ms is not None
        assert task.execution_time_ms >= 0


class TestTaskUserInteraction:
    """测试任务用户交互"""

    def test_mark_as_favorite(self):
        """测试标记收藏"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.mark_as_favorite()
        assert task._is_favorite is True

        task.unmark_as_favorite()
        assert task._is_favorite is False

    def test_rate_task(self):
        """测试任务评分"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.rate(5)
        assert task._user_rating == 5

        with pytest.raises(ValueError, match="评分必须在 0-5 之间"):
            task.rate(6)

    def test_add_notes(self):
        """测试添加备注"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        task.add_notes("这是一个测试备注")
        assert task._notes == "这是一个测试备注"


class TestDomainEvents:
    """测试领域事件"""

    def test_task_created_event(self):
        """测试任务创建事件"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        events = task.domain_events
        assert len(events) == 1
        assert events[0].task_id == task.id
        assert events[0].task_type == "txt2img"

    def test_clear_domain_events(self):
        """测试清空领域事件"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)

        assert len(task.domain_events) == 1

        task.clear_domain_events()
        assert len(task.domain_events) == 0
