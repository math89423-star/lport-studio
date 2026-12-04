# src/application/plugin/list_plugins_use_case.py
"""列出插件用例"""

from typing import List, Dict, Any, Optional
from src.domain.plugin.repositories.plugin_repository import PluginRepository


class ListPluginsUseCase:
    """
    列出插件用例

    职责：
    - 查询插件列表
    - 过滤和排序插件
    - 格式化输出
    """

    def __init__(self, plugin_repository: PluginRepository):
        self._plugin_repository = plugin_repository

    def execute(
        self,
        active_only: bool = False,
        tags: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        列出插件

        Args:
            active_only: 是否只返回激活的插件
            tags: 标签过滤（包含任一标签即返回）

        Returns:
            插件列表
        """
        # 1. 获取插件列表
        if active_only:
            plugins = self._plugin_repository.find_active()
        else:
            plugins = self._plugin_repository.find_all()

        # 2. 标签过滤
        if tags:
            plugins = [
                p for p in plugins
                if any(tag in p.metadata.tags for tag in tags)
            ]

        # 3. 转换为字典
        return [p.to_dict() for p in plugins]

    def get_plugin_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        根据名称获取插件

        Args:
            name: 插件名称

        Returns:
            插件信息，不存在返回 None
        """
        plugin = self._plugin_repository.find_by_name(name)
        return plugin.to_dict() if plugin else None
