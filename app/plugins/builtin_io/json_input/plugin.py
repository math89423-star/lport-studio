"""JSON 输入插件 - 用户输入 JSON 数据"""

from pydantic import BaseModel, Field, field_validator
from typing import Dict, Any
import sys
import json
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class JsonInputInput(BaseModel):
    json_data: str = Field(
        default="{}",
        description="JSON 数据",
        json_schema_extra={"portType": "json", "format": "textarea"}
    )

    @field_validator('json_data')
    @classmethod
    def validate_json(cls, v: str) -> str:
        """校验 JSON 格式"""
        if not v or not v.strip():
            return "{}"
        try:
            json.loads(v)
            return v
        except json.JSONDecodeError as e:
            raise ValueError(f'无效的 JSON 格式: {e}')


class JsonInputOutput(BaseModel):
    json_data: Any = Field(
        description="输出 JSON 数据",
        json_schema_extra={"portType": "json"}
    )


class JsonInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="json_input",
            display_name="JSON 输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入 JSON 数据",
            tags=["输入", "数据"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return JsonInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return JsonInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        json_str = inputs.get("json_data", "{}")
        try:
            if isinstance(json_str, str):
                parsed = json.loads(json_str)
            else:
                parsed = json_str
            return {"json_data": parsed}
        except json.JSONDecodeError:
            return {"json_data": {}}
