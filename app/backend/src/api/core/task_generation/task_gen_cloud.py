# backend/app/api/core/task_generation/cloud.py
"""
云端图像生成路由
"""

import base64
import json
import uuid
from typing import Tuple
from flask import request, jsonify, Response

from src.services.execution.task_service import TaskService
from src.utils.logger import global_logger


def generate_cloud_image() -> Tuple[Response, int]:
    """
    云端图像生成接口 (文生图 — /v1/images/generations)

    支持参数: prompt, model, size, quality, format, n, background, moderation
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        data = request.json
        if not data:
            return jsonify({"message": "error", "error": "Empty payload"}), 400

        if not data.get('prompt'):
            return jsonify({"message": "error", "error": "Missing prompt"}), 400

        task_params = {
            "engine_type": "cloud",
            "prompt": data.get('prompt'),
            "model": data.get('model'),
            "size": data.get('size'),
            "quality": data.get('quality'),
            "format": data.get('format'),
            "n": data.get('n', 1),
            "background": data.get('background'),
            "moderation": data.get('moderation'),
        }

        # NovelAI 等模板的额外可填参数直通（GPT 模板无这些键，行为不变）
        for _k in ('steps', 'scale', 'sampler', 'seed', 'strength', 'noise',
                   'negative_prompt', 'uc', 'base_prompt', 'character_prompts'):
            if data.get(_k) is not None:
                task_params[_k] = data[_k]

        # 参考图（Vibe）落盘为临时文件，避免 base64 进库
        import os as _os
        from src.core.config import Config as _Config

        _extra_image_paths = []
        for _item in data.get('reference_images') or []:
            _raw = _item.get('data') if isinstance(_item, dict) else _item
            if not isinstance(_raw, str) or not _raw:
                continue
            _b64 = _raw.split(',', 1)[1] if ',' in _raw else _raw
            try:
                _img_b = base64.b64decode(_b64)
            except Exception:
                continue
            _os.makedirs(_Config.TEMP_DIR, exist_ok=True)
            _fpath = _os.path.join(_Config.TEMP_DIR, f"ref_{uuid.uuid4().hex}.png")
            with open(_fpath, 'wb') as _f:
                _f.write(_img_b)
            _extra_image_paths.append(_fpath)
        if _extra_image_paths:
            task_params['_extra_image_paths'] = _extra_image_paths

        # 透传 template_id（云端参数单/模版历史回溯需要）
        if data.get('template_id'):
            task_params['template_id'] = data['template_id']

        display_name = data.get('display_name')
        task = TaskService.create_generation_task(task_params, display_name=display_name)

        return jsonify({
            "message": "success",
            "data": {
                "id": task.id,
                "task_id": task.id,
                "status": task.status
            }
        }), 201

    except Exception as e:
        global_logger.error(f"❌ cloud-image 任务创建失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


def generate_cloud_image_edit() -> Tuple[Response, int]:
    """
    云端图像编辑接口 (图生图 — /v1/images/edits)

    支持 multipart/form-data 或 JSON (base64) 两种方式上传图片。
    参数: prompt, image(s), mask, model, size, quality, n, background, moderation
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        import os as _os
        from src.core.config import Config as _Config

        image_bytes = None
        filename = None
        extra_image_paths = []
        mask_path = None

        if request.content_type and 'multipart' in request.content_type:
            data = json.loads(request.form.get('params', '{}'))
            if 'image' in request.files:
                file = request.files['image']
                image_bytes = file.read()
                filename = file.filename
            images = request.files.getlist('images')
            for img_file in images:
                _os.makedirs(_Config.TEMP_DIR, exist_ok=True)
                _fname = f"ref_{uuid.uuid4().hex}_{img_file.filename or 'image.png'}"
                _fpath = _os.path.join(_Config.TEMP_DIR, _fname)
                img_file.save(_fpath)
                extra_image_paths.append(_fpath)
            if 'mask' in request.files:
                _os.makedirs(_Config.TEMP_DIR, exist_ok=True)
                mask_path = _os.path.join(_Config.TEMP_DIR, f"mask_{uuid.uuid4().hex}.png")
                request.files['mask'].save(mask_path)
        else:
            data = request.json or {}
            img_data = data.get('image')
            if img_data and isinstance(img_data, str):
                if ',' in img_data:
                    img_data = img_data.split(',', 1)[1]
                image_bytes = base64.b64decode(img_data)
                filename = 'uploaded_edit.png'
            img_list = data.get('images') or data.get('reference_images') or []
            for item in img_list:
                if isinstance(item, str) and item:
                    raw = item.split(',', 1)[-1] if ',' in item else item
                    img_b = base64.b64decode(raw)
                    _os.makedirs(_Config.TEMP_DIR, exist_ok=True)
                    _fname = f"ref_{uuid.uuid4().hex}.png"
                    _fpath = _os.path.join(_Config.TEMP_DIR, _fname)
                    with open(_fpath, 'wb') as _f:
                        _f.write(img_b)
                    extra_image_paths.append(_fpath)
            mask_b64 = data.get('mask_image') or data.get('mask')
            if mask_b64 and isinstance(mask_b64, str):
                if ',' in mask_b64:
                    mask_b64 = mask_b64.split(',', 1)[1]
                mask_b = base64.b64decode(mask_b64)
                _os.makedirs(_Config.TEMP_DIR, exist_ok=True)
                mask_path = _os.path.join(_Config.TEMP_DIR, f"mask_{uuid.uuid4().hex}.png")
                with open(mask_path, 'wb') as _f:
                    _f.write(mask_b)

        if not data.get('prompt'):
            return jsonify({"message": "error", "error": "Missing prompt"}), 400

        if not image_bytes and not extra_image_paths:
            return jsonify({"message": "error", "error": "Missing image(s) for edit mode"}), 400

        task_params = {
            "engine_type": "cloud",
            "prompt": data.get('prompt'),
            "model": data.get('model'),
            "size": data.get('size'),
            "quality": data.get('quality'),
            "n": data.get('n', 1),
            "background": data.get('background'),
            "moderation": data.get('moderation'),
            "_extra_image_paths": extra_image_paths,
        }
        # NovelAI 等模板的额外可填参数直通（GPT 模板无这些键，行为不变）
        for _k in ('steps', 'scale', 'sampler', 'seed', 'strength', 'noise',
                   'negative_prompt', 'uc', 'base_prompt', 'character_prompts'):
            if data.get(_k) is not None:
                task_params[_k] = data[_k]
        if mask_path:
            task_params['_mask_path'] = mask_path

        # 透传 template_id（云端参数单/模版历史回溯需要）
        if data.get('template_id'):
            task_params['template_id'] = data['template_id']

        ref_names = data.get('reference_image_names') if isinstance(data, dict) else None
        if isinstance(ref_names, list):
            task_params['reference_image_names'] = [
                str(n) if n is not None else '' for n in ref_names
            ]

        display_name = data.get('display_name')
        task = TaskService.create_generation_task(task_params, image_bytes, filename, display_name=display_name)

        return jsonify({
            "message": "success",
            "data": {
                "id": task.id,
                "task_id": task.id,
                "status": task.status
            }
        }), 201

    except Exception as e:
        global_logger.error(f"❌ cloud-image-edit 任务创建失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500
