# backend/app/api/core/task_generation/image.py
"""
图片资源管理路由
"""

import hashlib
import hmac
import os
import time as _time
from typing import Tuple
from flask import request, jsonify, send_from_directory, Response

from src.services.execution.task_history_service import TaskHistoryService
from src.core.config import Config
from src.utils.logger import global_logger


def _validate_signed_image_token(filename: str, token: str, expires_str: str) -> bool:
    """验证 LLM 回读图片的签名 token: 时效 + HMAC-SHA256。

    与 chat_service._generate_signed_token 配对使用。
    """
    try:
        expires = int(expires_str)
    except (ValueError, TypeError):
        return False
    if _time.time() > expires:
        return False
    payload = f"{filename}:{expires}".encode('utf-8')
    key = Config.SECRET_KEY.encode('utf-8')
    expected = hmac.new(key, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, token)


def get_image(filename: str) -> Response:
    """返回图片文件。

    双模式访问:
    - 签名 URL: ?token=...&expires=... → 供 LLM API 回读, 5 分钟过期
    - 无参数: 前端 <img> 标签直连, 走常规 session/auth 中间件
    """
    token = request.args.get('token')
    expires = request.args.get('expires')

    if token and expires:
        if not _validate_signed_image_token(filename, token, expires):
            return jsonify({"error": "Invalid or expired image token"}), 403

    return send_from_directory(Config.OUTPUT_DIR, filename)


def delete_image(filename: str) -> Tuple[Response, int]:
    """
    Agent 知识库保护性删除：
    1. 物理销毁硬盘上的 PNG 图片，释放空间。
    2. 数据库中仅做软删除（is_deleted=True），将此记录作为未来 Agent 避坑的"负样本"。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        file_path = os.path.join(Config.OUTPUT_DIR, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            global_logger.info(f"🗑️ 已物理销毁图片: {filename}")

        search_url = f"/api/generate/image/{filename}"
        task = TaskHistoryService.get_by_image_url(search_url)

        if task:
            task.is_deleted = True
            TaskHistoryService.save()
            global_logger.info(f"🧠 已将记录 #{task.id} 标记为负样本 (is_deleted=True)")

        return jsonify({"message": "success", "data": "Image removed and marked as negative sample."}), 200

    except Exception as e:
        global_logger.error(f"❌ 删除图片失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500
