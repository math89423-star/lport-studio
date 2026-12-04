"""
DeploymentContextFactory

部署上下文工厂类，根据环境变量创建对应的部署上下文实例。

设计模式：工厂模式 + 单例模式
- 工厂模式：根据配置创建不同的上下文实例
- 单例模式：全局共享同一个上下文实例
"""

from typing import Optional
from .context import DeploymentContext
from .server_context import ServerContext


class DeploymentContextFactory:
    """
    部署上下文工厂类

    负责根据 DEPLOYMENT_MODE 环境变量创建对应的上下文实例。
    使用单例模式确保全局只有一个上下文实例。
    """

    _instance: Optional[DeploymentContext] = None

    @classmethod
    def create(cls) -> DeploymentContext:
        """
        创建部署上下文实例。

        单机模式：
        恒返回 ServerContext（MySQL 生产库路径）。
        DesktopContext 文件保留但不再选用；队列与中间件依赖已在外层摘除。
        """
        if cls._instance is not None:
            return cls._instance

        cls._instance = ServerContext()

        return cls._instance

    @classmethod
    def get_instance(cls) -> DeploymentContext:
        """
        获取当前的部署上下文实例

        如果实例不存在，则创建一个新实例。

        Returns:
            DeploymentContext: 部署上下文实例
        """
        if cls._instance is None:
            return cls.create()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """
        重置工厂实例

        主要用于测试场景，清除单例实例以便重新创建。
        """
        cls._instance = None

    @classmethod
    def set_instance(cls, instance: DeploymentContext) -> None:
        """
        设置部署上下文实例

        主要用于测试场景，注入 mock 上下文。

        Args:
            instance: 部署上下文实例
        """
        cls._instance = instance


# 全局便捷函数
def get_deployment_context() -> DeploymentContext:
    """
    获取当前的部署上下文实例

    这是一个全局便捷函数，等价于 DeploymentContextFactory.get_instance()

    Returns:
        DeploymentContext: 部署上下文实例

    Example:
        >>> from src.infrastructure.deployment import get_deployment_context
        >>> context = get_deployment_context()
        >>> print(context.get_deployment_mode())
        'desktop'
    """
    return DeploymentContextFactory.get_instance()
