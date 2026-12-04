# src/infrastructure/persistence/repositories/workflow_repository_impl.py
"""工作流仓储实现"""

import json
from typing import Optional, List, Dict, Any
from datetime import datetime

from src.core.extensions import db
from src.domain.workflow.entities.workflow_template import WorkflowTemplate, ParamSchema
from src.domain.workflow.repositories.workflow_repository import (
    WorkflowTemplateRepository,
    ParamSchemaRepository
)
from src.domain.workflow.value_objects.workflow_mode import EngineScope, MediaType, TaskType
from src.domain.workflow.value_objects.exposed_param import ExposedParam, InjectTarget
# 使用旧模型（临时方案，直到 DDD 重构完成）
from src.models.workflow_template import WorkflowTemplate as WorkflowTemplateORM
from src.models.param_schema import ParamSchema as ParamSchemaORM


class SQLAlchemyWorkflowTemplateRepository(WorkflowTemplateRepository):
    """工作流模板仓储实现（SQLAlchemy）"""

    def find_by_id(self, template_id: str) -> Optional[WorkflowTemplate]:
        """根据 ID 查找模板"""
        orm = db.session.get(WorkflowTemplateORM, template_id)
        if not orm:
            return None
        return self._to_entity(orm)

    def find_all_published(self) -> List[WorkflowTemplate]:
        """查找所有已发布的模板"""
        orms = WorkflowTemplateORM.query.filter_by(is_published=True).all()
        return [self._to_entity(orm) for orm in orms]

    def find_by_category(self, engine_scope: str, media_type: str, task_type: str) -> List[WorkflowTemplate]:
        """根据三级分组查找模板"""
        orms = WorkflowTemplateORM.query.filter_by(
            engine_scope=engine_scope,
            media_type=media_type,
            task_type=task_type
        ).all()
        return [self._to_entity(orm) for orm in orms]

    def save(self, template: WorkflowTemplate) -> WorkflowTemplate:
        """保存模板"""
        orm = db.session.get(WorkflowTemplateORM, template.id)

        if orm:
            # 更新现有模板
            self._update_orm(orm, template)
        else:
            # 创建新模板
            orm = self._to_orm(template)
            db.session.add(orm)

        db.session.commit()
        return self._to_entity(orm)

    def delete(self, template_id: str) -> bool:
        """删除模板"""
        orm = db.session.get(WorkflowTemplateORM, template_id)
        if not orm:
            return False

        db.session.delete(orm)
        db.session.commit()
        return True

    def _to_entity(self, orm: WorkflowTemplateORM) -> WorkflowTemplate:
        """ORM → 领域实体"""
        # 解析 JSON 字段
        api_workflow = self._parse_json(orm.api_workflow)
        frontend_workflow = self._parse_json(orm.frontend_workflow)
        topological_order = self._parse_json(orm.topological_order)

        # 转换参数面单
        param_schemas = [
            self._param_schema_to_entity(schema_orm)
            for schema_orm in orm.param_schemas
        ]

        return WorkflowTemplate(
            id=orm.id,
            name=orm.name,
            description=orm.description,
            icon=orm.icon or '⚙️',
            engine_scope=EngineScope(orm.engine_scope),
            media_type=MediaType(orm.media_type),
            task_type=TaskType(orm.task_type),
            schema_version=orm.schema_version,
            target_engine=orm.target_engine,
            api_workflow=api_workflow,
            frontend_workflow=frontend_workflow,
            topological_order=topological_order,
            requires_image=orm.requires_image,
            min_vram_mb=orm.min_vram_mb,
            estimated_time_sec=orm.estimated_time_sec,
            is_published=orm.is_published,
            is_draft=orm.is_draft,
            sort_order=orm.sort_order,
            is_builtin=orm.is_builtin,
            model_family=orm.model_family,
            thumbnail=orm.thumbnail,
            total_uses=orm.total_uses,
            success_count=orm.success_count,
            avg_rating=orm.avg_rating,
            created_at=orm.created_at,
            updated_at=orm.updated_at,
            param_schemas=param_schemas
        )

    def _to_orm(self, entity: WorkflowTemplate) -> WorkflowTemplateORM:
        """领域实体 → ORM"""
        return WorkflowTemplateORM(
            id=entity.id,
            name=entity.name,
            description=entity.description,
            icon=entity.icon,
            engine_scope=entity.engine_scope.value,
            media_type=entity.media_type.value,
            task_type=entity.task_type.value,
            schema_version=entity.schema_version,
            target_engine=entity.target_engine,
            api_workflow=json.dumps(entity.api_workflow, ensure_ascii=False),
            frontend_workflow=json.dumps(entity.frontend_workflow, ensure_ascii=False) if entity.frontend_workflow else None,
            topological_order=json.dumps(entity.topological_order, ensure_ascii=False) if entity.topological_order else None,
            requires_image=entity.requires_image,
            min_vram_mb=entity.min_vram_mb,
            estimated_time_sec=entity.estimated_time_sec,
            is_published=entity.is_published,
            is_draft=entity.is_draft,
            sort_order=entity.sort_order,
            is_builtin=entity.is_builtin,
            model_family=entity.model_family,
            thumbnail=entity.thumbnail,
            total_uses=entity.total_uses,
            success_count=entity.success_count,
            avg_rating=entity.avg_rating,
            created_at=entity.created_at,
            updated_at=entity.updated_at
        )

    def _update_orm(self, orm: WorkflowTemplateORM, entity: WorkflowTemplate):
        """更新 ORM 对象"""
        orm.name = entity.name
        orm.description = entity.description
        orm.icon = entity.icon
        orm.engine_scope = entity.engine_scope.value
        orm.media_type = entity.media_type.value
        orm.task_type = entity.task_type.value
        orm.schema_version = entity.schema_version
        orm.target_engine = entity.target_engine
        orm.api_workflow = json.dumps(entity.api_workflow, ensure_ascii=False)
        orm.frontend_workflow = json.dumps(entity.frontend_workflow, ensure_ascii=False) if entity.frontend_workflow else None
        orm.topological_order = json.dumps(entity.topological_order, ensure_ascii=False) if entity.topological_order else None
        orm.requires_image = entity.requires_image
        orm.min_vram_mb = entity.min_vram_mb
        orm.estimated_time_sec = entity.estimated_time_sec
        orm.is_published = entity.is_published
        orm.is_draft = entity.is_draft
        orm.sort_order = entity.sort_order
        orm.is_builtin = entity.is_builtin
        orm.model_family = entity.model_family
        orm.thumbnail = entity.thumbnail
        orm.total_uses = entity.total_uses
        orm.success_count = entity.success_count
        orm.avg_rating = entity.avg_rating
        orm.updated_at = entity.updated_at

    def _param_schema_to_entity(self, orm: ParamSchemaORM) -> ParamSchema:
        """ParamSchemaORM → ParamSchema 实体"""
        fields_data = self._parse_json(orm.fields)
        fields = [ExposedParam.from_dict(f) for f in fields_data] if fields_data else []

        return ParamSchema(
            id=orm.id,
            workflow_template_id=orm.workflow_template_id,
            is_default=orm.is_default,
            name=orm.name,
            description=orm.description,
            version=orm.version,
            engine_type=orm.engine_type,
            fields=fields,
            is_builtin=orm.is_builtin,
            is_published=orm.is_published,
            category=orm.category,
            usage_count=orm.usage_count,
            created_at=orm.created_at,
            updated_at=orm.updated_at
        )

    def _parse_json(self, field: Optional[str]) -> Optional[Any]:
        """解析 JSON 字段"""
        if not field:
            return None
        if isinstance(field, str):
            try:
                return json.loads(field)
            except json.JSONDecodeError:
                return None
        return field


class SQLAlchemyParamSchemaRepository(ParamSchemaRepository):
    """参数面单仓储实现（SQLAlchemy）"""

    def find_by_id(self, schema_id: str) -> Optional[ParamSchema]:
        """根据 ID 查找参数面单"""
        orm = db.session.get(ParamSchemaORM, schema_id)
        if not orm:
            return None
        return self._to_entity(orm)

    def find_by_template_id(self, template_id: str) -> List[ParamSchema]:
        """根据模板 ID 查找所有参数面单"""
        orms = ParamSchemaORM.query.filter_by(workflow_template_id=template_id).all()
        return [self._to_entity(orm) for orm in orms]

    def find_default_by_template_id(self, template_id: str) -> Optional[ParamSchema]:
        """根据模板 ID 查找默认参数面单"""
        orm = ParamSchemaORM.query.filter_by(
            workflow_template_id=template_id,
            is_default=True
        ).first()
        if not orm:
            # 如果没有默认的，返回第一个
            orm = ParamSchemaORM.query.filter_by(workflow_template_id=template_id).first()
        if not orm:
            return None
        return self._to_entity(orm)

    def save(self, schema: ParamSchema) -> ParamSchema:
        """保存参数面单"""
        orm = db.session.get(ParamSchemaORM, schema.id)

        if orm:
            # 更新现有面单
            self._update_orm(orm, schema)
        else:
            # 创建新面单
            orm = self._to_orm(schema)
            db.session.add(orm)

        db.session.commit()
        return self._to_entity(orm)

    def delete(self, schema_id: str) -> bool:
        """删除参数面单"""
        orm = db.session.get(ParamSchemaORM, schema_id)
        if not orm:
            return False

        db.session.delete(orm)
        db.session.commit()
        return True

    def _to_entity(self, orm: ParamSchemaORM) -> ParamSchema:
        """ORM → 领域实体"""
        fields_data = self._parse_json(orm.fields)
        fields = [ExposedParam.from_dict(f) for f in fields_data] if fields_data else []

        return ParamSchema(
            id=orm.id,
            workflow_template_id=orm.workflow_template_id,
            is_default=orm.is_default,
            name=orm.name,
            description=orm.description,
            version=orm.version,
            engine_type=orm.engine_type,
            fields=fields,
            is_builtin=orm.is_builtin,
            is_published=orm.is_published,
            category=orm.category,
            usage_count=orm.usage_count,
            created_at=orm.created_at,
            updated_at=orm.updated_at
        )

    def _to_orm(self, entity: ParamSchema) -> ParamSchemaORM:
        """领域实体 → ORM"""
        fields_data = [f.to_dict() for f in entity.fields]

        return ParamSchemaORM(
            id=entity.id,
            workflow_template_id=entity.workflow_template_id,
            is_default=entity.is_default,
            name=entity.name,
            description=entity.description,
            version=entity.version,
            engine_type=entity.engine_type,
            fields=json.dumps(fields_data, ensure_ascii=False),
            is_builtin=entity.is_builtin,
            is_published=entity.is_published,
            category=entity.category,
            usage_count=entity.usage_count,
            created_at=entity.created_at,
            updated_at=entity.updated_at
        )

    def _update_orm(self, orm: ParamSchemaORM, entity: ParamSchema):
        """更新 ORM 对象"""
        fields_data = [f.to_dict() for f in entity.fields]

        orm.workflow_template_id = entity.workflow_template_id
        orm.is_default = entity.is_default
        orm.name = entity.name
        orm.description = entity.description
        orm.version = entity.version
        orm.engine_type = entity.engine_type
        orm.fields = json.dumps(fields_data, ensure_ascii=False)
        orm.is_builtin = entity.is_builtin
        orm.is_published = entity.is_published
        orm.category = entity.category
        orm.usage_count = entity.usage_count
        orm.updated_at = entity.updated_at

    def _parse_json(self, field: Optional[str]) -> Optional[Any]:
        """解析 JSON 字段"""
        if not field:
            return None
        if isinstance(field, str):
            try:
                return json.loads(field)
            except json.JSONDecodeError:
                return None
        return field
