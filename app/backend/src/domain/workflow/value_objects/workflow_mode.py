# src/domain/workflow/value_objects/workflow_mode.py
"""工作流模式值对象"""

from enum import Enum


class EngineScope(str, Enum):
    """引擎范围"""
    LOCAL = "local"
    CLOUD = "cloud"
    HYBRID = "hybrid"


class MediaType(str, Enum):
    """媒体类型"""
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    TEXT = "text"


class TaskType(str, Enum):
    """任务类型"""
    TXT2IMG = "txt2img"
    IMG2IMG = "img2img"
    INPAINT = "inpaint"
    UPSCALE = "upscale"
    VIDEO_GEN = "video_gen"
    AUDIO_GEN = "audio_gen"
