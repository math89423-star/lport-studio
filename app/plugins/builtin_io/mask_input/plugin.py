"""Mask 输入插件 - 上传/手绘/AI 生成遮罩"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class MaskInputInput(BaseModel):
    mask: Any = Field(
        default="",
        description="Mask 图像数据",
        json_schema_extra={"portType": "mask", "format": "image_upload"}
    )
    source_image: Any = Field(
        default="",
        description="参考原图（连接后可启用手绘/AI生成）",
        json_schema_extra={"portType": "image_path", "format": "image_upload"}
    )


class MaskInputOutput(BaseModel):
    mask: Any = Field(
        description="输出 Mask 数据",
        json_schema_extra={"portType": "mask"}
    )


class MaskInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="mask_input",
            display_name="Mask 输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入 Mask 数据（上传/手绘/AI 生成）",
            tags=["输入", "遮罩"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return MaskInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return MaskInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        raw = inputs.get("mask", "")
        if isinstance(raw, dict):
            return {"mask": raw}
        return {"mask": raw or ""}
