# backend/app/utils/task_state_machine.py
"""
任务状态机 - 确保任务状态转换的原子性和合法性

使用 SQLAlchemy 的乐观锁机制（version 字段）防止并发冲突
"""

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm.exc import StaleDataError

from src.core.extensions import db
from src.models.task_log import TaskLog
from src.utils.logger import global_logger


class TaskStateMachine:
    """
    任务状态机 — 统一状态转换入口

    状态转换规则：
    - pending → queued / running / failed / cancelled
    - queued  → running / cancelled
    - running → completed / failed / cancelled
    - completed / failed / cancelled → 终态

    CloudRunner / LegacyTaskRunner / CompiledTaskRunner 必须通过本状态机完成转换，
    禁止直接写 task.status = '...'。
    """

    # 合法的状态转换映射
    VALID_TRANSITIONS = {
        'pending':   ['queued', 'running', 'failed', 'cancelled'],
        'queued':    ['running', 'cancelled'],
        'running':   ['completed', 'failed', 'cancelled'],
        'completed': [],
        'failed':    [],
        'cancelled': [],
    }

    @staticmethod
    def transition_to_running(task_id: str) -> bool:
        """
        原子化地将任务状态从 pending 转换为 running

        Args:
            task_id: 任务 ID

        Returns:
            True 如果转换成功，False 如果任务已被其他线程处理或状态不合法
        """
        try:
            task = db.session.get(TaskLog, task_id)
            if not task:
                global_logger.warning(f"任务 #{task_id} 不存在")
                return False

            # 状态机验证
            if task.status not in TaskStateMachine.VALID_TRANSITIONS:
                global_logger.error(f"任务 #{task_id} 状态 {task.status} 不在状态机中")
                return False

            if 'running' not in TaskStateMachine.VALID_TRANSITIONS[task.status]:
                global_logger.warning(f"任务 #{task_id} 状态为 {task.status}，不能转为 running")
                return False

            # 乐观锁更新
            previous_status = task.status
            task.status = 'running'
            task.started_at = datetime.now(timezone.utc)

            db.session.commit()
            global_logger.info(f"✅ 任务 #{task_id} 状态转换: {previous_status} → running")
            return True

        except StaleDataError:
            db.session.rollback()
            global_logger.warning(f"⚠️ 任务 #{task_id} 状态已被其他线程修改（乐观锁冲突）")
            return False
        except Exception as e:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 状态转换失败: {e}", exc_info=True)
            return False

    @staticmethod
    def transition_to_completed(task_id: str, **kwargs) -> bool:
        """
        原子化地将任务状态从 running 转换为 completed

        Args:
            task_id: 任务 ID
            **kwargs: 额外的字段更新（如 image_url, output_data, execution_time_ms 等）

        Returns:
            True 如果转换成功，False 如果状态不合法
        """
        try:
            task = db.session.get(TaskLog, task_id)
            if not task:
                global_logger.warning(f"任务 #{task_id} 不存在")
                return False

            # 状态机验证
            if task.status not in TaskStateMachine.VALID_TRANSITIONS:
                global_logger.error(f"任务 #{task_id} 状态 {task.status} 不在状态机中")
                return False

            if 'completed' not in TaskStateMachine.VALID_TRANSITIONS[task.status]:
                global_logger.warning(f"任务 #{task_id} 状态为 {task.status}，不能转为 completed")
                return False

            # 乐观锁更新
            task.status = 'completed'
            task.completed_at = datetime.now(timezone.utc)

            # 自动计算执行时间
            if task.started_at:
                started_at = task.started_at
                completed_at = task.completed_at
                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=timezone.utc)
                if completed_at.tzinfo is None:
                    completed_at = completed_at.replace(tzinfo=timezone.utc)
                if 'execution_time_ms' not in kwargs:
                    kwargs['execution_time_ms'] = int(
                        (completed_at - started_at).total_seconds() * 1000)

            # 更新额外字段
            for key, value in kwargs.items():
                if hasattr(task, key):
                    setattr(task, key, value)

            db.session.commit()
            global_logger.info(f"✅ 任务 #{task_id} 状态转换: running → completed")
            TaskStateMachine._persist_execution_receipt(task_id, 'completed')
            return True

        except StaleDataError:
            db.session.rollback()
            global_logger.warning(f"⚠️ 任务 #{task_id} 状态已被其他线程修改（乐观锁冲突）")
            return False
        except Exception as e:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 状态转换失败: {e}", exc_info=True)
            return False

    @staticmethod
    def transition_to_failed(task_id: str, error_message: str, error_traceback: Optional[str] = None) -> bool:
        """
        原子化地将任务状态转换为 failed

        Args:
            task_id: 任务 ID
            error_message: 错误信息
            error_traceback: 错误堆栈（可选）

        Returns:
            True 如果转换成功，False 如果状态不合法
        """
        try:
            task = db.session.get(TaskLog, task_id)
            if not task:
                global_logger.warning(f"任务 #{task_id} 不存在")
                return False

            # 状态机验证
            if task.status not in TaskStateMachine.VALID_TRANSITIONS:
                global_logger.error(f"任务 #{task_id} 状态 {task.status} 不在状态机中")
                return False

            if 'failed' not in TaskStateMachine.VALID_TRANSITIONS[task.status]:
                global_logger.warning(f"任务 #{task_id} 状态为 {task.status}，不能转为 failed")
                return False

            # 乐观锁更新
            old_status = task.status
            task.status = 'failed'
            task.error_message = error_message
            if error_traceback:
                task.error_traceback = error_traceback
            task.completed_at = datetime.now(timezone.utc)

            # 计算执行时间
            if task.started_at:
                started_at = task.started_at
                completed_at = task.completed_at

                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=timezone.utc)
                if completed_at.tzinfo is None:
                    completed_at = completed_at.replace(tzinfo=timezone.utc)

                task.execution_time_ms = int((completed_at - started_at).total_seconds() * 1000)

            db.session.commit()
            global_logger.info(f"✅ 任务 #{task_id} 状态转换: {old_status} → failed")
            TaskStateMachine._persist_execution_receipt(task_id, 'failed')
            return True

        except StaleDataError:
            db.session.rollback()
            global_logger.warning(f"⚠️ 任务 #{task_id} 状态已被其他线程修改（乐观锁冲突）")
            return False
        except Exception as e:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 状态转换失败: {e}", exc_info=True)
            return False

    @staticmethod
    def transition_to_queued(task_id: str) -> bool:
        """原子化地将任务状态从 pending 转换为 queued（进入调度队列）。"""
        try:
            task = db.session.get(TaskLog, task_id)
            if not task:
                return False
            if 'queued' not in TaskStateMachine.VALID_TRANSITIONS.get(task.status, []):
                global_logger.warning(
                    f"任务 #{task_id} 状态为 {task.status}，不能转为 queued")
                return False
            previous_status = task.status
            task.status = 'queued'
            db.session.commit()
            global_logger.info(f"✅ 任务 #{task_id} 状态转换: {previous_status} → queued")
            return True
        except StaleDataError:
            db.session.rollback()
            return False
        except Exception as e:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 状态转换失败: {e}", exc_info=True)
            return False

    @staticmethod
    def transition_to_cancelled(task_id: str, reason: str = "") -> bool:
        """原子化地将任务状态转换为 cancelled。"""
        try:
            task = db.session.get(TaskLog, task_id)
            if not task:
                return False
            if 'cancelled' not in TaskStateMachine.VALID_TRANSITIONS.get(task.status, []):
                global_logger.warning(
                    f"任务 #{task_id} 状态为 {task.status}，不能转为 cancelled")
                return False
            old_status = task.status
            task.status = 'cancelled'
            if reason:
                task.error_message = reason
            task.completed_at = datetime.now(timezone.utc)
            if task.started_at:
                started_at = task.started_at
                completed_at = task.completed_at
                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=timezone.utc)
                if completed_at.tzinfo is None:
                    completed_at = completed_at.replace(tzinfo=timezone.utc)
                task.execution_time_ms = int(
                    (completed_at - started_at).total_seconds() * 1000)
            db.session.commit()
            global_logger.info(f"✅ 任务 #{task_id} 状态转换: {old_status} → cancelled")
            TaskStateMachine._persist_execution_receipt(task_id, 'cancelled')
            return True
        except StaleDataError:
            db.session.rollback()
            return False
        except Exception as e:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 取消失败: {e}", exc_info=True)
            return False

    @staticmethod
    def _persist_execution_receipt(task_id: str, status: str) -> None:
        """只有存在 ExecutionJob 的任务才写 Atelier 回执；旧任务保持原行为。"""
        try:
            from src.services.execution.execution_receipt_service import ExecutionReceiptService

            ExecutionReceiptService.persist_for_task(task_id, status)
        except Exception as exc:
            db.session.rollback()
            global_logger.warning(
                f"⚠️ 任务 #{task_id} 执行回执写入失败: {exc}",
                exc_info=True,
            )

    @staticmethod
    def is_task_cancelled(task_id: str) -> bool:
        """轻量检查任务是否已被取消（只查 status 字段）。"""
        try:
            row = db.session.query(TaskLog.status).filter_by(id=task_id).first()
            return row is not None and row[0] == 'cancelled'
        except Exception:
            return False

    @staticmethod
    def is_valid_transition(from_status: str, to_status: str) -> bool:
        """
        检查状态转换是否合法

        Args:
            from_status: 当前状态
            to_status: 目标状态

        Returns:
            True 如果转换合法，False 否则
        """
        if from_status not in TaskStateMachine.VALID_TRANSITIONS:
            return False

        return to_status in TaskStateMachine.VALID_TRANSITIONS[from_status]
