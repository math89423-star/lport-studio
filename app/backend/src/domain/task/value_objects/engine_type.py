"""引擎类型值对象"""
from enum import Enum


class EngineType(str, Enum):
    """执行引擎类型"""
    COMFYUI = "comfyui"
    CLOUD = "cloud"  # 云端引擎（统一入口，包含 gpt_image、gemini、flux 等）
    AUDIOLDM = "audioldm"
    CUSTOM = "custom"

    def is_local(self) -> bool:
        """是否为本地引擎"""
        return self in {EngineType.COMFYUI, EngineType.AUDIOLDM}

    def is_cloud(self) -> bool:
        """是否为云端引擎"""
        return self == EngineType.CLOUD

    def requires_gpu(self) -> bool:
        """是否需要 GPU 资源"""
        return self.is_local()
