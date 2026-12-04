# backend/app/services/static_review_application_service.py
"""StaticReviewApplicationService — Phase A 唯一写路径。

所有 yes/other 决策必须通过此服务应用修改，禁止裸改 DB / 裸改 checkpoint。
"""

import json as _json
from typing import Any

from src.application.checkpoint.edit_checkpoint_use_case import EditCheckpointUseCase
from src.core.extensions import db
from src.utils.deep_equal import deep_equal


class ApplyResult:
    """应用结果。"""
    def __init__(self, success: bool, applied_count: int, errors: list[str] = None):
        self.success = success
        self.applied_count = applied_count
        self.errors = errors or []

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "applied_count": self.applied_count,
            "errors": self.errors,
        }


class StaticReviewApplicationService:
    """应用审查提案的唯一入口。"""

    def __init__(
        self,
        edit_checkpoint_use_case: EditCheckpointUseCase,
        execution_repo,  # ExecutionRepository (for run param updates)
    ):
        self._edit_checkpoint_uc = edit_checkpoint_use_case
        self._exec_repo = execution_repo

    def apply_ops(
        self,
        run_id: str,
        ops: list[dict],
        pack_hash: str,
        prepare_rerun: bool = False,
    ) -> ApplyResult:
        """应用一组 ReviewOp。

        路由规则:
          param_sheet/<schema_id>/<field> → 更新 run 参数
          checkpoint/<node_id>/<output_field> → 调用 EditCheckpointUseCase

        禁止: 直接改 DB、直接改 checkpoint 表、自动 rerun
        """
        applied = 0
        errors: list[str] = []

        for op_dict in ops:
            op = _normalize_op(op_dict)
            target = op.get("target", "")
            old_value = op.get("old_value")
            new_value = op.get("new_value")

            try:
                if target.startswith("param_sheet/"):
                    self._apply_param_sheet_op(run_id, target, old_value, new_value)
                elif target.startswith("checkpoint/"):
                    self._apply_checkpoint_op(run_id, target, old_value, new_value)
                else:
                    errors.append(f"Unknown target prefix: {target}")
                    continue
                applied += 1
            except Exception as e:
                errors.append(f"Failed to apply {target}: {e}")

        return ApplyResult(
            success=len(errors) == 0,
            applied_count=applied,
            errors=errors,
        )

    # ── Private ───────────────────────────────────────────────────

    def _apply_param_sheet_op(
        self, run_id: str, target: str, old_value: Any, new_value: Any,
    ) -> None:
        """更新 pipeline run 的参数值。

        target 格式: param_sheet/<schema_id>/<field>

        通过修改 workflow_run.nodes_json 中的节点 data.params 实现。
        """
        parts = target.split("/")
        if len(parts) < 3:
            raise ValueError(f"Invalid param_sheet target: {target}")

        schema_id = parts[1]
        field = parts[2]

        # 加载 run
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            raise ValueError(f"Run not found: {run_id}")

        nodes = _json.loads(run.nodes_json) if isinstance(run.nodes_json, str) else run.nodes_json

        # 找到对应 param_schema 节点
        found = False
        for node in nodes:
            ntype = node.get("type", "")
            if ntype == f"param_schema:{schema_id}" or ntype == schema_id:
                data = node.get("data", {}) or {}
                params = data.get("params", {}) or {}
                if field in params:
                    current = params[field]
                    # 验证 old_value
                    if not deep_equal(old_value, current):
                        raise ValueError(
                            f"old_value mismatch for {target}: "
                            f"expected={current}, got={old_value}"
                        )
                    params[field] = new_value
                    node["data"]["params"] = params
                    found = True
                    break

        if not found:
            # 参数可能在 run 级别的 context 中，尝试在任意节点中搜索
            for node in nodes:
                data = node.get("data", {}) or {}
                params = data.get("params", {}) or {}
                if field in params:
                    current = params[field]
                    if not deep_equal(old_value, current):
                        raise ValueError(
                            f"old_value mismatch for {target}: "
                            f"expected={current}, got={old_value}"
                        )
                    params[field] = new_value
                    node["data"]["params"] = params
                    found = True
                    break

        if not found:
            raise ValueError(f"Field {field} not found in any node for schema {schema_id}")

        # 持久化 — 走 SQLAlchemy session (service 层允许 ORM 访问)
        run.nodes_json = _json.dumps(nodes, ensure_ascii=False)
        db.session.commit()

    def _apply_checkpoint_op(
        self, run_id: str, target: str, old_value: Any, new_value: Any,
    ) -> None:
        """通过 EditCheckpointUseCase 修改 checkpoint。

        target 格式: checkpoint/<node_id>/<output_field>
        """
        parts = target.split("/")
        if len(parts) < 2:
            raise ValueError(f"Invalid checkpoint target: {target}")

        node_id = parts[1]
        output_field = parts[2] if len(parts) > 2 else "output"

        # 检查 run 状态并获取 base_revision
        run = self._exec_repo.get_workflow_run(run_id)
        if not run:
            raise ValueError(f"Run not found: {run_id}")

        # 构建 patch: 修改指定 output_field
        patch = {output_field: new_value}

        result = self._edit_checkpoint_uc.edit_checkpoint(
            run_id=run_id,
            node_id=node_id,
            edit_type="replace",
            patch=patch,
            base_revision=run.revision,
            edit_reason="static_review_apply",
        )

        if not result.get("success"):
            raise RuntimeError(f"Edit checkpoint failed: {result.get('error', 'unknown')}")

def _normalize_op(op_dict: dict) -> dict:
    """标准化 op dict: 兼容 {'op': 'replace', 'target': ..., 'old_value': ..., 'new_value': ...}"""
    return {
        "op": op_dict.get("op", "replace"),
        "target": op_dict.get("target", ""),
        "old_value": op_dict.get("old_value"),
        "new_value": op_dict.get("new_value"),
    }
