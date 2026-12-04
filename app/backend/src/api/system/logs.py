# backend/app/api/system/logs.py
import os
from flask import Blueprint, jsonify, request

from src.core.config import Config
from src.services.cluster.telemetry_service import TelemetryService

logs_bp = Blueprint('logs', __name__)

@logs_bp.route('/', methods=['GET'])
def get_system_logs():
    """
    统一错误日志查询大盘：
    1. 返回近期所有 status='failed' 的详细任务信息（带堆栈）
    2. 返回后端物理日志文件的最近报错记录
    """
    limit = request.args.get('limit', 50, type=int)
    
    failed_tasks = TelemetryService.get_failed_tasks(limit)
        
    # 2. 读取后端物理日志尾部 (Tail Logs)
    # 这里假设您在 utils/logger.py 中配置了将日志写入 logs/ 目录
    physical_logs = []
    log_file_path = os.path.join(Config.BASE_DIR, 'logs', 'lport.log') # 根据您的实际日志名调整
    if os.path.exists(log_file_path):
        try:
            with open(log_file_path, 'r', encoding='utf-8') as f:
                # 获取最后 N 行
                lines = f.readlines()
                physical_logs = [line.strip() for line in lines[-limit:]]
        except Exception as e:
            physical_logs.append(f"物理日志读取失败: {str(e)}")

    return jsonify({
        "message": "success",
        "data": {
            "failed_tasks": [t.to_dict() for t in failed_tasks],
            "physical_logs": physical_logs
        }
    }), 200

@logs_bp.route('/tasks/<task_id>', methods=['GET'])
def get_task_traceback(task_id):
    """单独获取某个任务的精确堆栈追踪信息 (供前端点击 '查看错误详情' 使用)"""
    task = TelemetryService.get_task(task_id)
    if not task:
        return jsonify({"error": "找不到该任务"}), 404
        
    return jsonify({
        "message": "success",
        "data": {
            "task_id": task.id,
            "status": task.status,
            "error_message": task.error_message,
            "error_traceback": task.error_traceback
        }
    }), 200