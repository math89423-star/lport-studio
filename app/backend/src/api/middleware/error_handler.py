"""全局错误处理中间件

统一处理 API 异常，避免在每个端点重复异常处理代码。
"""
import uuid
from flask import jsonify, request
from werkzeug.exceptions import HTTPException
from src.utils.logger import global_logger as logger
from src.infrastructure.observability.trace_context import get_current_trace_id


def register_error_handlers(app):
    """注册全局错误处理器"""

    @app.errorhandler(ValueError)
    def handle_value_error(e):
        """处理参数验证错误（400）"""
        # UnicodeEncodeError / UnicodeDecodeError 是 ValueError 的子类，
        # 但它们属于服务端编码问题，不是用户传参错误 —— 交给 500 处理器。
        if isinstance(e, UnicodeError):
            return handle_exception(e)
        request_id = getattr(request, 'request_id', str(uuid.uuid4()))
        logger.warning(f"⚠️ [ErrorHandler] 参数错误: {str(e)}, request_id={request_id}")
        return jsonify({
            'success': False,
            'error': str(e),
            'request_id': request_id
        }), 400

    @app.errorhandler(404)
    def handle_not_found(e):
        """处理资源不存在错误（404）"""
        request_id = getattr(request, 'request_id', str(uuid.uuid4()))
        logger.warning(f"⚠️ [ErrorHandler] 资源不存在: {request.path}, request_id={request_id}")
        return jsonify({
            'success': False,
            'error': '资源不存在',
            'request_id': request_id
        }), 404

    @app.errorhandler(HTTPException)
    def handle_http_exception(e):
        """处理 HTTP 异常"""
        request_id = getattr(request, 'request_id', str(uuid.uuid4()))
        logger.warning(f"⚠️ [ErrorHandler] HTTP 异常: {e.code} - {e.description}, request_id={request_id}")
        return jsonify({
            'success': False,
            'error': e.description,
            'request_id': request_id
        }), e.code

    @app.errorhandler(Exception)
    def handle_exception(e):
        """处理所有未捕获的异常（500）"""
        request_id = getattr(request, 'request_id', str(uuid.uuid4()))
        logger.error(f"❌ [ErrorHandler] 服务器错误: {str(e)}, request_id={request_id}", exc_info=True)
        return jsonify({
            'success': False,
            'error': '服务器内部错误',
            'request_id': request_id
        }), 500

    @app.before_request
    def add_request_id():
        """为每个请求添加唯一 ID，并关联 trace_id"""
        request.request_id = str(uuid.uuid4())
        trace_id = get_current_trace_id()
        if trace_id:
            request.trace_id = trace_id
        logger.debug(f"📥 [Request] {request.method} {request.path}, request_id={request.request_id}, trace_id={trace_id or 'N/A'}")

    @app.after_request
    def log_response(response):
        """记录响应日志，并添加 trace_id 到响应头"""
        request_id = getattr(request, 'request_id', 'unknown')
        trace_id = getattr(request, 'trace_id', None)

        # 将 trace_id 添加到响应头，方便前端关联
        if trace_id:
            response.headers['X-Trace-Id'] = trace_id
        response.headers['X-Request-Id'] = request_id

        logger.debug(f"📤 [Response] {response.status_code}, request_id={request_id}, trace_id={trace_id or 'N/A'}")
        return response
