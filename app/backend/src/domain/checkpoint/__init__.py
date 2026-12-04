"""Checkpoint 领域 — 可编辑字段注册 + 编辑请求/响应实体。"""

from .editable_registry import (
    EditableFieldSpec,
    EditMode,
    InvalidationScope,
    get_editable_fields,
    is_field_editable,
    validate_edit_patch,
    NODE_EDITABLE_REGISTRY,
)

__all__ = [
    "EditableFieldSpec",
    "EditMode",
    "InvalidationScope",
    "get_editable_fields",
    "is_field_editable",
    "validate_edit_patch",
    "NODE_EDITABLE_REGISTRY",
]
