"""日志接口（领域层）

定义日志接口，避免领域层直接依赖具体的日志实现。
"""
from abc import ABC, abstractmethod
from typing import Any


class ILogger(ABC):
    """日志接口"""

    @abstractmethod
    def debug(self, message: str, **kwargs: Any) -> None:
        """记录调试日志"""
        pass

    @abstractmethod
    def info(self, message: str, **kwargs: Any) -> None:
        """记录信息日志"""
        pass

    @abstractmethod
    def warning(self, message: str, **kwargs: Any) -> None:
        """记录警告日志"""
        pass

    @abstractmethod
    def error(self, message: str, **kwargs: Any) -> None:
        """记录错误日志"""
        pass
