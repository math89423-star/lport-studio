# src/application/workflow/create_workflow_use_case.py
"""创建工作流用例"""

import uuid
from datetime import datetime

from src.application.dto.workflow_dto import CreateWorkflowTemplateDTO, WorkflowTemplateDTO
from src.domain.workflow.entities.workflow_template import WorkflowTemplate
from src.domain.workflow.repositories.workflow_repository import WorkflowTemplateRepository
from src.domain.workflow.value_objects.workflow_mode import EngineScope, MediaType, TaskType


class CreateWorkflowTemplateUseCase:
    """创建工作流模板用例"""

    def __init__(self, workflow_repository: WorkflowTemplateRepository):
        self._workflow_repository = workflow_repository

    def execute(self, dto: CreateWorkflowTemplateDTO) -> WorkflowTemplateDTO:
        """
        执行创建工作流模板

        Args:
            dto: 创建工作流模板 DTO

        Returns:
            工作流模板 DTO

        Raises:
            ValueError: 参数验证失败
        """
        # 创建领域实体
        template = WorkflowTemplate(
            id=str(uuid.uuid4()),
            name=dto.name,
            description=dto.description,
            icon=dto.icon,
            engine_scope=EngineScope(dto.engine_scope),
            media_type=MediaType(dto.media_type),
            task_type=TaskType(dto.task_type),
            schema_version='v2.0',
            target_engine=dto.target_engine,
            api_workflow=dto.api_workflow,
            frontend_workflow=dto.frontend_workflow,
            topological_order=dto.topological_order,
            requires_image=dto.requires_image,
            min_vram_mb=dto.min_vram_mb,
            estimated_time_sec=dto.estimated_time_sec,
            is_published=False,
            is_draft=True,
            sort_order=0,
            is_builtin=dto.is_builtin,
            model_family=dto.model_family,
            thumbnail=dto.thumbnail,
            total_uses=0,
            success_count=0,
            avg_rating=0.0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            param_schemas=[]
        )

        # 保存到仓储
        saved_template = self._workflow_repository.save(template)

        # 转换为 DTO
        return self._to_dto(saved_template)

    def _to_dto(self, template: WorkflowTemplate) -> WorkflowTemplateDTO:
        """领域实体 → DTO"""
        return WorkflowTemplateDTO(
            id=template.id,
            name=template.name,
            description=template.description,
            icon=template.icon,
            engine_scope=template.engine_scope.value,
            media_type=template.media_type.value,
            task_type=template.task_type.value,
            target_engine=template.target_engine,
            requires_image=template.requires_image,
            min_vram_mb=template.min_vram_mb,
            estimated_time_sec=template.estimated_time_sec,
            is_published=template.is_published,
            is_draft=template.is_draft,
            is_builtin=template.is_builtin,
            model_family=template.model_family,
            thumbnail=template.thumbnail,
            total_uses=template.total_uses,
            success_count=template.success_count,
            avg_rating=template.avg_rating,
            success_rate=template.success_rate,
            created_at=template.created_at.isoformat(),
            updated_at=template.updated_at.isoformat()
        )
