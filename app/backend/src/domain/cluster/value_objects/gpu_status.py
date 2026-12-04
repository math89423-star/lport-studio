# src/domain/cluster/value_objects/gpu_status.py
"""GPU 状态值对象"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional
from datetime import datetime


class EngineType(str, Enum):
    """引擎类型"""
    COMFYUI = "comfyui"
    STABLE_DIFFUSION = "stable_diffusion"
    AUTOMATIC1111 = "automatic1111"


class GPUHealthStatus(str, Enum):
    """GPU 健康状态"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class AssetInventory:
    """资产清单值对象"""
    checkpoints: set[str]
    loras: set[str]
    controlnets: set[str]
    upscale_models: set[str]
    custom_nodes: set[str]

    def to_dict(self) -> dict:
        return {
            "checkpoints": list(self.checkpoints),
            "loras": list(self.loras),
            "controlnets": list(self.controlnets),
            "upscale_models": list(self.upscale_models),
            "custom_nodes": list(self.custom_nodes),
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'AssetInventory':
        return cls(
            checkpoints=set(data.get("checkpoints", [])),
            loras=set(data.get("loras", [])),
            controlnets=set(data.get("controlnets", [])),
            upscale_models=set(data.get("upscale_models", [])),
            custom_nodes=set(data.get("custom_nodes", [])),
        )

    @classmethod
    def empty(cls) -> 'AssetInventory':
        """创建空的资产清单"""
        return cls(
            checkpoints=set(),
            loras=set(),
            controlnets=set(),
            upscale_models=set(),
            custom_nodes=set(),
        )


@dataclass(frozen=True)
class EngineConfig:
    """引擎配置值对象"""
    startup_args: str
    api_key: Optional[str] = None
    timeout: int = 300

    def to_dict(self) -> dict:
        result = {"startup_args": self.startup_args, "timeout": self.timeout}
        if self.api_key:
            result["api_key"] = self.api_key
        return result

    @classmethod
    def from_dict(cls, data: dict) -> 'EngineConfig':
        return cls(
            startup_args=data.get("startup_args", ""),
            api_key=data.get("api_key"),
            timeout=data.get("timeout", 300),
        )

    @classmethod
    def default(cls) -> 'EngineConfig':
        """创建默认配置"""
        return cls(startup_args="", api_key=None, timeout=300)
