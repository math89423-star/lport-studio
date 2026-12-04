# backend/app/api/core/task_generation/status.py
"""
任务状态查询路由
"""

import json
import time
from typing import Tuple
from flask import jsonify, current_app, Response

from src.services.execution.task_service import TASK_PROGRESS
from src.services.execution.task_history_service import TaskHistoryService
from src.utils.logger import global_logger, get_task_logger


def stream_task_status(task_id: str) -> Response:
    """SSE 流式接口：主动向前端推送任务进度"""
    app = current_app._get_current_object()

    def generate_events():
        try:
            with app.app_context():
                while True:
                    try:
                        task = TaskHistoryService.get_by_id_fresh(task_id)
                        if not task:
                            yield f"data: {json.dumps({'status': 'failed', 'error_message': 'Task not found'})}\n\n"
                            break

                        if task.status == 'completed':
                            yield f"data: {json.dumps({'status': 'completed', 'image_url': task.image_url})}\n\n"
                            break

                        elif task.status == 'failed':
                            yield f"data: {json.dumps({'status': 'failed', 'error_message': task.error_message})}\n\n"
                            break

                        else:
                            progress_info = TASK_PROGRESS.get(task_id, {})
                            payload = {
                                'status': 'processing' if progress_info else 'pending',
                                'progress': {
                                    'step': progress_info.get('step', 0),
                                    'max_step': progress_info.get('max_step', 100),
                                    'node': progress_info.get('node', None)
                                }
                            }
                            yield f"data: {json.dumps(payload)}\n\n"

                    except Exception as db_err:
                        global_logger.error(f"❌ SSE 数据库轮询故障 (TaskID: {task_id}): {db_err}")
                        yield f"data: {json.dumps({'status': 'failed', 'error_message': 'Internal database query error'})}\n\n"
                        break
                    time.sleep(1)
        except GeneratorExit:
            task_log = get_task_logger(task_id=task_id)
            task_log.warning(f"🚫 前端主动断开了 SSE 状态订阅流，资源已安全释放。")
        except Exception as e:
            global_logger.error(f"🚨 SSE 流全局崩溃 (TaskID: {task_id}): {e}", exc_info=True)
            yield f"data: {json.dumps({'status': 'failed', 'error_message': 'System stream fault'})}\n\n"

    return Response(generate_events(), mimetype='text/event-stream')


def get_status(task_id: str) -> Tuple[Response, int]:
    clean_task_id = str(task_id).strip()
    task = TaskHistoryService.get_by_id(clean_task_id)
    if not task:
        return jsonify({"error": "Task not found", "received_id": clean_task_id}), 404
    return jsonify({"data": task.to_dict()}), 200


def get_task_status(task_id: str) -> Tuple[Response, int]:
    """获取特定任务的实时执行状态与进度"""
    task = TaskHistoryService.get_by_id(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    response = {
        "task_id": task.id,
        "status": task.status,
        "image_url": task.image_url,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat() + 'Z' if task.created_at else None,
        "progress": 0,
        "current_node": None
    }

    if task.status in ['pending', 'running']:
        progress_info = TASK_PROGRESS.get(task_id, {})
        if progress_info:
            response['status'] = 'running'
            response['progress'] = progress_info.get('value', 0)
            response['current_node'] = progress_info.get('node', None)

    return jsonify(response), 200
