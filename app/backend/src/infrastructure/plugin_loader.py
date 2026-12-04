# src/infrastructure/plugin_loader.py
"""插件加载器 - 启动时自动注册插件 + 插件仓储单例访问器"""

import sys
from pathlib import Path
from typing import List
from src.application.plugin.register_plugin_use_case import RegisterPluginUseCase
from src.utils.logger import global_logger
from src.infrastructure.persistence.repositories.plugin_repository_impl import InMemoryPluginRepository

# ── 插件仓储单例 (供全应用共享) ──
_plugin_repository: InMemoryPluginRepository | None = None


def set_plugin_repository(repo: InMemoryPluginRepository) -> None:
    """设置全局插件仓储 (由 api/core/pipeline.py 在启动时调用一次)。"""
    global _plugin_repository
    _plugin_repository = repo


def get_plugin_repository() -> InMemoryPluginRepository:
    """获取全局插件仓储实例。

    供 services / infrastructure 层使用, 避免直接导入 api/ 层。
    """
    if _plugin_repository is None:
        raise RuntimeError(
            "Plugin repository 尚未初始化 — "
            "请在 api/core/pipeline.py 启动时调用 set_plugin_repository()"
        )
    return _plugin_repository


class PluginLoader:
    """
    插件加载器

    职责：
    - 扫描插件目录
    - 动态加载插件模块
    - 自动注册插件到仓储
    """

    def __init__(self, plugin_repository: InMemoryPluginRepository):
        self._plugin_repository = plugin_repository
        self._register_use_case = RegisterPluginUseCase(plugin_repository)

    def load_plugins_from_directory(self, plugins_dir: Path) -> List[str]:
        """
        从目录加载所有插件

        Args:
            plugins_dir: 插件目录路径

        Returns:
            已加载的插件名称列表
        """
        if not plugins_dir.exists():
            global_logger.warning(f"[PluginLoader] 插件目录不存在: {plugins_dir}")
            return []

        # 添加插件目录到 sys.path
        plugins_dir_str = str(plugins_dir)
        if plugins_dir_str not in sys.path:
            sys.path.insert(0, plugins_dir_str)

        self._plugins_dir = plugins_dir
        loaded_plugins = []

        # 🔧 1. 扫描所有顶层 Python 文件
        for plugin_file in plugins_dir.glob('*.py'):
            # 跳过特殊文件
            if plugin_file.name.startswith('_'):
                continue
            if plugin_file.name in ['base.py', 'registry.py']:
                continue

            try:
                plugin_name = plugin_file.stem
                if self._load_plugin_from_file(plugin_file, plugin_name):
                    loaded_plugins.append(plugin_name)
            except Exception as e:
                global_logger.error(f"[PluginLoader] 加载插件失败 {plugin_file.name}: {e}", exc_info=True)

        # 🔧 2. 递归扫描所有子目录中的 plugin.py
        self._scan_plugins_recursive(plugins_dir, loaded_plugins)

        return loaded_plugins

    def _scan_plugins_recursive(self, directory: Path, loaded_plugins: List[str]):
        """递归扫描目录中的插件"""
        for item in directory.iterdir():
            if not item.is_dir():
                continue
            if item.name.startswith('_'):
                continue
            # 跳过模板目录
            if item.name == 'PLUGIN_TEMPLATE':
                continue

            # 检查当前目录是否包含 plugin.py
            plugin_file = item / 'plugin.py'
            if plugin_file.exists():
                try:
                    plugin_name = item.name
                    if self._load_plugin_from_file(plugin_file, plugin_name):
                        loaded_plugins.append(plugin_name)
                except Exception as e:
                    global_logger.error(f"[PluginLoader] 加载插件失败 {item.name}: {e}", exc_info=True)
            else:
                # 如果没有 plugin.py，继续递归扫描子目录
                self._scan_plugins_recursive(item, loaded_plugins)

    def _load_plugin_from_file(self, plugin_file: Path, plugin_name: str) -> bool:
        """
        从文件加载插件

        Args:
            plugin_file: 插件文件路径
            plugin_name: 插件名称

        Returns:
            是否加载成功
        """
        # 使用 importlib 动态导入，避免命名冲突
        import importlib.util

        # 🔧 检查是否为包内的 plugin.py（支持相对导入）
        plugin_dir = plugin_file.parent
        if plugin_file.name == 'plugin.py' and (plugin_dir / '__init__.py').exists():
            # 构建包路径：从 plugins 目录开始的相对路径
            plugins_root = getattr(self, '_plugins_dir', plugin_file.parents[2])
            relative_parts = plugin_dir.relative_to(plugins_root).parts
            package_name = '.'.join(relative_parts)
            module_name = f"{package_name}.plugin"

            # 确保父包已导入
            parent_package = package_name
            if parent_package not in sys.modules:
                # 递归导入父包
                self._ensure_package_imported(plugin_dir, plugins_root)

            spec = importlib.util.spec_from_file_location(module_name, plugin_file, submodule_search_locations=[str(plugin_dir)])
        else:
            # 普通单文件插件
            spec = importlib.util.spec_from_file_location(plugin_name, plugin_file)

        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module  # 注册到 sys.modules
            spec.loader.exec_module(module)
        else:
            global_logger.error(f"[PluginLoader] 无法加载模块: {plugin_name}")
            return False

        # 查找插件类
        plugin_class = self._find_plugin_class(module)

        if plugin_class:
            # 注册插件
            result = self._register_use_case.register_from_class(plugin_class)
            global_logger.info(f"[PluginLoader] [OK] Loaded plugin: {plugin_name}")
            return True
        else:
            global_logger.warning(f"[PluginLoader] [WARN] Plugin class not found: {plugin_name}")
            return False

    def _find_plugin_class(self, module):
        """
        在模块中查找插件类

        查找规则：
        1. 有 metadata 属性的类
        2. 有 execute 方法的类
        3. 不是抽象基类（排除 PluginBase）
        """
        import inspect

        for attr_name in dir(module):
            if attr_name.startswith('_'):
                continue

            attr = getattr(module, attr_name)

            # 检查是否为类
            if not isinstance(attr, type):
                continue

            # 排除抽象基类
            if inspect.isabstract(attr):
                continue

            # 检查是否有 metadata 属性和 execute 方法
            if hasattr(attr, 'metadata') and hasattr(attr, 'execute'):
                return attr

        return None

    def _ensure_package_imported(self, package_dir: Path, plugins_root: Path):
        """
        递归确保包及其父包被导入

        Args:
            package_dir: 包目录路径
            plugins_root: 插件根目录
        """
        import importlib.util

        # 构建从 plugins_root 到 package_dir 的所有包路径
        relative_parts = package_dir.relative_to(plugins_root).parts

        for i in range(len(relative_parts)):
            package_parts = relative_parts[:i+1]
            package_name = '.'.join(package_parts)

            if package_name in sys.modules:
                continue

            # 导入这个包
            package_path = plugins_root / Path(*package_parts)
            init_file = package_path / '__init__.py'

            if init_file.exists():
                spec = importlib.util.spec_from_file_location(
                    package_name,
                    init_file,
                    submodule_search_locations=[str(package_path)]
                )
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[package_name] = module
                    spec.loader.exec_module(module)
