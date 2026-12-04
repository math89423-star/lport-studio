# backend/app/services/cluster/telemetry_service.py
# 遥测服务 — 替代 api/system/telemetry.py 中的直接 Model.query

from typing import List
from src.utils.logger import global_logger


class TelemetryService:
    """遥测数据查询"""

    @staticmethod
    def get_recent_tasks(limit: int = 5) -> List[dict]:
        """获取最近任务摘要（供 environment_snapshot 使用）"""
        from src.models.task_log import TaskLog
        tasks = TaskLog.query.order_by(TaskLog.created_at.desc()).limit(limit).all()
        return [{"type": t.task_type, "status": t.status, "err": t.error_message} for t in tasks]

    @staticmethod
    def get_failed_tasks(limit: int = 50) -> List:
        """获取最近失败任务（供 logs 端点使用）"""
        from src.models.task_log import TaskLog
        return TaskLog.query.filter_by(status='failed').order_by(TaskLog.updated_at.desc()).limit(limit).all()

    @staticmethod
    def get_task(task_id: str):
        """获取单个任务详情"""
        from src.models.task_log import TaskLog
        from src.core.extensions import db
        return db.session.get(TaskLog, task_id)

    @staticmethod
    def log_cache_metrics(
        session_id: str,
        cache_hit_tokens: int,
        cache_miss_tokens: int,
    ) -> None:
        """记录 prefix caching 命中率遥测 (DeepSeek / OpenAI / Anthropic 兼容)。

        每轮对话结束时由 ChatService 调用。
        不阻塞主流程 — 仅写日志，不写 DB。
        """
        prompt_tokens = cache_hit_tokens + cache_miss_tokens
        hit_rate = (
            round(cache_hit_tokens / prompt_tokens * 100, 1)
            if prompt_tokens > 0
            else 0.0
        )
        global_logger.info(
            f"📊 [CacheMetrics] session={session_id} | "
            f"hit={cache_hit_tokens} miss={cache_miss_tokens} "
            f"total_prompt={prompt_tokens} hit_rate={hit_rate}%"
        )
