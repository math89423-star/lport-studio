# backend/app/services/inspection_context_pack_builder.py
"""InspectionContextPackBuilder — 0 LLM 确定性组装巡检上下文包。

输入: run_id
输出: InspectionContextPack (含 evidence_index, target_index, pack_hash)

原则:
  - 0 LLM，100% 确定性
  - 不读取原始 ComfyUI workflow JSON
  - 不读取 class_type
  - 每条 fact 必须有 evidence_id
  - 每个可修改字段必须进入 target_index
  - pack_snapshot 必须完整持久化
"""

import json as _json
from collections.abc import Callable
from typing import Any, Optional

from src.schemas.static_review_ir import (
    InspectionContextPack,
    EvidenceFact,
)
from src.services.inspection_projection_rules import get_projection_keys
from src.utils.hash_service import sha256_hex, canonical_json

# ── Token Budgets ──────────────────────────────────────────────────

PACK_BUDGETS = {
    "standard": {
        "max_chars": 32000,
        "p0_min_reserved_chars": 16000,
        "p1_max_chars": 12000,
        "p2_max_chars": 4000,
    },
    "large": {
        "max_chars": 96000,
        "p0_min_reserved_chars": 40000,
        "p1_max_chars": 40000,
        "p2_max_chars": 16000,
    },
}

# ── Builder ────────────────────────────────────────────────────────

class InspectionContextPackBuilder:
    """从已完成/已暂停的 run 确定性组装 InspectionContextPack。"""

    def __init__(
        self,
        execution_repo,          # ExecutionRepository
        param_schema_service,    # ParamSchemaService (module or class)
        asset_service,           # AssetService (module or class)
        gpu_config_service,      # GPUConfigService (module or class)
    ):
        self._exec_repo = execution_repo
        self._param_schema_svc = param_schema_service
        self._asset_svc = asset_service
        self._gpu_svc = gpu_config_service

    def build(
        self,
        run_id: str,
        pack_mode: str = "standard",
    ) -> InspectionContextPack:
        """组装 InspectionContextPack。"""

        # 1. 加载 workflow_run
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            raise ValueError(f"WorkflowRun not found: {run_id}")

        nodes_json = _json.loads(run.nodes_json) if isinstance(run.nodes_json, str) else run.nodes_json
        node_runs = self._exec_repo.get_node_runs(run_id)

        seq_counter = [0]  # mutable counter for evidence_id generation

        def _next_seq() -> int:
            seq_counter[0] += 1
            return seq_counter[0]

        # ── 2. 采集各 section ──

        run_meta_facts = self._collect_run_meta(run, run_id, _next_seq)
        param_sheet_facts, param_targets = self._collect_param_sheet(
            nodes_json, run_id, _next_seq,
        )
        node_chain_facts = self._collect_node_chain(
            nodes_json, node_runs, run_id, _next_seq,
        )
        physical_assets_facts = self._collect_physical_assets(
            nodes_json, run_id, _next_seq,
        )
        runtime_env_facts = self._collect_runtime_env(run_id, _next_seq)

        # ── 3. 构建索引 ──

        all_facts: list[EvidenceFact] = (
            run_meta_facts + param_sheet_facts + node_chain_facts +
            physical_assets_facts + runtime_env_facts
        )

        evidence_index: dict[str, EvidenceFact] = {}
        for f in all_facts:
            evidence_index[f.evidence_id] = f

        target_index: dict[str, Any] = {}
        target_index.update(param_targets)
        # checkpoint targets from node_chain: only for completed nodes with output snapshot
        for nr in node_runs:
            if nr.output_snapshot and nr.status in ("completed", "edited"):
                target_path = f"checkpoint/{nr.node_id}/output"
                output = (
                    _json.loads(nr.output_snapshot)
                    if isinstance(nr.output_snapshot, str)
                    else nr.output_snapshot
                )
                target_index[target_path] = output
                # also index individual top-level fields
                if isinstance(output, dict):
                    for key, val in output.items():
                        target_index[f"checkpoint/{nr.node_id}/{key}"] = val

        # ── 4. 计算 pack_hash ──

        budget = PACK_BUDGETS.get(pack_mode, PACK_BUDGETS["standard"])
        pack_json = _json.dumps(
            {
                "run_id": run_id,
                "pack_mode": pack_mode,
                "evidence_ids": sorted(evidence_index.keys()),
                "target_keys": sorted(target_index.keys()),
            },
            sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        )
        pack_hash = f"sha256:{sha256_hex(pack_json.encode('utf-8'))}"

        # ── 5. 组装返回 ──

        return InspectionContextPack(
            run_id=run_id,
            pack_hash=pack_hash,
            pack_mode=pack_mode,  # type: ignore[arg-type]
            run_meta=run_meta_facts,
            param_sheet=param_sheet_facts,
            node_chain=node_chain_facts,
            physical_assets=physical_assets_facts,
            runtime_env=runtime_env_facts,
            target_index=target_index,
            evidence_index=evidence_index,
            token_budget=budget,
            truncated=False,
        )

    # ── Section Collectors ──────────────────────────────────────────

    def _collect_run_meta(
        self, run: Any, run_id: str, _seq: Callable[[], int],
    ) -> list[EvidenceFact]:
        """采集 run_meta section。来源：workflow_runs 表。"""
        facts: list[EvidenceFact] = []

        meta_fields: dict[str, Any] = {
            "run_id": run.id,
            "pipeline_id": getattr(run, "pipeline_id", None),
            "workflow_template_id": getattr(run, "workflow_template_id", None),
            "target_engine": getattr(run, "target_engine", None),
            "status": run.status,
            "created_at": run.created_at.isoformat() if run.created_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "paused_at_node_id": run.paused_at_node_id,
            "pause_reason": run.pause_reason,
        }

        for field, value in meta_fields.items():
            facts.append(EvidenceFact(
                evidence_id=f"pack:{run_id}:run_meta:{_seq():04d}",
                section="run_meta",
                target_path=None,
                fact={"field": field, "value": value},
                source_ref={"table": "workflow_runs", "run_id": run_id},
            ))

        return facts

    def _collect_param_sheet(
        self, nodes_json: list[dict[str, Any]], run_id: str, _seq: Callable[[], int],
    ) -> tuple[list[EvidenceFact], dict[str, Any]]:
        """采集 param_sheet section。

        来源: ParamSchema 字段定义 + 管线节点 data 中的实际参数值。
        返回 (facts, target_index_entries)。
        """
        facts: list[EvidenceFact] = []
        targets: dict[str, Any] = {}

        # 1. 从 nodes_json 提取所有 param 节点类型对应的参数值
        node_params: dict[str, dict] = {}  # schema_id → actual params
        for node in nodes_json:
            ntype = node.get("type", "")
            if ntype.startswith("param_schema:"):
                schema_id = ntype.split(":", 1)[1]
                data = node.get("data", {}) or {}
                params = data.get("params", {}) or {}
                node_params[schema_id] = params

        # 2. 对每个已发现的 schema_id 加载 ParamSchema 定义
        for schema_id, actual_params in node_params.items():
            try:
                schema = self._param_schema_svc.get_by_id(schema_id)
            except Exception:
                schema = None

            fields_list: list[dict] = []
            if schema and hasattr(schema, "get_fields_list"):
                try:
                    fields_list = schema.get_fields_list()
                except Exception:
                    fields_list = []

            if not fields_list and actual_params:
                # 没有 schema 定义但有实际参数 — 从实际参数生成 fields
                for key, val in actual_params.items():
                    fields_list.append({
                        "key": key,
                        "label": key,
                        "type": type(val).__name__,
                    })

            for field_def in fields_list:
                key = field_def.get("key") or field_def.get("name", "")
                if not key:
                    continue

                value = actual_params.get(key, field_def.get("default"))

                target_path = f"param_sheet/{schema_id}/{key}"
                targets[target_path] = value

                fact_data: dict[str, Any] = {
                    "schema_id": schema_id,
                    "field": key,
                    "value": value,
                    "type": field_def.get("type", "unknown"),
                    "label": field_def.get("label", key),
                }
                # 附加元数据 (若存在)
                for meta_key in ("min", "max", "enum", "step", "semantic_role"):
                    if meta_key in field_def:
                        fact_data[meta_key] = field_def[meta_key]

                facts.append(EvidenceFact(
                    evidence_id=f"pack:{run_id}:param_sheet:{_seq():04d}",
                    section="param_sheet",
                    target_path=target_path,
                    fact=fact_data,
                    source_ref={"table": "param_schemas", "schema_id": schema_id, "run_id": run_id},
                ))

        return facts, targets

    def _collect_node_chain(
        self, nodes_json: list[dict[str, Any]], node_runs: list[Any], run_id: str, _seq: Callable[[], int],
    ) -> list[EvidenceFact]:
        """采集 node_chain section。来源: node_runs + checkpoint。"""
        facts: list[EvidenceFact] = []
        nr_by_node = {nr.node_id: nr for nr in node_runs}

        for node in nodes_json:
            node_id = node.get("id", "")
            node_type = node.get("type", "")
            nr = nr_by_node.get(node_id)

            # 投影规则
            projection_keys = get_projection_keys(node_type)
            is_known = projection_keys is not None

            if nr and nr.output_snapshot:
                output = (
                    _json.loads(nr.output_snapshot)
                    if isinstance(nr.output_snapshot, str)
                    else nr.output_snapshot
                )
                if isinstance(output, dict) and is_known:
                    output_summary = {
                        k: _truncate_text(output[k], 200) if isinstance(output.get(k), str) else output.get(k)
                        for k in projection_keys
                        if k in output
                    }
                elif isinstance(output, dict) and not is_known:
                    # 未知节点 — 只保留结构信息
                    output_summary = {
                        "input_keys": list((output.get("_input_keys") or [])[:20]),
                        "output_keys": list(output.keys())[:20],
                        "output_size_stats": _size_stats(output),
                    }
                else:
                    output_summary = {"value": _truncate_text(str(output), 200)}
            else:
                output_summary = None

            input_summary = None
            if nr and nr.input_snapshot:
                inp = (
                    _json.loads(nr.input_snapshot)
                    if isinstance(nr.input_snapshot, str)
                    else nr.input_snapshot
                )
                if isinstance(inp, dict):
                    input_summary = {
                        k: _truncate_text(str(inp[k]), 80)
                        for k in list(inp.keys())[:15]
                    }

            fact_data: dict[str, Any] = {
                "node_id": node_id,
                "node_type": node_type,
                "node_role": node.get("data", {}).get("role", "unknown") if node.get("data") else "unknown",
                "status": nr.status if nr else "unknown",
                "input_summary": input_summary,
                "output_summary": output_summary,
                "checkpoint_id": nr.id if nr else None,
                "created_at": nr.created_at.isoformat() if (nr and nr.created_at) else None,
            }

            truncated = not is_known and output_summary is not None

            facts.append(EvidenceFact(
                evidence_id=f"pack:{run_id}:node_chain:{_seq():04d}",
                section="node_chain",
                target_path=f"checkpoint/{node_id}/output",
                fact=fact_data,
                source_ref={"table": "node_runs", "run_id": run_id, "node_id": node_id},
                truncated=truncated,
            ))

        return facts

    def _collect_physical_assets(
        self, nodes_json: list[dict[str, Any]], run_id: str, _seq: Callable[[], int],
    ) -> list[EvidenceFact]:
        """采集 physical_assets section。来源: AssetService。

        仅采集本次 run 实际引用的资产 (从节点 data 中提取 model/lora/vae 引用)。
        """
        facts: list[EvidenceFact] = []

        # 尝试获取联合资产列表
        try:
            federated = self._asset_svc.get_federated_models()
        except Exception:
            federated = {}

        # 从 nodes_json 提取节点引用的模型/lora/vae id
        referenced_asset_ids: set[str] = set()
        for node in nodes_json:
            data = node.get("data", {}) or {}
            params = data.get("params", {}) or {}
            for key in ("model_id", "vae_id", "lora_ids", "checkpoint_id"):
                val = params.get(key)
                if isinstance(val, str) and val:
                    referenced_asset_ids.add(val)
                elif isinstance(val, list):
                    for v in val:
                        if isinstance(v, str) and v:
                            referenced_asset_ids.add(v)

        # 从联合资产中匹配
        all_models = federated.get("models", [])
        for model in all_models:
            asset_id = model.get("id") or model.get("name", "")
            if not asset_id:
                continue
            # 如果引用了资产或资产列表非空，全量采集（限制 50）
            if referenced_asset_ids and asset_id in referenced_asset_ids:
                facts.append(EvidenceFact(
                    evidence_id=f"pack:{run_id}:physical_assets:{_seq():04d}",
                    section="physical_assets",
                    target_path=None,
                    fact={
                        "asset_id": asset_id,
                        "name": model.get("name", ""),
                        "family": model.get("family", ""),
                        "semantic_role": model.get("semantic_role", ""),
                        "precision": model.get("precision", ""),
                        "file_size_bytes": model.get("file_size_bytes"),
                        "local_path_exists": model.get("local_path_exists", False),
                        "estimated_vram_gb": model.get("estimated_vram_gb"),
                        "tags": model.get("tags", []),
                    },
                    source_ref={"table": "federated_assets", "run_id": run_id},
                ))

        # 如果没有引用的资产，返回空 (不做全量拉取)
        return facts

    def _collect_runtime_env(
        self, run_id: str, _seq: Callable[[], int],
    ) -> list[EvidenceFact]:
        """采集 runtime_env section。来源: GPUConfigService。"""
        facts: list[EvidenceFact] = []

        try:
            gpus = self._gpu_svc.list_all(exclude_cloud=False)
        except Exception:
            gpus = []

        for gpu in gpus:
            facts.append(EvidenceFact(
                evidence_id=f"pack:{run_id}:runtime_env:{_seq():04d}",
                section="runtime_env",
                target_path=None,
                fact={
                    "gpu_name": getattr(gpu, "name", ""),
                    "vram_total_gb": getattr(gpu, "max_vram_gb", None),
                    "backend": getattr(gpu, "backend", ""),
                    "instance_profile": getattr(gpu, "instance_profile", ""),
                    "supports_quantized_model": getattr(gpu, "supports_quantized_model", False),
                    "notes": getattr(gpu, "notes", ""),
                },
                source_ref={"table": "gpu_configs", "run_id": run_id},
            ))

        return facts


# ── Helpers ────────────────────────────────────────────────────────

def _truncate_text(text: str, max_len: int) -> str:
    """截断文本: head 40% + [TRUNCATED] + tail 40%"""
    if not isinstance(text, str):
        text = str(text)
    if len(text) <= max_len:
        return text
    head_len = int(max_len * 0.4)
    tail_len = max_len - head_len - 30  # reserve for truncation marker
    if tail_len < 10:
        tail_len = 10
    return f"{text[:head_len]} ... [TRUNCATED {len(text) - max_len} chars] ... {text[-tail_len:]}"


def _size_stats(obj: dict) -> dict:
    """返回 dict 的粗略 size 统计 (不展开内容)。"""
    total_keys = len(obj)
    total_chars = len(_json.dumps(obj, ensure_ascii=False, default=str))
    return {
        "total_keys": total_keys,
        "total_chars": total_chars,
    }
