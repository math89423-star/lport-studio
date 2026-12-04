# src/api/middleware/request_logger.py
"""请求日志中间件"""

from flask import request, g
from src.utils.logger import global_logger
import time
import json


def register_request_logger(app):
    """注册请求日志中间件

    记录所有 API 请求的详细信息，包括：
    - 请求方法和路径
    - 客户端 IP
    - 请求参数
    - 响应状态码
    - 执行时间
    """

    @app.before_request
    def log_request_start():
        """请求开始时记录"""
        g.start_time = time.time()

        # 跳过健康检查、GPU 状态、管线轮询、生成状态轮询的日志
        if request.path in ['/api/health', '/api/health/live', '/api/health/ready', '/api/settings/gpu']:
            return
        if request.path.startswith('/api/workflow-runs/'):
            return
        if request.path.startswith('/api/system/gpus'):
            return
        if request.path.startswith('/api/library'):
            return
        if request.path.startswith('/api/generate/task/'):
            return
        if request.path.startswith('/api/generate/status/'):
            return
        if request.path.startswith('/api/probes/'):
            return

        # 跳过插件列表轮询
        if request.path == '/api/pipeline/plugins':
            return

        # 记录请求信息
        log_data = {
            "method": request.method,
            "path": request.path,
            "remote_addr": request.remote_addr,
            "user_agent": request.headers.get('User-Agent', 'Unknown')[:100]
        }

        # 记录查询参数（GET 请求）
        if request.args:
            log_data["query_params"] = dict(request.args)

        # 记录请求体大小（POST/PUT 请求）
        if request.method in ['POST', 'PUT', 'PATCH'] and request.content_length:
            log_data["content_length"] = request.content_length

        global_logger.debug(f"📥 API Request: {json.dumps(log_data, ensure_ascii=False)}")

    @app.after_request
    def log_request_end(response):
        """请求结束时记录"""
        # 跳过健康检查、GPU 状态、管线轮询、生成状态轮询的日志
        if request.path in ['/api/health', '/api/health/live', '/api/health/ready', '/api/settings/gpu']:
            return response
        if request.path.startswith('/api/workflow-runs/'):
            return response
        if request.path.startswith('/api/system/gpus'):
            return response
        if request.path.startswith('/api/library'):
            return response
        if request.path.startswith('/api/generate/task/'):
            return response
        if request.path.startswith('/api/generate/status/'):
            return response
        if request.path.startswith('/api/probes/'):
            return response
        if request.path == '/api/pipeline/plugins':
            return response

        # 计算执行时间
        if hasattr(g, 'start_time'):
            duration_ms = int((time.time() - g.start_time) * 1000)
        else:
            duration_ms = 0

        # 记录响应信息
        log_data = {
            "method": request.method,
            "path": request.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "content_length": response.content_length
        }

        # 根据状态码选择日志级别
        if response.status_code >= 500:
            global_logger.error(f"📤 API Response: {json.dumps(log_data, ensure_ascii=False)}")
        elif response.status_code >= 400:
            global_logger.warning(f"📤 API Response: {json.dumps(log_data, ensure_ascii=False)}")
        else:
            global_logger.debug(f"📤 API Response: {json.dumps(log_data, ensure_ascii=False)}")

        return response

    @app.teardown_request
    def log_request_error(error=None):
        """请求异常时记录"""
        if error:
            log_data = {
                "method": request.method,
                "path": request.path,
                "error": str(error)
            }
            global_logger.error(f"❌ API Error: {json.dumps(log_data, ensure_ascii=False)}", exc_info=True)
