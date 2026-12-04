"""任务仓储集成测试"""
import pytest
from datetime import datetime

from src import create_app
from src.domain.task import Task, TaskStatus, EngineType, TaskParams, TaskOutput, TaskError, AssetUsage
from src.infrastructure.persistence.repositories.task_repository_impl import TaskRepositoryImpl
from src.core.extensions import db


@pytest.fixture(scope='module')
def app():
    """Flask 应用 fixture"""
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture(scope='module')
def app_context(app):
    """应用上下文 fixture"""
    with app.app_context():
        yield


@pytest.fixture
def task_repository(app_context):
    """任务仓储 fixture"""
    return TaskRepositoryImpl()


@pytest.fixture
def sample_task():
    """示例任务 fixture"""
    params = TaskParams(prompt="test prompt", negative_prompt="bad quality")
    return Task.create(
        task_type="txt2img",
        engine_type=EngineType.COMFYUI,
        original_prompt="test prompt",
        params=params,
        gpu_id=0,
    )


class TestTaskRepositorySave:
    """测试任务保存"""

    def test_save_new_task(self, task_repository, sample_task):
        """测试保存新任务"""
        task_repository.save(sample_task)

        # 验证保存成功
        found_task = task_repository.find_by_id(sample_task.id)
        assert found_task is not None
        assert found_task.id == sample_task.id
        assert found_task.status == TaskStatus.PENDING
        assert found_task.task_type == "txt2img"

    def test_save_updates_existing_task(self, task_repository, sample_task):
        """测试更新现有任务"""
        # 保存初始任务
        task_repository.save(sample_task)

        # 修改任务
        sample_task.start(gpu_id=1)
        task_repository.save(sample_task)

        # 验证更新成功
        found_task = task_repository.find_by_id(sample_task.id)
        assert found_task.status == TaskStatus.RUNNING
        assert found_task.gpu_id == 1
        assert found_task.started_at is not None


class TestTaskRepositoryFind:
    """测试任务查找"""

    def test_find_by_id(self, task_repository, sample_task):
        """测试根据 ID 查找"""
        task_repository.save(sample_task)

        found_task = task_repository.find_by_id(sample_task.id)
        assert found_task is not None
        assert found_task.id == sample_task.id

    def test_find_by_id_returns_none_for_nonexistent(self, task_repository):
        """测试查找不存在的任务"""
        found_task = task_repository.find_by_id("nonexistent-id")
        assert found_task is None

    def test_find_by_status(self, task_repository):
        """测试根据状态查找"""
        # 创建多个任务
        params = TaskParams(prompt="test")
        task1 = Task.create("txt2img", EngineType.COMFYUI, "test1", params)
        task2 = Task.create("txt2img", EngineType.COMFYUI, "test2", params)
        task3 = Task.create("txt2img", EngineType.COMFYUI, "test3", params)

        task_repository.save(task1)
        task_repository.save(task2)
        task_repository.save(task3)

        # 修改一个任务状态
        task2.start()
        task_repository.save(task2)

        # 查找 pending 任务
        pending_tasks = task_repository.find_by_status('pending')
        assert len(pending_tasks) >= 2
        assert all(t.status == TaskStatus.PENDING for t in pending_tasks)

    def test_find_pending_tasks(self, task_repository, sample_task):
        """测试查找待执行任务"""
        task_repository.save(sample_task)

        pending_tasks = task_repository.find_pending_tasks()
        assert len(pending_tasks) >= 1
        assert any(t.id == sample_task.id for t in pending_tasks)

    def test_find_by_intent_id(self, task_repository):
        """测试根据意图 ID 查找"""
        params = TaskParams(prompt="test")
        task = Task.create(
            "txt2img",
            EngineType.COMFYUI,
            "test",
            params,
            source_intent_id="intent-123"
        )
        task_repository.save(task)

        tasks = task_repository.find_by_intent_id("intent-123")
        assert len(tasks) >= 1
        assert any(t.id == task.id for t in tasks)

    def test_find_active_tasks_by_gpu(self, task_repository):
        """测试查找 GPU 上的活跃任务"""
        params = TaskParams(prompt="test")
        task1 = Task.create("txt2img", EngineType.COMFYUI, "test1", params, gpu_id=0)
        task2 = Task.create("txt2img", EngineType.COMFYUI, "test2", params, gpu_id=0)
        task3 = Task.create("txt2img", EngineType.COMFYUI, "test3", params, gpu_id=1)

        task1.start()
        task2.start()
        task3.start()

        task_repository.save(task1)
        task_repository.save(task2)
        task_repository.save(task3)

        # 查找 GPU 0 上的任务
        gpu0_tasks = task_repository.find_active_tasks_by_gpu(0)
        assert len(gpu0_tasks) >= 2
        assert all(t.gpu_id == 0 for t in gpu0_tasks)


class TestTaskRepositoryDelete:
    """测试任务删除"""

    def test_delete_task(self, task_repository, sample_task):
        """测试软删除任务"""
        task_repository.save(sample_task)

        # 删除任务
        task_repository.delete(sample_task.id)

        # 验证无法查找到
        found_task = task_repository.find_by_id(sample_task.id)
        assert found_task is None


class TestTaskRepositoryCount:
    """测试任务统计"""

    def test_count_by_status(self, task_repository):
        """测试统计任务数量"""
        # 获取初始数量
        initial_count = task_repository.count_by_status('pending')

        # 创建新任务
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task_repository.save(task)

        # 验证数量增加
        new_count = task_repository.count_by_status('pending')
        assert new_count == initial_count + 1


class TestTaskRepositoryDataMapper:
    """测试数据映射"""

    def test_maps_all_fields_correctly(self, task_repository):
        """测试所有字段正确映射"""
        # 创建完整任务
        params = TaskParams(
            prompt="test prompt",
            negative_prompt="bad quality",
            workflow_data={"nodes": []},
            extra_params={"seed": 42}
        )
        asset_usage = AssetUsage(
            checkpoint_name="sd_xl_base.safetensors",
            loras_used=["lora1.safetensors"],
            preset_id="preset-123"
        )

        task = Task.create(
            task_type="txt2img",
            engine_type=EngineType.COMFYUI,
            original_prompt="test prompt",
            params=params,
            gpu_id=0,
            source_intent_id="intent-123",
            asset_usage=asset_usage,
        )

        # 开始并完成任务
        task.start()
        output = TaskOutput(
            image_url="http://example.com/image.png",
            thumbnail_url="http://example.com/thumb.png",
            output_data={"images": ["image1.png"]}
        )
        task.complete(output)
        task.mark_as_favorite()
        task.rate(5)
        task.add_notes("test notes")

        # 保存并重新加载
        task_repository.save(task)
        loaded_task = task_repository.find_by_id(task.id)

        # 验证所有字段
        assert loaded_task.id == task.id
        assert loaded_task.task_type == task.task_type
        assert loaded_task.engine_type == task.engine_type
        assert loaded_task.status == TaskStatus.COMPLETED
        assert loaded_task.params.prompt == "test prompt"
        assert loaded_task.params.negative_prompt == "bad quality"
        assert loaded_task.output.image_url == "http://example.com/image.png"
        assert loaded_task.asset_usage.checkpoint_name == "sd_xl_base.safetensors"
        assert loaded_task._is_favorite is True
        assert loaded_task._user_rating == 5
        assert loaded_task._notes == "test notes"

    def test_handles_task_with_error(self, task_repository):
        """测试处理失败任务"""
        params = TaskParams(prompt="test")
        task = Task.create("txt2img", EngineType.COMFYUI, "test", params)
        task.start()

        error = TaskError(message="GPU out of memory", traceback="stack trace")
        task.fail(error)

        # 保存并重新加载
        task_repository.save(task)
        loaded_task = task_repository.find_by_id(task.id)

        assert loaded_task.status == TaskStatus.FAILED
        assert loaded_task.error.message == "GPU out of memory"
        assert loaded_task.error.traceback == "stack trace"
