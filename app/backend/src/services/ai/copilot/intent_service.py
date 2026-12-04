# backend/app/services/ai/copilot/intent_service.py
# Copilot Intent 持久化服务 — 替代 copilot_intent/ API 文件中的裸 Model.query

from typing import Optional, List
from datetime import datetime, UTC

from src.core.extensions import db
from src.models.chat_model import CopilotSession, CopilotMessage
from src.models.copilot_models import StructuredIntentRecord
from src.models.conversation_memory_model import ConversationMemoryRecord


class CopilotIntentService:
    """StructuredIntentRecord / CopilotSession / ConversationMemory CRUD"""

    # ── StructuredIntentRecord ───────────────────────────

    @staticmethod
    def get_intent(intent_id: str) -> Optional[StructuredIntentRecord]:
        return StructuredIntentRecord.query.filter_by(intent_id=intent_id).first()

    @staticmethod
    def add_variant(variant: StructuredIntentRecord) -> None:
        db.session.add(variant)

    @staticmethod
    def delete_intent(intent: StructuredIntentRecord) -> None:
        db.session.delete(intent)

    @staticmethod
    def create_intent(intent: StructuredIntentRecord) -> None:
        db.session.add(intent)

    @staticmethod
    def link_task_and_advance(task, source_intent_id: str) -> bool:
        """任务提交后的意图推进事务：绑定 task 的来源意图，synthesized 推进到
        executed，随后提交整个事务。返回 False = 找不到意图记录；
        异常时先 rollback 再抛给调用方处置。"""
        from src.utils.logger import global_logger
        intent_record = CopilotIntentService.get_intent(source_intent_id)
        if not intent_record:
            return False
        if hasattr(task, 'source_intent_id') and not task.source_intent_id:
            task.source_intent_id = source_intent_id
        if intent_record.status == 'synthesized':
            intent_record.transition_to('executed')
            global_logger.info(
                f"✅ [Intent] /submit 推进意图状态: {source_intent_id} -> executed"
            )
        db.session.commit()
        return True

    @staticmethod
    def rollback() -> None:
        db.session.rollback()

    # ── CopilotSession ───────────────────────────────────

    @staticmethod
    def get_session(session_id: str) -> Optional[CopilotSession]:
        return CopilotSession.query.filter_by(id=session_id).first()

    @staticmethod
    def create_session(session_id: str) -> CopilotSession:
        session = CopilotSession(
            id=session_id,
            title='新对话',
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        db.session.add(session)
        return session

    @staticmethod
    def add_message(msg: CopilotMessage) -> None:
        db.session.add(msg)

    @staticmethod
    def get_messages(session_id: str, limit: int = 50) -> List[CopilotMessage]:
        return (
            CopilotMessage.query
            .filter_by(session_id=session_id)
            .order_by(CopilotMessage.created_at.asc())
            .limit(limit)
            .all()
        )

    # ── ConversationMemory ───────────────────────────────

    @staticmethod
    def get_memory(session_id: str) -> Optional[ConversationMemoryRecord]:
        return ConversationMemoryRecord.query.filter_by(session_id=session_id).first()

    @staticmethod
    def create_memory(memory: ConversationMemoryRecord) -> None:
        db.session.add(memory)

    # ── Variants / Multi-intent ───────────────────────────

    @staticmethod
    def get_intents_by_session(session_id: str) -> List[StructuredIntentRecord]:
        return StructuredIntentRecord.query.filter_by(session_id=session_id).all()

    @staticmethod
    def get_variant_by_id(intent_id: str) -> Optional[StructuredIntentRecord]:
        return StructuredIntentRecord.query.filter_by(intent_id=intent_id).first()

    # ── Memory update ────────────────────────────────────

    @staticmethod
    def upsert_memory(session_id: str, summary: str, message_count: int) -> None:
        record = ConversationMemoryRecord.query.filter_by(session_id=session_id).first()
        if not record:
            record = ConversationMemoryRecord(
                session_id=session_id,
                summary=summary,
                message_count=message_count,
                updated_at=datetime.now(UTC),
            )
            db.session.add(record)
        else:
            record.summary = summary
            record.message_count = message_count
            record.updated_at = datetime.now(UTC)

    # ── Transaction ──────────────────────────────────────

    @staticmethod
    def save() -> None:
        db.session.commit()
