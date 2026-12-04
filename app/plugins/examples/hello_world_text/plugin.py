"""
Hello World Text 插件

接收一个输入文本，输出固定的 "hello world" 字符串
"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

# 添加 plugins 目录到 sys.path
plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig


class HelloWorldTextInput(BaseModel):
    """输入 Schema"""
    text: str = Field(
        description="输入文本",
        json_schema_extra={"portType": "text"}
    )


class HelloWorldTextOutput(BaseModel):
    """输出 Schema"""
    text: str = Field(
        description="输出文本",
        json_schema_extra={"portType": "text"}
    )


class HelloWorldTextPlugin(PluginBase):
    """Hello World Text 插件"""

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="hello_world_text",
            display_name="Hello World 文本",
            version="1.0.0",
            author="L-Port Team",
            description="接收一个输入文本，输出固定的 'hello world' 字符串",
            tags=["测试", "文本"]
        )

    def get_input_schema(self) -> type[BaseModel]:
        return HelloWorldTextInput

    def get_output_schema(self) -> type[BaseModel]:
        return HelloWorldTextOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        """配置参数元数据"""
        return {
            'text': PluginParameterConfig(
                pinnable=True,
                importance=10,
                default_pinned=True
            )
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行插件逻辑"""
        # 忽略输入，直接返回 "hello world"
        return {'text': 'hello world'}
