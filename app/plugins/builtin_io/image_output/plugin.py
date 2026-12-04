"""图像输出插件 - 原样透传输入图像路径"""

from pydantic import BaseModel, Field, field_validator
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class ImageOutputInput(BaseModel):
    image_path: str = Field(
        default="",
        description="输入图像路径",
        json_schema_extra={"portType": "image_path"}
    )

    @field_validator('image_path')
    @classmethod
    def validate_image_path(cls, v: str) -> str:
        """校验图像路径格式"""
        if not v:
            return v

        # 支持的格式：HTTP URL、data URL、本地路径
        if v.startswith('http://') or v.startswith('https://'):
            return v
        if v.startswith('data:image/'):
            return v
        if Path(v).suffix.lower() in ['.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp']:
            return v

        raise ValueError(
            '图像路径必须是 HTTP URL、data URL 或有效的图像文件路径 '
            '(.jpg, .jpeg, .png, .webp, .gif, .bmp)'
        )


class ImageOutputOutput(BaseModel):
    image_path: str = Field(
        description="输出图像路径",
        json_schema_extra={"portType": "image_path"}
    )


class ImageOutputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="image_output",
            display_name="图像输出",
            version="1.0.0",
            author="L-Port Team",
            description="显示图像输出",
            tags=["输出", "图像"],
            category="builtin",
            role="output",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return ImageOutputInput

    def get_output_schema(self) -> type[BaseModel]:
        return ImageOutputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """接收上游图片路径并透传。

        管线执行器通过 edge 将上游输出字段映射到本节点的 image_path 字段，
        无需通过 prev_output 间接获取。
        """
        path = inputs.get("image_path")
        if path is None:
            return {"image_path": ""}
        if isinstance(path, dict):
            path = path.get("url") or path.get("path") or path.get("dataUrl") or ""
        return {"image_path": path if isinstance(path, str) else str(path)}
