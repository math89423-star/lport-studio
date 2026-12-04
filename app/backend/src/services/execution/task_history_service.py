# backend/app/services/execution/task_history_service.py
# 任务历史查询服务 — 替代 api/core/task_history/ 中的裸 Model.query

from typing import Optional, List
from sqlalchemy import or_
from src.core.extensions import db
from src.models.task_log import TaskLog
from src.models.config_model import GPUConfig
from src.models.workflow_template import WorkflowTemplate


class TaskHistoryService:
    """TaskLog 查询 + GPU/Template 关联"""

    @staticmethod
    def query_active() -> 'Query':
        return TaskLog.query.filter(or_(TaskLog.is_deleted == False, TaskLog.is_deleted.is_(None)))

    @staticmethod
    def get_by_id(task_id: str) -> Optional[TaskLog]:
        return db.session.get(TaskLog, task_id)

    @staticmethod
    def get_by_id_fresh(task_id: str) -> Optional[TaskLog]:
        """轮询用 fresh 读：先让整个 session 过期，强制下一访问重新查库，
        避免长连接（SSE/轮询）读到 ORM 缓存里的旧状态。"""
        db.session.expire_all()
        return db.session.get(TaskLog, task_id)

    @staticmethod
    def get_archived() -> List[TaskLog]:
        return TaskLog.query.filter_by(is_archived=True).order_by(TaskLog.created_at.desc()).all()

    @staticmethod
    def get_tagged_tasks() -> List[TaskLog]:
        return TaskLog.query.filter(
            TaskLog.is_deleted == False,
            TaskLog.tags.isnot(None),
            TaskLog.tags != '',
        ).all()

    @staticmethod
    def get_stats_query():
        return TaskLog.query.filter(or_(TaskLog.is_deleted == False, TaskLog.is_deleted.is_(None)))

    @staticmethod
    def query_tagged() -> 'Query':
        """带标签且未删除的任务（标签聚合统计用），返回 Query 供调用方续加过滤。"""
        return TaskLog.query.filter(
            or_(TaskLog.is_deleted == False, TaskLog.is_deleted.is_(None)),
            TaskLog.tags.isnot(None),
            TaskLog.tags != '',
        )

    @staticmethod
    def get_completed(limit: int = 100) -> List[TaskLog]:
        return TaskLog.query.filter_by(status='completed', is_deleted=False)\
            .order_by(TaskLog.created_at.desc()).limit(limit).all()

    @staticmethod
    def get_by_image_url(image_url: str) -> Optional[TaskLog]:
        return TaskLog.query.filter(TaskLog.image_url == image_url).first()

    @staticmethod
    def get_by_ids_alive(task_ids: List[str]) -> List[TaskLog]:
        return TaskLog.query.filter(
            TaskLog.id.in_(task_ids),
            TaskLog.is_deleted == False,
        ).all()

    @staticmethod
    def get_gpus_by_ids(gpu_ids: List[int]) -> List[GPUConfig]:
        return GPUConfig.query.filter(GPUConfig.id.in_(gpu_ids)).all()

    @staticmethod
    def get_gpu_by_id(gpu_id) -> Optional[GPUConfig]:
        return db.session.get(GPUConfig, gpu_id)

    @staticmethod
    def get_templates_by_ids(template_ids: List[str]) -> List[WorkflowTemplate]:
        return WorkflowTemplate.query.filter(WorkflowTemplate.id.in_(template_ids)).all()

    @staticmethod
    def get_template_by_id(template_id: str) -> Optional[WorkflowTemplate]:
        return db.session.get(WorkflowTemplate, template_id)

    @staticmethod
    def save() -> None:
        db.session.commit()

    @staticmethod
    def rollback() -> None:
        db.session.rollback()
