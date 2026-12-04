# backend/app/services/ai/copilot/session_service.py
# Copilot 会话服务 — 替代 api/core/copilot.py 中的裸 Model.query

from __future__ import annotations

from typing import Optional, Tuple, List
from datetime import datetime, UTC

from src.core.extensions import db
from src.models.chat_model import CopilotSession, CopilotMessage


class CopilotSessionService:
    """CopilotSession / CopilotMessage CRUD"""

    @staticmethod
    def get_session(session_id: str) -> Optional[CopilotSession]:
        return db.session.get(CopilotSession, session_id)

    @staticmethod
    def get_sessions_paginated(page: int, page_size: int, source: Optional[str] = None) -> Tuple[List[CopilotSession], int, int]:
        query = CopilotSession.query
        if source:
            from sqlalchemy import func, or_
            # 匹配 source 或 source_lite (e.g. creative 也匹配 creative_lite)
            query = query.filter(or_(
                func.json_extract(CopilotSession.source_meta, '$.source') == source,
                func.json_extract(CopilotSession.source_meta, '$.source') == f"{source}_lite",
            ))
        pagination = query.order_by(
            CopilotSession.updated_at.desc()
        ).paginate(page=page, per_page=page_size, error_out=False)
        return pagination.items, pagination.total, pagination.pages

    @staticmethod
    def get_messages_paginated(
        session_id: str, page: int, page_size: int
    ) -> Tuple[List[CopilotMessage], int, int]:
        pagination = CopilotMessage.query.filter_by(session_id=session_id).order_by(
            CopilotMessage.created_at.asc()
        ).paginate(page=page, per_page=page_size, error_out=False)
        return pagination.items, pagination.total, pagination.pages

    @staticmethod
    def create_session(session_id: str, title: str = '新对话',
                       engine_type: str = None, workflow_mode: str = None,
                       metadata: dict = None) -> CopilotSession:
        session = CopilotSession(
            id=session_id, title=title,
            engine_type=engine_type, workflow_mode=workflow_mode,
            source_meta=metadata,
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
        db.session.add(session)
        return session

    @staticmethod
    def add_message(session: CopilotSession, role: str, content: str) -> CopilotMessage:
        msg = CopilotMessage(
            session_id=session.id, role=role, content=content,
            created_at=datetime.now(UTC),
        )
        db.session.add(msg)
        session.updated_at = datetime.now(UTC)
        return msg

    @staticmethod
    def update_message(session: CopilotSession, message_id: int, new_content: str) -> CopilotMessage:
        """编辑消息内容 — 用于 reedit 功能。"""
        msg = CopilotMessage.query.filter_by(
            id=message_id, session_id=session.id
        ).first()
        if not msg:
            raise ValueError(f"Message {message_id} not found in session {session.id}")
        msg.content = new_content
        msg.updated_at = datetime.now(UTC)
        return msg

    @staticmethod
    def truncate_messages_after(session: CopilotSession, message_id: int) -> int:
        """删除指定消息之后的所有消息 (不含该消息本身)。返回删除数量。"""
        target = CopilotMessage.query.filter_by(
            id=message_id, session_id=session.id
        ).first()
        if not target:
            raise ValueError(f"Message {message_id} not found in session {session.id}")
        count = CopilotMessage.query.filter(
            CopilotMessage.session_id == session.id,
            CopilotMessage.created_at > target.created_at
        ).delete()
        return count

    @staticmethod
    def update_title(session: CopilotSession, title: str) -> None:
        session.title = title
        session.updated_at = datetime.now(UTC)

    @staticmethod
    def delete_session(session: CopilotSession) -> None:
        # 级联删除会话资料 (DB 记录 + 磁盘文件)
        from src.services.ai.copilot.session_attachment_service import (
            SessionAttachmentService,
        )
        SessionAttachmentService.delete_session_attachments(session.id)
        db.session.delete(session)

    @staticmethod
    def get_recent_messages(session: CopilotSession, limit: int = 20) -> List[CopilotMessage]:
        return CopilotMessage.query.filter_by(session_id=session.id).order_by(
            CopilotMessage.created_at.asc()
        ).limit(limit).all()

    @staticmethod
    def delete_all_sessions(source: Optional[str] = None) -> int:
        """批量删除会话。可选按 source 过滤。
        返回删除数量。自动提交事务。
        """
        from src.services.ai.copilot.session_attachment_service import (
            SessionAttachmentService,
        )
        query = CopilotSession.query
        if source:
            from sqlalchemy import func, or_
            query = query.filter(or_(
                func.json_extract(CopilotSession.source_meta, '$.source') == source,
                func.json_extract(CopilotSession.source_meta, '$.source') == f"{source}_lite",
            ))
        sessions = query.all()
        count = len(sessions)
        for s in sessions:
            SessionAttachmentService.delete_session_attachments(s.id)
            db.session.delete(s)
        db.session.commit()
        return count

    @staticmethod
    def export_all_sessions(source: Optional[str] = None) -> dict[str, Any]:
        """导出全部会话 (含消息) 为完整导出结构。
        可选按 source 过滤。返回 {exported_at, source_filter, session_count, sessions}。
        """
        query = CopilotSession.query
        if source:
            from sqlalchemy import func, or_
            query = query.filter(or_(
                func.json_extract(CopilotSession.source_meta, '$.source') == source,
                func.json_extract(CopilotSession.source_meta, '$.source') == f"{source}_lite",
            ))
        sessions = query.order_by(CopilotSession.updated_at.desc()).all()
        result: list[dict[str, Any]] = []
        for s in sessions:
            msgs = CopilotMessage.query.filter_by(session_id=s.id).order_by(
                CopilotMessage.created_at.asc()
            ).all()
            result.append({
                "id": s.id,
                "title": s.title,
                "engine_type": s.engine_type,
                "workflow_mode": s.workflow_mode,
                "source_meta": s.source_meta,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                "messages": [
                    {
                        "id": m.id,
                        "role": m.role,
                        "content": m.content,
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in msgs
                ],
            })
        return {
            "exported_at": datetime.now(UTC).isoformat(),
            "source_filter": source or "all",
            "session_count": len(result),
            "sessions": result,
        }

    @staticmethod
    def save() -> None:
        db.session.commit()
