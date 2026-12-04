# src/application/workflow/list_workflows_use_case.py
"""列出工作流用例"""

from typing import List

from src.application.dto.workflow_dto import WorkflowTemplateDTO
from src.domain.workflow.entities.workflow_template import WorkflowTemplate
from src.domain.workflow.repositories.workflow_repository import WorkflowTemplateRepository


class ListWorkflowTemplatesUseCase:
    """列出工作流模板用例"""

    def __init__(self, workflow_repository: WorkflowTemplateRepository):
        self._workflow_repository = workflow_repository

    def execute(self, published_only: bool = True) -> List[WorkflowTemplateDTO]:
        """
        执行列出工作流模板

        Args:
            published_only: 是否只返回已发布的模板

        Returns:
            工作流模板 DTO 列表
        """
        if published_only:
            templates = self._workflow_repository.find_all_published()
        else:
            # TODO: 实现 find_all 方法
            templates = self._workflow_repository.find_all_published()

        return [self._to_dto(template) for template in templates]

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
