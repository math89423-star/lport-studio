"""
Prompt Vision 插件 Pydantic Schema 定义

包含输入输出数据模型。
"""

from typing import Any
from pydantic import BaseModel, Field

from .config import MODEL_LABELS_ZH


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
