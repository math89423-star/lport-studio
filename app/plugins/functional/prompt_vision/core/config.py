"""
Prompt Vision 插件配置模块

包含全局常量、别名映射、标签定义、规范化函数和 LLM 配置管理。
"""

import logging
import sys
from pathlib import Path
from typing import Set, Dict, List, Any, Optional

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# 常量定义
# -----------------------------------------------------------------------------

VALID_LANGUAGES: Set[str] = {"zh", "en"}
VALID_MODEL_TYPES: Set[str] = {"flux", "sdxl", "cloud"}
VALID_TASK_TYPES: Set[str] = {
    "general",
    "composition_pose",
    "style_reference",
    "character_design",
    "scene_environment",
}

# -----------------------------------------------------------------------------
# 别名映射
# -----------------------------------------------------------------------------

# 旧版 README / 旧版工作流兼容：panoramic -> general，style_detail -> style_reference
TASK_ALIASES: Dict[str, str] = {
    "panoramic": "general",
    "general": "general",
    "composition_pose": "composition_pose",
    "pose": "composition_pose",
    "style_detail": "style_reference",
    "style_reference": "style_reference",
    "style": "style_reference",
    "character": "character_design",
    "character_design": "character_design",
    "scene": "scene_environment",
    "environment": "scene_environment",
    "scene_environment": "scene_environment",
}

# -----------------------------------------------------------------------------
# 标签定义
# -----------------------------------------------------------------------------

TASK_LABELS_ZH: Dict[str, str] = {
    "general": "通用描述",
    "composition_pose": "构图与姿态突出",
    "style_reference": "画风参考",
    "character_design": "角色设计",
    "scene_environment": "场景环境",
}

MODEL_LABELS_ZH: Dict[str, str] = {
    "flux": "FLUX - 自然语言提示词",
    "sdxl": "SDXL - 标签词 + 权重，重点前置",
    "cloud": "云端图像模型 - 导演式长描述",
}

# -----------------------------------------------------------------------------
# 规范化函数
# -----------------------------------------------------------------------------


def normalize_language(language: str) -> str:
    """规范化语言代码。"""
    return language if language in VALID_LANGUAGES else "zh"


def normalize_model_type(model_type: str) -> str:
    """规范化模型类型。"""
    value = (model_type or "cloud").strip().lower()
    return value if value in VALID_MODEL_TYPES else "cloud"


def normalize_task_type(prompt_style: str) -> str:
    """规范化任务类型，支持别名映射。"""
    value = (prompt_style or "general").strip().lower()
    return TASK_ALIASES.get(value, "general")


# -----------------------------------------------------------------------------
# LLM 配置管理
# -----------------------------------------------------------------------------

# 全局缓存
_LLMConfig = None


def _get_llm_config_model():
    """获取 LLMConfig 模型（带缓存）。"""
    global _LLMConfig
    if _LLMConfig is None:
        # 从 core/config.py 向上到 backend
        # core -> prompt_vision -> functional -> plugins -> app -> backend
        backend_dir = Path(__file__).parent.parent.parent.parent.parent / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        from src.models.config_model import LLMConfig

        _LLMConfig = LLMConfig
    return _LLMConfig


def get_llm_config_options() -> List[Dict[str, Any]]:
    """
    从数据库获取 LLM 配置列表作为下拉选项。

    Returns:
        LLM 配置选项列表，格式: [{"label": "配置名称", "value": "配置ID"}]
    """
    try:
        from flask import has_app_context

        if not has_app_context():
            return [{"label": "默认配置", "value": "default"}]

        LLMConfig = _get_llm_config_model()
        configs = LLMConfig.query.all()

        if not configs:
            return [{"label": "无可用配置", "value": ""}]

        active_configs = [c for c in configs if c.is_active]
        inactive_configs = [c for c in configs if not c.is_active]

        options = []
        for config in active_configs + inactive_configs:
            label = f"{config.name} ({config.provider} - {config.model_name})"
            if config.is_active:
                label = f"★ {label}"
            options.append({"label": label, "value": str(config.id)})

        if not active_configs:
            options.insert(0, {"label": "未配置（无激活配置）", "value": ""})

        return options
    except Exception as e:
        logger.error("获取 LLM 配置失败: %s", e)
        return [{"label": "默认配置", "value": "default"}]


def get_default_llm_config_id() -> str:
    """返回首个激活配置的 ID，无激活配置时返回空字符串。"""
    options = get_llm_config_options()
    for opt in options:
        val = opt.get("value", "")
        if val and val != "default":
            return val
    return ""


def get_llm_config_from_db(config_id: str) -> Dict[str, Any]:
    """
    从数据库获取 LLM 配置。

    Args:
        config_id: 配置 ID

    Returns:
        LLM 配置字典，包含 api_key, base_url, model
    """
    try:
        from flask import has_app_context

        LLMConfig = _get_llm_config_model()

        if not has_app_context():
            raise ValueError("无法访问数据库：应用上下文不存在")

        if not config_id or config_id == "default":
            config = LLMConfig.query.filter_by(is_active=True).first()
        else:
            config = LLMConfig.query.get(int(config_id))

        if not config:
            raise ValueError("未找到 LLM 配置")

        provider = (config.provider or "").lower()
        return {
            "api_key": config.api_key,
            "base_url": config.base_url,
            "model": config.model_name,
            "provider": provider,
            "supports_response_format": provider not in ("ollama", "lmstudio"),
            "vlm_resize_max_dim": config.vlm_resize_max_dim,
        }
    except Exception as e:
        raise ValueError(f"获取 LLM 配置失败: {str(e)}")
