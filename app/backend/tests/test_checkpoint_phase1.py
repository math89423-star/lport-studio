"""Phase 1+2 checkpoint 基础设施单元测试

覆盖:
- WorkflowRunStatus / NodeRunStatus 新增枚举值
- input_hash / output_hash 计算 (hash_service)
- ExecutionRepository checkpoint 方法 (complete_node_with_hash, find_valid_checkpoint, etc.)
- Breakpoint CRUD
- Run pause/resume 状态转换
- 缓存命中 / 失效流程
- 并发 revision 检查
"""

import json
import pytest

from src.models.execution_models import (
    Breakpoint,
    NodeRun,
    NodeRunStatus,
    WorkflowRun,
    WorkflowRunStatus,
)
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.utils.hash_service import (
    compute_input_hash,
    compute_output_hash,
    canonical_json,
    sha256_hex,
)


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
# 枚举值扩展测试
# =============================================================================

class TestExtendedStatusEnums:
    def test_workflow_run_status_includes_paused(self):
        values = {s.value for s in WorkflowRunStatus}
        assert 'paused' in values
        assert 'running' in values
        assert 'completed' in values
        assert 'failed' in values
        assert 'cancelled' in values
        assert 'queued' in values

    def test_terminal_statuses(self):
        terminal = WorkflowRunStatus.terminal_statuses()
        assert WorkflowRunStatus.COMPLETED in terminal
        assert WorkflowRunStatus.FAILED in terminal
        assert WorkflowRunStatus.CANCELLED in terminal
        assert WorkflowRunStatus.RUNNING not in terminal
        assert WorkflowRunStatus.PAUSED not in terminal

    def test_node_run_status_includes_new_states(self):
        values = {s.value for s in NodeRunStatus}
        assert 'paused' in values
        assert 'stale' in values
        assert 'edited' in values

    def test_reusable_statuses(self):
        reusable = NodeRunStatus.reusable_statuses()
        assert NodeRunStatus.COMPLETED in reusable
        assert NodeRunStatus.EDITED in reusable
        assert NodeRunStatus.FAILED not in reusable
        assert NodeRunStatus.STALE not in reusable
        assert NodeRunStatus.PAUSED not in reusable


# =============================================================================
# hash_service 测试
# =============================================================================

class TestHashService:
    def test_input_hash_stability(self):
        """相同输入产生相同 hash。"""
        h1 = compute_input_hash(
            node_id="n1", node_type="text_source",
            resolved_inputs={"text": "hello"},
            params={"seed": 42},
            upstream_hashes=[{"upstream_node_id": "n0", "output_hash": "abc123"}],
        )
        h2 = compute_input_hash(
            node_id="n1", node_type="text_source",
            resolved_inputs={"text": "hello"},
            params={"seed": 42},
            upstream_hashes=[{"upstream_node_id": "n0", "output_hash": "abc123"}],
        )
        assert h1 == h2
        assert len(h1) == 64

    def test_input_hash_changes_on_params(self):
        """参数变化导致 hash 变化。"""
        h1 = compute_input_hash("n1", "text_source", {}, {"seed": 42}, [])
        h2 = compute_input_hash("n1", "text_source", {}, {"seed": 99}, [])
        assert h1 != h2

    def test_input_hash_changes_on_upstream_hash(self):
        """上游 hash 变化导致下游 hash 变化。"""
        h1 = compute_input_hash("n2", "filter", {},
                                 {}, [{"upstream_node_id": "n1", "output_hash": "aaa"}])
        h2 = compute_input_hash("n2", "filter", {},
                                 {}, [{"upstream_node_id": "n1", "output_hash": "bbb"}])
        assert h1 != h2

    def test_input_hash_ignores_timestamp(self):
        """timestamp 字段不参与 hash。"""
        h1 = compute_input_hash("n1", "t", {"text": "x", "timestamp": 100}, {}, [])
        h2 = compute_input_hash("n1", "t", {"text": "x"}, {}, [])
        assert h1 == h2

    def test_input_hash_ignores_run_id(self):
        """run_id 不参与 hash。"""
        h1 = compute_input_hash("n1", "t", {"run_id": "run-1"}, {}, [])
        h2 = compute_input_hash("n1", "t", {}, {}, [])
        assert h1 == h2

    def test_output_hash_stability(self):
        """相同输出产生相同 hash。"""
        h1 = compute_output_hash({"result": "ok", "value": 42})
        h2 = compute_output_hash({"result": "ok", "value": 42})
        assert h1 == h2

    def test_output_hash_ignores_timestamp(self):
        """timestamp 不参与 output hash。"""
        h1 = compute_output_hash({"result": "ok", "duration": 100, "timestamp": "2024-01-01"})
        h2 = compute_output_hash({"result": "ok"})
        assert h1 == h2

    def test_canonical_json_key_order(self):
        """canonical_json 对 key 排序稳定。"""
        obj = {"z": 1, "a": 2, "m": 3}
        result = canonical_json(obj)
        assert result == '{"a":2,"m":3,"z":1}'

    def test_sha256_hex_format(self):
        h = sha256_hex(b"hello")
        assert len(h) == 64
        assert all(c in '0123456789abcdef' for c in h)


# =============================================================================
# ExecutionRepository checkpoint 扩展测试
# =============================================================================

class TestCheckpointRepository:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_complete_node_with_hash(self, app_ctx, repo):
        """complete_node_with_hash 保存 input_hash 和 output_hash。"""
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        nr_id = nrs[0].id

        repo.start_node(nr_id)
        output = {"text": "hello world"}
        ihash = "aa" * 32
        ohash = "bb" * 32
        assert repo.complete_node_with_hash(nr_id, output, ihash, ohash)

        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.COMPLETED.value
        assert nr.input_hash == ihash
        assert nr.output_hash == ohash
        assert json.loads(nr.output_snapshot) == output

    def test_find_valid_checkpoint_hit(self, app_ctx, repo):
        """相同 input_hash + completed 状态应该命中缓存。"""
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        nr_id = nrs[0].id

        repo.start_node(nr_id)
        repo.complete_node_with_hash(nr_id, {"text": "x"}, "hash_x", "ohash_x")

        cached = repo.find_valid_checkpoint(run.id, "node-1", "hash_x")
        assert cached is not None
        assert cached.input_hash == "hash_x"
        assert cached.status == NodeRunStatus.COMPLETED.value

    def test_find_valid_checkpoint_miss(self, app_ctx, repo):
        """不同 input_hash 不应该命中缓存。"""
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        nr_id = nrs[0].id

        repo.start_node(nr_id)
        repo.complete_node_with_hash(nr_id, {"text": "x"}, "hash_x", "ohash_x")

        cached = repo.find_valid_checkpoint(run.id, "node-1", "different_hash")
        assert cached is None

    def test_find_valid_checkpoint_excludes_failed(self, app_ctx, repo):
        """failed 状态不应该被缓存命中。"""
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        nr_id = nrs[0].id

        repo.start_node(nr_id)
        repo.fail_node(nr_id, error_code="ERR", failure_reason="test")

        cached = repo.find_valid_checkpoint(run.id, "node-1", "any_hash")
        assert cached is None

    def test_mark_node_paused(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.mark_node_paused(nrs[0].id)

        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.PAUSED.value

    def test_mark_node_stale(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node(nrs[0].id, {"x": 1})
        repo.mark_node_stale(nrs[0].id)

        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.STALE.value

    def test_mark_node_edited(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"x": 1}, "ih", "oh")
        repo.mark_node_edited(nrs[0].id, {"x": 2}, "ih2", "oh2")

        nr = repo.get_node_runs(run.id)[0]
        assert nr.status == NodeRunStatus.EDITED.value
        assert nr.input_hash == "ih2"
        assert json.loads(nr.output_snapshot) == {"x": 2}

    def test_mark_stale_downstream(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        # 全部完成
        for nid in ["node-1", "node-2", "node-3"]:
            repo.start_node(nr_map[nid])
            repo.complete_node(nr_map[nid], {"ok": True})

        # 标记 node-2 和 node-3 为 stale（模拟 node-1 编辑后的下游失效）
        count = repo.mark_stale_downstream(run.id, ["node-2", "node-3"])
        assert count == 2

        nrs2 = {nr.node_id: nr for nr in repo.get_node_runs(run.id)}
        assert nrs2["node-1"].status == NodeRunStatus.COMPLETED.value  # 未受影响的节点
        assert nrs2["node-2"].status == NodeRunStatus.STALE.value
        assert nrs2["node-3"].status == NodeRunStatus.STALE.value

    def test_mark_run_paused(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)
        repo.mark_run_paused(run.id, "node-2", "user_manual")

        updated = repo.get_workflow_run(run.id)
        assert updated.status == WorkflowRunStatus.PAUSED.value
        assert updated.paused_at_node_id == "node-2"
        assert updated.pause_reason == "user_manual"
        assert updated.revision == 1

    def test_mark_run_resuming(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)
        repo.mark_run_paused(run.id, "node-2")

        assert repo.mark_run_resuming(run.id)
        updated = repo.get_workflow_run(run.id)
        assert updated.status == WorkflowRunStatus.RUNNING.value
        assert updated.paused_at_node_id is None
        assert updated.pause_reason is None

    def test_mark_run_resuming_rejects_non_paused(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        assert not repo.mark_run_resuming(run.id)  # status is 'queued', not 'paused'

    def test_revision_increment(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        assert run.revision == 0

        assert repo.increment_revision(run.id) == 1
        assert repo.increment_revision(run.id) == 2

        updated = repo.get_workflow_run(run.id)
        assert updated.revision == 2


# =============================================================================
# Breakpoint CRUD 测试
# =============================================================================

class TestBreakpointCRUD:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_create_breakpoint(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        bp = repo.create_breakpoint(run.id, "node-2")

        assert bp.id is not None
        assert bp.run_id == run.id
        assert bp.node_id == "node-2"
        assert bp.active is True
        assert bp.source == "user_manual"
        assert bp.gate_policy == "global_barrier"

    def test_get_breakpoints(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.create_breakpoint(run.id, "node-1")
        repo.create_breakpoint(run.id, "node-2")

        bps = repo.get_breakpoints(run.id)
        assert len(bps) == 2
        assert {bp.node_id for bp in bps} == {"node-1", "node-2"}

    def test_deactivate_breakpoint(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        bp = repo.create_breakpoint(run.id, "node-2")

        assert repo.deactivate_breakpoint(bp.id)

        bps = repo.get_breakpoints(run.id)
        assert len(bps) == 0  # deactivated breakpoints not returned

    def test_get_active_breakpoints_for_node(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.create_breakpoint(run.id, "node-1")
        repo.create_breakpoint(run.id, "node-2")

        bps = repo.get_active_breakpoints_for_node(run.id, "node-1")
        assert len(bps) == 1
        assert bps[0].node_id == "node-1"

        bps = repo.get_active_breakpoints_for_node(run.id, "node-3")
        assert len(bps) == 0

    def test_node_requested_breakpoint(self, app_ctx, repo):
        """模拟 Node R ambiguous 自动断点。"""
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        bp = repo.create_breakpoint(run.id, "n4_external_asset_resolver",
                                     source="node_requested")
        assert bp.source == "node_requested"


# =============================================================================
# 整合测试: pause → resume 流程
# =============================================================================

class TestPauseResumeFlow:
    """验证完整的暂停→续跑流程。"""

    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_full_pause_resume_sequence(self, app_ctx, repo):
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        # node-1 完成 + checkpoint
        repo.start_node(nr_map["node-1"])
        repo.complete_node_with_hash(
            nr_map["node-1"], {"text": "hello"},
            input_hash="h1", output_hash="oh1",
        )

        # 在 node-2 处设置断点
        repo.create_breakpoint(run.id, "node-2")

        # node-2 完成后暂停
        repo.start_node(nr_map["node-2"])
        repo.complete_node_with_hash(
            nr_map["node-2"], {"filtered": True},
            input_hash="h2", output_hash="oh2",
        )
        repo.mark_run_paused(run.id, "node-2", "user_manual")

        # 验证暂停状态
        run_state = repo.get_workflow_run(run.id)
        assert run_state.status == WorkflowRunStatus.PAUSED.value
        assert run_state.paused_at_node_id == "node-2"

        # node-3 仍然是 queued
        nrs2 = repo.get_node_runs(run.id)
        nrs_by_id = {nr.node_id: nr for nr in nrs2}
        assert nrs_by_id["node-1"].status == NodeRunStatus.COMPLETED.value
        assert nrs_by_id["node-2"].status == NodeRunStatus.COMPLETED.value
        assert nrs_by_id["node-3"].status == NodeRunStatus.QUEUED.value

        # Resume
        repo.mark_run_resuming(run.id)
        run_state2 = repo.get_workflow_run(run.id)
        assert run_state2.status == WorkflowRunStatus.RUNNING.value

        # node-3 执行
        repo.start_node(nr_map["node-3"])
        repo.complete_node_with_hash(
            nr_map["node-3"], {"image": "output.png"},
            input_hash="h3", output_hash="oh3",
        )
        repo.transition_run_status(run.id, WorkflowRunStatus.COMPLETED)

        # 验证完成状态
        final = repo.get_workflow_run(run.id)
        assert final.status == WorkflowRunStatus.COMPLETED.value


# =============================================================================
# Phase 5: control_request / node_requested 断点测试
# =============================================================================

class TestControlRequestBreakpoint:
    """验证节点通过 control_request 输出请求暂停的语义。"""

    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_control_request_creates_breakpoint(self, app_ctx, repo):
        """节点输出包含 control_request.request_pause=true → 自动创建 node_requested 断点并暂停。"""
        from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
        from src.infrastructure.persistence.repositories.plugin_repository_impl import (
            InMemoryPluginRepository,
        )

        plugin_repo = InMemoryPluginRepository()
        uc = ExecutePipelineUseCase(plugin_repo, repo)

        # 验证 _check_pause_condition 方法
        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        # 模拟节点输出包含 control_request（如 Node R ambiguous）
        output = {
            "resolved_anchors": [],
            "resolution_ui_states": [{"display_status": "ambiguous"}],
            "control_request": {
                "request_pause": True,
                "reason": "ambiguous_resolution",
                "ui_panel": "candidate_selection",
            },
        }

        result = uc._check_pause_condition(run.id, "node-2", output)
        assert result is not None
        assert "node_requested" in result
        assert "ambiguous_resolution" in result

        # 验证自动创建的断点
        bps = repo.get_active_breakpoints_for_node(run.id, "node-2")
        assert len(bps) == 1
        assert bps[0].source == "node_requested"
        assert bps[0].active is True

    def test_no_pause_without_control_request(self, app_ctx, repo):
        """普通输出不触发暂停。"""
        from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
        from src.infrastructure.persistence.repositories.plugin_repository_impl import (
            InMemoryPluginRepository,
        )

        plugin_repo = InMemoryPluginRepository()
        uc = ExecutePipelineUseCase(plugin_repo, repo)

        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())

        output = {"result": "ok", "text": "hello"}

        result = uc._check_pause_condition(run.id, "node-2", output)
        assert result is None

    def test_control_request_pause_reason_preserved(self, app_ctx, repo):
        """验证 mark_run_paused 记录正确的 pause_reason。"""
        from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
        from src.infrastructure.persistence.repositories.plugin_repository_impl import (
            InMemoryPluginRepository,
        )

        plugin_repo = InMemoryPluginRepository()
        uc = ExecutePipelineUseCase(plugin_repo, repo)

        run = repo.create_workflow_run(_sample_nodes(), _sample_edges())
        repo.transition_run_status(run.id, WorkflowRunStatus.RUNNING)

        output = {
            "control_request": {
                "request_pause": True,
                "reason": "ambiguous_resolution",
                "ui_panel": "candidate_selection",
            },
        }

        pause_reason = uc._check_pause_condition(run.id, "node-1", output)
        assert pause_reason == "node_requested:ambiguous_resolution"

        # 模拟完整暂停流程
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}
        repo.mark_node_paused(nr_map["node-1"])
        repo.mark_run_paused(run.id, paused_at_node_id="node-1",
                            pause_reason=pause_reason)

        updated = repo.get_workflow_run(run.id)
        assert updated.status == WorkflowRunStatus.PAUSED.value
        assert updated.pause_reason == "node_requested:ambiguous_resolution"
        assert updated.paused_at_node_id == "node-1"


# =============================================================================
# conftest: 提供 app context fixture
# =============================================================================

@pytest.fixture(scope='session')
def _app_session():
    """Session-scoped Flask app — 只创建一次，避免重复加载插件。"""
    from src import create_app
    app = create_app()
    with app.app_context():
        yield app


@pytest.fixture(scope='function')
def app_ctx(_app_session):
    """Per-test 隔离：每个测试独立清理 execution 表数据。"""
    app = _app_session
    with app.app_context():
        yield
        # 清理测试数据（保留表结构）
        from sqlalchemy import text
        db_obj = app.extensions['sqlalchemy']
        try:
            db_obj.session.execute(text('DELETE FROM breakpoints'))
            db_obj.session.execute(text('DELETE FROM execution_events'))
            db_obj.session.execute(text('DELETE FROM node_runs'))
            db_obj.session.execute(text('DELETE FROM workflow_runs'))
            db_obj.session.commit()
        except Exception:
            db_obj.session.rollback()
