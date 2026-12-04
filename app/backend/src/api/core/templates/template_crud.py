# backend/app/api/core/templates/crud.py
# 模板 CRUD 薄路由 — 业务逻辑在 services/workflow/template_crud_service.py

import json
import logging
import os

from flask import Blueprint, jsonify, request

from src.models.workflow_template import WorkflowTemplate
from src.services.workflow.template_crud_service import TemplateCRUDService
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter

from .template_common import (
    get_template_dir, sanitize_filename,
    detect_and_convert, create_template_with_schema, backup_physical_file,
)

logger = logging.getLogger(__name__)
crud_bp = Blueprint('templates_crud', __name__)


def _ok(data, status=200):
    return jsonify({"message": "success", "data": data}), status


def _err(msg, status=400):
    return jsonify({"error": msg}), status


@crud_bp.route('/catalog', methods=['GET'])
def get_catalog():
    return _ok([t.to_catalog_dict() for t in TemplateCRUDService.list_published()])


@crud_bp.route('/', methods=['POST'])
def save_template():
    try:
        data = request.json
        workflow_input = data.get('workflow') or data.get('api_workflow')
        raw_frontend = data.get('raw_workflow') or data.get('frontend_workflow')
        if not workflow_input:
            return _err("工作流图纸不能为空")

        api_wf, fe_wf, err = detect_and_convert(workflow_input, raw_frontend)
        if err:
            return err

        template = create_template_with_schema(data, api_wf, fe_wf, is_draft=False)
        backup_physical_file(template, api_wf, fe_wf)
        return _ok(template.to_admin_dict(), 201)
    except Exception as e:
        TemplateCRUDService.rollback()
        return jsonify({"message": "error", "error": str(e)}), 500


@crud_bp.route('/', methods=['GET'])
def get_templates():
    view = request.args.get('view', 'admin')
    is_draft_param = request.args.get('is_draft', None)

    if view == 'marketplace':
        templates = TemplateCRUDService.list_published()
        group_stats: dict = {}
        for t in templates:
            es = t.engine_scope or 'local'
            mt = t.media_type or 'image'
            tt = t.task_type or 'custom'
            group_stats.setdefault(es, {}).setdefault(mt, {}).setdefault(tt, 0)
            group_stats[es][mt][tt] += 1
        return jsonify({
            "message": "success",
            "templates": [t.to_marketplace_dict() for t in templates],
            "groupStats": group_stats,
        })

    query = TemplateCRUDService.get_all_query()
    if is_draft_param is not None:
        query = query.filter_by(is_draft=is_draft_param.lower() == 'true')
    templates = query.order_by(WorkflowTemplate.created_at.desc()).all()
    return _ok([t.to_admin_dict() for t in templates])


@crud_bp.route('/default/<category>', methods=['GET'])
def get_default_template(category):
    model_family = request.args.get('model_family')
    query = TemplateCRUDService.query_published_by_category(category)
    if model_family:
        query = query.filter_by(model_family=model_family)
    t = query.order_by(WorkflowTemplate.is_builtin.desc(), WorkflowTemplate.sort_order).first()
    if not t:
        return _err("No template found", 404)
    return _ok(t.to_admin_dict())


@crud_bp.route('/families/<category>', methods=['GET'])
def get_model_families(category):
    families = TemplateCRUDService.query_distinct_model_families().filter(
        WorkflowTemplate.category == category
    ).all()
    return _ok([f[0] for f in families])


@crud_bp.route('/<template_id>', methods=['GET'])
def get_single_template(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return _err("Not found", 404)
    return _ok(t.to_admin_dict())


@crud_bp.route('/<template_id>', methods=['DELETE'])
def delete_template(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return _err("Not found", 404)
    try:
        target_dir = get_template_dir()
        file_name = f"{sanitize_filename(t.name)}_{t.id[:8]}.json"
        file_path = os.path.join(target_dir, file_name)
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        logger.warning(f"物理文件删除失败: {e}")
    TemplateCRUDService.delete(t)
    TemplateCRUDService.save()
    return jsonify({"message": "success"})


@crud_bp.route('/<template_id>/metadata', methods=['PATCH'])
def patch_template_metadata(template_id):
    try:
        t = TemplateCRUDService.patch_metadata(template_id, request.json)
        return _ok(t.to_marketplace_dict())
    except LookupError:
        return _err("Not found", 404)


@crud_bp.route('/<template_id>', methods=['PUT'])
def update_template(template_id):
    try:
        t = TemplateCRUDService.update_template(template_id, request.json)
        return _ok(t.to_admin_dict())
    except LookupError:
        return _err("Not found", 404)
    except ValueError as e:
        return _err(str(e))
    except Exception as e:
        TemplateCRUDService.rollback()
        logger.error(f"覆盖更新失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@crud_bp.route('/quick-try/', methods=['POST', 'OPTIONS'])
def quick_try_template():
    if request.method == 'OPTIONS':
        return jsonify({})
    try:
        data = request.json
        template_id = data.get('templateId') or data.get('template_id')
        if not template_id:
            return _err("template_id is required")
        result = TemplateCRUDService.quick_try(template_id, data.get('params', {}))
        return _ok(result)
    except LookupError as e:
        return _err(str(e), 404)
    except Exception as e:
        logger.error(f"快速试用失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500
