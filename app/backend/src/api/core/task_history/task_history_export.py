from src.services.execution.task_history_service import TaskHistoryService
from src.services.execution.task_history_service import TaskHistoryService
# backend/app/api/core/task_history/export.py
"""
批量导出路由
"""

import os
import json
from ._params import parse_tags
import zipfile
import io
from datetime import datetime
from flask import request, jsonify, send_file

from src.core.config import Config
from src.utils.logger import global_logger as logger


def batch_export():
    """批量导出历史记录"""
    try:
        data = request.get_json() or {}
        ids = data.get('ids', [])

        if not ids:
            return jsonify({'error': '未选择任何记录'}), 400

        tasks = TaskHistoryService.get_by_ids_alive(ids)

        if not tasks:
            return jsonify({'error': '未找到有效记录'}), 404

        memory_file = io.BytesIO()
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            for task in tasks:
                task_prefix = f"{task.id[:8]}"

                if task.workflow_data:
                    try:
                        wf_json = json.dumps(
                            json.loads(task.workflow_data) if isinstance(task.workflow_data, str) else task.workflow_data,
                            ensure_ascii=False,
                            indent=2
                        )
                        zf.writestr(f"{task_prefix}/workflow.json", wf_json)
                    except Exception:
                        pass

                if task.params:
                    try:
                        param_json = json.dumps(
                            json.loads(task.params) if isinstance(task.params, str) else task.params,
                            ensure_ascii=False,
                            indent=2
                        )
                        zf.writestr(f"{task_prefix}/params.json", param_json)
                    except Exception:
                        pass

                meta = {
                    'task_id': task.id,
                    'prompt': task.prompt,
                    'negative_prompt': task.negative_prompt,
                    'created_at': task.created_at.isoformat() if task.created_at else None,
                    'engine': task.engine_type,
                    'gpu_id': task.gpu_id,
                    'tags': parse_tags(task.tags),
                    'rating': task.user_rating,
                    'notes': task.notes,
                    'generation_time_ms': task.execution_time_ms
                }
                zf.writestr(f"{task_prefix}/metadata.json", json.dumps(meta, ensure_ascii=False, indent=2))

                if task.image_url:
                    filename = task.image_url.split('/')[-1]
                    image_path = os.path.join(Config.OUTPUT_DIR, filename)
                    if os.path.exists(image_path):
                        zf.write(image_path, arcname=f"{task_prefix}/{filename}")

        memory_file.seek(0)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        download_name = f"L-Port_Export_{timestamp}.zip"

        return send_file(
            memory_file,
            mimetype='application/zip',
            as_attachment=True,
            download_name=download_name
        )

    except Exception as e:
        logger.error(f"批量导出失败: {str(e)}")
        return jsonify({'error': str(e)}), 500
