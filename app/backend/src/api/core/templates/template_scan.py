from src.services.workflow.template_crud_service import TemplateCRUDService
# backend/app/api/core/templates_scan.py
# 扫描 + 草稿 + 发布

import json
import logging

from flask import Blueprint, jsonify, request

from src.models.param_schema import ParamSchema
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter
from src.services.cluster.env_alignment import EnvAlignmentService

from .template_common import detect_and_convert, create_template_with_schema

logger = logging.getLogger(__name__)
scan_bp = Blueprint('templates_scan', __name__)


@scan_bp.route('/scan', methods=['POST', 'OPTIONS'])
def scan_workflow():
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    data = request.json
    raw_workflow = data.get('workflow')
    gpu_id = data.get('gpu_id')

    if not raw_workflow or not isinstance(raw_workflow, dict):
        return jsonify({"error": "请提供有效的 ComfyUI workflow JSON"}), 400

    if not gpu_id or str(gpu_id).lower() in ['null', 'undefined', '', 'auto']:
        return jsonify({"error": "请先选择 ComfyUI 实例"}), 400

    fmt = WorkflowConverter.detect_format(raw_workflow)

    from src.services.gpu_service import GPUService
    import urllib.request

    gpu = GPUService.get_gpu_by_id(int(gpu_id))
    if not gpu:
        return jsonify({"error": "指定的 ComfyUI 实例不存在"}), 400

    cached_assets = gpu.get_cached_assets() if gpu else {}
    if not isinstance(cached_assets, dict):
        logger.warning(f"GPU {gpu_id} 的 cached_assets 不是字典类型: {type(cached_assets)}, 使用空字典")
        cached_assets = {}

    target_object_info = None
    try:
        req = urllib.request.Request(f"{gpu.url}/object_info")
        with urllib.request.urlopen(req, timeout=5) as resp:
            target_object_info = json.loads(resp.read())
    except Exception as e:
        logger.warning(f"获取 GPU {gpu_id} 的 object_info 失败: {e}")

    if fmt == "api":
        scan_result = TemplateScanner.scan(raw_workflow, cached_assets, target_object_info)
        topological_order = TemplateScanner.topological_sort(raw_workflow)
        return jsonify({"message": "success", "data": {
            **scan_result,
            "format_detected": "api",
            "api_workflow": raw_workflow,
            "frontend_workflow": None,
            "original_format": "api",
            "topological_order": topological_order
        }})

    elif fmt == "frontend":
        if not gpu:
            return jsonify({"error": "需要至少一个在线的 ComfyUI 实例来转换工作流格式"}), 400

        missing_nodes_fallback = []
        if target_object_info:
            missing_nodes_fallback = WorkflowConverter.extract_missing_node_types(raw_workflow, target_object_info)

        conversion = WorkflowConverter.convert_via_comfyui(raw_workflow, gpu.url, target_object_info)

        if not conversion["success"]:
            fallback_missing_nodes = []
            if missing_nodes_fallback:
                for m_class in missing_nodes_fallback:
                    hint = EnvAlignmentService.resolve_missing_node_hint(m_class)
                    fallback_missing_nodes.append({"class_type": m_class, "hint": hint})

            return jsonify({
                "message": "warning", "error": conversion["error"],
                "data": {
                    "format_detected": "frontend",
                    "original_format": "frontend",
                    "missing_nodes": fallback_missing_nodes,
                    "conversion_failed": True,
                    "suggestion": "请使用上方的【一键对齐】补全缺失节点"
                }
            }), 400

        api_workflow = conversion["api_workflow"]
        scan_result = TemplateScanner.scan(api_workflow, cached_assets, target_object_info)
        topological_order = TemplateScanner.topological_sort(api_workflow)

        return jsonify({"message": "success", "data": {
            **scan_result,
            "format_detected": "frontend",
            "original_format": "frontend",
            "api_workflow": api_workflow,
            "frontend_workflow": raw_workflow,
            "topological_order": topological_order
        }})

    else:
        return jsonify({"error": "无法识别的 JSON 格式。"}), 400


@scan_bp.route('/draft', methods=['POST', 'OPTIONS'])
def save_draft():
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        data = request.json
        workflow_input = data.get('workflow') or data.get('api_workflow')
        raw_frontend_workflow = data.get('raw_workflow') or data.get('frontend_workflow')

        if not workflow_input:
            return jsonify({"error": "工作流图纸不能为空"}), 400

        api_workflow, frontend_workflow, err = detect_and_convert(workflow_input, raw_frontend_workflow)
        if err:
            return err

        template = create_template_with_schema(data, api_workflow, frontend_workflow, is_draft=True)

        return jsonify({"message": "success", "data": template.to_admin_dict()}), 201

    except Exception as e:
        TemplateCRUDService.rollback()
        logger.error(f"草稿保存失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@scan_bp.route('/<template_id>/publish', methods=['POST'])
def toggle_publish(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404
    t.is_published = not t.is_published
    TemplateCRUDService.save()
    return jsonify({"message": "success", "is_published": t.is_published})


@scan_bp.route('/<template_id>/rescan-params', methods=['POST'])
def rescan_params(template_id):
    """重扫模版的 ParamSchema，从 api_workflow 重新生成参数定义（含 label/semantic_role）"""
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    try:
        api_workflow = json.loads(t.api_workflow) if isinstance(t.api_workflow, str) else t.api_workflow
    except (json.JSONDecodeError, TypeError):
        return jsonify({"error": "Invalid api_workflow JSON"}), 400

    scan_result = TemplateScanner.scan(api_workflow, {}, None)
    new_params = scan_result.get('suggested_params', [])

    schema = t.get_default_schema()
    if schema:
        schema.fields = json.dumps(new_params, ensure_ascii=False)
    else:
        schema = ParamSchema(
            name=f'{t.name}_默认参数',
            workflow_template_id=t.id,
            is_default=True,
            engine_type=t.target_engine,
            fields=json.dumps(new_params, ensure_ascii=False),
            category=t.category,
            is_published=True,
        )
        TemplateCRUDService.add_schema(schema)

    TemplateCRUDService.save()
    logger.info(f"Rescanned params for template {t.id[:16]}... → {len(new_params)} fields")

    return jsonify({
        "message": "success",
        "data": {
            "template_id": t.id,
            "schema_id": schema.id,
            "params": new_params,
        }
    })
