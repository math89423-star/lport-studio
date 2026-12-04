# src/application/plugin/register_plugin_use_case.py
"""注册插件用例"""

from typing import Dict, Any
from src.domain.plugin.entities.plugin import Plugin, PluginMetadata
from src.domain.plugin.repositories.plugin_repository import PluginRepository
from src.utils.logger import global_logger


class RegisterPluginUseCase:
    """
    注册插件用例

    职责：
    - 验证插件信息
    - 验证插件 schema 可构建（fail-fast：注册时就暴露问题）
    - 注册插件到仓储
    - 处理插件冲突
    """

    def __init__(self, plugin_repository: PluginRepository):
        self._plugin_repository = plugin_repository

    @staticmethod
    def _validate_plugin_schemas(name: str, plugin_class: type) -> None:
        """注册前预校验：尝试构建 input/output schema，失败则拒绝注册。"""
        try:
            instance = plugin_class()
            instance.get_input_schema().model_json_schema()
            instance.get_output_schema().model_json_schema()
        except Exception as e:
            raise ValueError(
                f"插件 {name} schema 构建失败，拒绝注册: {e}"
            ) from e

    def execute(
        self,
        plugin_id: str,
        name: str,
        display_name: str,
        version: str,
        author: str,
        description: str,
        plugin_class: type,
        icon: str = None,
        tags: list = None,
        category: str = 'plugin',
        role: str = 'process',
    ) -> Dict[str, Any]:
        """
        注册插件

        Args:
            plugin_id: 插件 ID
            name: 插件名称（唯一标识）
            display_name: 显示名称
            version: 版本号
            author: 作者
            description: 描述
            plugin_class: 插件类
            icon: 图标 URL
            tags: 标签列表
            role: 节点角色（input/process/output/side_effect）

        Returns:
            注册结果
        """
        # 1. 幂等：插件已存在则跳过，不报错（pytest 收集阶段会多次扫描）
        existing = self._plugin_repository.find_by_name(name)
        if existing:
            global_logger.debug("插件已存在，跳过重复注册: %s", name)
            return {
                'success': True,
                'plugin': existing.to_dict(),
                'skipped': True,
            }

        # 2. 注册前预校验 schema 可构建
        self._validate_plugin_schemas(name, plugin_class)

        # 3. 创建插件元数据
        metadata = PluginMetadata(
            name=name,
            display_name=display_name,
            version=version,
            author=author,
            description=description,
            icon=icon,
            tags=tags or [],
            category=category,
            role=role,
        )

        # 4. 创建插件实体
        plugin = Plugin(
            plugin_id=plugin_id,
            metadata=metadata,
            plugin_class=plugin_class
        )

        # 5. 保存到仓储
        self._plugin_repository.save(plugin)

        return {
            'success': True,
            'plugin': plugin.to_dict()
        }

    def register_from_class(self, plugin_class: type) -> Dict[str, Any]:
        """
        从插件类注册（自动提取元数据）

        Args:
            plugin_class: 插件类（需要有 metadata 属性）

        Returns:
            注册结果
        """
        if not hasattr(plugin_class, 'metadata'):
            raise ValueError("插件类必须包含 metadata 属性")

        meta_attr = getattr(plugin_class, 'metadata')

        # 统一处理：property / 普通方法 / 字典 — 优先实例化后访问
        if isinstance(meta_attr, property) or callable(meta_attr):
            try:
                instance = plugin_class()
                meta = instance.metadata
                # 普通方法（非 property）返回的可能是 bound method，再调用一次
                if callable(meta) and not hasattr(meta, 'name'):
                    meta = meta()
                if hasattr(meta, 'name'):
                    meta = {
                        'name': meta.name,
                        'display_name': getattr(meta, 'display_name', meta.name),
                        'version': getattr(meta, 'version', '0.0.0'),
                        'author': getattr(meta, 'author', ''),
                        'description': getattr(meta, 'description', ''),
                        'icon': getattr(meta, 'icon', None),
                        'tags': getattr(meta, 'tags', []),
                        'category': getattr(meta, 'category', 'plugin'),
                        'role': getattr(meta, 'role', 'process'),
                    }
                else:
                    raise ValueError(f"metadata 返回值无法解析: {type(meta)}")
            except Exception as e:
                if hasattr(plugin_class, '_metadata'):
                    meta = plugin_class._metadata
                else:
                    raise ValueError(f"无法获取插件 metadata: {e}")
        else:
            # 直接是字典
            meta = meta_attr

        return self.execute(
            plugin_id=meta.get('name'),
            name=meta.get('name'),
            display_name=meta.get('display_name'),
            version=meta.get('version'),
            author=meta.get('author'),
            description=meta.get('description'),
            plugin_class=plugin_class,
            icon=meta.get('icon'),
            tags=meta.get('tags', []),
            category=meta.get('category', 'plugin'),
            role=meta.get('role', 'process'),
        )

    def register_instance_factory(
        self,
        name: str,
        display_name: str,
        instance_factory,
        *,
        version: str = '1.0.0',
        author: str = 'system',
        description: str = '',
        icon: str = None,
        tags: list = None,
        category: str = 'plugin',
        role: str = 'process',
        overwrite: bool = True,
    ) -> Dict[str, Any]:
        """
        注册一个由工厂函数产生实例的插件（用于参数单/工作流模板等按 id 引用的动态节点）。

        instance_factory: 零参 callable，每次被调用时返回一个新的 plugin 实例。
        Plugin.create_instance 会调用 self._plugin_class()，这里把 factory 当作 plugin_class 传入。
        """
        existing = self._plugin_repository.find_by_name(name)
        if existing:
            if not overwrite:
                raise ValueError(f"插件已存在: {name}")
            self._plugin_repository.delete(existing.id)

        # 注册前预校验 schema 可构建
        self._validate_plugin_schemas(name, instance_factory)

        metadata = PluginMetadata(
            name=name,
            display_name=display_name,
            version=version,
            author=author,
            description=description,
            icon=icon,
            tags=tags or [],
            category=category,
            role=role,
        )
        plugin = Plugin(
            plugin_id=name,
            metadata=metadata,
            plugin_class=instance_factory,
        )
        self._plugin_repository.save(plugin)
        return {'success': True, 'plugin': plugin.to_dict()}

    def unregister(self, name: str) -> bool:
        existing = self._plugin_repository.find_by_name(name)
        if not existing:
            return False
        self._plugin_repository.delete(existing.id)
        return True
