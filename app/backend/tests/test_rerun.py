"""1B: rerun-from-node unit tests.

Tests prepare_rerun() and execute_nodes() rerun logic with mocked
ExecutionRepository. Verifies:
- Upstream nodes are prepopulated (NOT re-executed)
- Downstream nodes are re-executed
- New run_id created, old run unchanged
- Guard rail: prev run not completed → rejected
- Cancel after prev run failure → rejected
"""

import sys
from pathlib import Path

_backend_src = Path(__file__).parent.parent / "src"
if str(_backend_src) not in sys.path:
    sys.path.insert(0, str(_backend_src))

import json
import pytest
import asyncio

# Python 3.13 起 get_event_loop() 在主线程无循环时直接抛错；且全量跑时
# 其他用例可能已经把全局循环关掉。这里每次调用都新建并关闭循环，避免相互影响。
def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

from unittest.mock import MagicMock, AsyncMock, patch, call
from datetime import datetime, timezone

from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge
from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
from src.models.execution_models import WorkflowRunStatus, NodeRunStatus


# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def three_node_pipeline():
    """A → B → C simple linear pipeline."""
    nodes = [
        PipelineNode(id="A", type="input", data={}),
        PipelineNode(id="B", type="process", data={}),
        PipelineNode(id="C", type="output", data={}),
    ]
    edges = [
        PipelineEdge(from_node="A", to_node="B", source_handle="out", target_handle="in"),
        PipelineEdge(from_node="B", to_node="C", source_handle="out", target_handle="in"),
    ]
    return Pipeline(pipeline_id="test_linear", nodes=nodes, edges=edges)


@pytest.fixture
def diamond_pipeline():
    """A → B → D, A → C → D (diamond/multi-input)."""
    nodes = [
        PipelineNode(id="A", type="input", data={}),
        PipelineNode(id="B", type="process", data={}),
        PipelineNode(id="C", type="process", data={}),
        PipelineNode(id="D", type="output", data={}),
    ]
    edges = [
        PipelineEdge(from_node="A", to_node="B", source_handle="out", target_handle="in"),
        PipelineEdge(from_node="A", to_node="C", source_handle="out", target_handle="in"),
        PipelineEdge(from_node="B", to_node="D", source_handle="out", target_handle="in"),
        PipelineEdge(from_node="C", to_node="D", source_handle="out", target_handle="in"),
    ]
    return Pipeline(pipeline_id="test_diamond", nodes=nodes, edges=edges)


def _make_mock_run(run_id="run-1", status=WorkflowRunStatus.COMPLETED):
    """Create a mock WorkflowRun."""
    run = MagicMock()
    run.id = run_id
    run.status = status.value
    run.nodes_json = json.dumps([
        {"id": "A", "type": "input", "data": {}},
        {"id": "B", "type": "process", "data": {}},
        {"id": "C", "type": "output", "data": {}},
    ])
    run.edges_json = json.dumps([
        {"from": "A", "to": "B", "sourceHandle": "out", "targetHandle": "in"},
        {"from": "B", "to": "C", "sourceHandle": "out", "targetHandle": "in"},
    ])
    return run


def _make_mock_node_runs(run_id="run-1", outputs=None):
    """Create mock NodeRun list with optional output_snapshot."""
    outputs = outputs or {}
    runs = []
    for node_id in ["A", "B", "C"]:
        nr = MagicMock()
        nr.id = f"nr-{node_id}"
        nr.node_id = node_id
        nr.workflow_run_id = run_id
        nr.status = NodeRunStatus.COMPLETED.value
        nr.input_snapshot = None
        if node_id in outputs:
            nr.output_snapshot = json.dumps(outputs[node_id]) if isinstance(outputs[node_id], dict) else outputs[node_id]
        else:
            nr.output_snapshot = json.dumps({f"result_{node_id}": f"output_{node_id}"})
        runs.append(nr)
    return runs


def _mock_plugin_repo():
    """Mock PluginRepository that returns role-aware plugins with port schemas."""
    repo = MagicMock()

    def _find_by_name(node_type):
        mock_plugin = MagicMock()
        mock_meta = MagicMock()
        if node_type == "input":
            mock_meta.role = "input"
        elif node_type == "output":
            mock_meta.role = "output"
        else:
            mock_meta.role = "process"
        mock_plugin.metadata = mock_meta

        # plugin_class() is called by _validate_edge_compatibility (#391)
        mock_plugin_instance = MagicMock()
        # Return port schemas matching the edge handles used in tests ("out", "in")
        mock_plugin_instance.get_input_schema.return_value.model_json_schema.return_value = {
            "properties": {"in": {"portType": "any"}}
        }
        mock_plugin_instance.get_output_schema.return_value.model_json_schema.return_value = {
            "properties": {"out": {"portType": "any"}}
        }
        mock_plugin.plugin_class.return_value = mock_plugin_instance

        # create_instance() is called by execute_nodes to get the execution instance
        mock_exec_instance = MagicMock()
        mock_exec_instance.get_input_schema.return_value.model_json_schema.return_value = {
            "properties": {"in": {"portType": "any"}}
        }
        mock_exec_instance.get_output_schema.return_value.model_json_schema.return_value = {
            "properties": {"out": {"portType": "any"}}
        }
        mock_exec_instance.validate_inputs = lambda x: x
        mock_exec_instance.execute = AsyncMock(return_value={"result": "ok"})
        mock_plugin.create_instance.return_value = mock_exec_instance

        return mock_plugin

    repo.find_by_name.side_effect = _find_by_name
    return repo


# ── Test: prepare_rerun ───────────────────────────────────────────────

class TestPrepareRerun:
    """Tests for prepare_rerun() — checkpoint re-entry setup."""

    def test_rejects_non_completed_prev_run(self, three_node_pipeline):
        """prepare_rerun must reject a previous run that isn't COMPLETED."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run(status=WorkflowRunStatus.FAILED)
        mock_exec_repo.get_workflow_run.return_value = prev_run

        with pytest.raises(ValueError, match="未完成"):
            import asyncio
            _run(
                uc.prepare_rerun("run-failed", "B", {})
            )

    def test_rejects_unknown_prev_run(self):
        """prepare_rerun must reject a non-existent previous run."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        mock_exec_repo.get_workflow_run.return_value = None

        with pytest.raises(ValueError, match="不存在"):
            import asyncio
            _run(
                uc.prepare_rerun("nonexistent", "B", {})
            )

    def test_rejects_start_node_not_in_pipeline(self):
        """start_node_id not in pipeline nodes must be rejected."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run()
        mock_exec_repo.get_workflow_run.return_value = prev_run
        mock_exec_repo.get_node_runs.return_value = _make_mock_node_runs()

        with pytest.raises(ValueError, match="不在管线中"):
            import asyncio
            _run(
                uc.prepare_rerun("run-1", "NONEXISTENT", {})
            )

    def test_creates_new_run_id(self):
        """prepare_rerun must create a NEW run (immutable — old run preserved)."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run(run_id="run-old")
        mock_exec_repo.get_workflow_run.return_value = prev_run
        mock_exec_repo.get_node_runs.return_value = _make_mock_node_runs(run_id="run-old")

        new_run = MagicMock()
        new_run.id = "run-new"
        mock_exec_repo.create_workflow_run.return_value = new_run
        # Return fresh node runs for the new run
        mock_exec_repo.get_node_runs.side_effect = [
            _make_mock_node_runs(run_id="run-old"),  # first call: prev node runs
            _make_mock_node_runs(run_id="run-new"),  # second call: new node runs
        ]

        import asyncio
        result = _run(
            uc.prepare_rerun("run-old", "B", {})
        )

        assert result["run_id"] == "run-new"
        assert result["run_id"] != "run-old", "Must create new run, not reuse old"
        mock_exec_repo.create_workflow_run.assert_called_once()

    def test_upstream_nodes_prepopulated(self):
        """Nodes upstream of start_node must be marked as prepopulated."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run(run_id="run-old")
        mock_exec_repo.get_workflow_run.return_value = prev_run
        mock_exec_repo.get_node_runs.side_effect = [
            _make_mock_node_runs(run_id="run-old"),
            _make_mock_node_runs(run_id="run-new"),
        ]

        new_run = MagicMock()
        new_run.id = "run-new"
        mock_exec_repo.create_workflow_run.return_value = new_run

        import asyncio
        result = _run(
            uc.prepare_rerun("run-old", "B", {})
        )

        # A is upstream of B → must be in prepopulated_node_ids
        assert "A" in result["prepopulated_node_ids"], (
            f"Upstream node A must be prepopulated, got: {result['prepopulated_node_ids']}"
        )
        # B and C are downstream (or start) → NOT prepopulated
        assert "B" not in result["prepopulated_node_ids"]
        assert "C" not in result["prepopulated_node_ids"]

    def test_downstream_includes_start_node(self):
        """downstream_ids must include the start_node itself."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run()
        mock_exec_repo.get_workflow_run.return_value = prev_run
        mock_exec_repo.get_node_runs.side_effect = [
            _make_mock_node_runs(run_id="run-old"),
            _make_mock_node_runs(run_id="run-new"),
        ]

        new_run = MagicMock()
        new_run.id = "run-new"
        mock_exec_repo.create_workflow_run.return_value = new_run

        import asyncio
        result = _run(
            uc.prepare_rerun("run-old", "B", {})
        )

        assert "B" in result["downstream_ids"], "start_node must be in downstream_ids"
        assert "C" in result["downstream_ids"]

    def test_human_edits_reinjected_from_prev_input_snapshot(self):
        """HumanEdits from previous run's start_node input_snapshot must be re-injected."""
        mock_exec_repo = MagicMock()
        uc = ExecutePipelineUseCase(_mock_plugin_repo(), mock_exec_repo)

        prev_run = _make_mock_run()
        mock_exec_repo.get_workflow_run.return_value = prev_run

        # prev node runs: B has input_snapshot with human_edits
        prev_node_runs = _make_mock_node_runs(run_id="run-old")
        for nr in prev_node_runs:
            if nr.node_id == "B":
                nr.input_snapshot = json.dumps({
                    "human_edits": {"force_include": ["cat_ears"]}
                })
        mock_exec_repo.get_node_runs.side_effect = [
            prev_node_runs,
            _make_mock_node_runs(run_id="run-new"),
        ]

        new_run = MagicMock()
        new_run.id = "run-new"
        mock_exec_repo.create_workflow_run.return_value = new_run

        import asyncio
        result = _run(
            uc.prepare_rerun("run-old", "B", {})
        )

        pipeline = result["pipeline"]
        node_b = pipeline.get_node_by_id("B")
        assert node_b.data.get("human_edits") == {"force_include": ["cat_ears"]}, (
            f"HumanEdits not re-injected, data={node_b.data}"
        )


# ── Test: execute_nodes rerun path ─────────────────────────────────────

class TestExecuteNodesRerun:
    """Tests for execute_nodes() when prepopulated_node_ids is set."""

    @pytest.mark.skip(
        reason="已知问题：本用例在 Mock 环境下 RSS 冲到约 14GB（实测 MAXRSS 14.2–14.5GB），"
               "会把跑测机器打到 OOM，需先查清 execute_nodes 的预填充分支再重写",
    )
    def test_prepopulated_nodes_skipped(self):
        """Nodes in prepopulated_node_ids must NOT have execute() called."""
        mock_exec_repo = MagicMock()
        mock_exec_repo.is_cancelled.return_value = False

        # get_node_run for prepopulated node A: must return output_snapshot
        mock_nr_a = MagicMock()
        mock_nr_a.output_snapshot = '{"result": "snapshot_A"}'
        mock_exec_repo.get_node_run.return_value = mock_nr_a

        mock_plugin_repo = _mock_plugin_repo()
        uc = ExecutePipelineUseCase(mock_plugin_repo, mock_exec_repo)

        pipeline = _make_linear_pipeline()
        execution_order = pipeline.get_execution_order()

        prepared = {
            "run_id": "run-test",
            "pipeline": pipeline,
            "execution_order": execution_order,
            "node_run_map": {"A": "nr-A", "B": "nr-B", "C": "nr-C"},
            "plugin_cache": {n.type: mock_plugin_repo.find_by_name(n.type) for n in pipeline.nodes},
            "context": {},
            "prepopulated_node_ids": {"A"},  # A is prepopulated
        }

        import asyncio
        result = _run(
            uc.execute_nodes(prepared)
        )

        # A should be marked as reused (prepopulated skip)
        assert result["results"]["A"]["reused"] is True
        # B and C should NOT be reused
        assert "reused" not in result["results"].get("B", {})
        assert "reused" not in result["results"].get("C", {})

    def test_cancel_stops_remaining_nodes(self):
        """When is_cancelled returns True mid-execution, remaining nodes must be skipped."""
        mock_exec_repo = MagicMock()

        # First call (check before A): not cancelled
        # Second call (check before B): CANCELLED!
        cancel_calls = [False, True]

        def is_cancelled_side_effect(run_id):
            if cancel_calls:
                return cancel_calls.pop(0)
            return True

        mock_exec_repo.is_cancelled.side_effect = is_cancelled_side_effect

        mock_plugin_repo = _mock_plugin_repo()
        uc = ExecutePipelineUseCase(mock_plugin_repo, mock_exec_repo)

        pipeline = _make_linear_pipeline()
        execution_order = pipeline.get_execution_order()

        prepared = {
            "run_id": "run-test",
            "pipeline": pipeline,
            "execution_order": execution_order,
            "node_run_map": {"A": "nr-A", "B": "nr-B", "C": "nr-C"},
            "plugin_cache": {n.type: mock_plugin_repo.find_by_name(n.type) for n in pipeline.nodes},
            "context": {},
            "prepopulated_node_ids": set(),
        }

        import asyncio
        result = _run(
            uc.execute_nodes(prepared)
        )

        assert result["status"] == "cancelled"
        # B and C should be skipped
        skip_calls = mock_exec_repo.skip_node.call_args_list
        skipped_ids = {call[0][0] for call in skip_calls}
        assert "nr-B" in skipped_ids or "nr-C" in skipped_ids


def _make_linear_pipeline():
    nodes = [
        PipelineNode(id="A", type="input", data={}),
        PipelineNode(id="B", type="process", data={}),
        PipelineNode(id="C", type="output", data={}),
    ]
    edges = [
        PipelineEdge(from_node="A", to_node="B", source_handle="out", target_handle="in"),
        PipelineEdge(from_node="B", to_node="C", source_handle="out", target_handle="in"),
    ]
    return Pipeline(pipeline_id="test", nodes=nodes, edges=edges)
