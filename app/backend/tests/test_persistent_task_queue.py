"""持久任务队列回归测试。

覆盖：提交只入队不执行、队列深度、worker 领取/执行、崩溃恢复不取消排队任务。
"""

from __future__ import annotations

import uuid

import pytest

from src.core.extensions import db
from src.core.persistent_task_queue import PersistentTaskQueue
from src.domain.task.value_objects.task_status import TaskStatus
from src.models.task_log import TaskLog
from src.utils.crash_recovery import recover_crash_state
from src.utils.task_state_machine import TaskStateMachine


@pytest.fixture(autouse=True)
def clean_task_logs(app_context):
    """测试库是共享 tmp SQLite；每个用例先清空 task_logs，避免跨用例抢单。"""
    TaskLog.query.delete()
    db.session.commit()
    yield


def _make_task(status: str = 'pending') -> TaskLog:
    return TaskLog(
        id=str(uuid.uuid4()),
        task_type='txt2img',
        engine_type='comfyui',
        original_prompt='[test] queue task',
        prompt='queue task',
        params='{}',
        workflow_data='{}',
        status=status,
        gpu_id=-1,
    )


def test_submit_queues_without_executing(app_context, monkeypatch):
    queue = PersistentTaskQueue()
    task = _make_task()
    db.session.add(task)
    db.session.commit()

    dispatched: list[str] = []
    monkeypatch.setattr(queue, '_dispatch_task', lambda task_id, app: dispatched.append(task_id))

    queue.submit(task.id)

    db.session.expire_all()
    stored = db.session.get(TaskLog, task.id)
    assert stored is not None
    assert stored.status == 'queued'
    assert dispatched == []


def test_queue_depth_counts_queued_tasks(app_context):
    queue = PersistentTaskQueue()
    task = _make_task()
    db.session.add(task)
    db.session.commit()

    queue.submit(task.id)
    depth = queue.get_queue_depth()

    assert depth['queued'] >= 1
    assert depth['running'] >= 0
    assert depth['total_workers'] == 1


def test_worker_claims_and_completes_task(app, app_context, monkeypatch):
    queue = PersistentTaskQueue()
    task = _make_task()
    db.session.add(task)
    db.session.commit()

    queue.submit(task.id)

    def fake_dispatch(task_id: str, _app) -> None:
        assert TaskStateMachine.transition_to_running(task_id)
        assert TaskStateMachine.transition_to_completed(task_id)

    monkeypatch.setattr(queue, '_dispatch_task', fake_dispatch)
    processed = queue.run_once(app)

    assert processed == task.id
    db.session.expire_all()
    stored = db.session.get(TaskLog, task.id)
    assert stored is not None
    assert stored.status == 'completed'


def test_claim_next_task_releases_transaction(app_context):
    """领取后必须提交，否则 runner 的 nested app context 会被行锁挡住。"""
    queue = PersistentTaskQueue()
    task = _make_task()
    task_id = task.id
    db.session.add(task)
    db.session.commit()
    queue.submit(task_id)

    claimed = queue.claim_next_task()

    # 注意：不要在这里再访问 task.id；commit 会过期对象，访问会重新开启事务。
    assert claimed == task_id
    assert db.session().in_transaction() is False


def test_task_status_accepts_queued():
    assert TaskStatus('queued') is TaskStatus.QUEUED
    assert TaskStatus.PENDING.can_transition_to(TaskStatus.QUEUED)
    assert TaskStatus.QUEUED.can_transition_to(TaskStatus.RUNNING)
    assert TaskStatus.QUEUED.is_active()


def test_task_list_can_query_queued(client, app_context):
    task = _make_task(status='queued')
    db.session.add(task)
    db.session.commit()

    response = client.get('/api/tasks/?status=queued&limit=5')

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['success'] is True
    assert [item['id'] for item in payload['data']] == [task.id]


def test_worker_skips_failure_when_task_cancelled_after_claim(app, app_context, monkeypatch):
    queue = PersistentTaskQueue()
    task = _make_task()
    db.session.add(task)
    db.session.commit()
    queue.submit(task.id)

    def cancel_then_raise(task_id: str, _app) -> None:
        assert TaskStateMachine.transition_to_cancelled(task_id, 'test cancel')
        raise RuntimeError('runner lost the race')

    monkeypatch.setattr(queue, '_dispatch_task', cancel_then_raise)
    processed = queue.run_once(app)

    assert processed == task.id
    db.session.expire_all()
    stored = db.session.get(TaskLog, task.id)
    assert stored is not None
    assert stored.is_deleted or stored.status == 'cancelled'


def test_crash_recovery_returns_queued_to_pending(app_context):
    task = _make_task(status='queued')
    db.session.add(task)
    db.session.commit()

    recover_crash_state(recover_tasks=True)

    db.session.expire_all()
    stored = db.session.get(TaskLog, task.id)
    assert stored is not None
    assert stored.status == 'pending'


def test_crash_recovery_skips_tasks_for_api_process(app_context):
    task = _make_task(status='queued')
    db.session.add(task)
    db.session.commit()

    recover_crash_state(recover_tasks=False)

    db.session.expire_all()
    stored = db.session.get(TaskLog, task.id)
    assert stored is not None
    assert stored.status == 'queued'
