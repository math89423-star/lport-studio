"""
从 Pydantic AssetCard 模型自动生成前端 TypeScript 类型定义。

用法:
    cd app/backend
    PYTHONPATH=. python scripts/generate_asset_card_ts.py

输出: app/frontend/src/features/assets/assetCard.types.ts
"""

import sys
import os
import typing
import datetime
from enum import Enum

# 确保可以 import 项目模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.domain.assets.asset_card import (
    AssetType,
    ArchitectureFamily,
    SemanticRole,
    TriggerMode,
    TriggerPlacement,
    AssetCardBase,
    CheckpointCard,
    LoraCard,
    VAECard,
    EmbeddingCard,
    ControlNetCard,
    UpscalerCard,
    CustomNodeCard,
)

# ─── 输出路径 ───────────────────────────────────────────────────────
OUTPUT_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "frontend", "src", "features", "assets", "assetCard.types.ts"
)
OUTPUT_PATH = os.path.abspath(OUTPUT_PATH)

# ─── 类型映射 ───────────────────────────────────────────────────────
PY_TS_TYPE = {
    "str": "string",
    "int": "number",
    "float": "number",
    "bool": "boolean",
    "Any": "unknown",
    "NoneType": "null",
}


def resolve_ts_type(annotation) -> str:
    """将 Python 类型标注转为 TypeScript 类型字符串。"""
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)

    # Optional[X] = Union[X, None]
    if origin is typing.Union or (hasattr(typing, "UnionType") and origin is typing.UnionType):
        non_none = [a for a in args if a is not type(None)]
        has_none = len(non_none) < len(args)
        ts_parts = [resolve_ts_type(a) for a in non_none]
        result = " | ".join(ts_parts) if len(ts_parts) > 1 else ts_parts[0]
        if has_none:
            result = f"({result}) | null" if " | " in result else f"{result} | null"
        return result

    # List[X]
    if origin is list:
        return f"{resolve_ts_type(args[0])}[]"

    # Literal[X]
    if origin is typing.Literal:
        literals = []
        for a in args:
            if isinstance(a, str):
                literals.append(f"'{a}'")
            elif isinstance(a, (int, float)):
                literals.append(str(a))
            elif isinstance(a, bool):
                literals.append("true" if a else "false")
            else:
                literals.append(repr(a))
        return " | ".join(literals)

    # Dict[K, V]
    if origin is dict:
        k = resolve_ts_type(args[0]) if args else "string"
        v = resolve_ts_type(args[1]) if len(args) > 1 else "unknown"
        return f"Record<{k}, {v}>"

    # Enum subclass → reference by name
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        if annotation.__name__ in KNOWN_ENUMS:
            return annotation.__name__
        return "string"

    # Plain type
    if annotation in (str, int, float, bool):
        return PY_TS_TYPE.get(annotation.__name__, "unknown")

    # Custom reference (like ArchitectureFamily used as field type)
    if isinstance(annotation, type):
        name = annotation.__name__
        if name in KNOWN_ENUMS:
            return name
        if name in KNOWN_MODELS:
            return name

    return "unknown"


# ─── 已知类型名（用于识别引用）───────────────────────────────────────
KNOWN_ENUMS = {
    "AssetType", "ArchitectureFamily", "SemanticRole",
    "TriggerMode", "TriggerPlacement",
}
KNOWN_MODELS = {
    "AssetCardBase", "CheckpointCard", "LoraCard",
    "VAECard", "EmbeddingCard", "ControlNetCard",
    "UpscalerCard", "CustomNodeCard",
}

# 在基类中已定义、子类不重复输出的字段
BASE_FIELDS = {
    "schema_version", "asset_type", "filename", "display_name", "file_path",
    "architecture_family", "compatible_with", "user_notes", "thumbnail_path",
    "is_enabled", "usage_count", "last_used_at",
}


def generate_enum_ts(enum_cls) -> list[str]:
    """生成 TS enum 类型。"""
    name = enum_cls.__name__
    members = [f"  | '{m.value}'" for m in enum_cls]
    return [f"export type {name} =", *members, ""]


def generate_model_fields(model_cls) -> list[str]:
    """生成 TS interface 字段。Pydantic v2 使用 model_fields。"""
    lines = []
    try:
        fields = model_cls.model_fields
        hints = typing.get_type_hints(model_cls)
    except AttributeError:
        return lines

    for field_name, field_info in fields.items():
        # 跳过基类已定义的字段（extends 处理）
        if model_cls is not AssetCardBase and field_name in BASE_FIELDS:
            continue

        annotation = hints.get(field_name, field_info.annotation)
        try:
            ts_type = resolve_ts_type(annotation)
        except Exception:
            print(f"ERROR resolving field '{field_name}' in {model_cls.__name__}: annotation={annotation!r}")
            raise

        # Pydantic v2: is_required() → True 表示无默认值，必填
        is_required = field_info.is_required()
        suffix = "" if is_required else "?"

        lines.append(f"  {field_name}{suffix}: {ts_type}")

    return lines


def generate_interface_ts(model_cls, extends_base: bool = True) -> list[str]:
    """生成 TS interface。"""
    name = model_cls.__name__
    extend = " extends AssetCardBase" if extends_base and model_cls is not AssetCardBase else ""
    lines = [f"export interface {name}{extend} {{"]
    lines.extend(generate_model_fields(model_cls))
    lines.append("}")
    lines.append("")
    return lines


def generate() -> str:
    """生成完整的 assetCard.types.ts 内容。"""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    source = "app/backend/src/domain/assets/asset_card.py"

    parts: list[str] = []

    # 文件头
    parts.append("/**")
    parts.append(f" * AssetCard TypeScript 类型 — 自动生成，请勿手动编辑")
    parts.append(f" *")
    parts.append(f" * 权威源: {source}")
    parts.append(f" * 生成命令: python scripts/generate_asset_card_ts.py")
    parts.append(f" * 生成时间: {now}")
    parts.append(f" */")
    parts.append("")

    # Enums
    parts.append("// ─── Enums ───────────────────────────────────────────────────────")
    parts.append("")
    for e in [AssetType, ArchitectureFamily, SemanticRole, TriggerMode, TriggerPlacement]:
        parts.extend(generate_enum_ts(e))

    # Base
    parts.append("// ─── Base —────────────────────────────────────────────────────────")
    parts.append("")
    parts.extend(generate_interface_ts(AssetCardBase, extends_base=False))

    # Checkpoint
    parts.append("// ─── Checkpoint —──────────────────────────────────────────────────")
    parts.append("")
    parts.extend(generate_interface_ts(CheckpointCard))

    # LoRA
    parts.append("// ─── LoRA —────────────────────────────────────────────────────────")
    parts.append("")
    parts.extend(generate_interface_ts(LoraCard))

    # Generic (other types)
    parts.append("// ─── Generic (other asset types) —─────────────────────────────────")
    parts.append("")

    # 为其他类型生成统一的 GenericAssetCard
    other_types = ["'vae'", "'embedding'", "'controlnet'", "'upscaler'", "'custom_node'"]
    parts.append("export interface GenericAssetCard extends AssetCardBase {")
    parts.append(f"  asset_type: Exclude<AssetType, 'checkpoint' | 'lora'>")
    parts.append("  extra: Record<string, unknown>")
    parts.append("}")
    parts.append("")

    # Discriminated Union
    parts.append("// ─── Discriminated Union —─────────────────────────────────────────")
    parts.append("")
    parts.append("export type AssetCard = CheckpointCard | LoraCard | GenericAssetCard")
    parts.append("")

    return "\n".join(parts)


if __name__ == "__main__":
    content = generate()
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ 已生成: {OUTPUT_PATH}")
    print(f"   {len(content)} 字符")
