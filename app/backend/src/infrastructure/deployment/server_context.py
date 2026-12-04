"""
ServerContext Implementation

服务器版部署上下文实现。

特点：
- 使用 MySQL/PostgreSQL 数据库
- 使用 Celery 分布式任务队列
- 集群 GPU 提供者
- 依赖 Redis、RabbitMQ 等中间件
"""

import os
from typing import Optional
from .context import DeploymentContext


class ServerContext(DeploymentContext):
    """
    服务器版部署上下文

    适用场景：
    - 企业级部署
    - 多节点集群环境
    - 需要分布式能力
    - 高并发场景
    """

    def get_database_uri(self) -> str:
        """获取 MySQL/PostgreSQL 数据库 URI"""
        return os.getenv(
            'SERVER_DATABASE_URL',
            'sqlite:///lport_cluster.db'
        )

    def get_task_queue_type(self) -> str:
        """使用 Celery 分布式任务队列"""
        return 'celery'

    def is_cluster_mode(self) -> bool:
        """服务器版支持集群模式"""
        return True

    def get_gpu_provider_type(self) -> str:
        """使用集群 GPU 提供者"""
        return 'cluster'

    def get_cache_backend(self) -> str:
        """使用 Redis 缓存"""
        return 'redis'

    def get_file_storage_type(self) -> str:
        """使用对象存储服务（OSS）"""
        # 可以根据环境变量配置使用本地或 OSS
        return os.getenv('FILE_STORAGE_TYPE', 'local')

    def get_message_broker_url(self) -> Optional[str]:
        """获取 RabbitMQ 消息代理 URL"""
        return os.getenv('CELERY_BROKER_URL', 'amqp://localhost//')

    def get_deployment_mode(self) -> str:
        """返回部署模式名称"""
        return 'server'

    def supports_distributed_tasks(self) -> bool:
        """服务器版支持分布式任务"""
        return True

    def get_max_concurrent_tasks(self) -> int:
        """
        获取最大并发任务数

        服务器版根据集群配置决定，默认更高
        """
        # 从环境变量读取，默认为 16（集群环境通常更高）
        return int(os.getenv('TASK_QUEUE_WORKERS', '16'))

    def get_session_backend(self) -> str:
        """使用 Redis 存储会话"""
        return 'redis'

    def get_redis_url(self) -> str:
        """获取 Redis 连接 URL"""
        return os.getenv('REDIS_URL', 'redis://localhost:6379/0')

    def get_celery_result_backend(self) -> str:
        """获取 Celery 结果后端"""
        return os.getenv('CELERY_RESULT_BACKEND', 'rpc://')
