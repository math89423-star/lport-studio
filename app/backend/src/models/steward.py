"""Steward（资源管家）持久化模型。

三张表分别承载审批、审计和后台作业，和生成任务的 ``task_logs`` 解耦：
- 审批：写操作先落 pending，用户确认后才执行；
- 审计：工具调用的最小证据链，不保存敏感大字段；
- 作业：模型下载等长任务的状态与进度，页面可轮询。
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.core.extensions import db

try:
    from sqlalchemy.dialects.mysql import LONGTEXT
except Exception:  # pragma: no cover - 非 MySQL 环境
    LONGTEXT = None

_LONG_TEXT = db.Text().with_variant(LONGTEXT, 'mysql') if LONGTEXT is not None else db.Text()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_json(raw: Optional[str]) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


class StewardApproval(db.Model):
    __tablename__ = 'steward_approvals'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    token = db.Column(db.String(64), nullable=False, unique=True, index=True)
    session_id = db.Column(db.String(100), nullable=True, index=True)
    tool_name = db.Column(db.String(80), nullable=False, index=True)
    permission = db.Column(db.String(20), nullable=False, default='write')
    summary = db.Column(db.String(255), nullable=False, default='')
    details_json = db.Column(_LONG_TEXT, nullable=True)
    args_json = db.Column(_LONG_TEXT, nullable=False)
    args_hash = db.Column(db.String(64), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default='pending', index=True)
    result_json = db.Column(_LONG_TEXT, nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now)
    expires_at = db.Column(db.DateTime, nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)
    executed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self, include_args: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            'token': self.token,
            'session_id': self.session_id,
            'tool': self.tool_name,
            'permission': self.permission,
            'summary': self.summary,
            'details': _parse_json(self.details_json) or {},
            'status': self.status,
            'result': _parse_json(self.result_json),
            'error': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'expires_at': self.expires_at.isoformat() if self.expires_at else None,
            'decided_at': self.decided_at.isoformat() if self.decided_at else None,
            'executed_at': self.executed_at.isoformat() if self.executed_at else None,
        }
        if include_args:
            payload['args'] = _parse_json(self.args_json) or {}
        return payload


class StewardAudit(db.Model):
    __tablename__ = 'steward_audit'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    session_id = db.Column(db.String(100), nullable=True, index=True)
    tool_name = db.Column(db.String(80), nullable=False, index=True)
    permission = db.Column(db.String(20), nullable=False, default='read')
    args_digest = db.Column(db.String(64), nullable=False, default='')
    status = db.Column(db.String(20), nullable=False, default='ok', index=True)
    summary = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now, index=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'session_id': self.session_id,
            'tool': self.tool_name,
            'permission': self.permission,
            'args_digest': self.args_digest,
            'status': self.status,
            'summary': self.summary,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class StewardJob(db.Model):
    __tablename__ = 'steward_jobs'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.String(40), primary_key=True, default=lambda: f'stewardjob_{uuid.uuid4().hex[:16]}')
    approval_token = db.Column(db.String(64), nullable=True, unique=True, index=True)
    kind = db.Column(db.String(40), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default='queued', index=True)
    payload_json = db.Column(_LONG_TEXT, nullable=True)
    progress_json = db.Column(_LONG_TEXT, nullable=True)
    result_json = db.Column(_LONG_TEXT, nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utc_now, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'kind': self.kind,
            'status': self.status,
            'payload': _parse_json(self.payload_json) or {},
            'progress': _parse_json(self.progress_json) or {},
            'result': _parse_json(self.result_json),
            'error': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
