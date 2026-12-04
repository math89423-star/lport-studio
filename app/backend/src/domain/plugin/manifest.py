"""
Plugin Manifest - 插件元数据和端口定义的统一结构

Manifest 是"双运行面契约"的唯一声明来源：
- 插件单独运行时的 CLI 参数/返回值
- 插件作为节点时的端口定义

静态插件通过 PluginBase.get_manifest() 反射生成；
动态参数单通过 ParamSchemaPlugin 翻译到同一结构。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class PluginMetadata:
    """插件元数据"""
    name: str                           # 插件唯一标识（如 "text_input" 或 "param_schema:abc123"）
    display_name: str                   # 显示名称
    version: str                        # 版本号
    author: str = "Unknown"             # 作者
    description: str = ""               # 描述
    icon: Optional[str] = None          # 图标 URL
    tags: List[str] = field(default_factory=list)      # 标签
    category: Optional[str] = None      # 分类（builtin/plugin/param_schema/workflow_template）
    role: str = "process"               # 节点角色：input | process | output | side_effect | branch | blocking
    thumbnail_url: Optional[str] = None # 缩略图 URL（参数单节点左上角展示）


@dataclass
class PortDefinition:
    """端口定义（输入/输出）"""
    key: str                            # 端口键名（对应 execute 的 inputs/outputs dict key）
    label: str                          # 显示标签
    data_type: str                      # 数据类型（引用 datatypes.py 中的类型名）

    # 端口属性
    cardinality: str = "one"            # 基数：one（单值）/ many（数组）
    required: bool = True               # 是否必需（仅输入端口有效）
    default: Any = None                 # 默认值（仅输入端口有效）
    description: str = ""               # 描述

    # 类型约束（可选）
    format: Optional[str] = None        # 格式约束（如 "uri", "email"）
    enum: Optional[List[Any]] = None    # 枚举值（用于 select 类型）
    min_value: Optional[float] = None   # 最小值（数字类型）
    max_value: Optional[float] = None   # 最大值（数字类型）

    # UI 提示（输入/输出端口通用）
    pinnable: bool = True               # 是否可暴露为端口 Handle（输入=pin 到画布，输出=显示 Handle+行）
    importance: int = 5                 # 重要性等级 (1-10)，决定默认显示/折叠
    default_pinned: bool = True         # 是否默认暴露为端口（输入默认 False，输出默认 True；均在 build_manifest 层按方向覆盖）
    advanced: bool = False              # 高级/调试参数，前端默认折叠

    # 分组与排序（用于参数单抽象节点时保持原工作流的节点分组/数据流顺序）
    group: Optional[str] = None         # 所属分组名（通常是源工作流的节点标题）
    display_order: Optional[int] = None # 显示顺序（同节点内按 topo_idx*1000+field_idx 排序）

    # 来源节点 class_type（用于同名参数消歧）
    class_type: Optional[str] = None


@dataclass
class PluginManifest:
    """插件 Manifest - 完整的插件契约"""
    metadata: PluginMetadata                        # 元数据
    inputs: List[PortDefinition] = field(default_factory=list)   # 输入端口
    outputs: List[PortDefinition] = field(default_factory=list)  # 输出端口

    @property
    def params(self) -> List[PortDefinition]:
        """
        参数列表（派生视图）

        等价于 inputs 中 pinnable=True 的子集。
        这是为了向后兼容旧的 "params" 概念。
        """
        return [p for p in self.inputs if p.pinnable]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于 JSON 序列化）"""
        return {
            "metadata": {
                "name": self.metadata.name,
                "display_name": self.metadata.display_name,
                "version": self.metadata.version,
                "author": self.metadata.author,
                "description": self.metadata.description,
                "icon": self.metadata.icon,
                "tags": self.metadata.tags,
                "category": self.metadata.category,
                "role": self.metadata.role,
                "thumbnail_url": self.metadata.thumbnail_url,
            },
            "inputs": [
                {
                    "key": p.key,
                    "label": p.label,
                    "dataType": p.data_type,
                    "cardinality": p.cardinality,
                    "required": p.required,
                    "default": p.default,
                    "description": p.description,
                    "format": p.format,
                    "enum": p.enum,
                    "minValue": p.min_value,
                    "maxValue": p.max_value,
                    "pinnable": p.pinnable,
                    "importance": p.importance,
                    "defaultPinned": p.default_pinned,
                    "advanced": p.advanced,
                    "group": p.group,
                    "displayOrder": p.display_order,
                    "classType": p.class_type,
                }
                for p in self.inputs
            ],
            "outputs": [
                {
                    "key": p.key,
                    "label": p.label,
                    "dataType": p.data_type,
                    "cardinality": p.cardinality,
                    "description": p.description,
                    "format": p.format,
                    "pinnable": p.pinnable,
                    "defaultPinned": p.default_pinned,
                }
                for p in self.outputs
            ],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PluginManifest":
        """从字典构造 Manifest"""
        metadata = PluginMetadata(
            name=data["metadata"]["name"],
            display_name=data["metadata"]["display_name"],
            version=data["metadata"]["version"],
            author=data["metadata"].get("author", "Unknown"),
            description=data["metadata"].get("description", ""),
            icon=data["metadata"].get("icon"),
            tags=data["metadata"].get("tags", []),
            category=data["metadata"].get("category"),
            role=data["metadata"].get("role", "process"),
            thumbnail_url=data["metadata"].get("thumbnail_url"),
        )

        inputs = [
            PortDefinition(
                key=p["key"],
                label=p["label"],
                data_type=p["dataType"],
                cardinality=p.get("cardinality", "one"),
                required=p.get("required", True),
                default=p.get("default"),
                description=p.get("description", ""),
                format=p.get("format"),
                enum=p.get("enum"),
                min_value=p.get("minValue"),
                max_value=p.get("maxValue"),
                pinnable=p.get("pinnable", True),
                importance=p.get("importance", 5),
                default_pinned=p.get("defaultPinned", False),
                group=p.get("group"),
                display_order=p.get("displayOrder"),
                class_type=p.get("classType"),
            )
            for p in data.get("inputs", [])
        ]

        outputs = [
            PortDefinition(
                key=p["key"],
                label=p["label"],
                data_type=p["dataType"],
                cardinality=p.get("cardinality", "one"),
                description=p.get("description", ""),
                format=p.get("format"),
                pinnable=p.get("pinnable", True),
                default_pinned=p.get("defaultPinned", True),
            )
            for p in data.get("outputs", [])
        ]

        return cls(metadata=metadata, inputs=inputs, outputs=outputs)


def build_manifest_from_pydantic(
    name: str,
    display_name: str,
    version: str,
    input_schema: type,
    output_schema: type,
    parameter_config: Optional[Dict[str, Any]] = None,
    **metadata_kwargs
) -> PluginManifest:
    """
    从 Pydantic Schema 反射生成 Manifest

    用于 PluginBase.get_manifest() 的默认实现。

    Args:
        name: 插件名称
        display_name: 显示名称
        version: 版本号
        input_schema: Pydantic 输入 Schema
        output_schema: Pydantic 输出 Schema
        parameter_config: 参数配置（key -> PluginParameterConfig）
        **metadata_kwargs: 其他元数据字段
    """
    from pydantic import BaseModel

    parameter_config = parameter_config or {}

    # 解析输入端口
    inputs: List[PortDefinition] = []
    if hasattr(input_schema, "model_fields"):
        for field_name, field_info in input_schema.model_fields.items():
            # 从 Pydantic field 提取信息
            data_type = _infer_data_type(field_info)
            label = field_info.description or field_name
            required = field_info.is_required()
            default = field_info.default if field_info.default is not None else None

            # 从 json_schema_extra 提取额外信息
            extra = field_info.json_schema_extra or {}
            port_type = extra.get("portType", data_type)
            enum_values = extra.get("enum")
            # options (UI select 选项) 归一到 enum，保持 {label,value} 结构
            if enum_values is None:
                opts = extra.get("options")
                if isinstance(opts, list) and opts:
                    enum_values = list(opts)
            format_str = extra.get("format")
            # 非标准 JSON Schema type（如 'select' / 'textarea'）属于 UI hint，搬到 format
            extra_type = extra.get("type")
            if isinstance(extra_type, str) and extra_type not in {
                "string", "integer", "number", "boolean", "object", "array", "null"
            } and not format_str:
                format_str = extra_type

            # 从 parameter_config 获取 UI 配置
            param_cfg = parameter_config.get(field_name, {})
            pinnable = param_cfg.get("pinnable", True)
            importance = param_cfg.get("importance", 5)
            default_pinned = param_cfg.get("default_pinned", False)
            advanced = param_cfg.get("advanced", False)

            # 分组 / 排序 / class_type（静态插件可通过 json_schema_extra 显式声明）
            group = extra.get("group")
            display_order = extra.get("displayOrder")
            if display_order is None:
                display_order = extra.get("display_order")
            class_type = extra.get("classType")

            inputs.append(PortDefinition(
                key=field_name,
                label=label,
                data_type=port_type,
                required=required,
                default=default,
                description=field_info.description or "",
                enum=enum_values,
                format=format_str,
                pinnable=pinnable,
                importance=importance,
                default_pinned=default_pinned,
                advanced=advanced,
                group=group,
                display_order=display_order,
                class_type=class_type,
            ))

    # 解析输出端口
    # 输出端口默认全部显示（default_pinned=True），插件可通过 json_schema_extra 设置 defaultPinned=False 隐藏调试端口
    outputs: List[PortDefinition] = []
    if hasattr(output_schema, "model_fields"):
        for field_name, field_info in output_schema.model_fields.items():
            data_type = _infer_data_type(field_info)
            label = field_info.description or field_name

            extra = field_info.json_schema_extra or {}
            port_type = extra.get("portType", data_type)
            format_str = extra.get("format")
            pinnable = extra.get("pinnable", True)
            default_pinned = extra.get("defaultPinned", True)  # 输出默认可见

            outputs.append(PortDefinition(
                key=field_name,
                label=label,
                data_type=port_type,
                description=field_info.description or "",
                format=format_str,
                pinnable=pinnable,
                default_pinned=default_pinned,
            ))

    metadata = PluginMetadata(
        name=name,
        display_name=display_name,
        version=version,
        role=metadata_kwargs.pop("role", "process"),
        **metadata_kwargs
    )

    return PluginManifest(metadata=metadata, inputs=inputs, outputs=outputs)


def _infer_data_type(field_info) -> str:
    """从 Pydantic FieldInfo 推断数据类型"""
    from typing import get_args, get_origin

    annotation = field_info.annotation

    # 处理 Optional[T]
    origin = get_origin(annotation)
    if origin is type(None) or (hasattr(annotation, "__origin__") and annotation.__origin__ is type(None)):
        args = get_args(annotation)
        if args:
            annotation = args[0]

    # 基础类型映射
    if annotation is str or annotation == "str":
        return "text"
    elif annotation is int or annotation == "int":
        return "int"
    elif annotation is float or annotation == "float":
        return "float"
    elif annotation is bool or annotation == "bool":
        return "boolean"
    elif annotation is dict or (origin and origin is dict):
        return "json"
    elif annotation is list or (origin and origin is list):
        return "image_array"  # 默认假设是图像数组，可通过 portType 覆盖
    else:
        return "any"
