"""Edit Checkpoint 用例 — 校验编辑 patch + 持久化 edited checkpoint + 级联下游失效。"""

import json as _json
from typing import Any, Dict, List, Tuple

from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.domain.checkpoint.editable_registry import validate_edit_patch
from src.utils.hash_service import compute_output_hash, compute_input_hash


class EditCheckpointUseCase:
    """编辑节点 checkpoint 输出 + 触发下游失效。"""

    def __init__(self, exec_repo: ExecutionRepository):
        self._exec_repo = exec_repo

    def inspect_checkpoint(
        self, run_id: str, node_id: str,
    ) -> Dict[str, Any]:
        """获取节点的可检查数据，包含可编辑字段元信息。"""
        from src.domain.checkpoint.editable_registry import get_editable_fields

        node_run = self._exec_repo.find_checkpoint_by_node(run_id, node_id)
        if not node_run:
            return {"found": False, "run_id": run_id, "node_id": node_id}

        output = None
        if node_run.output_snapshot:
            output = (
                _json.loads(node_run.output_snapshot)
                if isinstance(node_run.output_snapshot, str)
                else node_run.output_snapshot
            )

        editable_fields = get_editable_fields(node_run.node_type)

        return {
            "found": True,
            "run_id": run_id,
            "node_id": node_id,
            "node_type": node_run.node_type,
            "status": node_run.status,
            "input_hash": node_run.input_hash,
            "output_hash": node_run.output_hash,
            "output": output,
            "editable_fields": [
                {
                    "json_path": f.json_path,
                    "edit_mode": f.edit_mode.value,
                    "invalidate_scope": f.invalidate_scope.value,
                    "user_label": f.user_label,
                    "help_text": f.help_text,
                }
                for f in editable_fields
            ],
            "downstream_impact": self._compute_downstream_impact(run_id, node_id),
        }

    def edit_checkpoint(
        self,
        run_id: str,
        node_id: str,
        edit_type: str,
        patch: Dict[str, Any],
        base_revision: int,
        edit_reason: str = "",
    ) -> Dict[str, Any]:
        """编辑节点 checkpoint 输出。

        流程:
        1. 检查 run 状态（必须 paused）
        2. 检查 revision 匹配
        3. 校验 patch（editable_registry）
        4. 应用 patch → 新 output
        5. 计算新 hash → mark edited
        6. 级联标记下游 stale
        7. 返回结果
        """
        # 1. 状态检查
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            return {"success": False, "error": "Run not found", "code": 404}

        from src.models.execution_models import WorkflowRunStatus
        if run.status != WorkflowRunStatus.PAUSED.value:
            return {
                "success": False, "code": 400,
                "error": f"Run 状态为 {run.status}，只有 paused 状态允许编辑。",
            }

        # 2. Revision 并发检查
        if run.revision != base_revision:
            return {
                "success": False, "code": 409,
                "error": f"Revision 冲突: 期望 {base_revision}, 实际 {run.revision}",
            }

        # 3. 获取 checkpoint
        node_run = self._exec_repo.find_checkpoint_by_node(run_id, node_id)
        if not node_run:
            return {"success": False, "error": "Checkpoint not found", "code": 404}

        # 4. 校验 patch
        validation = validate_edit_patch(node_run.node_type, patch)
        if not validation["valid"]:
            return {
                "success": False, "code": 422,
                "error": "编辑校验失败",
                "validation": validation,
            }

        # 5. 应用 patch
        current_output = {}
        if node_run.output_snapshot:
            current_output = (
                _json.loads(node_run.output_snapshot)
                if isinstance(node_run.output_snapshot, str)
                else node_run.output_snapshot
            )

        edited_output = {**current_output}
        edited_output.update(patch)
        edited_output["_edited_by"] = "user"
        edited_output["_edit_reason"] = edit_reason
        edited_output["_edited_at"] = None  # 将由 repository 填充时间戳

        # 6. 计算新 hash
        new_input_hash = compute_input_hash(
            node_id=node_id,
            node_type=node_run.node_type,
            resolved_inputs=edited_output,
            params={},
            upstream_hashes=[],
        )
        new_output_hash = compute_output_hash(edited_output)

        # 7. 持久化 edited checkpoint
        if not self._exec_repo.mark_node_edited(
            node_run.id, edited_output, new_input_hash, new_output_hash,
        ):
            return {"success": False, "error": "持久化 edited checkpoint 失败", "code": 500}

        # 8. 下游失效
        from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge
        run_nodes = _json.loads(run.nodes_json)
        run_edges = _json.loads(run.edges_json)

        pipeline = Pipeline(
            pipeline_id=run_id,
            nodes=[PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
                   for n in run_nodes],
            edges=[PipelineEdge(from_node=e.get('from') or e.get('source'),
                                to_node=e.get('to') or e.get('target'),
                                source_handle=e.get('sourceHandle'),
                                target_handle=e.get('targetHandle'))
                   for e in run_edges],
        )

        downstream = pipeline.get_downstream_nodes(node_id)
        stale_count = self._exec_repo.mark_stale_downstream(run_id, list(downstream))

        # 9. 递增 revision
        self._exec_repo.increment_revision(run_id)

        return {
            "success": True,
            "data": {
                "run_id": run_id,
                "node_id": node_id,
                "new_input_hash": new_input_hash,
                "new_output_hash": new_output_hash,
                "stale_count": stale_count,
                "stale_nodes": list(downstream),
                "invalid_scopes": validation.get("invalid_scopes", []),
                "warnings": validation.get("warnings", []),
            },
        }

    def rerun_node(
        self,
        run_id: str,
        node_id: str,
        base_revision: int,
        params_patch: Dict[str, Any] = None,
    ) -> Dict[str, Any]:
        """重跑单个节点 — 标记节点 stale 并返回 resume 所需信息。

        实际重跑由 resume API 触发（复用 prepare_rerun + execute_nodes 路径）。
        本方法仅做: 状态检查 + revision 检查 + 标记 stale + 返回下游列表。
        """
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            return {"success": False, "error": "Run not found", "code": 404}

        from src.models.execution_models import WorkflowRunStatus
        if run.status != WorkflowRunStatus.PAUSED.value:
            return {
                "success": False, "code": 400,
                "error": f"Run 状态为 {run.status}，只有 paused 状态允许 rerun。",
            }

        if run.revision != base_revision:
            return {
                "success": False, "code": 409,
                "error": f"Revision 冲突: 期望 {base_revision}, 实际 {run.revision}",
            }

        # 标记该节点 stale
        node_run = self._exec_repo.find_checkpoint_by_node(run_id, node_id)
        if node_run:
            self._exec_repo.mark_node_stale(node_run.id)

        # 下游失效
        import json as _json2
        from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge
        run_nodes = _json2.loads(run.nodes_json)
        run_edges = _json2.loads(run.edges_json)

        pipeline = Pipeline(
            pipeline_id=run_id,
            nodes=[PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
                   for n in run_nodes],
            edges=[PipelineEdge(from_node=e.get('from') or e.get('source'),
                                to_node=e.get('to') or e.get('target'),
                                source_handle=e.get('sourceHandle'),
                                target_handle=e.get('targetHandle'))
                   for e in run_edges],
        )

        downstream = set(pipeline.get_downstream_nodes(node_id)) | {node_id}
        stale_count = self._exec_repo.mark_stale_downstream(run_id, list(downstream))

        self._exec_repo.increment_revision(run_id)

        return {
            "success": True,
            "data": {
                "run_id": run_id,
                "node_id": node_id,
                "stale_count": stale_count,
                "stale_nodes": list(downstream),
                "message": f"节点 {node_id} + {stale_count} 个下游已标记 stale。通过 POST /resume 续跑。",
            },
        }

    def _compute_downstream_impact(self, run_id: str, node_id: str) -> Dict[str, Any]:
        """计算编辑 node_id 会影响的下游节点列表。"""
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            return {"downstream_nodes": [], "count": 0}

        import json as _json
        from src.domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge

        run_nodes = _json.loads(run.nodes_json)
        run_edges = _json.loads(run.edges_json)

        pipeline = Pipeline(
            pipeline_id=run_id,
            nodes=[PipelineNode(id=n['id'], type=n['type'], data=n.get('data', {}))
                   for n in run_nodes],
            edges=[PipelineEdge(from_node=e.get('from') or e.get('source'),
                                to_node=e.get('to') or e.get('target'),
                                source_handle=e.get('sourceHandle'),
                                target_handle=e.get('targetHandle'))
                   for e in run_edges],
        )

        downstream = pipeline.get_downstream_nodes(node_id)
        return {
            "downstream_nodes": list(downstream),
            "count": len(downstream),
        }
