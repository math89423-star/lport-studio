"""L3 执行持久化模型

workflow_runs  — 一次工作流运行的完整生命周期
node_runs      — 每个节点的执行状态、输入输出、错误信息
execution_events — 执行过程事件，用于恢复、追踪和调试
"""

import json
import uuid
from datetime import datetime
from enum import Enum

from src.core.extensions import db


class WorkflowRunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @classmethod
    def terminal_statuses(cls) -> set["WorkflowRunStatus"]:
        return {cls.COMPLETED, cls.FAILED, cls.CANCELLED}

    @property
    def is_terminal(self) -> bool:
        return self in self.terminal_statuses()


class NodeRunStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"
    PAUSED = "paused"
    STALE = "stale"
    EDITED = "edited"

    @classmethod
    def reusable_statuses(cls) -> set["NodeRunStatus"]:
        """可复用缓存的 checkpoint 状态——这些状态表示节点输出有效。"""
        return {cls.COMPLETED, cls.EDITED}


class WorkflowRun(db.Model):
    __tablename__ = 'workflow_runs'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status = db.Column(db.String(20), nullable=False, default='queued')
    nodes_json = db.Column(db.Text, nullable=False)
    edges_json = db.Column(db.Text, nullable=False)
    final_output = db.Column(db.Text, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    paused_at_node_id = db.Column(db.String(100), nullable=True)
    pause_reason = db.Column(db.String(50), nullable=True)
    revision = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    node_runs = db.relationship(
        'NodeRun', backref='workflow_run', lazy='select',
        cascade='all, delete-orphan',
    )
    execution_events = db.relationship(
        'ExecutionEvent', backref='workflow_run', lazy='select',
        cascade='all, delete-orphan',
    )

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'status': self.status,
            'nodes_json': self._parse_json(self.nodes_json),
            'edges_json': self._parse_json(self.edges_json),
            'final_output': self._parse_json(self.final_output),
            'paused_at_node_id': self.paused_at_node_id,
            'pause_reason': self.pause_reason,
            'revision': self.revision,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    @staticmethod
    def _parse_json(value):
        if not value:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        return value


class NodeRun(db.Model):
    __tablename__ = 'node_runs'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_run_id = db.Column(
        db.String(36), db.ForeignKey('workflow_runs.id'), nullable=False, index=True,
    )
    node_id = db.Column(db.String(100), nullable=False)
    node_type = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='queued')
    engine_type = db.Column(db.String(50), nullable=True)
    attempt = db.Column(db.Integer, nullable=False, default=1)
    input_snapshot = db.Column(db.Text, nullable=True)
    output_snapshot = db.Column(db.Text, nullable=True)
    input_hash = db.Column(db.String(64), nullable=True, index=True)
    output_hash = db.Column(db.String(64), nullable=True)
    error_code = db.Column(db.String(50), nullable=True)
    failure_reason = db.Column(db.Text, nullable=True)
    retryable = db.Column(db.Boolean, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'workflow_run_id': self.workflow_run_id,
            'node_id': self.node_id,
            'node_type': self.node_type,
            'status': self.status,
            'engine_type': self.engine_type,
            'attempt': self.attempt,
            'input_snapshot': self._parse_json(self.input_snapshot),
            'output_snapshot': self._parse_json(self.output_snapshot),
            'input_hash': self.input_hash,
            'output_hash': self.output_hash,
            'error_code': self.error_code,
            'failure_reason': self.failure_reason,
            'retryable': self.retryable,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }

    @staticmethod
    def _parse_json(value):
        if not value:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        return value


class ExecutionEvent(db.Model):
    __tablename__ = 'execution_events'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    workflow_run_id = db.Column(
        db.String(36), db.ForeignKey('workflow_runs.id'), nullable=False, index=True,
    )
    node_run_id = db.Column(
        db.String(36), db.ForeignKey('node_runs.id'), nullable=True, index=True,
    )
    event_type = db.Column(db.String(50), nullable=False)
    payload = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'workflow_run_id': self.workflow_run_id,
            'node_run_id': self.node_run_id,
            'event_type': self.event_type,
            'payload': self._parse_json(self.payload),
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
        }

    @staticmethod
    def _parse_json(value):
        if not value:
            return None
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        return value


class Breakpoint(db.Model):
    """断点模型 — 支持 per-node 断点设置。

    断点挂载在 workflow_run 上，节点完成后触发暂停。
    source: user_manual (用户手动设置) / node_requested (节点内部请求，如 Node R ambiguous)
    gate_policy: global_barrier (暂停整个 run) / descendants_only (仅暂停下游，预留)
    """

    __tablename__ = 'breakpoints'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = db.Column(
        db.String(36), db.ForeignKey('workflow_runs.id'), nullable=False, index=True,
    )
    node_id = db.Column(db.String(100), nullable=False)
    scope = db.Column(db.String(20), nullable=False, default='run')
    mode = db.Column(db.String(20), nullable=False, default='pause_after')
    source = db.Column(db.String(20), nullable=False, default='user_manual')
    gate_policy = db.Column(db.String(20), nullable=False, default='global_barrier')
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'run_id': self.run_id,
            'node_id': self.node_id,
            'scope': self.scope,
            'mode': self.mode,
            'source': self.source,
            'gate_policy': self.gate_policy,
            'active': self.active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
