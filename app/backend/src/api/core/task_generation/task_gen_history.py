# backend/app/api/core/task_generation/history.py
"""
任务历史记录与评分路由
"""

from typing import Tuple
from flask import request, jsonify, Response

from src.services.execution.task_history_service import TaskHistoryService
from src.utils.logger import global_logger


def get_history() -> Tuple[Response, int]:
    """
    Agent 知识库检索接口：
    获取所有成功完成且未被用户软删除的生成记录，按时间倒序排列。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        tasks = TaskHistoryService.get_completed(100)

        data = [task.to_dict() for task in tasks]

        return jsonify({
            "message": "success",
            "data": data
        }), 200

    except Exception as e:
        global_logger.error(f"❌ 获取知识库历史失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


def rate_task(task_id: str) -> Tuple[Response, int]:
    """[RLHF] 记录用户对生成结果的正负面反馈"""
    try:
        data = request.json or {}
        rating = data.get('rating', 0)

        task = TaskHistoryService.get_by_id(task_id)
        if not task:
            return jsonify({"error": "Task not found"}), 404

        task.user_rating = rating
        TaskHistoryService.save()

        global_logger.info(f"📊 [RLHF] 任务 {task_id} 获得用户反馈评分: {rating}")

        return jsonify({"message": "success", "rating": rating}), 200
    except Exception as e:
        return jsonify({"message": "error", "error": str(e)}), 500
