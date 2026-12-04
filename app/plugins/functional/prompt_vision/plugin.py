"""
Prompt Vision 插件

使用 LLM 视觉能力分析图片并生成描述性提示词，是 AI 绘画领域的逆向工程工具。

本版本支持多 Skill 架构：
- core/vision_core.{lang}.md
- prompt/{task_type}/{target_model}.{lang}.md

同时保留旧版 skill.{lang}.md 的解析能力，便于平滑迁移。
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Dict

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# 添加 plugins 目录到 sys.path，保持与现有插件工程兼容
plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

# 导入核心模块
from .core import config as config_module
from .core.config import (
    MODEL_LABELS_ZH,
    get_llm_config_options,
    get_default_llm_config_id,
)
from .core.image_processor import ImageProcessor
from .core.prompt_pipeline import PromptVisionLLMClient
from .core.skill_loader import get_prompts


# -----------------------------------------------------------------------------
# Pydantic 输入输出 Schema
# -----------------------------------------------------------------------------


class PromptVisionInput(BaseModel):
    """输入 Schema。"""

    image_path: Any = Field(
        description="输入图片路径、data URL、远程 URL 或前端图片对象",
        json_schema_extra={"portType": "image_path"},
    )

    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )

    model_type: str = Field(
        default="cloud",
        description="目标模型类型",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": MODEL_LABELS_ZH["flux"], "value": "flux"},
                {"label": MODEL_LABELS_ZH["sdxl"], "value": "sdxl"},
                {"label": MODEL_LABELS_ZH["cloud"], "value": "cloud"},
            ],
        },
    )

    prompt_style: str = Field(
        default="general",
        description="提示词任务类型",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "通用描述（兼容 panoramic）", "value": "general"},
                {"label": "构图与姿态突出", "value": "composition_pose"},
                {"label": "画风参考", "value": "style_reference"},
                {"label": "角色设计", "value": "character_design"},
                {"label": "场景环境", "value": "scene_environment"},
            ],
        },
    )

    language: str = Field(
        default="zh",
        description="输出语言",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "中文", "value": "zh"},
                {"label": "English", "value": "en"},
            ],
        },
    )

    two_stage_mode: bool = Field(
        default=False,
        description="两阶段模式：先提取视觉事实卡，再转写为提示词",
        json_schema_extra={"portType": "boolean"},
    )

    enable_image_resize: bool = Field(
        default=False,
        description="启用图片压缩（默认不压缩以保证质量）",
        json_schema_extra={"portType": "boolean"},
    )

    enable_post_check: bool = Field(
        default=True,
        description="启用后处理自检（检测幻觉问题）",
        json_schema_extra={"portType": "boolean"},
    )


class PromptVisionOutput(BaseModel):
    """输出 Schema。"""

    prompt: str = Field(description="生成的提示词", json_schema_extra={"portType": "text"})


# -----------------------------------------------------------------------------
# 插件实现
# -----------------------------------------------------------------------------


class PromptVisionPlugin(PluginBase):
    """Prompt Vision 插件 - 图像提示词生成器。"""

    def __init__(self):
        super().__init__()
        self.image_processor = ImageProcessor()
        self.llm_client = PromptVisionLLMClient()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="prompt_vision",
            display_name="Prompt Vision",
            version="1.1.0",
            author="L-Port Team",
            description="用 LLM 视觉能力分析图片并生成描述性提示词。",
            tags=["图片", "LLM", "llm", "提示词", "视觉分析", "AI绘画", "文本处理"],
            category="plugin",
        )

    def get_input_schema(self) -> type[BaseModel]:
        """返回输入 Schema，动态填充 LLM 配置选项。"""
        llm_field = PromptVisionInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = get_llm_config_options()
        llm_field.default = get_default_llm_config_id()
        return PromptVisionInput

    def get_output_schema(self) -> type[BaseModel]:
        return PromptVisionOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        """配置参数元数据。"""
        return {
            "image_path": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "prompt_style": PluginParameterConfig(pinnable=True, importance=8, default_pinned=False),
            "model_type": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "language": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """执行插件逻辑。"""
        image_path = inputs["image_path"]
        llm_config_id = inputs.get("llm_config_id", "")
        model_type = inputs.get("model_type", "cloud")
        prompt_style = inputs.get("prompt_style", "general")
        language = inputs.get("language", "zh")

        enable_image_resize = inputs.get("enable_image_resize", False)
        enable_post_check = inputs.get("enable_post_check", True)
        two_stage_mode = inputs.get("two_stage_mode", False)

        # Step 1: 获取 LLM 配置（需先于图片编码，Ollama 等本地 provider 需强制压缩）
        try:
            llm_config = config_module.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            return {"prompt": f"LLM 配置获取失败: {str(e)}"}

        # Step 2: 编码图片（Ollama/LM Studio 自动压缩，可从配置页覆盖尺寸）
        _provider = llm_config.get("provider", "")
        _force_dim = None
        if _provider in ("ollama", "lmstudio", "llama"):
            _configured_dim = llm_config.get("vlm_resize_max_dim")
            _force_dim = _configured_dim if _configured_dim else 1024
        try:
            image_base64, image_mime = self.image_processor.encode_image(
                image_path,
                enable_image_resize or (_force_dim is not None),
                force_resize_max_dim=_force_dim,
            )
        except Exception as e:
            return {"prompt": f"读取图片失败: {str(e)}"}

        try:
            if two_stage_mode:
                prompt = await self.llm_client.execute_two_stage(
                    image_base64=image_base64,
                    image_mime=image_mime,
                    llm_config=llm_config,
                    prompt_style=prompt_style,
                    model_type=model_type,
                    language=language,
                )
            else:
                system_prompt, user_prompt = get_prompts(prompt_style, model_type, language)
                prompt, _, _ = await self.llm_client.call_api(
                    llm_config=llm_config,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    image_base64=image_base64,
                    image_mime=image_mime,
                )

            if enable_post_check:
                prompt = await self.llm_client.post_check_hallucination(
                    prompt=prompt,
                    image_base64=image_base64,
                    image_mime=image_mime,
                    llm_config=llm_config,
                    language=language,
                )

            return {"prompt": prompt}

        except Exception as e:
            error_detail = f"{type(e).__name__}: {str(e)}"
            logger.exception("生成提示词失败: %s", error_detail)
            return {"prompt": f"生成提示词失败: {error_detail}"}


# 命令行运行支持
if __name__ == "__main__":
    import asyncio

    plugin = PromptVisionPlugin()

    test_inputs = {
        "image_path": "path/to/your/image.jpg",
        "llm_config_id": "default",
        "model_type": "cloud",
        "prompt_style": "general",
        "language": "zh",
    }

    test_context = {"session_id": "test-session"}
    result = asyncio.run(plugin.execute(test_inputs, test_context))
    print(f"生成的提示词: {result['prompt']}")
