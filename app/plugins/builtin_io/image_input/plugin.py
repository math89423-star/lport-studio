"""图像输入插件 - 用户选择/填写图像路径"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class ImageInputInput(BaseModel):
    image_path: Any = Field(
        default="",
        description="图像文件或 URL",
        json_schema_extra={"portType": "image_path", "format": "image_upload"}
    )


class ImageInputOutput(BaseModel):
    image_path: str = Field(
        description="图像路径",
        json_schema_extra={"portType": "image_path"}
    )


class ImageInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="image_input",
            display_name="图像输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入图像数据",
            tags=["输入", "图像"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return ImageInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return ImageInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        raw = inputs.get("image_path", "")
        if isinstance(raw, dict):
            # 保留完整 dict，让各消费方自取字段（前端缩略图用 url，后端落盘用 path）
            return {"image_path": raw}
        return {"image_path": raw or ""}
