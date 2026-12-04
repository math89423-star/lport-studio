"""滑块输入插件 - 用户通过滑块选择数值"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class SliderInputInput(BaseModel):
    value: float = Field(
        default=0.5,
        description="滑块值",
        json_schema_extra={
            "portType": "number",
            "format": "slider",
            "minimum": 0.0,
            "maximum": 1.0
        }
    )


class SliderInputOutput(BaseModel):
    value: float = Field(
        description="输出数值",
        json_schema_extra={"portType": "number"}
    )


class SliderInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="slider_input",
            display_name="滑块输入",
            version="1.0.0",
            author="L-Port Team",
            description="通过滑块输入数值（0-1）",
            tags=["输入", "数值"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return SliderInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return SliderInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        value = inputs.get("value", 0.5)
        try:
            value = float(value)
            value = max(0.0, min(1.0, value))
            return {"value": value}
        except (ValueError, TypeError):
            return {"value": 0.5}
