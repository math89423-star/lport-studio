"""执行持久化仓库

所有 workflow_run / node_run / execution_event 状态变更必须通过本仓库完成。
禁止调用方直接写 ORM 字段或裸 SQL。
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from src.core.extensions import db
from src.models.execution_models import (
    Breakpoint,
    ExecutionEvent,
    NodeRun,
    NodeRunStatus,
    WorkflowRun,
    WorkflowRunStatus,
)


class ExecutionRepository:
    """工作流执行持久化协调层。"""

    # ------------------------------------------------------------------
    # WorkflowRun
    # ------------------------------------------------------------------

    def create_workflow_run(
        self,
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
    ) -> WorkflowRun:
        """创建工作流运行记录，同时为所有节点创建 NodeRun（初始 queued）。"""
        run = WorkflowRun(
            nodes_json=json.dumps(nodes, ensure_ascii=False),
            edges_json=json.dumps(edges, ensure_ascii=False),
            status=WorkflowRunStatus.QUEUED.value,
        )
        db.session.add(run)
        db.session.flush()  # 获取 run.id

        for node in nodes:
            node_run = NodeRun(
                workflow_run_id=run.id,
                node_id=node.get('id', ''),
                node_type=node.get('type', ''),
                status=NodeRunStatus.QUEUED.value,
            )
            db.session.add(node_run)
            self._add_event(run.id, node_run.id, 'node_queued',
                            {'node_id': node_run.node_id, 'node_type': node_run.node_type})

        self._add_event(run.id, None, 'run_created',
                        {'node_count': len(nodes), 'edge_count': len(edges)})
        db.session.commit()
        return run

    def get_workflow_run(self, run_id: str) -> Optional[WorkflowRun]:
        return db.session.get(WorkflowRun, run_id)

    def list_recent_runs(self, limit: int = 20) -> List[WorkflowRun]:
        """列出最近的 workflow_runs"""
        return (
            WorkflowRun.query
            .order_by(WorkflowRun.created_at.desc())
            .limit(min(limit, 100))
            .all()
        )

    def transition_run_status(self, run_id: str, to_status: WorkflowRunStatus) -> bool:
        """原子化地更新 workflow_run 状态。"""
        try:
            run = db.session.get(WorkflowRun, run_id)
            if not run:
                return False

            if to_status == WorkflowRunStatus.RUNNING:
                run.status = to_status.value
                run.started_at = datetime.now(timezone.utc)
            elif to_status in (WorkflowRunStatus.COMPLETED, WorkflowRunStatus.FAILED,
                               WorkflowRunStatus.CANCELLED):
                run.status = to_status.value
                run.completed_at = datetime.now(timezone.utc)
            else:
                run.status = to_status.value

            self._add_event(run_id, None, f'run_{to_status.value}')
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def cancel_workflow_run(self, run_id: str) -> bool:
        """取消工作流：标记 run 为 cancelled，queued 节点 skipped、running 节点 cancelled。

        running 节点一并标 cancelled：正在执行的插件调用无法强制打断（LLM 请求已发出），
        但先标终态可以让前端立刻停止等待/续跑，不必空等到那个节点自己跑完。
        节点随后真跑完时，complete_node 仍会按事实把状态改回 completed。
        """
        try:
            run = db.session.get(WorkflowRun, run_id)
            if not run:
                return False

            run.status = WorkflowRunStatus.CANCELLED.value
            run.completed_at = datetime.now(timezone.utc)

            queued_nodes = NodeRun.query.filter_by(
                workflow_run_id=run_id, status=NodeRunStatus.QUEUED.value,
            ).all()
            for nr in queued_nodes:
                nr.status = NodeRunStatus.SKIPPED.value
                self._add_event(run_id, nr.id, 'node_skipped',
                                {'reason': 'Workflow cancelled'})

            running_nodes = NodeRun.query.filter_by(
                workflow_run_id=run_id, status=NodeRunStatus.RUNNING.value,
            ).all()
            for nr in running_nodes:
                nr.status = NodeRunStatus.CANCELLED.value
                nr.completed_at = datetime.now(timezone.utc)
                self._add_event(run_id, nr.id, 'node_cancelled',
                                {'reason': 'Workflow cancelled'})

            self._add_event(run_id, None, 'run_cancelled')
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def is_cancelled(self, run_id: str) -> bool:
        """轻量取消检查 —— 只查状态字段，不加载整个 ORM 对象。

        先 rollback 结束当前事务再查：后台执行线程里的 session 是个长事务，
        SQLite 下会一直持有旧的读快照 —— 看不到别的线程/进程刚提交的 cancel 状态，
        结果就是「用户点了中止，节点照跑到底」。
        """
        try:
            db.session.rollback()
        except Exception:
            pass
        try:
            row = db.session.query(WorkflowRun.status).filter_by(id=run_id).first()
            return row is not None and row[0] == WorkflowRunStatus.CANCELLED.value
        except Exception:
            return False

    # ------------------------------------------------------------------
    # NodeRun
    # ------------------------------------------------------------------

    def get_node_runs(self, run_id: str) -> List[NodeRun]:
        # 不按 id 排序（UUID 顺序不确定），SQLite 默认按插入顺序返回
        return NodeRun.query.filter_by(workflow_run_id=run_id).all()

    def get_node_run(self, node_run_id: str) -> Optional[NodeRun]:
        return db.session.get(NodeRun, node_run_id)

    def start_node(self, node_run_id: str) -> bool:
        """节点开始执行：status → running, started_at = now。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.RUNNING.value
            nr.started_at = datetime.now(timezone.utc)
            self._add_event(nr.workflow_run_id, node_run_id, 'node_started',
                            {'node_id': nr.node_id, 'node_type': nr.node_type})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def complete_node(self, node_run_id: str, output_snapshot: Dict[str, Any]) -> bool:
        """节点执行成功：status → completed, output_snapshot。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.COMPLETED.value
            nr.output_snapshot = json.dumps(output_snapshot, ensure_ascii=False)
            nr.completed_at = datetime.now(timezone.utc)
            self._add_event(nr.workflow_run_id, node_run_id, 'node_completed',
                            {'node_id': nr.node_id})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def fail_node(
        self, node_run_id: str,
        error_code: str, failure_reason: str,
        retryable: bool = False,
        output_snapshot: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """节点执行失败：status → failed, 记录 error_code/failure_reason/retryable。

        output_snapshot 可选：用于持久化失败时的上下文数据（如 safety_report）。
        """
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.FAILED.value
            nr.error_code = error_code
            nr.failure_reason = failure_reason
            nr.retryable = retryable
            nr.completed_at = datetime.now(timezone.utc)
            if output_snapshot is not None:
                nr.output_snapshot = json.dumps(output_snapshot, ensure_ascii=False)
            self._add_event(nr.workflow_run_id, node_run_id, 'node_failed', {
                'node_id': nr.node_id,
                'error_code': error_code,
                'failure_reason': failure_reason,
                'retryable': retryable,
            })
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def cancel_node(self, node_run_id: str, reason: str = "Cancelled") -> bool:
        """节点取消：status → cancelled。已终态（completed/failed/cancelled）的节点不动。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            if nr.status in (NodeRunStatus.COMPLETED.value, NodeRunStatus.FAILED.value,
                             NodeRunStatus.CANCELLED.value):
                return False
            nr.status = NodeRunStatus.CANCELLED.value
            nr.completed_at = datetime.now(timezone.utc)
            self._add_event(nr.workflow_run_id, nr.id, 'node_cancelled', {'reason': reason})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def skip_node(self, node_run_id: str, reason: str = "Cancelled") -> bool:
        """跳过节点：status → skipped。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.SKIPPED.value
            self._add_event(nr.workflow_run_id, node_run_id, 'node_skipped',
                            {'node_id': nr.node_id, 'reason': reason})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def complete_node_with_hash(
        self, node_run_id: str,
        output_snapshot: Dict[str, Any],
        input_hash: str,
        output_hash: str,
    ) -> bool:
        """节点完成并保存 checkpoint hash（Phase 1+2）。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.COMPLETED.value
            nr.output_snapshot = json.dumps(output_snapshot, ensure_ascii=False)
            nr.input_hash = input_hash
            nr.output_hash = output_hash
            nr.completed_at = datetime.now(timezone.utc)
            self._add_event(nr.workflow_run_id, node_run_id, 'node_completed', {
                'node_id': nr.node_id,
                'input_hash': input_hash,
                'output_hash': output_hash,
            })
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def find_valid_checkpoint(
        self, run_id: str, node_id: str, input_hash: str,
    ) -> Optional[NodeRun]:
        """查找可复用的 checkpoint：相同 input_hash + 状态为 completed/edited。"""
        return NodeRun.query.filter_by(
            workflow_run_id=run_id,
            node_id=node_id,
            input_hash=input_hash,
        ).filter(
            NodeRun.status.in_([NodeRunStatus.COMPLETED.value, NodeRunStatus.EDITED.value])
        ).first()

    def find_checkpoint_by_node(
        self, run_id: str, node_id: str,
    ) -> Optional[NodeRun]:
        """查找节点的最新 checkpoint（不限制 input_hash）。"""
        return NodeRun.query.filter_by(
            workflow_run_id=run_id,
            node_id=node_id,
        ).order_by(NodeRun.completed_at.desc()).first()

    def mark_node_paused(self, node_run_id: str) -> bool:
        """标记节点为 paused。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.PAUSED.value
            self._add_event(nr.workflow_run_id, node_run_id, 'node_paused',
                            {'node_id': nr.node_id})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def mark_node_stale(self, node_run_id: str) -> bool:
        """标记节点 checkpoint 为 stale。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.STALE.value
            self._add_event(nr.workflow_run_id, node_run_id, 'node_stale',
                            {'node_id': nr.node_id})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def mark_node_edited(
        self, node_run_id: str,
        output_snapshot: Dict[str, Any],
        input_hash: str, output_hash: str,
    ) -> bool:
        """标记节点 checkpoint 为 edited（用户编辑后）。"""
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.EDITED.value
            nr.output_snapshot = json.dumps(output_snapshot, ensure_ascii=False)
            nr.input_hash = input_hash
            nr.output_hash = output_hash
            self._add_event(nr.workflow_run_id, node_run_id, 'node_edited', {
                'node_id': nr.node_id,
                'input_hash': input_hash,
                'output_hash': output_hash,
            })
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def mark_stale_downstream(self, run_id: str, node_ids: List[str]) -> int:
        """批量标记下游节点为 stale。返回标记数量。"""
        try:
            count = 0
            for nid in node_ids:
                nrs = NodeRun.query.filter_by(
                    workflow_run_id=run_id, node_id=nid,
                ).filter(
                    NodeRun.status.in_([
                        NodeRunStatus.COMPLETED.value,
                        NodeRunStatus.QUEUED.value,
                    ])
                ).all()
                for nr in nrs:
                    nr.status = NodeRunStatus.STALE.value
                    self._add_event(run_id, nr.id, 'node_stale', {
                        'node_id': nr.node_id,
                        'reason': 'upstream changed',
                    })
                    count += 1
            db.session.commit()
            return count
        except Exception:
            db.session.rollback()
            return 0

    def mark_run_paused(
        self, run_id: str, paused_at_node_id: str,
        pause_reason: str = "user_manual",
    ) -> bool:
        """标记 run 为 paused，记录暂停节点和原因。"""
        try:
            run = db.session.get(WorkflowRun, run_id)
            if not run:
                return False
            run.status = WorkflowRunStatus.PAUSED.value
            run.paused_at_node_id = paused_at_node_id
            run.pause_reason = pause_reason
            run.revision = (run.revision or 0) + 1
            self._add_event(run_id, None, 'run_paused', {
                'paused_at_node_id': paused_at_node_id,
                'pause_reason': pause_reason,
            })
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def mark_run_resuming(self, run_id: str) -> bool:
        """标记 run 从 paused 恢复为 running。"""
        try:
            run = db.session.get(WorkflowRun, run_id)
            if not run or run.status != WorkflowRunStatus.PAUSED.value:
                return False
            run.status = WorkflowRunStatus.RUNNING.value
            run.paused_at_node_id = None
            run.pause_reason = None
            run.revision = (run.revision or 0) + 1
            self._add_event(run_id, None, 'run_resuming')
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def increment_revision(self, run_id: str) -> int:
        """递增 run revision 并返回新值（用于并发控制）。"""
        try:
            run = db.session.get(WorkflowRun, run_id)
            if not run:
                return 0
            run.revision = (run.revision or 0) + 1
            db.session.commit()
            return run.revision
        except Exception:
            db.session.rollback()
            return 0

    # ── Phase 7: Artifact validation ──────────────────────────────

    def validate_artifact_exists(self, node_run_id: str) -> bool:
        """检查 checkpoint 的输出 artifact 文件是否仍然存在。

        对 renderer 节点：检查 output_snapshot 中引用的图片路径是否可访问。
        对非 renderer 节点（纯 JSON 输出）：始终返回 True。
        """
        nr = db.session.get(NodeRun, node_run_id) if hasattr(db, 'session') else None
        if not nr or not nr.output_snapshot:
            return True  # 无输出，不算 artifact 丢失

        import json as _json
        import os
        output = (
            _json.loads(nr.output_snapshot)
            if isinstance(nr.output_snapshot, str)
            else nr.output_snapshot
        )

        # 检查 output 中是否包含文件路径
        if isinstance(output, dict):
            # AnimaRunManifest 格式: output_images[].path
            images = output.get("output_images") or output.get("images") or []
            for img in images:
                if isinstance(img, dict) and img.get("path"):
                    if not os.path.exists(img["path"]):
                        return False
            # 单图片路径
            for key in ("image_path", "output_path", "file_path"):
                p = output.get(key)
                if p and isinstance(p, str) and not p.startswith("data:") and not p.startswith("http"):
                    if not os.path.exists(p):
                        return False
        return True

    # ------------------------------------------------------------------
    # Breakpoint CRUD
    # ------------------------------------------------------------------

    def create_breakpoint(
        self,
        run_id: str,
        node_id: str,
        source: str = "user_manual",
        gate_policy: str = "global_barrier",
    ) -> Breakpoint:
        """创建断点。"""
        bp = Breakpoint(
            run_id=run_id,
            node_id=node_id,
            source=source,
            gate_policy=gate_policy,
        )
        db.session.add(bp)
        self._add_event(run_id, None, 'breakpoint_created', {
            'breakpoint_id': bp.id,
            'node_id': node_id,
            'source': source,
        })
        db.session.commit()
        return bp

    def get_breakpoints(self, run_id: str) -> List[Breakpoint]:
        """获取 run 的所有断点。"""
        return Breakpoint.query.filter_by(run_id=run_id, active=True).all()

    def deactivate_breakpoint(self, breakpoint_id: str) -> bool:
        """取消断点（软删除，设置 active=False）。"""
        try:
            bp = db.session.get(Breakpoint, breakpoint_id)
            if not bp:
                return False
            bp.active = False
            bp.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def get_active_breakpoints_for_node(
        self, run_id: str, node_id: str,
    ) -> List[Breakpoint]:
        """获取某个节点的活跃断点。"""
        return Breakpoint.query.filter_by(
            run_id=run_id, node_id=node_id, active=True,
        ).all()

    # ------------------------------------------------------------------

    def prepopulate_node(self, node_run_id: str, output_snapshot: Dict[str, Any]) -> bool:
        """预填充节点结果（rerun-from-node 上游复用）：status → completed，output_snapshot 来自旧 run。

        不调用 start_node——预填充节点不需要 running 状态转换。
        """
        try:
            nr = db.session.get(NodeRun, node_run_id)
            if not nr:
                return False
            nr.status = NodeRunStatus.COMPLETED.value
            nr.output_snapshot = json.dumps(output_snapshot, ensure_ascii=False)
            nr.completed_at = datetime.now(timezone.utc)
            self._add_event(nr.workflow_run_id, node_run_id, 'node_prepopulated',
                            {'node_id': nr.node_id, 'source': 'upstream_reuse'})
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    # ------------------------------------------------------------------
    # ExecutionEvent
    # ------------------------------------------------------------------

    def add_event(
        self, workflow_run_id: str, node_run_id: Optional[str],
        event_type: str, payload: Optional[Dict[str, Any]] = None,
    ) -> ExecutionEvent:
        """添加执行事件（公开方法，用于调用方记录自定义事件）。"""
        evt = self._add_event(workflow_run_id, node_run_id, event_type, payload)
        db.session.commit()
        return evt

    def get_events(self, run_id: str) -> List[ExecutionEvent]:
        return ExecutionEvent.query.filter_by(workflow_run_id=run_id).order_by(
            ExecutionEvent.timestamp.asc(),
        ).all()

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    def _add_event(
        self, workflow_run_id: str, node_run_id: Optional[str],
        event_type: str, payload: Optional[Dict[str, Any]] = None,
    ) -> ExecutionEvent:
        evt = ExecutionEvent(
            workflow_run_id=workflow_run_id,
            node_run_id=node_run_id,
            event_type=event_type,
            payload=json.dumps(payload, ensure_ascii=False) if payload else None,
        )
        db.session.add(evt)
        return evt
