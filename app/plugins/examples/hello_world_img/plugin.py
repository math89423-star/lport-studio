"""
Hello World Image 插件

接收一个图片输入，输出固定的图片路径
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


class HelloWorldImageInput(BaseModel):
    """输入 Schema"""
    image_path: str = Field(
        description="输入图片路径",
        json_schema_extra={"portType": "image_path"}
    )


class HelloWorldImageOutput(BaseModel):
    """输出 Schema"""
    image_path: str = Field(
        description="输出图片路径",
        json_schema_extra={"portType": "image_path"}
    )


class HelloWorldImagePlugin(PluginBase):
    """Hello World Image 插件"""

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="hello_world_img",
            display_name="Hello World 图片",
            version="1.0.0",
            author="L-Port Team",
            description="接收一个图片输入，输出固定的图片路径",
            tags=["测试", "图片"]
        )

    def get_input_schema(self) -> type[BaseModel]:
        return HelloWorldImageInput

    def get_output_schema(self) -> type[BaseModel]:
        return HelloWorldImageOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        """配置参数元数据"""
        return {
            'image_path': PluginParameterConfig(
                pinnable=True,
                importance=10,
                default_pinned=True
            )
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行插件逻辑"""
        # 返回固定示例图片路径（需替换为实际存在的图片路径）
        fixed_image_path = "path/to/example_image.png"
        return {'image_path': fixed_image_path}
