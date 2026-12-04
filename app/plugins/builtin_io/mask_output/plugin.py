"""Mask 输出插件 - 原样透传输入 Mask 数据"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class MaskOutputInput(BaseModel):
    mask: Any = Field(
        default="",
        description="输入 Mask 数据",
        json_schema_extra={"portType": "mask"}
    )


class MaskOutputOutput(BaseModel):
    mask: Any = Field(
        description="输出 Mask 数据",
        json_schema_extra={"portType": "mask"}
    )


class MaskOutputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="mask_output",
            display_name="Mask 输出",
            version="1.0.0",
            author="L-Port Team",
            description="显示 Mask 输出",
            tags=["输出", "遮罩"],
            category="builtin",
            role="output",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return MaskOutputInput

    def get_output_schema(self) -> type[BaseModel]:
        return MaskOutputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        raw = inputs.get("mask", "")
        if isinstance(raw, dict):
            raw = raw.get("url") or raw.get("path") or raw.get("dataUrl") or ""
        return {"mask": raw if isinstance(raw, str) else str(raw)}
