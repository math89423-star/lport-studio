"""任务参数值对象"""
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
import json


@dataclass(frozen=True)
class TaskParams:
    """任务参数（不可变值对象）"""
    prompt: Optional[str] = None
    negative_prompt: Optional[str] = None
    workflow_data: Optional[Dict[str, Any]] = None
    extra_params: Optional[Dict[str, Any]] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskParams":
        """从字典创建"""
        return cls(
            prompt=data.get("prompt"),
            negative_prompt=data.get("negative_prompt"),
            workflow_data=data.get("workflow_data"),
            extra_params=data.get("extra_params"),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "prompt": self.prompt,
            "negative_prompt": self.negative_prompt,
            "workflow_data": self.workflow_data,
            "extra_params": self.extra_params,
        }

    def to_json(self) -> str:
        """序列化为 JSON"""
        return json.dumps(self.to_dict())


@dataclass(frozen=True)
class AssetUsage:
    """资产使用记录（不可变值对象）"""
    checkpoint_name: Optional[str] = None
    loras_used: Optional[List[str]] = None
    preset_id: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AssetUsage":
        """从字典创建"""
        return cls(
            checkpoint_name=data.get("checkpoint_name"),
            loras_used=data.get("loras_used"),
            preset_id=data.get("preset_id"),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "checkpoint_name": self.checkpoint_name,
            "loras_used": self.loras_used,
            "preset_id": self.preset_id,
        }
