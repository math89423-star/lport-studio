"""L3 执行持久化层单元测试

覆盖：
- 模型构造 / to_dict()
- 状态枚举值
- ExecutionRepository 全部 CRUD + 状态转换
- 整合：3 节点成功/失败/取消流程
- Compiler 合规：runner 源码不含 task.status = 直接赋值
- CloudEngineError → node_runs 错误映射
"""

import json
import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from src.models.execution_models import (
    ExecutionEvent,
    NodeRun,
    NodeRunStatus,
    WorkflowRun,
    WorkflowRunStatus,
)
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.infrastructure.http import CloudEngineError, ErrorCode


# =============================================================================
# Helpers
# =============================================================================

def _sample_nodes():
    return [
        {"id": "node-1", "type": "text_source"},
        {"id": "node-2", "type": "image_filter"},
        {"id": "node-3", "type": "image_output"},
    ]


def _sample_edges():
    return [
        {"from": "node-1", "to": "node-2"},
        {"from": "node-2", "to": "node-3"},
    ]


# =============================================================================
# Model + Enum tests
# =============================================================================

class TestWorkflowRunModel:
    def test_construction_defaults(self, app_ctx):
        from src.core.extensions import db
        run = WorkflowRun(nodes_json="[]", edges_json="[]")
        db.session.add(run)
        db.session.flush()
        assert run.status == WorkflowRunStatus.QUEUED.value
        assert run.id is not None
        assert len(run.id) == 36

    def test_to_dict(self, app_ctx):
        from src.core.extensions import db
        run = WorkflowRun(
            nodes_json=json.dumps(_sample_nodes()),
            edges_json=json.dumps(_sample_edges()),
        )
        db.session.add(run)
        db.session.flush()
        d = run.to_dict()
        assert d['status'] == 'queued'
        assert isinstance(d['nodes_json'], list)
        assert len(d['nodes_json']) == 3
        assert d['started_at'] is None


class TestNodeRunModel:
    def test_construction_defaults(self, app_ctx):
        from src.core.extensions import db
        nr = NodeRun(
            workflow_run_id="fake-run-id",
            node_id="n1",
            node_type="text_source",
        )
        db.session.add(nr)
        db.session.flush()
        assert nr.status == NodeRunStatus.QUEUED.value
        assert nr.attempt == 1

    def test_to_dict(self, app_ctx):
        nr = NodeRun(
            workflow_run_id="fake-run-id",
            node_id="n1",
            node_type="text_source",
            output_snapshot=json.dumps({"text": "hello"}),
        )
        d = nr.to_dict()
        assert d['node_id'] == 'n1'
        assert isinstance(d['output_snapshot'], dict)
        assert d['output_snapshot']['text'] == 'hello'


class TestExecutionEventModel:
    def test_construction(self, app_ctx):
        evt = ExecutionEvent(
            workflow_run_id="fake-run-id",
            node_run_id="fake-nr-id",
            event_type="node_started",
            payload=json.dumps({"key": "val"}),
        )
        assert evt.event_type == "node_started"

    def test_to_dict(self, app_ctx):
        evt = ExecutionEvent(
            workflow_run_id="fake-run-id",
            event_type="run_completed",
            payload=None,
        )
        d = evt.to_dict()
        assert d['event_type'] == 'run_completed'
        assert d['payload'] is None


class TestStatusEnums:
    def test_workflow_run_status_values(self):
        values = {s.value for s in WorkflowRunStatus}
        assert values == {'queued', 'running', 'completed', 'failed', 'cancelled'}

    def test_node_run_status_values(self):
        values = {s.value for s in NodeRunStatus}
        assert values == {'queued', 'running', 'completed', 'failed', 'cancelled', 'skipped'}


# =============================================================================
# ExecutionRepository tests (with app context)
# =============================================================================

class TestExecutionRepository:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_create_workflow_run(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        assert run.id is not None
        assert run.status == WorkflowRunStatus.QUEUED.value

        # 验证 node_runs 已创建
        node_runs = repo.get_node_runs(run.id)
        assert len(node_runs) == 3
        for nr in node_runs:
            assert nr.status == NodeRunStatus.QUEUED.value

        # 验证 execution_events 已创建
        events = repo.get_events(run.id)
        assert len(events) >= 4  # run_created + 3 node_queued

    def test_transition_run_status(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        assert repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)
        assert repo.transition_run_status(run.id, WorkflowRunStatus.COMPLETED)

        updated = repo.get_workflow_run(run.id)
        assert updated.status == WorkflowRunStatus.COMPLETED.value
        assert updated.started_at is not None
        assert updated.completed_at is not None

    def test_start_node(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        node_runs = repo.get_node_runs(run.id)
        nr_id = node_runs[0].id

        assert repo.start_node(nr_id)
        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.RUNNING.value
        assert nr.started_at is not None

    def test_complete_node(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        node_runs = repo.get_node_runs(run.id)
        nr_id = node_runs[1].id  # node-2

        repo.start_node(nr_id)
        output = {"image_url": "/output/test.png", "width": 512}
        assert repo.complete_node(nr_id, output_snapshot=output)

        nr = repo.get_node_runs(run.id)[1]
        assert nr.status == NodeRunStatus.COMPLETED.value
        assert json.loads(nr.output_snapshot) == output
        assert nr.completed_at is not None

    def test_fail_node_with_error_code(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        node_runs = repo.get_node_runs(run.id)
        nr_id = node_runs[0].id

        repo.start_node(nr_id)
        assert repo.fail_node(nr_id, error_code="AUTH_ERROR",
                              failure_reason="API key invalid", retryable=False)

        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.FAILED.value
        assert nr.error_code == "AUTH_ERROR"
        assert nr.failure_reason == "API key invalid"
        assert nr.retryable is False

    def test_fail_node_retryable(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        node_runs = repo.get_node_runs(run.id)
        nr_id = node_runs[1].id

        repo.start_node(nr_id)
        assert repo.fail_node(nr_id, error_code="RATE_LIMITED",
                              failure_reason="Too many requests", retryable=True)

        nr = repo.get_node_runs(run.id)[1]
        assert nr.retryable is True

    def test_skip_node(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        node_runs = repo.get_node_runs(run.id)
        nr_id = node_runs[2].id  # node-3, still queued

        assert repo.skip_node(nr_id, reason="Upstream failure")
        nr = repo.get_node_runs(run.id)[2]
        assert nr.status == NodeRunStatus.SKIPPED.value

    def test_cancel_workflow_run(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        # Start first node
        node_runs = repo.get_node_runs(run.id)
        repo.start_node(node_runs[0].id)

        assert repo.cancel_workflow_run(run.id)

        updated = repo.get_workflow_run(run.id)
        assert updated.status == WorkflowRunStatus.CANCELLED.value

        # running node stays running, queued nodes → skipped
        nrs = repo.get_node_runs(run.id)
        assert nrs[0].status == NodeRunStatus.RUNNING.value  # already started
        assert nrs[1].status == NodeRunStatus.SKIPPED.value
        assert nrs[2].status == NodeRunStatus.SKIPPED.value

    def test_is_cancelled(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        assert repo.is_cancelled(run.id) is False
        repo.cancel_workflow_run(run.id)
        assert repo.is_cancelled(run.id) is True

    def test_is_cancelled_nonexistent(self, app_ctx, repo):
        assert repo.is_cancelled("nonexistent-id") is False

    def test_add_custom_event(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        evt = repo.add_event(run.id, None, "custom_event", {"key": "val"})
        assert evt.id is not None
        assert evt.event_type == "custom_event"

    def test_get_workflow_run_not_found(self, app_ctx, repo):
        assert repo.get_workflow_run("nonexistent") is None


# =============================================================================
# CloudEngineError → node_runs 错误映射测试
# =============================================================================

class TestCloudEngineErrorMapping:
    """验证 CloudEngineError 的结构化字段正确写入 NodeRun。"""

    def test_auth_error_mapping(self, app_ctx):
        repo = ExecutionRepository()
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nr = repo.get_node_runs(run.id)[0]
        repo.start_node(nr.id)

        err = CloudEngineError("GptImageProvider", ErrorCode.AUTH_ERROR, "bad key",
                               status_code=401)
        repo.fail_node(nr.id, error_code=err.code.value,
                       failure_reason=str(err), retryable=err.retryable)

        updated = repo.get_node_runs(run.id)[0]
        assert updated.error_code == "AUTH_ERROR"
        assert updated.retryable is False
        assert "bad key" in updated.failure_reason

    def test_rate_limited_mapping(self, app_ctx):
        repo = ExecutionRepository()
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nr = repo.get_node_runs(run.id)[0]
        repo.start_node(nr.id)

        err = CloudEngineError("GptImageProvider", ErrorCode.RATE_LIMITED, "too fast",
                               status_code=429)
        repo.fail_node(nr.id, error_code=err.code.value,
                       failure_reason=str(err), retryable=err.retryable)

        updated = repo.get_node_runs(run.id)[0]
        assert updated.error_code == "RATE_LIMITED"
        assert updated.retryable is True

    def test_provider_5xx_mapping(self, app_ctx):
        repo = ExecutionRepository()
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nr = repo.get_node_runs(run.id)[0]
        repo.start_node(nr.id)

        err = CloudEngineError("FluxProvider", ErrorCode.PROVIDER_5XX, "server error",
                               status_code=502)
        repo.fail_node(nr.id, error_code=err.code.value,
                       failure_reason=str(err), retryable=err.retryable)

        updated = repo.get_node_runs(run.id)[0]
        assert updated.error_code == "PROVIDER_5XX"
        assert updated.retryable is True

    def test_cdn_html_mapping(self, app_ctx):
        repo = ExecutionRepository()
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nr = repo.get_node_runs(run.id)[0]
        repo.start_node(nr.id)

        err = CloudEngineError("GptImageProvider", ErrorCode.CDN_HTML_RESPONSE,
                               "CDN error page detected")
        repo.fail_node(nr.id, error_code=err.code.value,
                       failure_reason=str(err), retryable=err.retryable)

        updated = repo.get_node_runs(run.id)[0]
        assert updated.error_code == "CDN_HTML_RESPONSE"
        assert updated.retryable is False


# =============================================================================
# 整合测试：模拟 ExecutePipelineUseCase 执行流程
# =============================================================================

class TestPipelineExecutionFlow:
    """模拟 ExecutePipelineUseCase 的执行流程，验证完整持久化。"""

    def test_three_node_success_flow(self, app_ctx):
        """3 节点全部成功 → workflow_run completed + 3 node_runs completed + events"""
        repo = ExecutionRepository()
        nodes = _sample_nodes()
        edges = _sample_edges()

        # Phase: 创建 run
        run = repo.create_workflow_run(nodes, edges)
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        node_runs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in node_runs}

        # 模拟执行 3 节点
        execution_order = ["node-1", "node-2", "node-3"]
        for node_id in execution_order:
            nr_id = nr_map[node_id]
            repo.start_node(nr_id)
            output = {f"output_from_{node_id}": True}
            repo.complete_node(nr_id, output_snapshot=output)

        repo.transition_run_status(run.id, WorkflowRunStatus.COMPLETED)

        # 断言
        updated_run = repo.get_workflow_run(run.id)
        assert updated_run.status == WorkflowRunStatus.COMPLETED.value
        assert updated_run.started_at is not None
        assert updated_run.completed_at is not None

        nrs_list = repo.get_node_runs(run.id)
        assert len(nrs_list) == 3
        for nr in nrs_list:
            assert nr.status == NodeRunStatus.COMPLETED.value, f"{nr.node_id} should be completed"
            assert nr.started_at is not None
            assert nr.completed_at is not None
            assert nr.output_snapshot is not None

        events = repo.get_events(run.id)
        event_types = [e.event_type for e in events]
        assert 'run_created' in event_types
        assert 'run_running' in event_types
        assert 'run_completed' in event_types
        assert event_types.count('node_started') == 3
        assert event_types.count('node_completed') == 3

    def test_node_two_failure_blocks_remaining(self, app_ctx):
        """第 2 个节点失败 → node-1 completed, node-2 failed, node-3 skipped"""
        repo = ExecutionRepository()
        nodes = _sample_nodes()
        edges = _sample_edges()

        run = repo.create_workflow_run(nodes, edges)
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        node_runs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in node_runs}

        # node-1: success
        repo.start_node(nr_map["node-1"])
        repo.complete_node(nr_map["node-1"], {"result": "ok"})

        # node-2: fail
        repo.start_node(nr_map["node-2"])
        repo.fail_node(nr_map["node-2"], error_code="TIMEOUT",
                       failure_reason="Request timed out", retryable=True)

        # node-3: skipped
        repo.skip_node(nr_map["node-3"], reason="Upstream node node-2 failed")

        repo.transition_run_status(run.id, WorkflowRunStatus.FAILED)

        # 断言（按 node_id 查找，避免 UUID 排序不确定）
        nrs = {nr.node_id: nr for nr in repo.get_node_runs(run.id)}
        assert nrs["node-1"].status == NodeRunStatus.COMPLETED.value
        assert nrs["node-2"].status == NodeRunStatus.FAILED.value
        assert nrs["node-2"].error_code == "TIMEOUT"
        assert nrs["node-2"].failure_reason == "Request timed out"
        assert nrs["node-2"].retryable is True
        assert nrs["node-3"].status == NodeRunStatus.SKIPPED.value

        updated_run = repo.get_workflow_run(run.id)
        assert updated_run.status == WorkflowRunStatus.FAILED.value

    def test_mid_execution_cancel(self, app_ctx):
        """执行中途取消 → 当前节点不受影响，后续节点全部 skipped"""
        repo = ExecutionRepository()
        nodes = _sample_nodes()
        edges = _sample_edges()

        run = repo.create_workflow_run(nodes, edges)
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        node_runs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in node_runs}

        # node-1: success
        repo.start_node(nr_map["node-1"])
        repo.complete_node(nr_map["node-1"], {"result": "ok"})

        # 在 node-2 执行前取消
        assert repo.cancel_workflow_run(run.id)

        # 应该在取消检查时跳过 node-2 和 node-3
        # node-2 and node-3 were queued → should be skipped by cancel
        nrs = {nr.node_id: nr for nr in repo.get_node_runs(run.id)}
        assert nrs["node-1"].status == NodeRunStatus.COMPLETED.value  # already done
        assert nrs["node-2"].status == NodeRunStatus.SKIPPED.value    # cancelled before start
        assert nrs["node-3"].status == NodeRunStatus.SKIPPED.value    # cancelled before start

        updated_run = repo.get_workflow_run(run.id)
        assert updated_run.status == WorkflowRunStatus.CANCELLED.value


# =============================================================================
# Runner 合规测试（源码检查）
# =============================================================================

class TestRunnerCompliance:
    """验收：Runner 源码不含 task.status = 直接赋值（允许 == 比较）。"""

    # 匹配直接赋值（=）但不匹配比较（==）
    _ASSIGN_PATTERN = __import__('re').compile(r'(?<![=!<>])\btask\.status\s*=\s*(?!=)')

    @classmethod
    def _has_direct_status_assign(cls, source: str) -> bool:
        return bool(cls._ASSIGN_PATTERN.search(source))

    def test_cloud_runner_no_direct_status_write(self):
        import inspect
        from src.services.execution.runners import cloud_runner as mod
        source = inspect.getsource(mod)
        assert not self._has_direct_status_assign(source), (
            "CloudRunner must not assign task.status directly"
        )

    def test_legacy_runner_no_direct_status_write(self):
        import inspect
        from src.services.execution.runners import legacy_runner as mod
        source = inspect.getsource(mod)
        assert not self._has_direct_status_assign(source), (
            "LegacyTaskRunner must not assign task.status directly"
        )

    def test_task_executor_no_direct_status_write(self):
        import inspect
        from src.application.task import task_executor_service as mod
        source = inspect.getsource(mod)
        assert not self._has_direct_status_assign(source), (
            "TaskExecutor must not assign task.status directly"
        )

    def test_task_scheduler_no_direct_status_write(self):
        # 单机裁定：TaskScheduler 已删，同等约束转到 SerialExecutor.submit
        import inspect
        from src.core import serial_executor
        source = inspect.getsource(serial_executor.SerialExecutor.submit)
        assert not self._has_direct_status_assign(source), (
            "SerialExecutor.submit must not assign task.status directly"
        )

    def test_compiled_runner_uses_state_machine(self):
        import inspect
        from src.services.execution.runners import compiled_runner as mod
        source = inspect.getsource(mod)
        assert 'TaskStateMachine' in source, (
            "CompiledTaskRunner should use TaskStateMachine"
        )
        assert not self._has_direct_status_assign(source), (
            "CompiledTaskRunner must not assign task.status directly"
        )


# =============================================================================
# conftest: 提供 app context fixture
# =============================================================================

@pytest.fixture(scope='function')
def app_ctx():
    """为每个测试提供独立 Flask 应用上下文，通过 DELETE 确保测试隔离。"""
    from src import create_app
    app = create_app()
    with app.app_context():
        db_obj = app.extensions['sqlalchemy']
        db_obj.create_all()
        yield
        # 通过 raw SQL 清理测试数据（绕过 ORM 缓存问题）
        from sqlalchemy import text
        try:
            db_obj.session.execute(text('DELETE FROM execution_events'))
            db_obj.session.execute(text('DELETE FROM node_runs'))
            db_obj.session.execute(text('DELETE FROM workflow_runs'))
            db_obj.session.commit()
        except Exception:
            db_obj.session.rollback()
