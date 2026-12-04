# src/domain/plugin/repositories/plugin_repository.py
"""插件仓储接口"""

from abc import ABC, abstractmethod
from typing import Optional, List
from src.domain.plugin.entities.plugin import Plugin


class PluginRepository(ABC):
    """
    插件仓储接口

    职责：定义插件的持久化操作接口
    """

    @abstractmethod
    def save(self, plugin: Plugin) -> None:
        """保存插件"""
        pass

    @abstractmethod
    def find_by_id(self, plugin_id: str) -> Optional[Plugin]:
        """根据 ID 查找插件"""
        pass

    @abstractmethod
    def find_by_name(self, name: str) -> Optional[Plugin]:
        """根据名称查找插件"""
        pass

    @abstractmethod
    def find_all(self) -> List[Plugin]:
        """查找所有插件"""
        pass

    @abstractmethod
    def find_active(self) -> List[Plugin]:
        """查找所有激活的插件"""
        pass

    @abstractmethod
    def delete(self, plugin_id: str) -> None:
        """删除插件"""
        pass

    @abstractmethod
    def exists(self, plugin_id: str) -> bool:
        """检查插件是否存在"""
        pass
