# src/domain/workflow/repositories/workflow_repository.py
"""工作流仓储接口"""

from abc import ABC, abstractmethod
from typing import Optional, List

from src.domain.workflow.entities.workflow_template import WorkflowTemplate, ParamSchema


class WorkflowTemplateRepository(ABC):
    """工作流模板仓储接口"""

    @abstractmethod
    def find_by_id(self, template_id: str) -> Optional[WorkflowTemplate]:
        """根据 ID 查找模板"""
        pass

    @abstractmethod
    def find_all_published(self) -> List[WorkflowTemplate]:
        """查找所有已发布的模板"""
        pass

    @abstractmethod
    def find_by_category(self, engine_scope: str, media_type: str, task_type: str) -> List[WorkflowTemplate]:
        """根据三级分组查找模板"""
        pass

    @abstractmethod
    def save(self, template: WorkflowTemplate) -> WorkflowTemplate:
        """保存模板"""
        pass

    @abstractmethod
    def delete(self, template_id: str) -> bool:
        """删除模板"""
        pass


class ParamSchemaRepository(ABC):
    """参数面单仓储接口"""

    @abstractmethod
    def find_by_id(self, schema_id: str) -> Optional[ParamSchema]:
        """根据 ID 查找参数面单"""
        pass

    @abstractmethod
    def find_by_template_id(self, template_id: str) -> List[ParamSchema]:
        """根据模板 ID 查找所有参数面单"""
        pass

    @abstractmethod
    def find_default_by_template_id(self, template_id: str) -> Optional[ParamSchema]:
        """根据模板 ID 查找默认参数面单"""
        pass

    @abstractmethod
    def save(self, schema: ParamSchema) -> ParamSchema:
        """保存参数面单"""
        pass

    @abstractmethod
    def delete(self, schema_id: str) -> bool:
        """删除参数面单"""
        pass
