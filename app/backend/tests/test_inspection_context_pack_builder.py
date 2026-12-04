"""InspectionContextPackBuilder 单元测试

验收标准 (蓝图 15.1):
  - pack_hash 稳定
  - 每条 evidence_id 唯一
  - evidence_index 完整
  - target_index 完整
  - param_sheet 全量进入 pack
  - runtime_env 全量进入 pack
  - physical_assets 仅包含本 run 引用资产
  - node_chain 使用投影白名单
  - 未知节点不全量展开
  - 大文本截断时 truncated=true
  - 不读取 workflow JSON class_type
"""

import json
import pytest
from unittest.mock import MagicMock, PropertyMock
from datetime import datetime

from src.schemas.static_review_ir import InspectionContextPack, EvidenceFact
from src.services.inspection_context_pack_builder import (
    InspectionContextPackBuilder,
    _truncate_text,
    _size_stats,
)
from src.services.inspection_projection_rules import get_projection_keys


# ── Mock Helpers ───────────────────────────────────────────────────

def _mock_run(run_id="run_001", status="completed"):
    """构造 mock WorkflowRun"""
    run = MagicMock()
    run.id = run_id
    run.status = status
    run.nodes_json = json.dumps([
        {
            "id": "node_1",
            "type": "intent_blueprint",
            "data": {"params": {}}
        },
        {
            "id": "node_2",
            "type": "param_schema:anima_base",
            "data": {
                "params": {
                    "prompt": "masterpiece, 1girl, raiden shogun",
                    "negative_prompt": "lowres, bad anatomy",
                    "width": 1024,
                    "height": 1024,
                    "steps": 28,
                    "cfg": 7.0,
                    "sampler": "euler",
                    "scheduler": "normal",
                    "seed": 12345,
                }
            }
        },
        {
            "id": "node_3",
            "type": "text_output",
            "data": {"params": {}}
        },
    ])
    run.edges_json = json.dumps([
        {"from": "node_1", "to": "node_2", "sourceHandle": "output", "targetHandle": "prompt"},
        {"from": "node_2", "to": "node_3", "sourceHandle": "output", "targetHandle": "input"},
    ])
    run.created_at = datetime(2026, 6, 10, 12, 0, 0)
    run.completed_at = datetime(2026, 6, 10, 12, 5, 0)
    run.paused_at_node_id = None
    run.pause_reason = None
    return run


def _mock_node_run(node_id, node_type, status="completed", output=None):
    """构造 mock NodeRun"""
    nr = MagicMock()
    nr.id = f"nr_{node_id}"
    nr.node_id = node_id
    nr.node_type = node_type
    nr.status = status
    nr.output_snapshot = json.dumps(output) if isinstance(output, dict) else output
    nr.input_snapshot = None
    nr.created_at = datetime(2026, 6, 10, 12, 1, 0)
    return nr


def _mock_param_schema_service():
    """构造 mock ParamSchemaService"""
    svc = MagicMock()

    def _get_by_id(schema_id):
        schema = MagicMock()
        schema.id = schema_id
        schema.name = "Anima Base"
        if schema_id == "anima_base":
            schema.get_fields_list = MagicMock(return_value=[
                {"key": "prompt", "label": "正向提示词", "type": "text", "semantic_role": "prompt"},
                {"key": "negative_prompt", "label": "负向提示词", "type": "text", "semantic_role": "negative_prompt"},
                {"key": "width", "label": "宽度", "type": "int", "min": 64, "max": 2048},
                {"key": "height", "label": "高度", "type": "int", "min": 64, "max": 2048},
                {"key": "steps", "label": "步数", "type": "int", "min": 1, "max": 80},
                {"key": "cfg", "label": "CFG Scale", "type": "float", "min": 1.0, "max": 30.0},
                {"key": "sampler", "label": "采样器", "type": "string"},
                {"key": "scheduler", "label": "调度器", "type": "string"},
                {"key": "seed", "label": "随机种子", "type": "int", "semantic_role": "seed"},
            ])
        else:
            schema.get_fields_list = MagicMock(return_value=[])
        return schema

    svc.get_by_id = _get_by_id
    return svc


def _mock_asset_service():
    """构造 mock AssetService — 返回空资产列表"""
    svc = MagicMock()
    svc.get_federated_models = MagicMock(return_value={"models": []})
    return svc


def _mock_gpu_config_service():
    """构造 mock GPUConfigService"""
    svc = MagicMock()

    def _list_all(exclude_cloud=False):
        gpu = MagicMock()
        gpu.name = "RTX 3070"
        gpu.max_vram_gb = 8
        gpu.backend = "cuda"
        gpu.instance_profile = "desktop"
        gpu.supports_quantized_model = True
        gpu.notes = "本地开发机"
        return [gpu]

    svc.list_all = _list_all
    return svc


def _make_builder():
    """构造完整的 mock builder"""
    exec_repo = MagicMock()
    exec_repo.get_workflow_run = MagicMock(return_value=_mock_run())
    exec_repo.get_node_runs = MagicMock(return_value=[
        _mock_node_run("node_1", "intent_blueprint", "completed",
                       {"user_intent": "雷电将军在海边", "scene": "beach"}),
        _mock_node_run("node_2", "param_schema:anima_base", "completed",
                       {"status": "ok"}),
        _mock_node_run("node_3", "text_output", "completed",
                       {"positive_prompt": "masterpiece, 1girl", "steps": 28, "cfg": 7.0}),
    ])

    builder = InspectionContextPackBuilder(
        execution_repo=exec_repo,
        param_schema_service=_mock_param_schema_service(),
        asset_service=_mock_asset_service(),
        gpu_config_service=_mock_gpu_config_service(),
    )
    return builder, exec_repo


# ── Tests ──────────────────────────────────────────────────────────

class TestPackHashStability:
    """pack_hash 必须在相同输入下稳定。"""

    def test_pack_hash_stable(self):
        builder, _ = _make_builder()
        pack1 = builder.build("run_001")
        pack2 = builder.build("run_001")
        assert pack1.pack_hash == pack2.pack_hash
        assert pack1.pack_hash.startswith("sha256:")

    def test_pack_hash_changes_with_different_run(self):
        builder, repo = _make_builder()
        pack1 = builder.build("run_001")

        # 不同的 run 产生不同的 hash
        repo.get_workflow_run = MagicMock(return_value=_mock_run("run_002"))
        pack2 = builder.build("run_002")
        assert pack1.pack_hash != pack2.pack_hash


class TestEvidenceIdUniqueness:
    """每条 evidence_id 必须唯一。"""

    def test_all_evidence_ids_unique(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        ids = list(pack.evidence_index.keys())
        assert len(ids) == len(set(ids)), f"重复 evidence_id: {[x for x in ids if ids.count(x) > 1]}"

    def test_evidence_id_format(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        for eid in pack.evidence_index:
            assert eid.startswith("pack:run_001:"), f"bad format: {eid}"
            parts = eid.split(":")
            assert len(parts) == 4, f"expected 4 parts, got {len(parts)}: {eid}"


class TestEvidenceIndex:
    """evidence_index 完整性。"""

    def test_evidence_index_covers_all_facts(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        all_facts = (
            list(pack.run_meta) +
            list(pack.param_sheet) +
            list(pack.node_chain) +
            list(pack.physical_assets) +
            list(pack.runtime_env)
        )
        for fact in all_facts:
            assert fact.evidence_id in pack.evidence_index
            assert pack.evidence_index[fact.evidence_id] is fact


class TestTargetIndex:
    """target_index 完整性。"""

    def test_target_index_has_param_sheet_targets(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        # 应有 param_sheet targets
        param_targets = [k for k in pack.target_index if k.startswith("param_sheet/")]
        assert len(param_targets) > 0, "target_index 应包含 param_sheet 条目"

    def test_target_index_has_checkpoint_targets(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        cp_targets = [k for k in pack.target_index if k.startswith("checkpoint/")]
        assert len(cp_targets) > 0, "target_index 应包含 checkpoint 条目"

    def test_param_sheet_target_has_correct_value(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        # steps=28 应从 node data 传入
        assert pack.target_index.get("param_sheet/anima_base/steps") == 28
        assert pack.target_index.get("param_sheet/anima_base/cfg") == 7.0


class TestParamSheet:
    """param_sheet section 要求。"""

    def test_param_sheet_all_fields_in_pack(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        field_keys = {f.fact.get("field") for f in pack.param_sheet}
        # 应包含全部 9 个字段
        for key in ("prompt", "negative_prompt", "width", "height", "steps", "cfg", "sampler", "scheduler", "seed"):
            assert key in field_keys, f"param_sheet 缺少字段: {key}"

    def test_param_sheet_evidence_has_target_path(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        for fact in pack.param_sheet:
            assert fact.target_path is not None, f"param_sheet fact 缺少 target_path: {fact.evidence_id}"
            assert fact.target_path.startswith("param_sheet/")


class TestRuntimeEnv:
    """runtime_env section 要求。"""

    def test_runtime_env_in_pack(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        assert len(pack.runtime_env) > 0, "runtime_env 不应为空"

    def test_runtime_env_has_required_fields(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        for fact in pack.runtime_env:
            f = fact.fact
            assert "gpu_name" in f
            assert "vram_total_gb" in f


class TestNodeChainProjection:
    """node_chain 使用投影白名单。"""

    def test_known_node_uses_projection(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        # intent_blueprint 是已知节点
        ib_facts = [f for f in pack.node_chain if f.fact.get("node_type") == "intent_blueprint"]
        assert len(ib_facts) == 1
        ib = ib_facts[0]
        output_summary = ib.fact.get("output_summary") or {}
        # 已知节点应当有投影字段
        projection = get_projection_keys("intent_blueprint")
        assert projection is not None
        assert "user_intent" in output_summary or "scene" in output_summary or ib.truncated

    def test_unknown_node_not_fully_expanded(self):
        builder, repo = _make_builder()

        # 添加一个未知节点类型
        run = _mock_run()
        nodes = json.loads(run.nodes_json)
        nodes.append({"id": "node_unknown", "type": "some_unknown_plugin", "data": {"params": {}}})
        run.nodes_json = json.dumps(nodes)
        repo.get_workflow_run = MagicMock(return_value=run)
        repo.get_node_runs = MagicMock(return_value=[
            _mock_node_run("node_unknown", "some_unknown_plugin", "completed",
                           {"secret_internal_data": "SHOULD_NOT_APPEAR", "x": 1, "y": 2}),
        ])

        builder2 = InspectionContextPackBuilder(
            execution_repo=repo,
            param_schema_service=_mock_param_schema_service(),
            asset_service=_mock_asset_service(),
            gpu_config_service=_mock_gpu_config_service(),
        )
        pack = builder2.build("run_001")
        unknown_facts = [f for f in pack.node_chain if f.fact.get("node_type") == "some_unknown_plugin"]
        assert len(unknown_facts) == 1
        uf = unknown_facts[0]
        assert uf.truncated is True, "未知节点必须 truncated=true"
        # 蓝图 §6.2: 未知节点保留 output_keys (结构信息) 但不展开完整值
        output_summary = uf.fact.get("output_summary") or {}
        assert "output_keys" in output_summary, "未知节点应保留 output_keys"
        # 不应包含完整数据值 (内部字段的具体内容)
        full_dump = str(output_summary)
        assert "SHOULD_NOT_APPEAR" not in full_dump, "未知节点不应暴露内部字段值"


class TestNoWorkflowJsonLeak:
    """不读取 workflow JSON class_type。"""

    def test_no_class_type_in_pack(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001")
        # 将整个 pack 序列化，检查 class_type 没有泄露
        pack_json = pack.model_dump_json()
        assert "class_type" not in pack_json.lower(), "pack 中不应出现 class_type"


class TestTextTruncation:
    """大文本截断。"""

    def test_truncate_text_short(self):
        result = _truncate_text("hello", 100)
        assert result == "hello"

    def test_truncate_text_long(self):
        long_text = "A" * 1000
        result = _truncate_text(long_text, 100)
        assert len(result) <= 110  # 允许 truncation marker 的额外字符
        assert "TRUNCATED" in result

    def test_size_stats(self):
        result = _size_stats({"a": 1, "b": "x" * 100})
        assert result["total_keys"] == 2
        assert result["total_chars"] > 100


class TestPackMode:
    """pack_mode 切换。"""

    def test_standard_mode(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001", pack_mode="standard")
        assert pack.pack_mode == "standard"
        assert pack.token_budget["max_chars"] == 32000

    def test_large_mode(self):
        builder, _ = _make_builder()
        pack = builder.build("run_001", pack_mode="large")
        assert pack.pack_mode == "large"
        assert pack.token_budget["max_chars"] == 96000


class TestRunNotFound:
    """run 不存在时抛异常。"""

    def test_run_not_found_raises(self):
        builder, repo = _make_builder()
        repo.get_workflow_run = MagicMock(return_value=None)
        with pytest.raises(ValueError, match="not found"):
            builder.build("nonexistent_run")


class TestEmptyRun:
    """空 run — 最少节点。"""

    def test_minimal_run(self):
        builder, repo = _make_builder()
        run = _mock_run()
        run.nodes_json = json.dumps([
            {"id": "node_out", "type": "text_output", "data": {"params": {}}}
        ])
        repo.get_workflow_run = MagicMock(return_value=run)
        repo.get_node_runs = MagicMock(return_value=[
            _mock_node_run("node_out", "text_output", "completed", {"positive_prompt": "test"}),
        ])
        pack = builder.build("run_001")
        assert pack.run_id == "run_001"
        assert len(pack.run_meta) > 0
