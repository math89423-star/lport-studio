from src.services.workflow.template_crud_service import TemplateCRUDService
# backend/app/api/core/templates_assets.py
# 缩略图 + 工作流组件替换 + 下载

import os
import json
import logging
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request

from src.services.workflow.template_scanner import TemplateScanner
from src.services.workflow.workflow_converter import WorkflowConverter

from .template_common import sanitize_filename

logger = logging.getLogger(__name__)
assets_bp = Blueprint('templates_assets', __name__)


# ---- 工作流组件替换 ----

@assets_bp.route('/<template_id>/api-workflow', methods=['PUT'])
def replace_api_workflow(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    workflow = request.json.get('workflow')
    if not workflow:
        return jsonify({"error": "workflow 不能为空"}), 400

    fmt = WorkflowConverter.detect_format(workflow)
    if fmt != "api":
        return jsonify({"error": "请提供 API 格式的工作流"}), 400

    t.api_workflow = json.dumps(workflow, ensure_ascii=False)
    t.topological_order = json.dumps(TemplateScanner.topological_sort(workflow), ensure_ascii=False)
    TemplateCRUDService.save()
    return jsonify({"message": "success", "data": t.to_admin_dict()}), 200


@assets_bp.route('/<template_id>/frontend-workflow', methods=['PUT'])
def replace_frontend_workflow(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    workflow = request.json.get('workflow')
    if workflow is None:
        return jsonify({"error": "workflow 不能为空"}), 400

    if workflow:
        fmt = WorkflowConverter.detect_format(workflow)
        if fmt != "frontend":
            return jsonify({"error": "请提供 frontend 格式的工作流"}), 400
        t.frontend_workflow = json.dumps(workflow, ensure_ascii=False)
    else:
        t.frontend_workflow = None

    TemplateCRUDService.save()
    return jsonify({"message": "success", "data": t.to_admin_dict()}), 200


@assets_bp.route('/<template_id>/download/<component>', methods=['GET'])
def download_component(template_id, component):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    if component == 'api-workflow':
        data = t.api_workflow
        filename = f"{sanitize_filename(t.name)}_api.json"
    elif component == 'frontend-workflow':
        data = t.frontend_workflow
        filename = f"{sanitize_filename(t.name)}_frontend.json"
    else:
        return jsonify({"error": "无效的组件类型"}), 400

    if not data:
        return jsonify({"error": f"该模板没有 {component}"}), 404

    return Response(
        data,
        mimetype='application/json',
        headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(filename)}"}
    )


# ---- 缩略图 ----

@assets_bp.route('/<template_id>/thumbnail', methods=['GET'])
def get_template_thumbnail(template_id):
    from flask import send_file
    import io
    from PIL import Image, ImageDraw

    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Template not found"}), 404

    if t.thumbnail and os.path.exists(t.thumbnail):
        return send_file(t.thumbnail, mimetype='image/png')

    try:
        img = Image.new('RGB', (400, 300), color=(10, 10, 10))
        draw = ImageDraw.Draw(img)
        text = f"{t.icon or '🎨'}\n{t.name[:20]}"
        draw.text((200, 150), text, fill=(0, 255, 255), anchor="mm")
        img_io = io.BytesIO()
        img.save(img_io, 'PNG')
        img_io.seek(0)
        return send_file(img_io, mimetype='image/png')
    except Exception as e:
        logger.error(f"生成缩略图失败: {e}")
        return jsonify({"error": "Failed to generate thumbnail"}), 500


@assets_bp.route('/<template_id>/thumbnail', methods=['POST'])
def upload_template_thumbnail(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    if 'thumbnail' not in request.files:
        return jsonify({"error": "缺少 thumbnail 文件"}), 400

    file = request.files['thumbnail']
    if not file.filename:
        return jsonify({"error": "文件名为空"}), 400

    allowed_ext = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in allowed_ext:
        return jsonify({"error": f"不支持的图片格式，允许: {', '.join(allowed_ext)}"}), 400

    try:
        thumb_dir = os.path.join(os.getcwd(), 'uploads', 'thumbnails')
        os.makedirs(thumb_dir, exist_ok=True)

        filename = f"{template_id}{ext}"
        filepath = os.path.join(thumb_dir, filename)

        if t.thumbnail and os.path.exists(t.thumbnail) and t.thumbnail != filepath:
            try:
                os.remove(t.thumbnail)
            except Exception:
                pass

        file.save(filepath)
        t.thumbnail = filepath
        TemplateCRUDService.save()

        return jsonify({"message": "success", "thumbnail": f"/api/templates/{template_id}/thumbnail"}), 200

    except Exception as e:
        logger.error(f"上传缩略图失败: {e}")
        return jsonify({"error": str(e)}), 500


# ---- 管线工作流缩略图 (纯前端 localStorage 模版, 无 DB 记录) ----

_WF_THUMB_DIR = os.path.join(os.getcwd(), 'uploads', 'thumbnails')
_WF_ALLOWED_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}


@assets_bp.route('/workflows/<workflow_id>/thumbnail', methods=['GET'])
def get_workflow_thumbnail(workflow_id):
    """获取管线工作流封面图 (遍历扩展名找文件)。"""
    from flask import send_file

    for ext in _WF_ALLOWED_EXT:
        filepath = os.path.join(_WF_THUMB_DIR, f"wf_{workflow_id}{ext}")
        if os.path.exists(filepath):
            mime_map = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                        '.webp': 'image/webp', '.gif': 'image/gif'}
            return send_file(filepath, mimetype=mime_map.get(ext, 'image/png'))

    return jsonify({"error": "Not found"}), 404


@assets_bp.route('/workflows/<workflow_id>/thumbnail', methods=['POST'])
def upload_workflow_thumbnail(workflow_id):
    """上传管线工作流封面图 — 不依赖 DB 记录, 纯文件存储。"""
    if 'thumbnail' not in request.files:
        return jsonify({"error": "缺少 thumbnail 文件"}), 400

    file = request.files['thumbnail']
    if not file.filename:
        return jsonify({"error": "文件名为空"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in _WF_ALLOWED_EXT:
        return jsonify({"error": f"不支持的图片格式，允许: {', '.join(_WF_ALLOWED_EXT)}"}), 400

    try:
        os.makedirs(_WF_THUMB_DIR, exist_ok=True)

        # 删除旧扩展名的封面 (用户可能从 png 换成 jpg)
        for old_ext in _WF_ALLOWED_EXT:
            old_path = os.path.join(_WF_THUMB_DIR, f"wf_{workflow_id}{old_ext}")
            if old_path != os.path.join(_WF_THUMB_DIR, f"wf_{workflow_id}{ext}"):
                try:
                    os.remove(old_path)
                except FileNotFoundError:
                    pass

        filepath = os.path.join(_WF_THUMB_DIR, f"wf_{workflow_id}{ext}")
        file.save(filepath)

        return jsonify({
            "message": "success",
            "thumbnail": f"/api/templates/workflows/{workflow_id}/thumbnail"
        }), 200

    except Exception as e:
        logger.error(f"上传工作流缩略图失败: {e}")
        return jsonify({"error": str(e)}), 500


@assets_bp.route('/workflows/<workflow_id>/thumbnail', methods=['DELETE'])
def delete_workflow_thumbnail(workflow_id):
    """删除管线工作流封面图。"""
    deleted = 0
    for ext in _WF_ALLOWED_EXT:
        filepath = os.path.join(_WF_THUMB_DIR, f"wf_{workflow_id}{ext}")
        try:
            os.remove(filepath)
            deleted += 1
        except FileNotFoundError:
            pass
    return jsonify({"message": "success", "deleted": deleted}), 200
