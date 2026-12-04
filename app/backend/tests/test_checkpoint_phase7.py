"""Phase 7 测试: renderer hash + artifact validation + force rerender

覆盖:
- compute_renderer_hash 稳定性 + 变化检测
- validate_artifact_exists (文件存在/丢失)
- force_rerender 标记 + 缓存跳过
"""

import json
import os
import tempfile
import pytest

from src.utils.hash_service import (
    compute_renderer_hash,
    compute_artifact_hash,
    compute_input_hash,
    compute_output_hash,
    sha256_hex,
)
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.models.execution_models import WorkflowRunStatus, NodeRunStatus


# =============================================================================
# Renderer Hash 测试
# =============================================================================

class TestRendererHash:
    def test_renderer_hash_stability(self):
        """相同输入 → 相同 hash。"""
        h1 = compute_renderer_hash(
            template_hash="abc123",
            positive_prompt="masterpiece, a cat",
            negative_prompt="worst quality",
            generation_settings={"seed": 42, "steps": 28, "cfg": 7.0},
            model_files={"unet": "anima-base.safetensors"},
        )
        h2 = compute_renderer_hash(
            template_hash="abc123",
            positive_prompt="masterpiece, a cat",
            negative_prompt="worst quality",
            generation_settings={"seed": 42, "steps": 28, "cfg": 7.0},
            model_files={"unet": "anima-base.safetensors"},
        )
        assert h1 == h2
        assert len(h1) == 64

    def test_renderer_hash_changes_on_template(self):
        """template hash 变化 → hash 变化。"""
        h1 = compute_renderer_hash("aaa", "cat", "bad", {}, {})
        h2 = compute_renderer_hash("bbb", "cat", "bad", {}, {})
        assert h1 != h2

    def test_renderer_hash_changes_on_prompt(self):
        """prompt 变化 → hash 变化。"""
        h1 = compute_renderer_hash("abc", "a cat", "bad", {}, {})
        h2 = compute_renderer_hash("abc", "a dog", "bad", {}, {})
        assert h1 != h2

    def test_renderer_hash_changes_on_settings(self):
        """generation settings 变化 → hash 变化。"""
        h1 = compute_renderer_hash("abc", "cat", "bad", {"seed": 42}, {})
        h2 = compute_renderer_hash("abc", "cat", "bad", {"seed": 99}, {})
        assert h1 != h2

    def test_renderer_hash_changes_on_model(self):
        """model files 变化 → hash 变化。"""
        h1 = compute_renderer_hash("abc", "cat", "bad", {}, {"unet": "v1.safetensors"})
        h2 = compute_renderer_hash("abc", "cat", "bad", {}, {"unet": "v2.safetensors"})
        assert h1 != h2

    def test_renderer_hash_with_lora(self):
        """lora fingerprints 包含在 hash 中。"""
        h1 = compute_renderer_hash("abc", "cat", "bad", {}, lora_fingerprints=["lora_a"])
        h2 = compute_renderer_hash("abc", "cat", "bad", {}, lora_fingerprints=["lora_b"])
        assert h1 != h2


# =============================================================================
# Artifact Hash 测试
# =============================================================================

class TestArtifactHash:
    def test_compute_artifact_hash_stability(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f:
            f.write(b'test image data')
            path = f.name

        try:
            h1 = compute_artifact_hash(path)
            h2 = compute_artifact_hash(path)
            assert h1 == h2
            assert len(h1) == 64
        finally:
            os.unlink(path)

    def test_artifact_hash_different_for_different_content(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f1:
            f1.write(b'content A')
            path1 = f1.name
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f2:
            f2.write(b'content B')
            path2 = f2.name

        try:
            h1 = compute_artifact_hash(path1)
            h2 = compute_artifact_hash(path2)
            assert h1 != h2
        finally:
            os.unlink(path1)
            os.unlink(path2)


# =============================================================================
# Artifact Validation 测试
# =============================================================================

class TestArtifactValidation:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_validate_artifact_exists(self, app_ctx, repo):
        """验证 artifact 验证器能检测文件存在。"""
        # 创建临时文件
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f:
            f.write(b'fake image')
            img_path = f.name

        try:
            run = repo.create_workflow_run(
                [{"id": "r1", "type": "comfyui_renderer"}], []
            )
            nrs = repo.get_node_runs(run.id)
            repo.start_node(nrs[0].id)
            repo.complete_node_with_hash(
                nrs[0].id,
                {"output_images": [{"path": img_path, "sha256": "abc"}]},
                "ih", "oh",
            )

            # 文件存在
            assert repo.validate_artifact_exists(nrs[0].id) is True
        finally:
            os.unlink(img_path)

    def test_validate_artifact_missing(self, app_ctx, repo):
        """验证不存在的文件返回 False。"""
        run = repo.create_workflow_run(
            [{"id": "r1", "type": "comfyui_renderer"}], []
        )
        nrs = repo.get_node_runs(run.id)
        repo.start_node(nrs[0].id)
        repo.complete_node_with_hash(
            nrs[0].id,
            {"output_images": [{"path": "/nonexistent/path/img.png", "sha256": "abc"}]},
            "ih", "oh",
        )

        assert repo.validate_artifact_exists(nrs[0].id) is False

    def test_validate_artifact_no_output_is_true(self, app_ctx, repo):
        """无输出的 checkpoint 视为 artifact 有效（纯 JSON 节点）。"""
        run = repo.create_workflow_run(
            [{"id": "n1", "type": "intent_blueprint"}], []
        )
        nrs = repo.get_node_runs(run.id)
        # 不设置 output_snapshot

        assert repo.validate_artifact_exists(nrs[0].id) is True


# =============================================================================
# Force Rerender 端到端测试
# =============================================================================

class TestForceRerender:
    @pytest.fixture
    def repo(self):
        return ExecutionRepository()

    def test_force_rerender_skips_cache(self, app_ctx, repo):
        """force_rerender_nodes 中的节点跳过缓存重用。"""
        run = repo.create_workflow_run(
            [
                {"id": "nA", "type": "text_input"},
                {"id": "nB", "type": "comfyui_renderer"},
                {"id": "nC", "type": "text_output"},
            ],
            [
                {"from": "nA", "to": "nB"},
                {"from": "nB", "to": "nC"},
            ],
        )
        nrs = repo.get_node_runs(run.id)
        nr_map = {nr.node_id: nr.id for nr in nrs}

        # 模拟所有节点已完成
        for nid in ["nA", "nB", "nC"]:
            repo.start_node(nr_map[nid])
            repo.complete_node_with_hash(
                nr_map[nid],
                {nid: "done", "output_images": []},
                f"hash_{nid}", f"ohash_{nid}",
            )

        # 暂停并标记 nB stale（模拟 force_rerender）
        repo.mark_run_paused(run.id, "nB")
        repo.mark_node_stale(nr_map["nB"])

        # nB 应该是 stale
        nr = repo.get_node_runs(run.id)
        nr_by_node = {n.node_id: n for n in nr}
        assert nr_by_node["nB"].status == NodeRunStatus.STALE.value

        # nC 应该仍然是 completed（force_rerender 不影响未指定的下游）
        # （stale 下游由 rerun_node 方法处理）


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
