"""持久任务队列：API 只入队，独立 worker 串行消费。

任务状态以 ``TaskLog`` 为唯一信源：
- ``pending`` / ``queued``：等待 worker 领取
- ``running``：worker 已交给执行器（runner 负责状态机迁移）
- ``completed``：执行成功

worker 只负责领取任务与调用执行器，不直接改写 ``TaskLog.status``；
所有状态迁移仍走 ``TaskStateMachine``。
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Optional

from sqlalchemy import func

from src.core.extensions import db
from src.models.task_log import TaskLog
from src.utils.logger import global_logger
from src.utils.task_state_machine import TaskStateMachine

_QUEUE_STATUSES = ('pending', 'queued')
_DEFAULT_POLL_INTERVAL = 1.0


class PersistentTaskQueue:
    """数据库持久队列 + 单 worker 串行消费。

    同一个实例既可以作为 API 侧的队列入队器（``submit``），也可以作为
    独立 worker 的执行循环（``run_forever``）。两种角色共享同一张
    ``task_logs`` 表，不依赖进程内队列。
    """

    def __init__(self, config: Optional[dict[str, Any]] = None, app: Any = None) -> None:
        self.config = config or {}
        self._app = app
        self._stop_event = threading.Event()
        poll_interval = self.config.get('TASK_QUEUE_POLL_INTERVAL', _DEFAULT_POLL_INTERVAL)
        self._poll_interval = float(poll_interval)

    def start(self) -> None:
        """API 侧启动钩子：持久队列无进程内线程，保持空操作。"""
        global_logger.info("🚀 持久任务队列已就绪（API 提交入队，worker 独立消费）")

    def shutdown(self, wait: bool = True) -> None:
        """通知 worker 在当前任务结束后退出。"""
        self._stop_event.set()
        global_logger.info("🛑 持久任务队列已收到停止信号")

    def submit(self, task_id: str, priority: int = 5) -> None:
        """把已创建的 pending 任务标记为 queued。

        这里只改数据库状态，不做任何执行；真正的执行由独立 worker 领取。
        """
        del priority  # 当前队列按 created_at 先入先出，保留参数以兼容旧调用。
        try:
            queued = TaskStateMachine.transition_to_queued(task_id)
        except Exception as exc:
            db.session.rollback()
            global_logger.error(f"❌ 任务 #{task_id} 入队失败: {exc}", exc_info=True)
            raise
        if not queued:
            global_logger.warning(f"⚠️ 任务 #{task_id} 无法入队（状态已变化或记录不存在）")

    def get_queue_depth(self) -> dict[str, Any]:
        """返回数据库中的队列快照，供任务创建日志与队列页使用。"""
        counts = dict(
            db.session.query(TaskLog.status, func.count(TaskLog.id))
            .filter(TaskLog.is_deleted.is_(False), TaskLog.status.in_(_QUEUE_STATUSES + ('running',)))
            .group_by(TaskLog.status)
            .all()
        )
        queued = int(counts.get('queued', 0)) + int(counts.get('pending', 0))
        running = int(counts.get('running', 0))
        return {
            'running': running,
            'queued': queued,
            'available_workers': 1,
            'total_workers': 1,
            'gpu_status': {},
        }

    def claim_next_task(self) -> Optional[str]:
        """领取最早的一条待执行任务；不改变任务状态。

        状态迁移由 runner 负责（runner 会调用 ``TaskStateMachine``）。这里的
        ``FOR UPDATE SKIP LOCKED`` 仅用于防止意外启动多个 worker 时重复领取。

        注意：必须在返回任务 ID 前提交事务释放行锁。runner 会新开 app context，
        使用另一条数据库连接更新 ``task_logs``；如果这里继续持有 ``FOR UPDATE``
        行锁，runner 的 ``running`` 更新会一直等到 MySQL 锁超时（默认 50s），
        任务会卡在 ``queued``。
        """
        task = (
            db.session.query(TaskLog)
            .filter(
                TaskLog.is_deleted.is_(False),
                TaskLog.status.in_(_QUEUE_STATUSES),
            )
            .order_by(TaskLog.created_at.asc(), TaskLog.id.asc())
            .with_for_update(skip_locked=True)
            .first()
        )
        if task is None:
            db.session.rollback()
            return None

        task_id = task.id
        db.session.commit()  # 释放 FOR UPDATE 行锁；不改变任务状态
        return task_id

    def run_once(self, app: Any) -> Optional[str]:
        """领取并执行一条任务；返回任务 ID，没有任务时返回 None。"""
        with app.app_context():
            task_id = self.claim_next_task()
            if not task_id:
                db.session.rollback()
                return None

            try:
                self._dispatch_task(task_id, app)
            except Exception as exc:
                db.session.rollback()
                current_status = (
                    db.session.query(TaskLog.status)
                    .filter(TaskLog.id == task_id)
                    .scalar()
                )
                if current_status in (None, 'cancelled'):
                    global_logger.info(
                        f"⏭️ 队列任务 #{task_id} 在领取后已被取消/删除，跳过失败写入"
                    )
                    return task_id
                global_logger.error(f"❌ 队列任务 #{task_id} 执行失败: {exc}", exc_info=True)
                try:
                    TaskStateMachine.transition_to_failed(task_id, error_message=str(exc))
                except Exception as state_exc:
                    db.session.rollback()
                    global_logger.error(
                        f"❌ 队列任务 #{task_id} 失败状态写入失败: {state_exc}",
                        exc_info=True,
                    )
            finally:
                try:
                    self._notify_a2a(script_task_id=task_id)
                except Exception as notify_exc:
                    global_logger.warning(
                        f"⚠️ A2A 回调失败（不影响任务）: #{task_id} {notify_exc}"
                    )
                db.session.remove()
            return task_id

    @staticmethod
    def _notify_a2a(script_task_id: str) -> None:
        """任务进入终态后，若带 a2a_job_id 则通知 Atelier；回调失败由轮询兜底。"""
        from src.services.production.a2a_callback import notify_task
        from src.services.execution.task_history_service import TaskHistoryService

        # runner 可能在其他 session 提交终态；先结束当前读事务，避免读到旧快照。
        db.session.commit()
        task = TaskHistoryService.get_by_id_fresh(script_task_id)
        if not task or task.status not in ('completed', 'failed', 'cancelled'):
            return
        raw_params = task.params
        try:
            params = json.loads(raw_params) if isinstance(raw_params, str) else (raw_params or {})
        except Exception:
            return
        job_id = str(params.get('a2a_job_id') or '').strip()
        if not job_id:
            return
        global_logger.info("[a2a] 任务终态回调 job=%s task=%s status=%s", job_id, task.id, task.status)
        notify_task(
            job_id=job_id,
            task_id=task.id,
            status=task.status,
            image_url=task.image_url or '',
            error=task.error_message or '',
        )

    def run_forever(self, app: Any) -> None:
        """独立 worker 主循环：一次只执行一条任务。"""
        global_logger.info("🚀 持久任务队列 worker 已启动（单 worker 串行消费）")
        try:
            while not self._stop_event.is_set():
                task_id = self.run_once(app)
                if task_id is None:
                    self._stop_event.wait(self._poll_interval)
        except KeyboardInterrupt:
            global_logger.info("🛑 持久任务队列 worker 收到 KeyboardInterrupt")
        finally:
            global_logger.info("🛑 持久任务队列 worker 已退出")

    def _dispatch_task(self, task_id: str, app: Any) -> None:
        """按任务类型分派执行器；runner 内部负责 running/completed 迁移。"""
        from src.services.execution.task_dispatcher import TaskDispatcher
        from src.services.execution.runners.compiled_runner import CompiledTaskRunner
        from src.services.execution.runners.cloud_runner import CloudRunner
        from src.application.task.task_execution_context import TaskExecutionContext
        from src.services.workflow.template_engine import TemplateEngine
        from src.models.workflow_template import WorkflowTemplate

        task = db.session.get(TaskLog, task_id)
        if not task:
            global_logger.warning(f"⚠️ 队列任务 #{task_id} 不存在，跳过")
            return
        if TaskStateMachine.is_task_cancelled(task_id):
            global_logger.info(f"⏭️ 队列任务 #{task_id} 已取消，跳过")
            return

        params = json.loads(task.params) if isinstance(task.params, str) else (task.params or {})
        template_id = params.get('template_id')

        if task.engine_type == 'cloud':
            global_logger.info(f"☁️ 队列任务 #{task_id} 使用云端引擎执行")
            CloudRunner.execute(task_id, app)
            return

        gpu = self._pick_node(task)
        if gpu is None:
            raise RuntimeError("单机无可用执行节点（请检查 GPU/ComfyUI 配置）")

        if template_id:
            global_logger.info(f"🎯 队列任务 #{task_id} 使用模板模式执行（模板ID: {template_id}）")
            template = db.session.get(WorkflowTemplate, template_id)
            if not template:
                raise ValueError(f"模板不存在: {template_id}")

            image_bytes = None
            filename = None
            if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
                with open(task.uploaded_image_path, 'rb') as image_file:
                    image_bytes = image_file.read()
                filename = os.path.basename(task.uploaded_image_path)

            user_params = params.get('params', {})
            if filename:
                exposed_params = (
                    json.loads(template.exposed_params)
                    if isinstance(template.exposed_params, str)
                    else (template.exposed_params or [])
                )
                for param_def in exposed_params:
                    if isinstance(param_def, dict) and param_def.get('type') == 'image_upload':
                        param_key = param_def.get('key')
                        if param_key:
                            user_params[param_key] = filename

            workflow = TemplateEngine.generate_workflow(template, user_params)
            context = TaskExecutionContext(
                task_id=task_id,
                workflow=workflow,
                target_server=gpu.url,
                app=app,
                progress_dict=TaskDispatcher.TASK_PROGRESS,
                template_id=template_id,
                image_bytes=image_bytes,
                filename=filename,
            )
            CompiledTaskRunner.execute(context)

            if task.uploaded_image_path and os.path.exists(task.uploaded_image_path):
                try:
                    os.remove(task.uploaded_image_path)
                except Exception as exc:
                    global_logger.warning(f"⚠️ 清理临时图片失败: {exc}")
        else:
            global_logger.info(f"🔧 队列任务 #{task_id} 使用遗留模式执行（类型: {task.task_type}）")
            TaskDispatcher.dispatch_and_execute(task_id, gpu.url)

    @staticmethod
    def _pick_node(task: TaskLog) -> Any:
        """单机选点：指定 id 优先，否则首个同引擎活跃节点。"""
        from src.models.config_model import GPUConfig

        if task.gpu_id and task.gpu_id > 0:
            return db.session.get(GPUConfig, task.gpu_id)
        return GPUConfig.query.filter_by(is_active=True, engine_type=task.engine_type).first()
