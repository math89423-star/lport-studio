# src/domain/workflow/value_objects/exposed_param.py
"""暴露参数值对象"""

from typing import Any, Optional, List, Dict
from dataclasses import dataclass


@dataclass(frozen=True)
class InjectTarget:
    """参数注入目标"""
    node_id: str
    field: str

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "field": self.field
        }


@dataclass(frozen=True)
class ExposedParam:
    """
    暴露参数值对象

    铁律三（语义隔离）：只定义"暴露什么参数"，不定义"如何修改工作流"
    """
    key: str
    label: str
    type: str  # UI 类型：text, slider, seed, combo, etc.
    value_type: Optional[str]  # 精确类型：int, float, string, bool
    default: Any
    hidden: bool
    inject: List[InjectTarget]
    semantic_role: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    step: Optional[float] = None
    options: Optional[List[str]] = None

    def is_visible(self) -> bool:
        """是否可见"""
        return not self.hidden

    def to_dict(self) -> dict:
        """转换为字典"""
        result = {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "default": self.default,
            "hidden": self.hidden,
            "inject": [t.to_dict() for t in self.inject]
        }

        if self.value_type:
            result["value_type"] = self.value_type
        if self.semantic_role:
            result["semantic_role"] = self.semantic_role
        if self.min_value is not None:
            result["min"] = self.min_value
        if self.max_value is not None:
            result["max"] = self.max_value
        if self.step is not None:
            result["step"] = self.step
        if self.options:
            result["options"] = self.options

        return result

    @classmethod
    def from_dict(cls, data: dict) -> 'ExposedParam':
        """从字典创建"""
        inject_list = [
            InjectTarget(node_id=str(t["node_id"]), field=t["field"])
            for t in data.get("inject", [])
        ]

        return cls(
            key=data["key"],
            label=data["label"],
            type=data["type"],
            value_type=data.get("value_type"),
            default=data["default"],
            hidden=data.get("hidden", False),
            inject=inject_list,
            semantic_role=data.get("semantic_role"),
            min_value=data.get("min"),
            max_value=data.get("max"),
            step=data.get("step"),
            options=data.get("options")
        )
