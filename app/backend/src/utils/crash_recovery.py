"""崩溃恢复 — 系统启动时清理异常关闭遗留的幽灵任务。

系统被强杀后，task_logs / workflow_runs / node_runs 中残留 running 状态，
内存调度器状态全部丢失，这些记录永远卡死。本模块在 create_app 时执行一次，
将它们标记为终态（failed/skipped）。

持久队列的 queued 任务不在这里取消：worker 启动后会把它们重新领走，
因此 queued 只回退为 pending。
"""

from datetime import datetime, timezone

from src.core.extensions import db
from src.utils.logger import global_logger

CRASH_MESSAGE = "系统异常关闭，任务中断"


def recover_crash_state(recover_tasks: bool = True) -> None:
    """系统启动时执行一次的崩溃恢复。

    Args:
        recover_tasks: 是否处理 task_logs。API 进程跳过，避免误伤仍在
            运行的独立队列 worker；worker 进程负责回收自己的任务。
    """
    now = datetime.now(timezone.utc)

    if recover_tasks:
        _recover_task_logs(now)

    _recover_workflow_runs(now)


def _recover_task_logs(now: datetime) -> None:
    from src.models.task_log import TaskLog

    running_tasks = TaskLog.query.filter_by(status='running').all()
    queued_tasks = TaskLog.query.filter_by(status='queued').all()

    if not running_tasks and not queued_tasks:
        return

    for task in running_tasks:
        task.status = 'failed'
        task.error_message = CRASH_MESSAGE
        task.completed_at = now
        if task.started_at:
            started_at = task.started_at.replace(tzinfo=timezone.utc) if task.started_at.tzinfo is None else task.started_at
            task.execution_time_ms = int((now - started_at).total_seconds() * 1000)

    for task in queued_tasks:
        task.status = 'pending'

    db.session.commit()
    global_logger.info(
        f"🛡️ 崩溃恢复 task_logs: running→failed={len(running_tasks)}, "
        f"queued→pending={len(queued_tasks)}"
    )


def _recover_workflow_runs(now: datetime):
    from src.models.execution_models import WorkflowRun, NodeRun, NodeRunStatus, WorkflowRunStatus

    # PAUSED 状态的 run 不回收——用户可能正在检查中间产物
    stuck_runs = WorkflowRun.query.filter_by(status=WorkflowRunStatus.RUNNING.value).all()
    paused_runs = WorkflowRun.query.filter_by(status=WorkflowRunStatus.PAUSED.value).all()

    if not stuck_runs and not paused_runs:
        return

    if paused_runs:
        global_logger.info(
            f"🛡️ 崩溃恢复: {len(paused_runs)} 个 PAUSED run 保留不回收"
        )

    if not stuck_runs:
        return

    stuck_run_ids = [r.id for r in stuck_runs]

    # 子节点: running→failed, queued→skipped
    running_nodes = NodeRun.query.filter(
        NodeRun.workflow_run_id.in_(stuck_run_ids),
        NodeRun.status == NodeRunStatus.RUNNING.value,
    ).all()
    queued_nodes = NodeRun.query.filter(
        NodeRun.workflow_run_id.in_(stuck_run_ids),
        NodeRun.status == NodeRunStatus.QUEUED.value,
    ).all()

    for nr in running_nodes:
        nr.status = NodeRunStatus.FAILED.value
        nr.failure_reason = CRASH_MESSAGE
        nr.completed_at = now

    for nr in queued_nodes:
        nr.status = NodeRunStatus.SKIPPED.value

    for run in stuck_runs:
        run.status = WorkflowRunStatus.FAILED.value
        run.completed_at = now

    db.session.commit()
    global_logger.info(
        f"🛡️ 崩溃恢复 workflow_runs: running→failed={len(stuck_runs)}, "
        f"node_runs: running→failed={len(running_nodes)}, queued→skipped={len(queued_nodes)}"
    )
