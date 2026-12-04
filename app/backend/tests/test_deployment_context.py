"""
Unit Tests for DeploymentContext

测试部署上下文的抽象接口、具体实现和工厂类。

测试覆盖：
1. DesktopContext 的所有方法
2. ServerContext 的所有方法
3. DeploymentContextFactory 的创建逻辑
4. 向后兼容性（toc/tob）
5. 单例模式
6. 错误处理
"""

import os
import unittest
from unittest.mock import patch
from src.infrastructure.deployment import (
    DeploymentContext,
    DesktopContext,
    ServerContext,
    DeploymentContextFactory,
    get_deployment_context,
)


class TestDesktopContext(unittest.TestCase):
    """测试 DesktopContext"""

    def setUp(self):
        """每个测试前重置"""
        self.context = DesktopContext()

    def test_get_database_uri_default(self):
        """测试默认数据库 URI"""
        with patch.dict(os.environ, {}, clear=True):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'sqlite:///lport_desktop.db')

    def test_get_database_uri_from_env(self):
        """测试从环境变量读取数据库 URI"""
        with patch.dict(os.environ, {'DESKTOP_DATABASE_URL': 'sqlite:///custom.db'}):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'sqlite:///custom.db')

    def test_get_database_uri_backward_compatible(self):
        """测试向后兼容的 TOC_DATABASE_URL"""
        with patch.dict(os.environ, {'TOC_DATABASE_URL': 'sqlite:///old.db'}, clear=True):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'sqlite:///old.db')

    def test_get_task_queue_type(self):
        """测试任务队列类型"""
        self.assertEqual(self.context.get_task_queue_type(), 'local')

    def test_is_cluster_mode(self):
        """测试集群模式"""
        self.assertFalse(self.context.is_cluster_mode())

    def test_get_gpu_provider_type(self):
        """测试 GPU 提供者类型"""
        self.assertEqual(self.context.get_gpu_provider_type(), 'local')

    def test_get_cache_backend(self):
        """测试缓存后端"""
        self.assertEqual(self.context.get_cache_backend(), 'memory')

    def test_get_file_storage_type(self):
        """测试文件存储类型"""
        self.assertEqual(self.context.get_file_storage_type(), 'local')

    def test_get_message_broker_url(self):
        """测试消息代理 URL"""
        self.assertIsNone(self.context.get_message_broker_url())

    def test_get_deployment_mode(self):
        """测试部署模式名称"""
        self.assertEqual(self.context.get_deployment_mode(), 'desktop')

    def test_supports_distributed_tasks(self):
        """测试是否支持分布式任务"""
        self.assertFalse(self.context.supports_distributed_tasks())

    def test_get_max_concurrent_tasks_default(self):
        """测试默认最大并发任务数"""
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.context.get_max_concurrent_tasks(), 4)

    def test_get_max_concurrent_tasks_from_env(self):
        """测试从环境变量读取最大并发任务数"""
        with patch.dict(os.environ, {'TASK_QUEUE_WORKERS': '8'}):
            self.assertEqual(self.context.get_max_concurrent_tasks(), 8)

    def test_get_session_backend(self):
        """测试会话后端"""
        self.assertEqual(self.context.get_session_backend(), 'filesystem')

    def test_repr(self):
        """测试字符串表示"""
        repr_str = repr(self.context)
        self.assertIn('DesktopContext', repr_str)
        self.assertIn('desktop', repr_str)


class TestServerContext(unittest.TestCase):
    """测试 ServerContext"""

    def setUp(self):
        """每个测试前重置"""
        self.context = ServerContext()

    def test_get_database_uri_default(self):
        """测试默认数据库 URI"""
        with patch.dict(os.environ, {}, clear=True):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'sqlite:///lport_cluster.db')

    def test_get_database_uri_from_env(self):
        """测试从环境变量读取数据库 URI"""
        with patch.dict(os.environ, {'SERVER_DATABASE_URL': 'mysql://localhost/lport'}):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'mysql://localhost/lport')

    def test_get_database_uri_backward_compatible(self):
        """测试向后兼容的 TOB_DATABASE_URL"""
        with patch.dict(os.environ, {'TOB_DATABASE_URL': 'mysql://old/lport'}, clear=True):
            uri = self.context.get_database_uri()
            self.assertEqual(uri, 'mysql://old/lport')

    def test_get_task_queue_type(self):
        """测试任务队列类型"""
        self.assertEqual(self.context.get_task_queue_type(), 'celery')

    def test_is_cluster_mode(self):
        """测试集群模式"""
        self.assertTrue(self.context.is_cluster_mode())

    def test_get_gpu_provider_type(self):
        """测试 GPU 提供者类型"""
        self.assertEqual(self.context.get_gpu_provider_type(), 'cluster')

    def test_get_cache_backend(self):
        """测试缓存后端"""
        self.assertEqual(self.context.get_cache_backend(), 'redis')

    def test_get_file_storage_type_default(self):
        """测试默认文件存储类型"""
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.context.get_file_storage_type(), 'local')

    def test_get_file_storage_type_from_env(self):
        """测试从环境变量读取文件存储类型"""
        with patch.dict(os.environ, {'FILE_STORAGE_TYPE': 'oss'}):
            self.assertEqual(self.context.get_file_storage_type(), 'oss')

    def test_get_message_broker_url_default(self):
        """测试默认消息代理 URL"""
        with patch.dict(os.environ, {}, clear=True):
            url = self.context.get_message_broker_url()
            self.assertEqual(url, 'amqp://localhost//')

    def test_get_message_broker_url_from_env(self):
        """测试从环境变量读取消息代理 URL"""
        with patch.dict(os.environ, {'CELERY_BROKER_URL': 'amqp://rabbitmq:5672//'}):
            url = self.context.get_message_broker_url()
            self.assertEqual(url, 'amqp://rabbitmq:5672//')

    def test_get_deployment_mode(self):
        """测试部署模式名称"""
        self.assertEqual(self.context.get_deployment_mode(), 'server')

    def test_supports_distributed_tasks(self):
        """测试是否支持分布式任务"""
        self.assertTrue(self.context.supports_distributed_tasks())

    def test_get_max_concurrent_tasks_default(self):
        """测试默认最大并发任务数"""
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.context.get_max_concurrent_tasks(), 16)

    def test_get_max_concurrent_tasks_from_env(self):
        """测试从环境变量读取最大并发任务数"""
        with patch.dict(os.environ, {'TASK_QUEUE_WORKERS': '32'}):
            self.assertEqual(self.context.get_max_concurrent_tasks(), 32)

    def test_get_session_backend(self):
        """测试会话后端"""
        self.assertEqual(self.context.get_session_backend(), 'redis')

    def test_get_redis_url_default(self):
        """测试默认 Redis URL"""
        with patch.dict(os.environ, {}, clear=True):
            url = self.context.get_redis_url()
            self.assertEqual(url, 'redis://localhost:6379/0')

    def test_get_redis_url_from_env(self):
        """测试从环境变量读取 Redis URL"""
        with patch.dict(os.environ, {'REDIS_URL': 'redis://redis:6379/1'}):
            url = self.context.get_redis_url()
            self.assertEqual(url, 'redis://redis:6379/1')

    def test_get_celery_result_backend_default(self):
        """测试默认 Celery 结果后端"""
        with patch.dict(os.environ, {}, clear=True):
            backend = self.context.get_celery_result_backend()
            self.assertEqual(backend, 'rpc://')

    def test_get_celery_result_backend_from_env(self):
        """测试从环境变量读取 Celery 结果后端"""
        with patch.dict(os.environ, {'CELERY_RESULT_BACKEND': 'redis://redis:6379/2'}):
            backend = self.context.get_celery_result_backend()
            self.assertEqual(backend, 'redis://redis:6379/2')

    def test_repr(self):
        """测试字符串表示"""
        repr_str = repr(self.context)
        self.assertIn('ServerContext', repr_str)
        self.assertIn('server', repr_str)


class TestDeploymentContextFactory(unittest.TestCase):
    """测试 DeploymentContextFactory"""

    def setUp(self):
        """每个测试前重置工厂"""
        DeploymentContextFactory.reset()

    def tearDown(self):
        """每个测试后重置工厂"""
        DeploymentContextFactory.reset()

    def test_create_desktop_context(self):
        """测试创建 DesktopContext"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context = DeploymentContextFactory.create()
            self.assertIsInstance(context, DesktopContext)
            self.assertEqual(context.get_deployment_mode(), 'desktop')

    def test_create_server_context(self):
        """测试创建 ServerContext"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'server'}):
            context = DeploymentContextFactory.create()
            self.assertIsInstance(context, ServerContext)
            self.assertEqual(context.get_deployment_mode(), 'server')

    def test_backward_compatible_toc(self):
        """测试向后兼容 toc"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'toc'}):
            with self.assertWarns(DeprecationWarning):
                context = DeploymentContextFactory.create()
            self.assertIsInstance(context, DesktopContext)

    def test_backward_compatible_tob(self):
        """测试向后兼容 tob"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'tob'}):
            with self.assertWarns(DeprecationWarning):
                context = DeploymentContextFactory.create()
            self.assertIsInstance(context, ServerContext)

    def test_fallback_to_app_mode(self):
        """测试回退到 APP_MODE 环境变量"""
        with patch.dict(os.environ, {'APP_MODE': 'server'}, clear=True):
            context = DeploymentContextFactory.create()
            self.assertIsInstance(context, ServerContext)

    def test_default_to_desktop(self):
        """测试默认为 desktop 模式"""
        with patch.dict(os.environ, {}, clear=True):
            context = DeploymentContextFactory.create()
            self.assertIsInstance(context, DesktopContext)

    def test_invalid_deployment_mode(self):
        """测试无效的部署模式"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'invalid'}):
            with self.assertRaises(ValueError) as cm:
                DeploymentContextFactory.create()
            self.assertIn('Invalid DEPLOYMENT_MODE', str(cm.exception))

    def test_singleton_pattern(self):
        """测试单例模式"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context1 = DeploymentContextFactory.create()
            context2 = DeploymentContextFactory.create()
            self.assertIs(context1, context2)

    def test_get_instance(self):
        """测试 get_instance 方法"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context = DeploymentContextFactory.get_instance()
            self.assertIsInstance(context, DesktopContext)

    def test_reset(self):
        """测试 reset 方法"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context1 = DeploymentContextFactory.create()
            DeploymentContextFactory.reset()
            context2 = DeploymentContextFactory.create()
            self.assertIsNot(context1, context2)

    def test_set_instance(self):
        """测试 set_instance 方法（用于测试注入）"""
        mock_context = DesktopContext()
        DeploymentContextFactory.set_instance(mock_context)
        context = DeploymentContextFactory.get_instance()
        self.assertIs(context, mock_context)


class TestGlobalFunction(unittest.TestCase):
    """测试全局便捷函数"""

    def setUp(self):
        """每个测试前重置工厂"""
        DeploymentContextFactory.reset()

    def tearDown(self):
        """每个测试后重置工厂"""
        DeploymentContextFactory.reset()

    def test_get_deployment_context(self):
        """测试 get_deployment_context 全局函数"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context = get_deployment_context()
            self.assertIsInstance(context, DesktopContext)

    def test_get_deployment_context_singleton(self):
        """测试全局函数返回单例"""
        with patch.dict(os.environ, {'DEPLOYMENT_MODE': 'desktop'}):
            context1 = get_deployment_context()
            context2 = get_deployment_context()
            self.assertIs(context1, context2)


if __name__ == '__main__':
    unittest.main()
