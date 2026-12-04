# backend/app/api/core/templates/cloud.py
# 云端模板薄路由 — 业务逻辑在 services/workflow/template_crud_service.py

import json
import logging

from flask import Blueprint, jsonify, request

from src.services.workflow.template_crud_service import TemplateCRUDService

logger = logging.getLogger(__name__)
cloud_bp = Blueprint('templates_cloud', __name__)


def _ok(data, status=200):
    return jsonify({"message": "success", "data": data}), status


def _err(msg, status=400):
    return jsonify({"error": msg}), status


# ── 云端参数面单定义 (纯数据, 保留在 API 层作为配置) ──

def _build_flux_kontext_params():
    return [
        {"key": "input_image", "label": "输入图片", "type": "image_upload", "default": "",
         "hidden": False, "inject": [], "required": True, "value_type": "image", "builtin": True,
         "description": "用作参考的图片，支持 jpeg/png/gif/webp"},
        {"key": "prompt", "label": "编辑指令", "type": "textarea", "default": "",
         "hidden": False, "inject": [], "required": True, "value_type": "str", "builtin": True,
         "description": "描述你想要的编辑效果"},
        {"key": "aspect_ratio", "label": "长宽比", "type": "select", "default": "match_input_image",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["match_input_image", "1:1", "16:9", "9:16", "4:3", "3:4"]},
        {"key": "guidance", "label": "提示词引导强度", "type": "slider", "default": 2.5,
         "hidden": False, "inject": [], "value_type": "float", "builtin": True,
         "min": 0, "max": 10, "step": 0.1},
        {"key": "num_inference_steps", "label": "推理步数", "type": "slider", "default": 28,
         "hidden": False, "inject": [], "value_type": "int", "builtin": True,
         "min": 4, "max": 50, "step": 1},
        {"key": "go_fast", "label": "快速模式", "type": "boolean", "default": True,
         "hidden": True, "inject": [], "value_type": "bool", "builtin": True},
        {"key": "output_format", "label": "输出格式", "type": "select", "default": "webp",
         "hidden": True, "inject": [], "value_type": "str", "builtin": True,
         "options": ["webp", "jpg", "png"]},
        {"key": "output_quality", "label": "输出质量", "type": "slider", "default": 80,
         "hidden": True, "inject": [], "value_type": "int", "builtin": True,
         "min": 0, "max": 100, "step": 1},
    ]


def _build_txt2img_params(default_bg, default_mod):
    return [
        {"key": "prompt", "label": "图像描述", "type": "textarea", "default": "",
         "hidden": False, "inject": [], "required": True, "value_type": "str",
         "description": "描述你想要生成的图像内容", "builtin": True},
        {"key": "size", "label": "图片尺寸", "type": "select", "default": "1024x1024",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["1024x1024", "1536x1024", "1024x1536", "2048x2048", "2048x1152", "3840x2160", "2160x3840", "auto"]},
        {"key": "quality", "label": "画质", "type": "select", "default": "medium",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["low", "medium", "high", "auto"]},
        {"key": "format", "label": "图片格式", "type": "select", "default": "png",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["png", "jpeg", "webp"]},
        {"key": "n", "label": "生成数量", "type": "number", "default": 1,
         "hidden": False, "inject": [], "min": 1, "max": 10, "step": 1, "value_type": "int", "builtin": True},
        {"key": "background", "label": "背景", "type": "select", "default": default_bg,
         "hidden": True, "inject": [], "value_type": "str", "builtin": True,
         "options": ["transparent", "opaque", "auto"], "description": "仅 format=png 时生效"},
        {"key": "moderation", "label": "内容审核", "type": "select", "default": default_mod,
         "hidden": True, "inject": [], "value_type": "str", "builtin": True,
         "options": ["low", "auto"]},
    ]


def _build_img2img_params(default_bg, default_mod):
    return [
        {"key": "reference_images", "label": "参考图片", "type": "image_array", "default": [],
         "hidden": False, "inject": [], "required": True, "value_type": "image_array",
         "description": "上传 1~16 张参考图片（单张 ≤50MB）", "builtin": True, "min": 1, "max": 16},
        {"key": "prompt", "label": "图像描述", "type": "textarea", "default": "",
         "hidden": False, "inject": [], "required": True, "value_type": "str",
         "description": "描述你想要的编辑效果", "builtin": True},
        {"key": "mask_image", "label": "蒙版 (可选)", "type": "image_upload", "default": "",
         "hidden": False, "inject": [], "required": False, "value_type": "image",
         "description": "PNG 透明区域 (alpha=0) 表示要重绘的位置，仅作用于第一张图", "builtin": True},
        {"key": "model", "label": "模型", "type": "select", "default": "gpt-image-2",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["gpt-image-2", "gpt-image-2-all", "gpt-image-1", "gpt-image-1-all", "flux-kontext-pro", "flux-kontext-max"]},
        {"key": "size", "label": "图片尺寸", "type": "select", "default": "1024x1024",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["1024x1024", "1536x1024", "1024x1536", "2048x2048", "2048x1152", "3840x2160", "2160x3840", "auto"]},
        {"key": "quality", "label": "画质", "type": "select", "default": "medium",
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["low", "medium", "high", "auto"]},
        {"key": "n", "label": "生成数量", "type": "number", "default": 1,
         "hidden": False, "inject": [], "min": 1, "max": 10, "step": 1, "value_type": "int", "builtin": True},
        {"key": "background", "label": "背景", "type": "select", "default": default_bg,
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["transparent", "opaque", "auto"], "description": "transparent=透明背景, opaque=不透明, auto=自动"},
        {"key": "moderation", "label": "内容审核", "type": "select", "default": default_mod,
         "hidden": False, "inject": [], "value_type": "str", "builtin": True,
         "options": ["low", "auto"], "description": "low=宽松审核, auto=默认审核"},
    ]


# ── 路由 ──

@cloud_bp.route('/cloud/default-params', methods=['GET'])
def get_cloud_default_params():
    from src.models.cloud_engine_config_model import CloudEngineConfig
    config = TemplateCRUDService.get_active_cloud_config()
    default_bg = config.default_background if config else 'auto'
    default_mod = config.default_moderation if config else 'auto'

    provider = (request.args.get('provider') or 'gpt_image').lower()
    task_type = request.args.get('task_type', 'txt2img')

    if provider == 'flux':
        params = _build_flux_kontext_params()
    elif provider == 'gpt_image':
        params = _build_txt2img_params(default_bg, default_mod) if task_type != 'img2img' else _build_img2img_params(default_bg, default_mod)
    else:
        params = []
    return _ok(params)


@cloud_bp.route('/cloud', methods=['POST'])
def create_cloud_template():
    try:
        template = TemplateCRUDService.create_cloud_template(request.json)
        return _ok(template.to_admin_dict(), 201)
    except ValueError as e:
        return _err(str(e))
    except Exception as e:
        TemplateCRUDService.rollback()
        logger.error(f"云端模板创建失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@cloud_bp.route('/<template_id>', methods=['PUT'])
def update_cloud_template(template_id):
    try:
        template = TemplateCRUDService.update_cloud_template(template_id, request.json)
        return _ok(template.to_admin_dict())
    except LookupError as e:
        return _err(str(e), 404)
    except ValueError as e:
        return _err(str(e))
    except Exception as e:
        TemplateCRUDService.rollback()
        logger.error(f"云端模板更新失败: {e}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500
