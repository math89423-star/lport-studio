"""Steward 会话边界：复用 Copilot 会话表，一处决定 steward 归属与初始元数据。

`/agent` 页面可切换多个会话；每个会话仍是 `copilot_sessions` 中的
`steward_*` 行。DSH 的 `dsh_session_id` 存在该行的 `source_meta` 里，
不新增表，也不改变前端会话接口。
"""

from __future__ import annotations

import uuid
from typing import Optional

from src.core.extensions import db
from src.models.chat_model import CopilotSession
from src.services.ai.copilot.session_service import CopilotSessionService


class StewardSessionService:
    @staticmethod
    def get_or_create(session_id: Optional[str], message: str) -> CopilotSession:
        if session_id:
            session = CopilotSessionService.get_session(session_id)
            if not session:
                raise ValueError('会话不存在')
            meta = session.source_meta if isinstance(session.source_meta, dict) else {}
            if meta.get('source') != 'steward':
                raise ValueError('该会话不属于资源管家，请新建对话')
            return session

        new_id = f'steward_{uuid.uuid4().hex[:16]}'
        title = (message or '新对话').strip().replace('\n', ' ')[:40] or '新对话'
        session = CopilotSessionService.create_session(
            new_id,
            title=title,
            metadata={'source': 'steward'},
        )
        db.session.commit()
        return session

    @staticmethod
    def runtime_meta(session: CopilotSession) -> dict:
        meta = session.source_meta if isinstance(session.source_meta, dict) else {}
        return dict(meta)

    @staticmethod
    def set_runtime_meta(session: CopilotSession, **values) -> dict:
        """复制-替换 JSON 字段，避免 SQLAlchemy 对原地 dict 变更不落库。"""
        meta = StewardSessionService.runtime_meta(session)
        meta.update({key: value for key, value in values.items() if value is not None})
        session.source_meta = meta
        return meta
