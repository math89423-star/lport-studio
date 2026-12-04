# src/application/workflow/get_workflow_use_case.py
"""获取工作流用例"""

from typing import Optional

from src.application.dto.workflow_dto import WorkflowTemplateDTO
from src.domain.workflow.entities.workflow_template import WorkflowTemplate
from src.domain.workflow.repositories.workflow_repository import WorkflowTemplateRepository


class GetWorkflowTemplateUseCase:
    """获取工作流模板用例"""

    def __init__(self, workflow_repository: WorkflowTemplateRepository):
        self._workflow_repository = workflow_repository

    def execute(self, template_id: str) -> Optional[WorkflowTemplateDTO]:
        """
        执行获取工作流模板

        Args:
            template_id: 模板 ID

        Returns:
            工作流模板 DTO，如果不存在返回 None
        """
        template = self._workflow_repository.find_by_id(template_id)

        if not template:
            return None

        return self._to_dto(template)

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
