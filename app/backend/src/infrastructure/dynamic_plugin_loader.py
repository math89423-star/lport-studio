"""
动态插件加载器 - 把数据库中的 ParamSchema 实时注入 plugin 仓储。

使用时机：
1. 应用启动：批量注入所有 is_published 的参数单
2. CRUD 钩子：参数单创建/更新/删除时同步刷新 registry
"""

from typing import Optional

from src.application.plugin.register_plugin_use_case import RegisterPluginUseCase
from src.infrastructure.dynamic_plugins.param_schema_plugin import build_instance_factory
from src.models.param_schema import ParamSchema
from src.utils.logger import global_logger


def _build_register_use_case():
    from src.infrastructure.plugin_loader import get_plugin_repository
    return RegisterPluginUseCase(get_plugin_repository())


def register_param_schema(schema: ParamSchema, register_use_case: Optional[RegisterPluginUseCase] = None) -> str:
    """注册单个参数单到 plugin 仓储，返回插件 name。"""
    register_use_case = register_use_case or _build_register_use_case()
    snapshot = schema.to_dict()
    factory = build_instance_factory(snapshot)
    plugin_name = f'param_schema:{snapshot["id"]}'
    display_name = snapshot.get('name') or f'参数单 {snapshot["id"][:8]}'
    register_use_case.register_instance_factory(
        name=plugin_name,
        display_name=display_name,
        instance_factory=factory,
        version=snapshot.get('version') or '1.0.0',
        author='param_schema',
        description=snapshot.get('description') or '',
        tags=['param_schema', snapshot.get('engine_type') or ''],
        category='param_schema',
        overwrite=True,
    )
    return plugin_name


def unregister_param_schema(schema_id: str, register_use_case: Optional[RegisterPluginUseCase] = None) -> bool:
    register_use_case = register_use_case or _build_register_use_case()
    return register_use_case.unregister(f'param_schema:{schema_id}')


def refresh_all_param_schemas() -> int:
    """全量刷新：拉所有 is_published 的参数单，注入 plugin 仓储。返回注入数量。"""
    register_use_case = _build_register_use_case()
    schemas = ParamSchema.query.filter_by(is_published=True).all()
    for s in schemas:
        try:
            register_param_schema(s, register_use_case)
        except Exception as e:
            global_logger.error(f"[DynamicPluginLoader] 注入参数单失败 {s.id}: {e}", exc_info=True)
    return len(schemas)
