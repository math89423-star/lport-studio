from src.services.workflow.template_crud_service import TemplateCRUDService
# backend/app/api/core/templates_common.py
# 模板模块公共函数、常量、设置路由

import os
import re
import json
import logging

from flask import Blueprint, jsonify, request

from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema
from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter
from src.services.gpu_service import GPUService

logger = logging.getLogger(__name__)

VALID_ENGINE_SCOPES = {'local', 'cloud'}
VALID_MEDIA_TYPES = {'image', 'video'}
VALID_TASK_TYPES_IMAGE = {'txt2img', 'img2img', 'inpaint', 'upscale', 'preprocess', 'custom'}
VALID_TASK_TYPES_VIDEO = {'txt2video', 'img2video', 'video2video', 'frame_interp', 'custom_video'}
VALID_TASK_TYPES_BUILTIN = VALID_TASK_TYPES_IMAGE | VALID_TASK_TYPES_VIDEO

def is_valid_task_type(value: str) -> bool:
    """接受任意非空字符串 — 前端动态管理任务类型，后端不做白名单限制"""
    return isinstance(value, str) and len(value.strip()) > 0

CONFIG_FILE = os.path.join(os.getcwd(), 'lport_config.json')


def get_template_dir():
    default_dir = os.path.join(os.getcwd(), 'workflows_template')
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                if cfg.get('template_dir'):
                    return cfg['template_dir']
        except Exception as e:
            logger.warning(f"读取配置文件失败，使用默认路径: {e}")
    return default_dir


def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name)


def detect_and_convert(workflow_input, raw_frontend_workflow=None, gpu=None, object_info=None):
    workflow_format = WorkflowConverter.detect_format(workflow_input)

    if workflow_format == "frontend":
        frontend_wf = raw_frontend_workflow or workflow_input
        if not gpu:
            gpu = GPUService.get_active_gpu()
        if not gpu:
            return None, None, (jsonify({"error": "无可用的 ComfyUI 节点进行格式转换"}), 400)
        try:
            convert_result = WorkflowConverter.convert_via_comfyui(workflow_input, gpu.url, object_info)
            if convert_result.get('success'):
                return convert_result['api_workflow'], frontend_wf, None
            return None, None, (jsonify({"error": f"工作流转换失败: {convert_result.get('error')}"}), 400)
        except Exception as e:
            logger.error(f"工作流转换异常: {e}", exc_info=True)
            return None, None, (jsonify({"error": f"工作流转换失败: {str(e)}"}), 400)

    elif workflow_format == "api":
        return workflow_input, raw_frontend_workflow, None

    return None, None, (jsonify({"error": "无法识别的工作流格式"}), 400)


def create_template_with_schema(data, api_workflow, frontend_workflow, is_draft=False):
    topological_order = TemplateScanner.topological_sort(api_workflow)
    exposed_params_array = data.get('exposed_params', [])

    template = WorkflowTemplate(
        name=data.get('name', '未命名草稿' if is_draft else '未命名模板'),
        description=data.get('description', ''),
        category=data.get('category', 'draft' if is_draft else 'general'),
        icon=data.get('icon', '📝' if is_draft else '🎨'),
        engine_scope=data.get('engine_scope', 'local'),
        media_type=data.get('media_type', 'image'),
        task_type=data.get('task_type', 'txt2img'),
        api_workflow=json.dumps(api_workflow, ensure_ascii=False),
        frontend_workflow=json.dumps(frontend_workflow, ensure_ascii=False) if frontend_workflow else None,
        topological_order=json.dumps(topological_order, ensure_ascii=False),
        requires_image=data.get('requires_image', False),
        min_vram_mb=data.get('min_vram_mb', 4000),
        estimated_time_sec=data.get('estimated_time_sec', 30),
        is_published=not is_draft,
        is_draft=is_draft,
        model_family=data.get('model_family')
    )
    TemplateCRUDService.create(template)
    TemplateCRUDService.flush()

    if exposed_params_array:
        schema = ParamSchema(
            name=f"{template.name}_默认参数",
            workflow_template_id=template.id,
            is_default=True,
            engine_type=data.get('target_engine', 'comfyui'),
            fields=json.dumps(exposed_params_array, ensure_ascii=False),
            category=data.get('category', 'general'),
            is_published=not is_draft,
        )
        TemplateCRUDService.add_schema(schema)

    TemplateCRUDService.save()
    return template


def backup_physical_file(template, api_workflow, frontend_workflow):
    try:
        target_dir = get_template_dir()
        os.makedirs(target_dir, exist_ok=True)
        file_name = f"{sanitize_filename(template.name)}_{template.id[:8]}.json"
        file_path = os.path.join(target_dir, file_name)
        backup_data = frontend_workflow if frontend_workflow else api_workflow
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(backup_data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"模板物理文件备份失败: {e}")


# ---- 设置路由 ----
settings_bp = Blueprint('templates_settings', __name__)


@settings_bp.route('/settings', methods=['GET'])
def get_settings():
    return jsonify({"message": "success", "template_dir": get_template_dir()})


@settings_bp.route('/settings', methods=['POST'])
def update_settings():
    path = request.json.get('template_dir', '').strip()
    if path:
        cfg = {}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            except Exception as e:
                logger.warning(f"读取现有配置文件失败: {e}")
        cfg['template_dir'] = path
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return jsonify({"message": "success", "template_dir": path})
    return jsonify({"error": "路径不能为空"}), 400
