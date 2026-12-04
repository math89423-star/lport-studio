"""数值输入插件 - 用户输入数字"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class NumberInputInput(BaseModel):
    value: float = Field(
        default=0.0,
        description="数值",
        json_schema_extra={"portType": "number", "format": "number"}
    )


class NumberInputOutput(BaseModel):
    value: float = Field(
        description="输出数值",
        json_schema_extra={"portType": "number"}
    )


class NumberInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="number_input",
            display_name="数值输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入数值数据",
            tags=["输入", "数值"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return NumberInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return NumberInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        value = inputs.get("value", 0.0)
        try:
            return {"value": float(value)}
        except (ValueError, TypeError):
            return {"value": 0.0}
