"""Steward 审计账本。

只记录“谁在哪个会话调用了什么工具、结果如何”的最小证据，不保存完整模型 URL
或工作流 JSON。审计写入失败不能阻断用户操作，因此只记日志并回滚。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from src.core.extensions import db
from src.models.steward import StewardAudit
from src.utils.logger import global_logger


class StewardAuditService:
    @staticmethod
    def _digest(args: Optional[dict[str, Any]]) -> str:
        raw = json.dumps(args or {}, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]

    @staticmethod
    def record(
        *,
        session_id: Optional[str],
        tool_name: str,
        permission: str,
        args: Optional[dict[str, Any]] = None,
        status: str = 'ok',
        summary: str = '',
    ) -> None:
        try:
            StewardAuditService._write(
                session_id=session_id,
                tool_name=tool_name,
                permission=permission,
                args=args,
                status=status,
                summary=summary,
            )
        except Exception as exc:  # 审计不能反噬主流程
            try:
                db.session.rollback()
                # 连接池旧连接会污染事务；回滚后重试一次，仍失败才放弃。
                StewardAuditService._write(
                    session_id=session_id,
                    tool_name=tool_name,
                    permission=permission,
                    args=args,
                    status=status,
                    summary=summary,
                )
            except Exception as retry_exc:
                db.session.rollback()
                global_logger.warning(f'⚠️ [Steward] 审计写入失败: {exc} / retry: {retry_exc}')

    @staticmethod
    def _write(*, session_id: Optional[str], tool_name: str, permission: str,
               args: Optional[dict[str, Any]], status: str, summary: str) -> None:
        db.session.add(StewardAudit(
            session_id=session_id or None,
            tool_name=tool_name,
            permission=permission,
            args_digest=StewardAuditService._digest(args),
            status=status,
            summary=(summary or '')[:500],
        ))
        db.session.commit()

    @staticmethod
    def list(session_id: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        query = StewardAudit.query
        if session_id:
            query = query.filter_by(session_id=session_id)
        rows = query.order_by(StewardAudit.created_at.desc()).limit(max(1, min(limit, 200))).all()
        return [row.to_dict() for row in rows]
