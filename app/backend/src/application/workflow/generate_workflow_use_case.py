# src/application/workflow/generate_workflow_use_case.py
"""生成工作流用例"""

from typing import Dict, Any

from src.application.dto.workflow_dto import GenerateWorkflowDTO
from src.domain.workflow.repositories.workflow_repository import WorkflowTemplateRepository
from src.domain.workflow.services.template_engine import TemplateEngine


class GenerateWorkflowUseCase:
    """生成工作流用例"""

    def __init__(self, workflow_repository: WorkflowTemplateRepository):
        self._workflow_repository = workflow_repository
        self._template_engine = TemplateEngine()

    def execute(self, dto: GenerateWorkflowDTO) -> Dict[str, Any]:
        """
        执行生成工作流

        Args:
            dto: 生成工作流 DTO

        Returns:
            生成的工作流字典

        Raises:
            ValueError: 模板不存在或参数无效
        """
        # 查找模板
        template = self._workflow_repository.find_by_id(dto.template_id)

        if not template:
            raise ValueError(f"模板不存在: {dto.template_id}")

        # 使用模板引擎生成工作流
        workflow = self._template_engine.generate_workflow(template, dto.params)

        return workflow
