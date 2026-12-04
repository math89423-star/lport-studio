"""
DataType 字典 - 管线节点类型系统的单一权威源（SSOT）

所有端口类型、前端颜色、widget 映射、序列化契约都从这里派生。
前端 TypeScript 定义由构建脚本自动生成，禁止手动编辑。
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Type


class TransportMode(str, Enum):
    """数据传输形态"""
    INLINE = "inline"      # 直接在 JSON 中传递值
    PATH = "path"          # 传递文件路径
    BASE64 = "base64"      # Base64 编码
    URL = "url"            # HTTP URL
    REF = "ref"            # 引用 ID（如 task_ref）


class WidgetType(str, Enum):
    """前端 widget 类型"""
    TEXT = "text"
    TEXTAREA = "textarea"
    NUMBER = "number"
    BOOLEAN = "boolean"
    SELECT = "select"
    IMAGE_UPLOAD = "image_upload"
    IMAGE_ARRAY = "image_array"
    FILE_UPLOAD = "file_upload"
    JSON_EDITOR = "json_editor"
    INSTANCE_SELECTOR = "instance_selector"  # ComfyUI 实例选择器


@dataclass(frozen=True)
class DataType:
    """数据类型定义"""
    name: str                          # 类型名称（唯一标识）
    display_name: str                  # 显示名称
    python_type: Type                  # Python 类型映射
    json_schema_type: str              # JSON Schema 类型
    port_color: str                    # 前端端口颜色（hex）
    widget: WidgetType                 # 前端默认 widget
    transport: TransportMode           # 传输形态
    description: str                   # 类型描述
    category: str                      # 类型分层（primitive/media/structured/system/universal）

    # 可选字段
    json_schema_format: Optional[str] = None  # JSON Schema format
    serializer: Optional[str] = None          # 序列化函数名
    deserializer: Optional[str] = None        # 反序列化函数名


# ============================================================================
# DataType 注册表（SSOT）
# ============================================================================

_DATATYPE_REGISTRY: Dict[str, DataType] = {}


def register_datatype(dt: DataType) -> None:
    """注册数据类型"""
    if dt.name in _DATATYPE_REGISTRY:
        raise ValueError(f"DataType '{dt.name}' 已注册")
    _DATATYPE_REGISTRY[dt.name] = dt


def get_datatype(name: str) -> Optional[DataType]:
    """获取数据类型"""
    return _DATATYPE_REGISTRY.get(name)


def get_all_datatypes() -> Dict[str, DataType]:
    """获取所有数据类型"""
    return _DATATYPE_REGISTRY.copy()


# ============================================================================
# Primitive 类型
# ============================================================================

register_datatype(DataType(
    name="text",
    display_name="文本",
    python_type=str,
    json_schema_type="string",
    port_color="#10b981",  # emerald-500
    widget=WidgetType.TEXT,
    transport=TransportMode.INLINE,
    description="单行文本",
    category="primitive",
))

register_datatype(DataType(
    name="textarea",
    display_name="多行文本",
    python_type=str,
    json_schema_type="string",
    port_color="#10b981",  # emerald-500
    widget=WidgetType.TEXTAREA,
    transport=TransportMode.INLINE,
    description="多行文本",
    category="primitive",
))

register_datatype(DataType(
    name="int",
    display_name="整数",
    python_type=int,
    json_schema_type="integer",
    port_color="#3b82f6",  # blue-500
    widget=WidgetType.NUMBER,
    transport=TransportMode.INLINE,
    description="整数",
    category="primitive",
))

register_datatype(DataType(
    name="float",
    display_name="浮点数",
    python_type=float,
    json_schema_type="number",
    port_color="#3b82f6",  # blue-500
    widget=WidgetType.NUMBER,
    transport=TransportMode.INLINE,
    description="浮点数",
    category="primitive",
))

register_datatype(DataType(
    name="number",
    display_name="数字",
    python_type=float,
    json_schema_type="number",
    port_color="#3b82f6",  # blue-500
    widget=WidgetType.NUMBER,
    transport=TransportMode.INLINE,
    description="数字（整数或浮点数）",
    category="primitive",
))

register_datatype(DataType(
    name="boolean",
    display_name="布尔值",
    python_type=bool,
    json_schema_type="boolean",
    port_color="#8b5cf6",  # violet-500
    widget=WidgetType.BOOLEAN,
    transport=TransportMode.INLINE,
    description="布尔值（true/false）",
    category="primitive",
))

register_datatype(DataType(
    name="enum",
    display_name="枚举",
    python_type=str,
    json_schema_type="string",
    port_color="#f59e0b",  # amber-500
    widget=WidgetType.SELECT,
    transport=TransportMode.INLINE,
    description="枚举值（从预定义选项中选择）",
    category="primitive",
))

# ============================================================================
# Media 类型
# ============================================================================

register_datatype(DataType(
    name="image",
    display_name="图像",
    python_type=str,
    json_schema_type="string",
    port_color="#ec4899",  # pink-500
    widget=WidgetType.IMAGE_UPLOAD,
    transport=TransportMode.PATH,
    description="单张图像（路径）",
    category="media",
    json_schema_format="uri",
))

register_datatype(DataType(
    name="image_path",
    display_name="图像路径",
    python_type=str,
    json_schema_type="string",
    port_color="#ec4899",  # pink-500
    widget=WidgetType.IMAGE_UPLOAD,
    transport=TransportMode.PATH,
    description="图像文件路径",
    category="media",
    json_schema_format="uri",
))

register_datatype(DataType(
    name="image_array",
    display_name="图像数组",
    python_type=list,
    json_schema_type="array",
    port_color="#f472b6",  # pink-400
    widget=WidgetType.IMAGE_ARRAY,
    transport=TransportMode.PATH,
    description="多张图像（路径数组）",
    category="media",
))

register_datatype(DataType(
    name="audio",
    display_name="音频",
    python_type=str,
    json_schema_type="string",
    port_color="#06b6d4",  # cyan-500
    widget=WidgetType.FILE_UPLOAD,
    transport=TransportMode.PATH,
    description="音频文件",
    category="media",
    json_schema_format="uri",
))

register_datatype(DataType(
    name="video",
    display_name="视频",
    python_type=str,
    json_schema_type="string",
    port_color="#8b5cf6",  # violet-500
    widget=WidgetType.FILE_UPLOAD,
    transport=TransportMode.PATH,
    description="视频文件",
    category="media",
    json_schema_format="uri",
))

register_datatype(DataType(
    name="file",
    display_name="文件",
    python_type=str,
    json_schema_type="string",
    port_color="#6b7280",  # gray-500
    widget=WidgetType.FILE_UPLOAD,
    transport=TransportMode.PATH,
    description="通用文件",
    category="media",
    json_schema_format="uri",
))

# ============================================================================
# Structured 类型
# ============================================================================

register_datatype(DataType(
    name="json",
    display_name="JSON",
    python_type=dict,
    json_schema_type="object",
    port_color="#f59e0b",  # amber-500
    widget=WidgetType.JSON_EDITOR,
    transport=TransportMode.INLINE,
    description="JSON 对象",
    category="structured",
))

register_datatype(DataType(
    name="vector",
    display_name="向量",
    python_type=list,
    json_schema_type="array",
    port_color="#14b8a6",  # teal-500
    widget=WidgetType.JSON_EDITOR,
    transport=TransportMode.INLINE,
    description="数值向量",
    category="structured",
))

register_datatype(DataType(
    name="mask",
    display_name="遮罩",
    python_type=str,
    json_schema_type="string",
    port_color="#a855f7",  # purple-500
    widget=WidgetType.IMAGE_UPLOAD,
    transport=TransportMode.PATH,
    description="图像遮罩",
    category="structured",
))

# ============================================================================
# System 类型
# ============================================================================

register_datatype(DataType(
    name="instance",
    display_name="实例",
    python_type=str,
    json_schema_type="string",
    port_color="#f97316",  # orange-500
    widget=WidgetType.INSTANCE_SELECTOR,
    transport=TransportMode.INLINE,
    description="ComfyUI 实例选择器",
    category="system",
))

register_datatype(DataType(
    name="task_ref",
    display_name="任务引用",
    python_type=str,
    json_schema_type="string",
    port_color="#ef4444",  # red-500
    widget=WidgetType.TEXT,
    transport=TransportMode.REF,
    description="任务引用 ID",
    category="system",
))

register_datatype(DataType(
    name="secret",
    display_name="密钥",
    python_type=str,
    json_schema_type="string",
    port_color="#dc2626",  # red-600
    widget=WidgetType.TEXT,
    transport=TransportMode.INLINE,
    description="敏感信息（密钥、令牌等）",
    category="system",
    json_schema_format="password",
))

# ============================================================================
# Universal 类型
# ============================================================================

register_datatype(DataType(
    name="any",
    display_name="任意类型",
    python_type=Any,
    json_schema_type="any",
    port_color="#9ca3af",  # gray-400
    widget=WidgetType.JSON_EDITOR,
    transport=TransportMode.INLINE,
    description="任意类型（兜底，跨端口连接需显式标记 lossy）",
    category="universal",
))


# ============================================================================
# 类型兼容性矩阵（用于端口连线校验）
# ============================================================================

def is_compatible(source_type: str, target_type: str) -> bool:
    """
    判断两个类型是否兼容（source 能否连接到 target）

    规则：
    1. 相同类型总是兼容
    2. any 可以连接到任何类型（但需要显式标记 lossy）
    3. 任何类型可以连接到 any
    4. 特定类型之间的兼容性（如 int -> float）
    """
    if source_type == target_type:
        return True

    if source_type == "any" or target_type == "any":
        return True

    # 数字类型兼容
    if source_type == "int" and target_type in ("float", "number"):
        return True
    if source_type == "float" and target_type == "number":
        return True
    if source_type == "number" and target_type in ("int", "float"):
        return True

    # 文本类型兼容
    if source_type in ("text", "textarea") and target_type in ("text", "textarea"):
        return True

    # 图像类型兼容
    if source_type == "image" and target_type == "image_path":
        return True
    if source_type == "image_path" and target_type == "image":
        return True

    return False


# ============================================================================
# 类型别名映射（用于向后兼容）
# ============================================================================

_TYPE_ALIASES: Dict[str, str] = {
    "str": "text",
    "string": "text",
    "integer": "int",
    "slider": "number",
    "bool": "boolean",
    "select": "enum",
    "image_upload": "image",
}


def resolve_type_alias(type_name: str) -> str:
    """解析类型别名，返回规范类型名"""
    return _TYPE_ALIASES.get(type_name.lower(), type_name.lower())
