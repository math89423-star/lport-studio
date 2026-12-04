# src/api/system/health.py
"""系统健康检查 API"""

from datetime import datetime, UTC
from flask import Blueprint, jsonify
import sys
import os

health_bp = Blueprint('health', __name__)


@health_bp.route('/health', methods=['GET'])
def health_check():
    """全局健康检查端点

    返回系统状态、版本信息和时间戳
    """
    try:
        from src.services.system_health_service import SystemHealthService

        # 检查数据库连接
        db_healthy = SystemHealthService.check_database()

        health_status = {
            "status": "healthy" if db_healthy else "degraded",
            "version": "1.0.0",
            "timestamp": datetime.now(UTC).isoformat(),
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "environment": os.getenv('FLASK_ENV', 'production'),
            "components": {
                "database": "healthy" if db_healthy else "unhealthy",
                "api": "healthy"
            }
        }

        status_code = 200 if db_healthy else 503
        return jsonify(health_status), status_code

    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now(UTC).isoformat()
        }), 503


@health_bp.route('/health/ready', methods=['GET'])
def readiness_check():
    """就绪检查端点（用于 Kubernetes readiness probe）

    检查应用是否准备好接收流量
    """
    try:
        from src.services.system_health_service import SystemHealthService

        # 检查数据库连接
        if not SystemHealthService.check_database():
            return jsonify({
                "status": "not_ready",
                "timestamp": datetime.now(UTC).isoformat()
            }), 503

        return jsonify({
            "status": "ready",
            "timestamp": datetime.now(UTC).isoformat()
        }), 200

    except Exception as e:
        return jsonify({
            "status": "not_ready",
            "error": str(e),
            "timestamp": datetime.now(UTC).isoformat()
        }), 503


@health_bp.route('/health/live', methods=['GET'])
def liveness_check():
    """存活检查端点（用于 Kubernetes liveness probe）

    检查应用进程是否存活
    """
    return jsonify({
        "status": "alive",
        "timestamp": datetime.now(UTC).isoformat()
    }), 200
