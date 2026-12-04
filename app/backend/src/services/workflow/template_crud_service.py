# backend/app/services/workflow/template_crud_service.py
# 工作流模板 CRUD 服务 — 替代 api/core/templates/ 中的裸 Model.query

from typing import Optional, List
from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.models.cloud_engine_config_model import CloudEngineConfig


class TemplateCRUDService:
    """WorkflowTemplate / ParamSchema CRUD"""

    # ── Template ────────────────────────────────────────

    @staticmethod
    def list_published(sort_order: bool = True) -> List[WorkflowTemplate]:
        q = WorkflowTemplate.query.filter_by(is_published=True)
        if sort_order:
            q = q.order_by(WorkflowTemplate.sort_order)
        return q.all()

    @staticmethod
    def list_by_category(category: str) -> List[WorkflowTemplate]:
        return (
            WorkflowTemplate.query
            .filter_by(category=category, is_published=True)
            .all()
        )

    @staticmethod
    def get_by_id(template_id) -> Optional[WorkflowTemplate]:
        return db.session.get(WorkflowTemplate, template_id)

    @staticmethod
    def get_by_category(category: str) -> Optional[WorkflowTemplate]:
        return WorkflowTemplate.query.filter_by(
            category=category, is_published=True
        ).first()

    @staticmethod
    def get_by_category_and_name(category: str, name_pattern: str) -> Optional[WorkflowTemplate]:
        return WorkflowTemplate.query.filter_by(
            category=category, is_published=True
        ).filter(WorkflowTemplate.name.like(name_pattern)).first()

    @staticmethod
    def get_all() -> List[WorkflowTemplate]:
        return WorkflowTemplate.query.all()

    @staticmethod
    def create(template: WorkflowTemplate) -> None:
        db.session.add(template)

    @staticmethod
    def delete(template: WorkflowTemplate) -> None:
        db.session.delete(template)

    # ── ParamSchema ──────────────────────────────────────

    @staticmethod
    def add_schema(schema: ParamSchema) -> None:
        db.session.add(schema)

    @staticmethod
    def delete_schema(schema: ParamSchema) -> None:
        db.session.delete(schema)

    @staticmethod
    def get_schemas_for_template(template_id) -> List[ParamSchema]:
        return ParamSchema.query.filter_by(workflow_template_id=template_id).all()

    @staticmethod
    def get_remaining_schema_for_template(template_id) -> Optional[ParamSchema]:
        return ParamSchema.query.filter_by(workflow_template_id=template_id).first()

    @staticmethod
    def set_default_schema(schema: ParamSchema, template_id) -> None:
        ParamSchema.query.filter_by(workflow_template_id=template_id).update({'is_default': False})
        schema.is_default = True

    @staticmethod
    def get_active_cloud_config() -> Optional[CloudEngineConfig]:
        return CloudEngineConfig.query.filter_by(is_active=True).first()

    # ── 模板更新 (从 api/core/templates/crud.py 提取) ──

    @staticmethod
    def patch_metadata(template_id: str, data: dict) -> WorkflowTemplate:
        """补丁式更新模板元数据字段。未找到抛 LookupError。"""
        from src.api.core.templates.template_common import VALID_ENGINE_SCOPES, VALID_MEDIA_TYPES, is_valid_task_type

        t = TemplateCRUDService.get_by_id(template_id)
        if not t:
            raise LookupError("Not found")

        if 'name' in data:
            t.name = data['name']
        if 'description' in data:
            t.description = data['description']
        if 'category' in data:
            t.category = data['category']
        if 'icon' in data:
            t.icon = data['icon']
        if 'min_vram_mb' in data:
            t.min_vram_mb = data['min_vram_mb']
        if 'engine_scope' in data and data['engine_scope'] in VALID_ENGINE_SCOPES:
            t.engine_scope = data['engine_scope']
        if 'media_type' in data and data['media_type'] in VALID_MEDIA_TYPES:
            t.media_type = data['media_type']
        if 'task_type' in data and is_valid_task_type(data['task_type']):
            t.task_type = data['task_type']
        if 'model_family' in data:
            t.model_family = data['model_family'] or None

        TemplateCRUDService.save()
        return t

    @staticmethod
    def update_template(template_id: str, data: dict) -> WorkflowTemplate:
        """完整模板更新 (cloud 分支 + 本地工作流分支)。"""
        import os
        import json as _json

        from src.api.core.templates.template_common import (
            get_template_dir, sanitize_filename,
            detect_and_convert, backup_physical_file,
        )

        t = TemplateCRUDService.get_by_id(template_id)
        if not t:
            raise LookupError("Not found")

        exposed_params = data.get('exposed_params')

        # Cloud 分支: 元数据更新 + 参数单同步
        if t.engine_scope == 'cloud':
            t.name = data.get('name', t.name)
            t.description = data.get('description', t.description)
            t.category = data.get('category', t.category)
            t.icon = data.get('icon', t.icon)
            if 'media_type' in data:
                t.media_type = data['media_type']
            if 'task_type' in data:
                t.task_type = data['task_type']

            if exposed_params is not None:
                default_schema = t.get_default_schema()
                if default_schema:
                    default_schema.fields = _json.dumps(exposed_params, ensure_ascii=False)
                else:
                    s = ParamSchema(
                        name=f"{t.name}_默认参数",
                        workflow_template_id=t.id,
                        is_default=True,
                        engine_type='cloud',
                        fields=_json.dumps(exposed_params, ensure_ascii=False),
                        category=t.category,
                        is_published=True,
                    )
                    TemplateCRUDService.add_schema(s)

            TemplateCRUDService.save()
            return t

        # 本地工作流分支: 完整覆盖更新
        workflow_input = data.get('workflow') or data.get('api_workflow')
        raw_frontend = data.get('raw_workflow') or data.get('frontend_workflow')

        if not workflow_input:
            raise ValueError("工作流图纸不能为空")

        api_workflow, frontend_workflow, err = detect_and_convert(workflow_input, raw_frontend)
        if err:
            raise ValueError(err[0].get_data(as_text=True) if hasattr(err, '__getitem__') else str(err))

        # 清理旧物理文件
        target_dir = get_template_dir()
        old_name = f"{sanitize_filename(t.name)}_{t.id[:8]}.json"
        old_path = os.path.join(target_dir, old_name)
        if os.path.exists(old_path):
            os.remove(old_path)

        from src.services.workflow.template_scanner import TemplateScanner
        topological = TemplateScanner.topological_sort(api_workflow)

        t.name = data.get('name', t.name)
        t.description = data.get('description', t.description)
        t.category = data.get('category', t.category)
        t.icon = data.get('icon', t.icon)
        if 'engine_scope' in data:
            t.engine_scope = data['engine_scope']
        if 'media_type' in data:
            t.media_type = data['media_type']
        if 'task_type' in data:
            t.task_type = data['task_type']
        if 'model_family' in data:
            t.model_family = data['model_family'] or None
        t.api_workflow = _json.dumps(api_workflow, ensure_ascii=False)
        t.frontend_workflow = _json.dumps(frontend_workflow, ensure_ascii=False) if frontend_workflow else None
        t.topological_order = _json.dumps(topological, ensure_ascii=False)
        t.requires_image = data.get('requires_image', t.requires_image)
        if 'is_draft' in data:
            t.is_draft = data.get('is_draft')

        if exposed_params is not None:
            default_schema = t.get_default_schema()
            if default_schema:
                default_schema.fields = _json.dumps(exposed_params, ensure_ascii=False)
            else:
                s = ParamSchema(
                    name=f"{t.name}_默认参数",
                    workflow_template_id=t.id,
                    is_default=True,
                    engine_type=t.target_engine,
                    fields=_json.dumps(exposed_params, ensure_ascii=False),
                    category=t.category,
                    is_published=True,
                )
                TemplateCRUDService.add_schema(s)

        TemplateCRUDService.save()
        backup_physical_file(t, api_workflow, frontend_workflow)
        return t

    @staticmethod
    def quick_try(template_id: str, params: dict) -> dict:
        """快速试用模板 — 创建临时任务。返回 {"task_id": str, "template_name": str}。"""
        t = TemplateCRUDService.get_by_id(template_id)
        if not t:
            raise LookupError("Template not found")

        from src.application.task.create_task_use_case import CreateTaskUseCase
        from src.application.dto.task_dto import CreateTaskDTO
        from src.infrastructure.persistence.repositories.task_repository_impl import TaskRepositoryImpl
        import json as _json

        task_dto = CreateTaskDTO(
            task_type=t.category or 'custom',
            engine_type=t.target_engine or 'comfyui',
            original_prompt=params.get('prompt', '快速试用'),
            prompt=params.get('prompt'),
            negative_prompt=params.get('negative_prompt'),
            workflow_data=_json.loads(t.api_workflow) if t.api_workflow else None,
            extra_params=params,
            gpu_id=params.get('gpu_id'),
            checkpoint_name=params.get('checkpoint'),
            loras_used=params.get('loras', []),
        )

        task_repo = TaskRepositoryImpl()
        use_case = CreateTaskUseCase(task_repo)
        task_result = use_case.execute(task_dto)

        return {"task_id": task_result.id, "template_name": t.name}

    @staticmethod
    def create_cloud_template(data: dict) -> WorkflowTemplate:
        """创建云端模板 + 默认参数单。"""
        import json as _json

        name = data.get('name', '').strip()
        if not name:
            raise ValueError("模板名称不能为空")

        exposed_params = data.get('exposed_params', [])
        if not exposed_params:
            raise ValueError("至少需要一个参数字段")

        task_type = data.get('task_type', 'txt2img')
        provider = (data.get('provider') or 'gpt_image').lower()
        requires_image = data.get('requires_image', False) or task_type in ('img2img', 'inpaint')

        template = WorkflowTemplate(
            name=name,
            description=data.get('description', ''),
            category=data.get('category', 'general'),
            icon=data.get('icon', '☁️'),
            engine_scope='cloud',
            media_type=data.get('media_type', 'image'),
            task_type=task_type,
            target_engine='cloud',
            model_family=provider,
            api_workflow='{}',
            frontend_workflow=None,
            topological_order='[]',
            requires_image=requires_image,
            min_vram_mb=0,
            estimated_time_sec=data.get('estimated_time_sec', 10),
            is_published=True,
            is_draft=False,
        )
        TemplateCRUDService.create(template)
        db.session.flush()

        schema = ParamSchema(
            name=f"{name}_默认参数",
            workflow_template_id=template.id,
            is_default=True,
            engine_type='cloud',
            provider=provider,
            fields=_json.dumps(exposed_params, ensure_ascii=False),
            category=data.get('category', 'general'),
            is_published=True,
        )
        TemplateCRUDService.add_schema(schema)
        TemplateCRUDService.save()

        return template

    @staticmethod
    def update_cloud_template(template_id: str, data: dict) -> WorkflowTemplate:
        """更新云端模板及其默认参数单。"""
        import json as _json

        template = TemplateCRUDService.get_by_id(template_id)
        if not template:
            raise LookupError("模板不存在")
        if template.engine_scope != 'cloud':
            raise ValueError("只能更新云端模板")

        name = data.get('name', '').strip()
        if name:
            template.name = name
        if 'description' in data:
            template.description = data['description']
        if 'category' in data:
            template.category = data['category']
        if 'media_type' in data:
            template.media_type = data['media_type']
        if 'task_type' in data:
            template.task_type = data['task_type']
            template.requires_image = data['task_type'] in ('img2img', 'inpaint')
        if 'provider' in data:
            template.model_family = (data['provider'] or 'gpt_image').lower()
        if 'tags' in data:
            template.tags = data['tags']

        exposed_params = data.get('exposed_params')
        if exposed_params is not None:
            all_schemas = TemplateCRUDService.get_schemas_for_template(template_id)
            default_schema = next((s for s in all_schemas if s.is_default), None)

            if default_schema:
                default_schema.fields = _json.dumps(exposed_params, ensure_ascii=False)
                default_schema.name = f"{template.name}_默认参数"
                if 'provider' in data:
                    default_schema.provider = (data['provider'] or 'gpt_image').lower()
            else:
                schema = ParamSchema(
                    name=f"{template.name}_默认参数",
                    workflow_template_id=template_id,
                    is_default=True,
                    engine_type='cloud',
                    provider=template.model_family or 'gpt_image',
                    fields=_json.dumps(exposed_params, ensure_ascii=False),
                    category=template.category,
                    is_published=True,
                )
                TemplateCRUDService.add_schema(schema)

        TemplateCRUDService.save()
        return template

    # ── Transaction ──────────────────────────────────────

    @staticmethod
    def get_all_query():
        """返回基础 WorkflowTemplate 查询对象，供调用方动态链式过滤"""
        return WorkflowTemplate.query

    @staticmethod
    def query_published_by_category(category: str):
        """返回基础查询对象，供调用方动态链式过滤"""
        return WorkflowTemplate.query.filter_by(category=category, is_published=True)

    @staticmethod
    def query_distinct_model_families():
        return db.session.query(WorkflowTemplate.model_family).filter(
            WorkflowTemplate.is_published == True,
            WorkflowTemplate.model_family.isnot(None),
            WorkflowTemplate.model_family != '',
        ).distinct()

    @staticmethod
    def save() -> None:
        db.session.commit()

    @staticmethod
    def flush() -> None:
        """把未决的 ORM 变更推到 DB（生成自增/主键），不结束事务。"""
        db.session.flush()

    @staticmethod
    def rollback() -> None:
        db.session.rollback()
