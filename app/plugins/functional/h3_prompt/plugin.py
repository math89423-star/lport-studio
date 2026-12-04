"""H3 提示词节点（第一截 workflow 用）：确定性渲染，无 LLM、无 DB。"""
import sys
from pathlib import Path
from typing import Dict, Any

from pydantic import BaseModel, Field

plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig
from functional.h3_prompt.renderer import render_h3_t2va, lint_h3


class H3PromptInput(BaseModel):
    title: str = Field(default="", description="套皮标题",
                       json_schema_extra={"portType": "text"})
    look_en: str = Field(default="", description="人物锚点英文（image_prompt_en）",
                         json_schema_extra={"portType": "text", "format": "textarea"})
    hook_cn: str = Field(default="", description="钩子中文对白",
                         json_schema_extra={"portType": "text"})
    cta_cn: str = Field(default="", description="红包CTA中文",
                        json_schema_extra={"portType": "text"})
    aspect: str = Field(default="3:4", description="竖屏比例",
                        json_schema_extra={"portType": "enum", "options": [
                            {"label": "竖屏 3:4", "value": "3:4"},
                            {"label": "竖屏 9:16", "value": "9:16"}]})
    duration_s: int = Field(default=8, description="总时长秒",
                            json_schema_extra={"portType": "int", "minimum": 4, "maximum": 15})


class H3PromptOutput(BaseModel):
    h3_prompt: str = Field(default="", description="H3 T2VA 最终提示词",
                           json_schema_extra={"portType": "text", "format": "textarea"})
    h3_report: Dict[str, Any] = Field(default_factory=dict, description="渲染诊断",
                                      json_schema_extra={"portType": "json"})


class H3PromptPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="h3_prompt",
            display_name="H3提示词",
            version="1.0.0",
            author="L-Port Team",
            description="第一截：套皮输入确定性渲染Minimax H3 T2VA提示词，无LLM。",
            tags=["视频", "H3", "提示词"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return H3PromptInput

    def get_output_schema(self) -> type[BaseModel]:
        return H3PromptOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "title": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "look_en": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "hook_cn": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "cta_cn": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "aspect": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "duration_s": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        h3 = render_h3_t2va(
            title=inputs.get("title", ""),
            look_en=inputs.get("look_en", ""),
            hook_cn=inputs.get("hook_cn", ""),
            cta_cn=inputs.get("cta_cn", ""),
            aspect=inputs.get("aspect", "3:4") or "3:4",
            duration_s=int(inputs.get("duration_s", 8) or 8),
        )
        warnings = lint_h3(h3, int(inputs.get("duration_s", 8) or 8))
        if warnings:
            raise ValueError(f"H3 lint 未过: {warnings}")
        return {"h3_prompt": h3, "h3_report": {
            "node": "h3_prompt", "version": "1.0.0",
            "aspect": inputs.get("aspect", "3:4"),
            "duration_s": int(inputs.get("duration_s", 8) or 8),
            "warnings": warnings}}


if __name__ == "__main__":
    import argparse, asyncio, json
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, required=True, help="JSON input")
    args = parser.parse_args()
    plugin = H3PromptPlugin()
    result = asyncio.run(plugin.execute(json.loads(args.json), {}))
    print(json.dumps(result, ensure_ascii=False, indent=2))
