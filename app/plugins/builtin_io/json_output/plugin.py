"""JSON 输出插件 - 显示 JSON 数据"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
import json
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class JsonOutputInput(BaseModel):
    json_data: Any = Field(
        default=None,
        description="输入 JSON 数据",
        json_schema_extra={"portType": "json"}
    )


class JsonOutputOutput(BaseModel):
    json_data: Any = Field(
        description="输出 JSON 数据",
        json_schema_extra={"portType": "json"}
    )


class JsonOutputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="json_output",
            display_name="JSON 输出",
            version="1.0.0",
            author="L-Port Team",
            description="显示 JSON 数据",
            tags=["输出", "数据"],
            category="builtin",
            role="output",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return JsonOutputInput

    def get_output_schema(self) -> type[BaseModel]:
        return JsonOutputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """接收上游 JSON 数据并透传。

        管线执行器通过 edge 将上游输出字段映射到本节点的 input schema 字段。
        json_output 的输入 schema 仅一个字段 json_data (portType=json)，
        与上游任意 portType=json 的输出端口连线后，数据即位于 inputs['json_data']。
        """
        json_data = inputs.get("json_data")
        if json_data is None:
            return {"json_data": {}}

        return {"json_data": json_data}
