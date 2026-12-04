"""
DesktopContext Implementation

桌面单机版部署上下文实现。

特点：
- 使用 SQLite 数据库
- 使用内存任务队列
- 本地 GPU 提供者
- 不依赖外部中间件（Redis、RabbitMQ）
"""

import os
from typing import Optional
from .context import DeploymentContext


class DesktopContext(DeploymentContext):
    """
    桌面单机版部署上下文

    适用场景：
    - 个人用户本地使用
    - 单机环境
    - 不需要分布式能力
    """

    def get_database_uri(self) -> str:
        """获取 SQLite 数据库 URI"""
        return os.getenv(
            'DESKTOP_DATABASE_URL',
            'sqlite:///lport_desktop.db'
        )

    def get_task_queue_type(self) -> str:
        """使用内存任务队列"""
        return 'local'

    def is_cluster_mode(self) -> bool:
        """桌面版不支持集群模式"""
        return False

    def get_gpu_provider_type(self) -> str:
        """使用本地 GPU 提供者"""
        return 'local'

    def get_cache_backend(self) -> str:
        """使用内存缓存"""
        return 'memory'

    def get_file_storage_type(self) -> str:
        """使用本地文件系统"""
        return 'local'

    def get_message_broker_url(self) -> Optional[str]:
        """桌面版不使用消息代理"""
        return None

    def get_deployment_mode(self) -> str:
        """返回部署模式名称"""
        return 'desktop'

    def supports_distributed_tasks(self) -> bool:
        """桌面版不支持分布式任务"""
        return False

    def get_max_concurrent_tasks(self) -> int:
        """
        获取最大并发任务数

        桌面版根据本地 GPU 数量和配置决定
        """
        # 从环境变量读取，默认为 4
        return int(os.getenv('TASK_QUEUE_WORKERS', '4'))

    def get_session_backend(self) -> str:
        """使用文件系统存储会话"""
        return 'filesystem'
