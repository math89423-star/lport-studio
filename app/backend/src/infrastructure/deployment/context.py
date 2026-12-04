"""
DeploymentContext Abstract Base Class

部署上下文抽象基类，定义不同部署模式需要实现的接口。

设计原则：
1. 依赖倒置：业务代码依赖抽象，不依赖具体配置
2. 可测试性：可以注入 mock 上下文进行测试
3. 可扩展性：新增部署模式只需实现接口
"""

from abc import ABC, abstractmethod
from typing import Any, Optional


class DeploymentContext(ABC):
    """
    部署上下文抽象基类

    不同的部署模式（desktop/server）需要实现此接口，
    提供各自的数据库、任务队列、GPU 提供者等配置。
    """

    @abstractmethod
    def get_database_uri(self) -> str:
        """
        获取数据库连接 URI

        Returns:
            str: 数据库连接字符串
            - desktop: sqlite:///lport_desktop.db
            - server: mysql://...
        """
        pass

    @abstractmethod
    def get_task_queue_type(self) -> str:
        """
        获取任务队列类型

        Returns:
            str: 任务队列类型
            - desktop: 'local' (内存队列)
            - server: 'celery' (分布式队列)
        """
        pass

    @abstractmethod
    def is_cluster_mode(self) -> bool:
        """
        是否为集群模式

        Returns:
            bool: True 表示集群模式，False 表示单机模式
            - desktop: False
            - server: True
        """
        pass

    @abstractmethod
    def get_gpu_provider_type(self) -> str:
        """
        获取 GPU 提供者类型

        Returns:
            str: GPU 提供者类型
            - desktop: 'local' (本地 GPU)
            - server: 'cluster' (集群 GPU)
        """
        pass

    @abstractmethod
    def get_cache_backend(self) -> str:
        """
        获取缓存后端类型

        Returns:
            str: 缓存后端类型
            - desktop: 'memory' (内存缓存)
            - server: 'redis' (Redis 缓存)
        """
        pass

    @abstractmethod
    def get_file_storage_type(self) -> str:
        """
        获取文件存储类型

        Returns:
            str: 文件存储类型
            - desktop: 'local' (本地文件系统)
            - server: 'oss' (对象存储服务)
        """
        pass

    @abstractmethod
    def get_message_broker_url(self) -> Optional[str]:
        """
        获取消息代理 URL

        Returns:
            Optional[str]: 消息代理 URL
            - desktop: None (不使用消息代理)
            - server: 'amqp://...' (RabbitMQ)
        """
        pass

    @abstractmethod
    def get_deployment_mode(self) -> str:
        """
        获取部署模式名称

        Returns:
            str: 部署模式
            - 'desktop': 桌面单机版
            - 'server': 服务器版
        """
        pass

    @abstractmethod
    def supports_distributed_tasks(self) -> bool:
        """
        是否支持分布式任务

        Returns:
            bool: True 表示支持分布式任务
            - desktop: False
            - server: True
        """
        pass

    @abstractmethod
    def get_max_concurrent_tasks(self) -> int:
        """
        获取最大并发任务数

        Returns:
            int: 最大并发任务数
            - desktop: 根据本地 GPU 数量
            - server: 根据集群配置
        """
        pass

    @abstractmethod
    def get_session_backend(self) -> str:
        """
        获取会话存储后端

        Returns:
            str: 会话存储后端类型
            - desktop: 'filesystem' (文件系统)
            - server: 'redis' (Redis)
        """
        pass

    def __repr__(self) -> str:
        """字符串表示"""
        return f"<{self.__class__.__name__} mode={self.get_deployment_mode()}>"
