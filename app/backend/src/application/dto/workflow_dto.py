# src/application/dto/workflow_dto.py
"""工作流 DTO（数据传输对象）"""

from typing import Optional, List, Dict, Any
from dataclasses import dataclass


@dataclass
class CreateWorkflowTemplateDTO:
    """创建工作流模板 DTO"""
    name: str
    description: Optional[str]
    icon: str
    engine_scope: str
    media_type: str
    task_type: str
    target_engine: str
    api_workflow: Dict[str, Any]
    frontend_workflow: Optional[Dict[str, Any]]
    topological_order: Optional[List[str]]
    requires_image: bool
    min_vram_mb: int
    estimated_time_sec: int
    is_builtin: bool = False
    model_family: Optional[str] = None
    thumbnail: Optional[str] = None


@dataclass
class WorkflowTemplateDTO:
    """工作流模板 DTO"""
    id: str
    name: str
    description: Optional[str]
    icon: str
    engine_scope: str
    media_type: str
    task_type: str
    target_engine: str
    requires_image: bool
    min_vram_mb: int
    estimated_time_sec: int
    is_published: bool
    is_draft: bool
    is_builtin: bool
    model_family: Optional[str]
    thumbnail: Optional[str]
    total_uses: int
    success_count: int
    avg_rating: float
    success_rate: float
    created_at: str
    updated_at: str


@dataclass
class GenerateWorkflowDTO:
    """生成工作流 DTO"""
    template_id: str
    params: Dict[str, Any]


@dataclass
class CreateParamSchemaDTO:
    """创建参数面单 DTO"""
    workflow_template_id: str
    name: str
    description: Optional[str]
    version: str
    engine_type: str
    fields: List[Dict[str, Any]]
    is_default: bool = False
    is_builtin: bool = False
    category: Optional[str] = None


@dataclass
class ParamSchemaDTO:
    """参数面单 DTO"""
    id: str
    workflow_template_id: Optional[str]
    is_default: bool
    name: str
    description: Optional[str]
    version: str
    engine_type: str
    fields: List[Dict[str, Any]]
    is_builtin: bool
    is_published: bool
    category: Optional[str]
    usage_count: int
    field_count: int
    hidden_count: int
    created_at: str
    updated_at: str
