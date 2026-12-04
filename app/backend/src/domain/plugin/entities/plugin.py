# src/domain/plugin/entities/plugin.py
"""插件领域实体"""

from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime


# JSON Schema 标量类型集合（避免把 'select' / 'textarea' 等 UI hint 漏出到前端 type 字段）
_STANDARD_JSON_SCHEMA_TYPES = {
    'string', 'integer', 'number', 'boolean', 'object', 'array', 'null'
}


def _normalize_properties(properties: Dict[str, Any]) -> Dict[str, Any]:
    """
    把 Pydantic model_json_schema() 产出的属性归一到前端消费契约：

    - json_schema_extra 里写的 `options` → 顶层 `enum`（前端据此决定 select 控件）
    - 非标准 JSON Schema `type`（如 'select' / 'textarea'）→ 搬到 `format` 作为 UI hint，
      `type` 回填为底层 JSON Schema 类型（默认 string），前端 widget 选择器按正确规则走
    """
    if not isinstance(properties, dict):
        return properties

    normalized: Dict[str, Any] = {}
    for name, prop in properties.items():
        if not isinstance(prop, dict):
            normalized[name] = prop
            continue
        p = dict(prop)

        # options → enum（保留 {label, value} 结构，前端 select 已支持两种格式）
        if 'enum' not in p and isinstance(p.get('options'), list) and p['options']:
            p['enum'] = list(p['options'])

        # anyOf → 提取顶层 type（Pydantic Optional 字段用 anyOf 表达 nullable，
        # 导致 schema 没有顶层 type，前端 resolveWidget 无法匹配正确的控件类型）
        if 'type' not in p and isinstance(p.get('anyOf'), list):
            for alt in p['anyOf']:
                if isinstance(alt, dict):
                    t = alt.get('type')
                    if isinstance(t, str) and t != 'null':
                        p['type'] = t
                        break

        # 非标准 type 值搬到 format 作为 UI 提示
        raw_type = p.get('type')
        if isinstance(raw_type, str) and raw_type not in _STANDARD_JSON_SCHEMA_TYPES:
            p.setdefault('format', raw_type)
            p['type'] = 'string'

        normalized[name] = p
    return normalized


@dataclass
class PluginMetadata:
    """插件元数据值对象"""
    name: str                    # 插件名称（唯一标识）
    display_name: str            # 显示名称
    version: str                 # 版本号
    author: str                  # 作者
    description: str             # 描述
    icon: Optional[str] = None   # 图标 URL
    tags: list[str] = field(default_factory=list)  # 标签
    category: str = 'plugin'     # 分类：builtin/plugin/param_schema/workflow_template
    role: str = 'process'        # 节点角色：input | process | output | side_effect | branch | blocking
    thumbnail_url: Optional[str] = None  # 缩略图 URL（参数单节点左上角展示）


class Plugin:
    """
    插件领域实体

    职责：
    - 封装插件的业务逻辑
    - 管理插件的生命周期
    - 验证插件的有效性
    """

    def __init__(
        self,
        plugin_id: str,
        metadata: PluginMetadata,
        plugin_class: type,
        created_at: Optional[datetime] = None
    ):
        self._id = plugin_id
        self._metadata = metadata
        self._plugin_class = plugin_class
        self._created_at = created_at or datetime.utcnow()
        self._is_active = True

        # 验证插件
        self._validate()

    def _validate(self):
        """验证插件有效性"""
        if not self._id:
            raise ValueError("插件 ID 不能为空")
        if not self._metadata.name:
            raise ValueError("插件名称不能为空")
        if not self._plugin_class:
            raise ValueError("插件类不能为空")

    @property
    def id(self) -> str:
        return self._id

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    @property
    def plugin_class(self) -> type:
        return self._plugin_class

    @property
    def is_active(self) -> bool:
        return self._is_active

    def activate(self):
        """激活插件"""
        self._is_active = True

    def deactivate(self):
        """停用插件"""
        self._is_active = False

    def create_instance(self):
        """创建插件实例"""
        if not self._is_active:
            raise ValueError(f"插件 {self._id} 已停用")
        return self._plugin_class()

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（前端 NodeDefinition 格式）"""
        input_schema = {'type': 'object', 'properties': {}, 'required': []}
        output_schema = {'type': 'object', 'properties': {}, 'required': []}
        parameter_config = {}
        engine_type = None
        provider = None
        workflow_template_id = None
        thumbnail_url = None

        try:
            instance = self._plugin_class()
            in_cls = instance.get_input_schema()
            out_cls = instance.get_output_schema()
            if in_cls is not None and hasattr(in_cls, 'model_json_schema'):
                raw_in = in_cls.model_json_schema()
                input_schema = {
                    'type': raw_in.get('type', 'object'),
                    'properties': _normalize_properties(raw_in.get('properties', {})),
                    'required': raw_in.get('required', [])
                }
            if out_cls is not None and hasattr(out_cls, 'model_json_schema'):
                raw_out = out_cls.model_json_schema()
                output_schema = {
                    'type': raw_out.get('type', 'object'),
                    'properties': _normalize_properties(raw_out.get('properties', {})),
                    'required': raw_out.get('required', [])
                }

            # 获取参数配置
            if hasattr(instance, 'get_parameter_config'):
                param_configs = instance.get_parameter_config()
                for param_name, config in param_configs.items():
                    parameter_config[param_name] = {
                        'pinnable': config.pinnable,
                        'importance': config.importance,
                        'defaultPinned': config.default_pinned,
                        'advanced': getattr(config, 'advanced', False),
                    }

            # 提取 engine_type、provider、workflow_template_id（用于参数单节点分类与拓扑反查）
            if hasattr(instance, 'engine_type'):
                engine_type = instance.engine_type
            if hasattr(instance, 'provider'):
                provider = instance.provider
            if hasattr(instance, 'workflow_template_id'):
                workflow_template_id = instance.workflow_template_id
            if hasattr(instance, 'thumbnail_url'):
                thumbnail_url = instance.thumbnail_url
        except Exception as e:
            from src.utils.logger import global_logger
            global_logger.error(
                f"Plugin.to_dict {self._id} schema 构建失败: {e}", exc_info=True
            )

        metadata = {
            'name': self._metadata.name,
            'displayName': self._metadata.display_name,
            'version': self._metadata.version,
            'author': self._metadata.author,
            'description': self._metadata.description,
            'icon': self._metadata.icon,
            'tags': self._metadata.tags,
            'category': self._metadata.category,
            'role': self._metadata.role,
        }

        # 添加 engineType、provider、workflowTemplateId 到 metadata
        if engine_type is not None:
            metadata['engineType'] = engine_type
        if provider is not None:
            metadata['provider'] = provider
        if workflow_template_id is not None:
            metadata['workflowTemplateId'] = workflow_template_id
        if thumbnail_url is not None:
            metadata['thumbnailUrl'] = thumbnail_url

        return {
            'type': self._metadata.name,
            'metadata': metadata,
            'inputSchema': input_schema,
            'outputSchema': output_schema,
            'parameterConfig': parameter_config
        }
