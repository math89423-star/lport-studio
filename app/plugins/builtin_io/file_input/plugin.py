"""文件输入插件 - 用户上传文件"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata


class FileInputInput(BaseModel):
    file_path: str = Field(
        default="",
        description="文件路径或 URL",
        json_schema_extra={"portType": "file", "format": "file_upload"}
    )


class FileInputOutput(BaseModel):
    file_path: str = Field(
        description="文件路径",
        json_schema_extra={"portType": "file"}
    )


class FileInputPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="file_input",
            display_name="文件输入",
            version="1.0.0",
            author="L-Port Team",
            description="输入文件数据",
            tags=["输入", "文件"],
            category="builtin",
            role="input",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return FileInputInput

    def get_output_schema(self) -> type[BaseModel]:
        return FileInputOutput

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        file_path = inputs.get("file_path", "")
        if isinstance(file_path, dict):
            file_path = file_path.get("path") or file_path.get("name") or ""
        return {"file_path": str(file_path) if file_path else ""}
