from src.services.execution.task_history_service import TaskHistoryService
# backend/app/api/core/task_history/legacy.py
"""
兼容旧接口的归档功能路由
"""

import os
import json
from ._params import parse_tags
import zipfile
import io
from flask import request, jsonify, send_file

from src.models.task_log import TaskLog
from src.core.extensions import db
from src.core.config import Config


def archive_generation(task_id):
    """将历史任务标记为精选作品（兼容旧接口）"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    task = TaskHistoryService.get_by_id(task_id)
    if not task:
        return jsonify({"error": "找不到该任务记录"}), 404

    data = request.get_json(silent=True) or {}

    task.is_archived = data.get('is_archived', True)

    if 'tags' in data:
        tags = data['tags']
        task.tags = json.dumps(tags, ensure_ascii=False) if isinstance(tags, list) else tags

    TaskHistoryService.save()
    return jsonify({
        "message": "success",
        "data": {"is_archived": task.is_archived, "tags": task.tags}
    }), 200


def list_archives():
    """获取用户所有已归档的精选作品（兼容旧接口）"""
    tasks = TaskHistoryService.get_archived()
    result = []
    for t in tasks:
        parsed_tags = []
        try:
            if t.tags:
                parsed_tags = json.loads(t.tags)
        except Exception:
            pass

        result.append({
            "id": t.id,
            "prompt": t.prompt,
            "image_url": t.image_url,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "task_type": t.task_type,
            "engine_type": t.engine_type,
            "gpu_id": t.gpu_id,
            "tags": parsed_tags,
            "params": json.loads(t.params) if t.params else {},
            "workflow_data": json.loads(t.workflow_data) if t.workflow_data else {}
        })
    return jsonify({"message": "success", "data": result}), 200


def export_package(task_id):
    """一键打包下载（兼容旧接口）"""
    task = TaskHistoryService.get_by_id(task_id)
    if not task:
        return jsonify({"error": "找不到该任务"}), 404

    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        if task.workflow_data:
            try:
                wf_json = json.dumps(json.loads(task.workflow_data), ensure_ascii=False, indent=2)
                zf.writestr(f"backend_workflow_{task.id[:8]}.json", wf_json)
            except Exception:
                pass

        if task.params:
            try:
                param_json = json.dumps(json.loads(task.params), ensure_ascii=False, indent=2)
                zf.writestr(f"frontend_params_{task.id[:8]}.json", param_json)
            except Exception:
                pass

        meta = {
            "task_id": task.id,
            "prompt": task.prompt,
            "negative_prompt": task.negative_prompt,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "engine": task.engine_type,
            "gpu_id": task.gpu_id,
            "tags": parse_tags(task.tags)
        }
        zf.writestr("lport_metadata.json", json.dumps(meta, ensure_ascii=False, indent=2))

        if task.image_url:
            filename = task.image_url.split('/')[-1]
            image_path = os.path.join(Config.OUTPUT_DIR, filename)
            if os.path.exists(image_path):
                zf.write(image_path, arcname=f"render_{task.id[:8]}_{filename}")

    memory_file.seek(0)

    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f"L-Port_Asset_{task.id[:8]}.zip"
    )
