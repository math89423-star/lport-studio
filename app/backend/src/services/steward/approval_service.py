"""Steward 审批账本与执行入口。

写操作永远只在这里落 pending；审批通过后才调用具体执行器。审批表是
Gunicorn 多 worker 下唯一可信状态源，不使用进程内字典。

审批卡是用户对一次具体写操作的显式确认，默认长期有效，不按时间自动
过期；执行器仍会按审批快照复核文件/环境状态，避免旧确认直接落到已变化
的目标上。
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from src.core.extensions import db
from src.models.steward import StewardApproval
from src.services.steward.audit_service import StewardAuditService
from src.utils.logger import global_logger


class StewardApprovalService:
    @staticmethod
    def _hash_args(args: dict[str, Any]) -> str:
        raw = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]

    @staticmethod
    def create(
        *,
        session_id: Optional[str],
        tool_name: str,
        args: dict[str, Any],
        summary: str,
        details: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        args_hash = StewardApprovalService._hash_args(args)
        # 同一会话、同一工具、同一参数重复调用时复用 pending，避免 Agent
        # 重试或模型抖动生成多张相同审批卡。
        existing = StewardApproval.query.filter_by(
            session_id=session_id or None,
            tool_name=tool_name,
            args_hash=args_hash,
            status='pending',
        ).first()
        if existing:
            # 历史 pending 记录可能带旧的过期时间；复用时就地清空，避免
            # Agent 重发后拿到的仍是一张会过期的卡。
            if existing.expires_at is not None:
                existing.expires_at = None
                db.session.commit()
            return existing.to_dict()

        token = f'apr_{uuid.uuid4().hex[:24]}'
        approval = StewardApproval(
            token=token,
            session_id=session_id or None,
            tool_name=tool_name,
            permission='write',
            summary=(summary or '')[:255],
            details_json=json.dumps(details or {}, ensure_ascii=False, default=str),
            args_json=json.dumps(args, ensure_ascii=False, sort_keys=True, default=str),
            args_hash=args_hash,
            status='pending',
            # 审批不自动过期；expires_at 仅为历史字段兼容，新建一律为空。
            expires_at=None,
        )
        db.session.add(approval)
        db.session.commit()
        StewardAuditService.record(
            session_id=session_id,
            tool_name=tool_name,
            permission='write',
            args=args,
            status='pending',
            summary=summary,
        )
        return approval.to_dict()

    @staticmethod
    def get(token: str) -> Optional[StewardApproval]:
        return StewardApproval.query.filter_by(token=token).first()

    @staticmethod
    def list(
        *,
        session_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        query = StewardApproval.query
        if session_id:
            query = query.filter_by(session_id=session_id)
        if status:
            query = query.filter_by(status=status)
        rows = query.order_by(StewardApproval.created_at.desc()).limit(max(1, min(limit, 100))).all()
        return [row.to_dict() for row in rows]

    @staticmethod
    def decide(token: str, decision: str) -> dict[str, Any]:
        """approve / reject。返回审批结果或抛 ValueError。"""
        if decision not in {'approve', 'reject'}:
            raise ValueError("decision 只能是 approve 或 reject")
        approval = StewardApprovalService.get(token)
        if not approval:
            raise ValueError('审批不存在')
        if approval.status != 'pending':
            raise ValueError(f'审批当前状态为 {approval.status}，不能重复处理')

        approval.decided_at = datetime.now(timezone.utc)
        if decision == 'reject':
            approval.status = 'rejected'
            db.session.commit()
            StewardAuditService.record(
                session_id=approval.session_id,
                tool_name=approval.tool_name,
                permission='write',
                status='rejected',
                summary='用户拒绝执行',
            )
            return approval.to_dict()

        approval.status = 'approved'
        db.session.commit()

        # 执行器按工具名分派；失败的审批会保留错误信息，便于 UI 恢复。
        try:
            from src.services.steward.approval_executor import StewardApprovalExecutor
            result = StewardApprovalExecutor.execute(approval)
            approval.status = 'executed'
            approval.result_json = json.dumps(result or {}, ensure_ascii=False, default=str)
            approval.executed_at = datetime.now(timezone.utc)
            db.session.commit()
            StewardAuditService.record(
                session_id=approval.session_id,
                tool_name=approval.tool_name,
                permission='write',
                status='executed',
                summary=f'审批通过并执行: {approval.summary}'[:500],
            )
            return approval.to_dict()
        except Exception as exc:
            db.session.rollback()
            approval = StewardApprovalService.get(token)
            if approval:
                approval.status = 'failed'
                approval.error_message = str(exc)[:2000]
                db.session.commit()
                StewardAuditService.record(
                    session_id=approval.session_id,
                    tool_name=approval.tool_name,
                    permission='write',
                    status='failed',
                    summary=f'执行失败: {exc}'[:500],
                )
            global_logger.error(f'❌ [Steward] 审批执行失败 {str(token)[:6]}…: {exc}', exc_info=True)
            raise
