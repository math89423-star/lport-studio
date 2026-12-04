"""应用层用例测试"""
import pytest
from unittest.mock import Mock, MagicMock

from src.domain.task import Task, TaskStatus, EngineType, TaskParams, TaskOutput, TaskError
from src.application.task import CreateTaskUseCase, GetTaskUseCase, ExecuteTaskUseCase
from src.application.dto import CreateTaskDTO, UpdateTaskStatusDTO, TaskQueryDTO


@pytest.fixture
def mock_task_repository():
    """Mock 任务仓储"""
    return Mock()


@pytest.fixture
def sample_task():
    """示例任务"""
    params = TaskParams(prompt="test prompt")
    return Task.create(
        task_type="txt2img",
        engine_type=EngineType.COMFYUI,
        original_prompt="test prompt",
        params=params,
    )


class TestCreateTaskUseCase:
    """测试创建任务用例"""

    def test_create_task_success(self, mock_task_repository):
        """测试成功创建任务"""
        use_case = CreateTaskUseCase(mock_task_repository)

        dto = CreateTaskDTO(
            task_type="txt2img",
            engine_type="comfyui",
            original_prompt="test prompt",
            prompt="test prompt",
            negative_prompt="bad quality",
        )

        result = use_case.execute(dto)

        # 验证返回结果
        assert result.task_type == "txt2img"
        assert result.engine_type == "comfyui"
        assert result.status == "pending"
        assert result.prompt == "test prompt"

        # 验证仓储被调用
        mock_task_repository.save.assert_called_once()

    def test_create_task_with_invalid_engine_type(self, mock_task_repository):
        """测试无效引擎类型"""
        use_case = CreateTaskUseCase(mock_task_repository)

        dto = CreateTaskDTO(
            task_type="txt2img",
            engine_type="invalid_engine",
            original_prompt="test prompt",
        )

        with pytest.raises(ValueError, match="不支持的引擎类型"):
            use_case.execute(dto)

    def test_create_task_with_empty_prompt(self, mock_task_repository):
        """测试空提示词"""
        use_case = CreateTaskUseCase(mock_task_repository)

        dto = CreateTaskDTO(
            task_type="txt2img",
            engine_type="comfyui",
            original_prompt="",
        )

        with pytest.raises(ValueError, match="original_prompt 不能为空"):
            use_case.execute(dto)

    def test_create_task_with_asset_usage(self, mock_task_repository):
        """测试创建任务时包含资产使用"""
        use_case = CreateTaskUseCase(mock_task_repository)

        dto = CreateTaskDTO(
            task_type="txt2img",
            engine_type="comfyui",
            original_prompt="test prompt",
            checkpoint_name="sd_xl_base.safetensors",
            loras_used=["lora1.safetensors"],
            preset_id="preset-123",
        )

        result = use_case.execute(dto)

        assert result.id is not None
        mock_task_repository.save.assert_called_once()


class TestGetTaskUseCase:
    """测试查询任务用例"""

    def test_get_task_by_id_success(self, mock_task_repository, sample_task):
        """测试根据 ID 查询任务成功"""
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = GetTaskUseCase(mock_task_repository)

        result = use_case.execute(sample_task.id)

        assert result is not None
        assert result.id == sample_task.id
        assert result.status == "pending"
        mock_task_repository.find_by_id.assert_called_once_with(sample_task.id)

    def test_get_task_by_id_not_found(self, mock_task_repository):
        """测试查询不存在的任务"""
        mock_task_repository.find_by_id.return_value = None
        use_case = GetTaskUseCase(mock_task_repository)

        result = use_case.execute("nonexistent-id")

        assert result is None
        mock_task_repository.find_by_id.assert_called_once_with("nonexistent-id")

    def test_query_tasks_by_status(self, mock_task_repository, sample_task):
        """测试根据状态查询任务"""
        mock_task_repository.find_by_status.return_value = [sample_task]
        use_case = GetTaskUseCase(mock_task_repository)

        query_dto = TaskQueryDTO(status="pending", limit=10)
        results = use_case.execute_query(query_dto)

        assert len(results) == 1
        assert results[0].status == "pending"
        mock_task_repository.find_by_status.assert_called_once_with("pending", limit=10)

    def test_query_tasks_by_intent_id(self, mock_task_repository, sample_task):
        """测试根据意图 ID 查询任务"""
        mock_task_repository.find_by_intent_id.return_value = [sample_task]
        use_case = GetTaskUseCase(mock_task_repository)

        query_dto = TaskQueryDTO(source_intent_id="intent-123")
        results = use_case.execute_query(query_dto)

        assert len(results) == 1
        mock_task_repository.find_by_intent_id.assert_called_once_with("intent-123")


class TestExecuteTaskUseCase:
    """测试执行任务用例"""

    def test_start_task_success(self, mock_task_repository, sample_task):
        """测试开始任务成功"""
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        result = use_case.start_task(sample_task.id, gpu_id=0)

        assert result.status == "running"
        assert result.gpu_id == 0
        assert result.started_at is not None
        mock_task_repository.save.assert_called_once()

    def test_start_task_not_found(self, mock_task_repository):
        """测试开始不存在的任务"""
        mock_task_repository.find_by_id.return_value = None
        use_case = ExecuteTaskUseCase(mock_task_repository)

        with pytest.raises(ValueError, match="任务不存在"):
            use_case.start_task("nonexistent-id")

    def test_complete_task_success(self, mock_task_repository, sample_task):
        """测试完成任务成功"""
        sample_task.start()
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        dto = UpdateTaskStatusDTO(
            task_id=sample_task.id,
            status="completed",
            image_url="http://example.com/image.png",
            thumbnail_url="http://example.com/thumb.png",
        )

        result = use_case.complete_task(dto)

        assert result.status == "completed"
        assert result.image_url == "http://example.com/image.png"
        assert result.completed_at is not None
        mock_task_repository.save.assert_called_once()

    def test_fail_task_success(self, mock_task_repository, sample_task):
        """测试任务失败"""
        sample_task.start()
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        dto = UpdateTaskStatusDTO(
            task_id=sample_task.id,
            status="failed",
            error_message="GPU out of memory",
            error_traceback="stack trace",
        )

        result = use_case.fail_task(dto)

        assert result.status == "failed"
        assert result.error_message == "GPU out of memory"
        mock_task_repository.save.assert_called_once()

    def test_cancel_task_success(self, mock_task_repository, sample_task):
        """测试取消任务"""
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        result = use_case.cancel_task(sample_task.id)

        assert result.status == "cancelled"
        mock_task_repository.save.assert_called_once()

    def test_retry_task_success(self, mock_task_repository, sample_task):
        """测试重试任务"""
        sample_task.start()
        sample_task.fail(TaskError(message="error"))
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        result = use_case.retry_task(sample_task.id)

        assert result.status == "pending"
        assert result.healing_attempts == 1
        mock_task_repository.save.assert_called_once()

    def test_record_healing_attempt(self, mock_task_repository, sample_task):
        """测试记录自愈尝试"""
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        result = use_case.record_healing_attempt(sample_task.id)

        assert result.healing_attempts == 1
        mock_task_repository.save.assert_called_once()

    def test_record_token_usage(self, mock_task_repository, sample_task):
        """测试记录 Token 使用"""
        mock_task_repository.find_by_id.return_value = sample_task
        use_case = ExecuteTaskUseCase(mock_task_repository)

        result = use_case.record_token_usage(sample_task.id, tokens=100)

        assert result.token_used == 100
        mock_task_repository.save.assert_called_once()
