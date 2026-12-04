"""文本输出插件 - 原样透传输入文本"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class TextOutputInput(BaseModel):
    text: str = Field(
        default="",
        description="输入文本",
        json_schema_extra={"portType": "text"}
    )


class TextOutputOutput(BaseModel):
    text: str = Field(
        description="输出文本",
        json_schema_extra={"portType": "text"}
    )


class TextOutputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="text_output",
            display_name="文本输出",
            version="1.0.0",
            author="L-Port Team",
            description="显示文本输出",
            tags=["输出", "文本"],
            category="builtin",
            role="output",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return TextOutputInput

    def get_output_schema(self) -> type[BaseModel]:
        return TextOutputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """接收上游文本数据并透传。

        管线执行器通过 edge 将上游输出字段映射到本节点的 text 字段，
        无需通过 prev_output 间接获取。
        """
        text = inputs.get("text")
        if text is None:
            return {"text": ""}
        return {"text": text if isinstance(text, str) else str(text)}
