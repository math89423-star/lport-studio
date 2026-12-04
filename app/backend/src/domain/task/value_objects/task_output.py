"""任务输出值对象"""
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
import json


@dataclass(frozen=True)
class TaskOutput:
    """任务输出（不可变值对象）"""
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    output_data: Optional[Dict[str, Any]] = None  # {"images": [...], "audio": "...", "text": "..."}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskOutput":
        """从字典创建"""
        return cls(
            image_url=data.get("image_url"),
            thumbnail_url=data.get("thumbnail_url"),
            output_data=data.get("output_data"),
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "image_url": self.image_url,
            "thumbnail_url": self.thumbnail_url,
            "output_data": self.output_data,
        }

    def has_output(self) -> bool:
        """是否有输出"""
        return bool(self.image_url or self.output_data)


@dataclass(frozen=True)
class TaskError:
    """任务错误（不可变值对象）"""
    message: str
    traceback: Optional[str] = None

    @classmethod
    def from_exception(cls, exc: Exception, traceback: Optional[str] = None) -> "TaskError":
        """从异常创建"""
        return cls(message=str(exc), traceback=traceback)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "message": self.message,
            "traceback": self.traceback,
        }
