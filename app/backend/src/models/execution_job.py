# backend/app/models/execution_job.py
"""Atelier 执行契约的持久化模型。

execution_jobs      — 冻结的 JobSpec 与内部 task_id 的映射
execution_slots     — 每张 GPU 的执行槽位，供能力目录报价与任务分配使用
execution_receipts  — 任务终态回执，独立于可能被清理的 TaskLog
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from src.core.extensions import db


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ExecutionJob(db.Model):
    __tablename__ = 'execution_jobs'
    __table_args__ = {'extend_existing': True}

    job_id = db.Column(db.String(64), primary_key=True)
    task_id = db.Column(db.String(36), unique=True, nullable=True, index=True)
    request_id = db.Column(db.String(100), nullable=False)
    plan_id = db.Column(db.String(100), nullable=False)
    capability_id = db.Column(db.String(100), nullable=False)
    project_id = db.Column(db.String(64), nullable=False, default='default', index=True)
    idempotency_key = db.Column(db.String(128), unique=True, nullable=True, index=True)
    workflow_version = db.Column(db.String(64), nullable=False)
    param_schema_version = db.Column(db.String(64), nullable=False)
    params_hash = db.Column(db.String(80), nullable=False)
    priority = db.Column(db.Integer, nullable=False, default=100)
    attempt = db.Column(db.Integer, nullable=False, default=1)
    status = db.Column(db.String(20), nullable=False, default='queued')
    engine_type = db.Column(db.String(20), nullable=False)
    provider = db.Column(db.String(50), nullable=True)
    gpu_node_id = db.Column(db.String(20), nullable=True)
    slot_id = db.Column(db.String(64), nullable=True)
    actual_cost_usd = db.Column(db.Float, nullable=False, default=0.0)
    spec_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    def spec(self) -> dict[str, Any]:
        if not self.spec_json:
            return {}
        try:
            value = json.loads(self.spec_json)
        except (json.JSONDecodeError, TypeError):
            return {}
        return value if isinstance(value, dict) else {}

    def to_dict(self, task_status: str | None = None) -> dict[str, Any]:
        return {
            'job_id': self.job_id,
            'task_id': self.task_id,
            'request_id': self.request_id,
            'plan_id': self.plan_id,
            'capability_id': self.capability_id,
            'project_id': self.project_id,
            'idempotency_key': self.idempotency_key,
            'workflow_version': self.workflow_version,
            'param_schema_version': self.param_schema_version,
            'params_hash': self.params_hash,
            'priority': self.priority,
            'attempt': self.attempt,
            'status': task_status or self.status,
            'engine_type': self.engine_type,
            'provider': self.provider,
            'gpu_node_id': self.gpu_node_id,
            'slot_id': self.slot_id,
            'actual_cost_usd': self.actual_cost_usd,
            'spec': self.spec(),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class ExecutionSlot(db.Model):
    __tablename__ = 'execution_slots'
    __table_args__ = (
        db.UniqueConstraint('gpu_node_id', 'slot_index', name='uq_execution_slot_gpu_index'),
        {'extend_existing': True},
    )

    id = db.Column(db.String(64), primary_key=True)
    gpu_node_id = db.Column(db.String(20), nullable=False, index=True)
    slot_index = db.Column(db.Integer, nullable=False, default=0)
    capacity = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            'slot_id': self.id,
            'gpu_node_id': self.gpu_node_id,
            'slot_index': self.slot_index,
            'capacity': self.capacity,
            'is_active': self.is_active,
        }


class ExecutionReceipt(db.Model):
    __tablename__ = 'execution_receipts'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    receipt_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    def receipt(self) -> dict[str, Any]:
        if not self.receipt_json:
            return {}
        try:
            value = json.loads(self.receipt_json)
        except (json.JSONDecodeError, TypeError):
            return {}
        return value if isinstance(value, dict) else {}

    def to_dict(self) -> dict[str, Any]:
        return {
            'job_id': self.job_id,
            'status': self.status,
            'receipt': self.receipt(),
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
