"""任务数据传输对象（DTOs）"""
from dataclasses import dataclass
from typing import Optional, Dict, Any, List
from datetime import datetime


@dataclass
class CreateTaskDTO:
    """创建任务 DTO"""
    task_type: str
    engine_type: str
    original_prompt: str
    prompt: Optional[str] = None
    negative_prompt: Optional[str] = None
    workflow_data: Optional[Dict[str, Any]] = None
    extra_params: Optional[Dict[str, Any]] = None
    gpu_id: Optional[int] = None
    source_intent_id: Optional[str] = None
    checkpoint_name: Optional[str] = None
    loras_used: Optional[List[str]] = None
    preset_id: Optional[str] = None
    uploaded_image_path: Optional[str] = None


@dataclass
class TaskResponseDTO:
    """任务响应 DTO"""
    id: str
    task_type: str
    engine_type: str
    status: str
    original_prompt: str
    prompt: Optional[str] = None
    negative_prompt: Optional[str] = None
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    gpu_id: Optional[int] = None
    healing_attempts: int = 0
    token_used: int = 0
    execution_time_ms: Optional[int] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    is_favorite: bool = False
    user_rating: int = 0
    notes: Optional[str] = None


@dataclass
class UpdateTaskStatusDTO:
    """更新任务状态 DTO"""
    task_id: str
    status: str
    gpu_id: Optional[int] = None
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    error_traceback: Optional[str] = None


@dataclass
class TaskQueryDTO:
    """任务查询 DTO"""
    task_id: Optional[str] = None
    status: Optional[str] = None
    engine_type: Optional[str] = None
    gpu_id: Optional[int] = None
    source_intent_id: Optional[str] = None
    limit: int = 100
    offset: int = 0
