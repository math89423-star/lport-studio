"""
Prompt Vision 核心模块

包含配置、Schema、图片处理、LLM 客户端等核心功能。
"""

from .config import (
    VALID_LANGUAGES,
    VALID_MODEL_TYPES,
    VALID_TASK_TYPES,
    TASK_ALIASES,
    TASK_LABELS_ZH,
    MODEL_LABELS_ZH,
    normalize_language,
    normalize_model_type,
    normalize_task_type,
)

from .schemas import PromptVisionInput, PromptVisionOutput

from .image_processor import ImageProcessor

from .skill_loader import SkillLoader

__all__ = [
    # 配置
    "VALID_LANGUAGES",
    "VALID_MODEL_TYPES",
    "VALID_TASK_TYPES",
    "TASK_ALIASES",
    "TASK_LABELS_ZH",
    "MODEL_LABELS_ZH",
    "normalize_language",
    "normalize_model_type",
    "normalize_task_type",
    # Schema
    "PromptVisionInput",
    "PromptVisionOutput",
    # 处理器
    "ImageProcessor",
    # 加载器
    "SkillLoader",
]
