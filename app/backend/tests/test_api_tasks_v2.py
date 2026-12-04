"""任务 API 测试（DDD 风格）"""
import pytest
import json
from unittest.mock import Mock, patch

from src import create_app
from src.application.dto import TaskResponseDTO


@pytest.fixture(scope='module')
def app():
    """Flask 应用 fixture"""
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture(scope='module')
def client(app):
    """测试客户端 fixture"""
    return app.test_client()


@pytest.fixture
def sample_task_response():
    """示例任务响应 DTO"""
    return TaskResponseDTO(
        id='test-task-id',
        task_type='txt2img',
        engine_type='comfyui',
        status='pending',
        original_prompt='test prompt',
        prompt='test prompt',
        negative_prompt='bad quality',
        gpu_id=0,
    )


class TestCreateTaskAPI:
    """测试创建任务 API"""

    @patch('src.api.core.tasks_v2.container')
    def test_create_task_success(self, mock_container, client, sample_task_response):
        """测试成功创建任务"""
        # Mock 用例
        mock_use_case = Mock()
        mock_use_case.execute.return_value = sample_task_response
        mock_container.create_task_use_case = mock_use_case

        # 发送请求
        response = client.post('/api/v2/tasks/',
            data=json.dumps({
                'task_type': 'txt2img',
                'engine_type': 'comfyui',
                'original_prompt': 'test prompt',
                'prompt': 'test prompt',
                'negative_prompt': 'bad quality',
                'gpu_id': 0,
            }),
            content_type='application/json'
        )

        # 验证响应
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['id'] == 'test-task-id'
        assert data['data']['status'] == 'pending'


class TestGetTaskAPI:
    """测试查询任务 API"""

    @patch('src.api.core.tasks_v2.container')
    def test_get_task_success(self, mock_container, client, sample_task_response):
        """测试成功获取任务"""
        # Mock 用例
        mock_use_case = Mock()
        mock_use_case.execute.return_value = sample_task_response
        mock_container.get_task_use_case = mock_use_case

        # 发送请求
        response = client.get('/api/v2/tasks/test-task-id')

        # 验证响应
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['success'] is True
        assert data['data']['id'] == 'test-task-id'

    @patch('src.api.core.tasks_v2.container')
    def test_get_task_not_found(self, mock_container, client):
        """测试获取不存在的任务"""
        # Mock 用例返回 None
        mock_use_case = Mock()
        mock_use_case.execute.return_value = None
        mock_container.get_task_use_case = mock_use_case

        # 发送请求
        response = client.get('/api/v2/tasks/nonexistent-id')

        # 验证响应
        assert response.status_code == 404
        data = json.loads(response.data)
        assert data['success'] is False
