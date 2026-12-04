"""布尔输入插件 - 用户输入开关状态"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class BooleanInputInput(BaseModel):
    value: bool = Field(
        default=False,
        description="布尔值",
        json_schema_extra={"portType": "boolean", "format": "checkbox"}
    )


class BooleanInputOutput(BaseModel):
    value: bool = Field(
        description="输出布尔值",
        json_schema_extra={"portType": "boolean"}
    )


class BooleanInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="boolean_input",
            display_name="布尔输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入布尔值（开关）",
            tags=["输入", "布尔"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return BooleanInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return BooleanInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        value = inputs.get("value", False)
        if isinstance(value, bool):
            return {"value": value}
        if isinstance(value, str):
            return {"value": value.lower() in ('true', '1', 'yes', 'on')}
        return {"value": bool(value)}
