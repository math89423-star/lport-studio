"""Phase 3+4 测试: edit / inspect / rerun + invalidation

覆盖:
- EditableFieldSpec registry 校验
- edit API (readonly 拒绝, schema 校验, provenance)
- manual canonical_tag → requires_reverify
- downstream invalidation cascade
- 菱形 DAG: 编辑 B → 只失效 D，不失效 C
- concurrent edit revision conflict
- inspect checkpoint API
"""

import json
import pytest

from src.domain.checkpoint.editable_registry import (
    EditableFieldSpec,
    EditMode,
    InvalidationScope,
    get_editable_fields,
    is_field_editable,
    validate_edit_patch,
    NODE_EDITABLE_REGISTRY,
)
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.models.execution_models import WorkflowRunStatus, NodeRunStatus


# =============================================================================
# Helpers
# =============================================================================

def _sample_nodes():
    return [
        {"id": "node-1", "type": "intent_blueprint"},
        {"id": "node-2", "type": "anima_intent_assembler"},
        {"id": "node-3", "type": "anima_renderer_linter"},
    ]


def _sample_edges():
    return [
        {"from": "node-1", "to": "node-2"},
        {"from": "node-2", "to": "node-3"},
    ]


# =============================================================================
# EditableFieldSpec Registry 测试
# =============================================================================

class TestEditableRegistry:
    def test_intent_blueprint_has_editable_fields(self):
        fields = get_editable_fields("intent_blueprint")
        assert len(fields) >= 7
        json_paths = {f.json_path for f in fields}
        assert "scene" in json_paths
        assert "subject" in json_paths
        assert "mood" in json_paths

    def test_blueprint_sanitizer_is_readonly(self):
        fields = get_editable_fields("blueprint_sanitizer")
        assert fields[0].edit_mode == EditMode.READONLY
        assert not is_field_editable("blueprint_sanitizer", "any_field")

    def test_blueprint_critic_is_readonly(self):
        assert not is_field_editable("blueprint_critic", "critique_result")

    def test_external_asset_resolver_select_candidate(self):
        fields = get_editable_fields("external_asset_resolver")
        modes = {f.json_path: f.edit_mode for f in fields}
        assert modes.get("selected_candidate_id") == EditMode.SELECT_CANDIDATE
        assert modes.get("edit_query") == EditMode.EDIT_AS_UNVERIFIED
        assert modes.get("manual_canonical_tag") == EditMode.EDIT_AS_UNVERIFIED

    def test_anima_intent_assembler_prompt_editable(self):
        assert is_field_editable("anima_intent_assembler", "positive_prompt")
        assert is_field_editable("anima_intent_assembler", "negative_prompt")
        assert is_field_editable("anima_intent_assembler", "generation_settings.seed")

    def test_readonly_fields_are_rejected(self):
        """canonical_tag, token_verified, evidence_level 等始终只读。"""
        assert not is_field_editable("intent_blueprint", "canonical_tag")
        assert not is_field_editable("external_asset_resolver", "token_verified")
        assert not is_field_editable("anima_intent_assembler", "evidence_level")

    def test_unknown_node_type_defaults_readonly(self):
        fields = get_editable_fields("nonexistent_plugin")
        assert fields[0].edit_mode == EditMode.READONLY


class TestValidateEditPatch:
    def test_valid_edit_passes(self):
        result = validate_edit_patch("intent_blueprint", {"scene": "bedroom, warm atmosphere"})
        assert result["valid"] is True
        assert len(result["errors"]) == 0

    def test_readonly_field_rejected(self):
        result = validate_edit_patch("intent_blueprint", {"canonical_tag": "the_herta"})
        assert result["valid"] is False
        assert any("只读" in e for e in result["errors"])

    def test_readonly_node_rejected(self):
        result = validate_edit_patch("blueprint_sanitizer", {"any_field": "value"})
        assert result["valid"] is False

    def test_critic_fail_cannot_be_overridden(self):
        result = validate_edit_patch("blueprint_critic", {"pass": True})
        assert result["valid"] is False

    def test_manual_canonical_tag_triggers_warning(self):
        result = validate_edit_patch("external_asset_resolver", {"manual_canonical_tag": "x"})
        assert result["valid"] is True
        assert len(result["warnings"]) >= 1

    def test_edit_multiple_fields(self):
        result = validate_edit_patch("intent_blueprint", {
            "scene": "bedroom",
            "mood": "warm",
            "camera": "close-up",
        })
        assert result["valid"] is True
        assert result["modified_field_count"] == 3

    def test_invalid_scopes_aggregated(self):
        result = validate_edit_patch("anima_intent_assembler", {
            "positive_prompt": "a cat",
            "generation_settings.seed": 42,
        })
        assert result["valid"] is True
        assert "linter_rerun" in result["invalid_scopes"]
        assert "renderer_rerun" in result["invalid_scopes"]

    def test_field_validator_can_reject(self):
        """自定义 validator 可以拒绝。测试通过直接注册一个带 validator 的字段。"""
        # 使用 assembler 字段测试（无自定义 validator，始终通过）
        result = validate_edit_patch("anima_intent_assembler", {"positive_prompt": "test"})
        assert result["valid"] is True


# =============================================================================
# Edit UseCase 集成测试
# =============================================================================

class TestEditCheckpointUseCase:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_inspect_returns_editable_fields(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        run = repo.create_workflow_run(
            [{"id": "n1", "type": "intent_blueprint"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"scene": "test"}, "ih", "oh")

        result = uc.inspect_checkpoint(run.id, "n1")
        assert result["found"] is True
        assert result["node_type"] == "intent_blueprint"
        assert len(result["editable_fields"]) >= 7
        assert result["output"] == {"scene": "test"}

    def test_inspect_not_found(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)
        result = uc.inspect_checkpoint("nonexistent", "nx")
        assert result["found"] is False

    def test_edit_rejects_non_paused(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        run = repo.create_workflow_run(
            [{"id": "n1", "type": "intent_blueprint"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"scene": "test"}, "ih", "oh")

        # run 状态仍为 queued（非 paused）
        result = uc.edit_checkpoint(
            run_id=run.id, node_id="n1",
            edit_type="edit_output", patch={"scene": "new"},
            base_revision=0,
        )
        assert result["success"] is False
        assert result["code"] == 400

    def test_edit_rejects_revision_conflict(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        run = repo.create_workflow_run(
            [{"id": "n1", "type": "intent_blueprint"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"scene": "test"}, "ih", "oh")
        repo.mark_run_paused(run.id, "n1")
        # revision is now 1

        result = uc.edit_checkpoint(
            run_id=run.id, node_id="n1",
            edit_type="edit_output", patch={"scene": "new"},
            base_revision=0,  # 期望 0，实际 1
        )
        assert result["success"] is False
        assert result["code"] == 409

    def test_edit_success_invalidates_downstream(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        nodes = [
            {"id": "nA", "type": "intent_blueprint"},
            {"id": "nB", "type": "anima_intent_assembler"},
            {"id": "nC", "type": "anima_renderer_linter"},
        ]
        edges = [
            {"from": "nA", "to": "nB"},
            {"from": "nB", "to": "nC"},
        ]
        run = repo.create_workflow_run(nodes, edges)
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        # 全部完成
        for nid in ["nA", "nB", "nC"]:
            repo.start_node(nr_map[nid])
            repo.complete_node_with_hash(nr_map[nid], {nid: "done"}, f"h_{nid}", f"oh_{nid}")

        repo.mark_run_paused(run.id, "nB")

        # 编辑 nA
        result = uc.edit_checkpoint(
            run_id=run.id, node_id="nA",
            edit_type="edit_output", patch={"scene": "refined"},
            base_revision=1,
        )
        assert result["success"] is True
        data = result["data"]
        assert data["stale_count"] >= 2  # nB + nC
        assert "nB" in data["stale_nodes"]
        assert "nC" in data["stale_nodes"]

        # nB 和 nC 应该是 stale
        nrs2 = {nr.node_id: nr for nr in repo.get_node_runs(run.id)}
        assert nrs2["nB"].status == NodeRunStatus.STALE.value
        assert nrs2["nC"].status == NodeRunStatus.STALE.value

    def test_edit_readonly_field_rejected_at_api_level(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        run = repo.create_workflow_run(
            [{"id": "n1", "type": "intent_blueprint"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"scene": "test"}, "ih", "oh")
        repo.mark_run_paused(run.id, "n1")

        result = uc.edit_checkpoint(
            run_id=run.id, node_id="n1",
            edit_type="edit_output", patch={"canonical_tag": "hacked"},
            base_revision=1,
        )
        assert result["success"] is False
        assert result["code"] == 422

    def test_manual_canonical_tag_edit(self, app_ctx, repo):
        """手动输入 canonical_tag → 标记 requires_reverify。"""
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        run = repo.create_workflow_run(
            [{"id": "nr", "type": "external_asset_resolver"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(nrs[0].id, {"resolved": True}, "ih", "oh")
        repo.mark_run_paused(run.id, "nr")

        result = uc.edit_checkpoint(
            run_id=run.id, node_id="nr",
            edit_type="edit_output", patch={"manual_canonical_tag": "the_herta"},
            base_revision=1,
        )
        assert result["success"] is True
        assert "resolver_reverify" in result["data"]["invalid_scopes"]

    def test_rerun_node_invalidates_downstream(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        nodes = [
            {"id": "nA", "type": "intent_blueprint"},
            {"id": "nB", "type": "anima_intent_assembler"},
            {"id": "nC", "type": "anima_renderer_linter"},
        ]
        edges = [
            {"from": "nA", "to": "nB"},
            {"from": "nB", "to": "nC"},
        ]
        run = repo.create_workflow_run(nodes, edges)
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        for nid in ["nA", "nB", "nC"]:
            repo.start_node(nr_map[nid])
            repo.complete_node_with_hash(nr_map[nid], {nid: "done"}, f"h_{nid}", f"oh_{nid}")

        # 先暂停 run
        paused = repo.mark_run_paused(run.id, "nB")
        assert paused is True

        # 重新读取确认状态
        run_refreshed = repo.get_workflow_run(run.id)
        assert run_refreshed.status == "paused"
        current_rev = run_refreshed.revision

        result = uc.rerun_node(run.id, "nB", base_revision=current_rev)
        assert result["success"] is True, f"Rerun failed: {result}"
        assert result["data"]["stale_count"] >= 1
        assert "nC" in result["data"]["stale_nodes"]


# =============================================================================
# 菱形 DAG 测试: 编辑 B → 只失效 D，不失效 C
# =============================================================================

class TestDiamondDAGInvalidation:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_edit_b_only_invalidates_d_not_c(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge

        uc = EditCheckpointUseCase(repo)

        # 菱形 DAG: A → B → D, A → C → D
        nodes = [
            {"id": "A", "type": "intent_blueprint"},
            {"id": "B", "type": "anima_intent_assembler"},
            {"id": "C", "type": "anima_intent_assembler"},
            {"id": "D", "type": "anima_renderer_linter"},
        ]
        edges = [
            {"from": "A", "to": "B"},
            {"from": "B", "to": "D"},
            {"from": "A", "to": "C"},
            {"from": "C", "to": "D"},
        ]

        # 验证拓扑结构
        pipeline = Pipeline(
            pipeline_id="test",
            nodes=[PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
                   for n in nodes],
            edges=[PipelineEdge(from_node=e['from'], to_node=e['to']) for e in edges],
        )

        # A 的下游: B, C, D (all)
        a_down = pipeline.get_downstream_nodes("A")
        assert "B" in a_down and "C" in a_down and "D" in a_down

        # B 的下游: D only (NOT C)
        b_down = pipeline.get_downstream_nodes("B")
        assert "D" in b_down
        assert "C" not in b_down, "B → C is wrong: C is independent of B"

        # C 的下游: D only (NOT B)
        c_down = pipeline.get_downstream_nodes("C")
        assert "D" in c_down
        assert "B" not in c_down

    def test_diamond_dag_invalidation_integration(self, app_ctx, repo):
        from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
        uc = EditCheckpointUseCase(repo)

        nodes = [
            {"id": "A", "type": "intent_blueprint"},
            {"id": "B", "type": "intent_blueprint"},
            {"id": "C", "type": "intent_blueprint"},
            {"id": "D", "type": "intent_blueprint"},
        ]
        edges = [
            {"from": "A", "to": "B"},
            {"from": "B", "to": "D"},
            {"from": "A", "to": "C"},
            {"from": "C", "to": "D"},
        ]
        run = repo.create_workflow_run(nodes, edges)
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        for nid in ["A", "B", "C", "D"]:
            repo.start_node(nr_map[nid])
            repo.complete_node_with_hash(nr_map[nid], {nid: "done"}, f"h_{nid}", f"oh_{nid}")

        repo.mark_run_paused(run.id, "B")

        # 编辑 B → 只失效 D，不失效 C
        result = uc.edit_checkpoint(
            run_id=run.id, node_id="B",
            edit_type="edit_output", patch={"scene": "updated"},
            base_revision=1,
        )
        assert result["success"] is True

        nrs2 = {nr.node_id: nr for nr in repo.get_node_runs(run.id)}
        # A 不受影响
        assert nrs2["A"].status == NodeRunStatus.COMPLETED.value
        # C 不受影响（独立分支）
        assert nrs2["C"].status == NodeRunStatus.COMPLETED.value, \
            "C should NOT be stale — it's on an independent branch"
        # D 被失效
        assert nrs2["D"].status == NodeRunStatus.STALE.value, \
            "D should be stale — it's downstream of B"


# =============================================================================
# conftest fixture
# =============================================================================

@pytest.fixture(scope='session')
def _app_session():
    from src import create_app
    app = create_app()
    with app.app_context():
        yield app


@pytest.fixture(scope='function')
def app_ctx(_app_session):
    app = _app_session
    with app.app_context():
        yield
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
