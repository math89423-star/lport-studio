# backend/app/services/system_health_service.py
# 系统健康探针服务 — api/system/health 的 DB 连通探测经由本服务

from src.core.extensions import db


class SystemHealthService:
    """健康检查探针（api 层不直接摸 ORM）。"""

    @staticmethod
    def check_database() -> bool:
        """通过 SELECT 1 探测数据库连通性。"""
        try:
            db.session.execute(db.text('SELECT 1'))
            return True
        except Exception:
            return False
