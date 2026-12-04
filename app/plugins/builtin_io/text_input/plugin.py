"""文本输入插件 - 用户直接填写文本"""

from pydantic import BaseModel, Field, field_validator
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class TextInputInput(BaseModel):
    text: str = Field(
        default="",
        description="输入文本内容",
        json_schema_extra={"portType": "text", "format": "textarea"}
    )

    @field_validator('text')
    @classmethod
    def validate_text_not_too_long(cls, v: str) -> str:
        """校验文本长度不超过 100KB"""
        if len(v.encode('utf-8')) > 100 * 1024:
            raise ValueError('文本内容不能超过 100KB')
        return v


class TextInputOutput(BaseModel):
    text: str = Field(
        description="输出文本",
        json_schema_extra={"portType": "text"}
    )


class TextInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="text_input",
            display_name="文本输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入文本数据",
            tags=["输入", "文本"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return TextInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return TextInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        text = inputs.get("text", "")
        return {"text": text if isinstance(text, str) else str(text)}
