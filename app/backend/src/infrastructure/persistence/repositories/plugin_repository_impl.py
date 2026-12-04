# src/infrastructure/persistence/repositories/plugin_repository_impl.py
"""插件仓储实现（内存版本）"""

from typing import Optional, List, Dict
from src.domain.plugin.entities.plugin import Plugin
from src.domain.plugin.repositories.plugin_repository import PluginRepository


class InMemoryPluginRepository(PluginRepository):
    """
    内存插件仓储实现

    职责：在内存中管理插件（适用于插件系统）
    """

    def __init__(self):
        self._plugins: Dict[str, Plugin] = {}

    def save(self, plugin: Plugin) -> None:
        """保存插件"""
        self._plugins[plugin.id] = plugin

    def find_by_id(self, plugin_id: str) -> Optional[Plugin]:
        """根据 ID 查找插件"""
        return self._plugins.get(plugin_id)

    def find_by_name(self, name: str) -> Optional[Plugin]:
        """根据名称查找插件"""
        for plugin in self._plugins.values():
            if plugin.metadata.name == name:
                return plugin
        return None

    def find_all(self) -> List[Plugin]:
        """查找所有插件"""
        return list(self._plugins.values())

    def find_active(self) -> List[Plugin]:
        """查找所有激活的插件"""
        return [p for p in self._plugins.values() if p.is_active]

    def delete(self, plugin_id: str) -> None:
        """删除插件"""
        if plugin_id in self._plugins:
            del self._plugins[plugin_id]

    def exists(self, plugin_id: str) -> bool:
        """检查插件是否存在"""
        return plugin_id in self._plugins
