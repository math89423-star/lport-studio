# backend/app/models/conversation_memory_model.py
"""
ConversationMemory 数据模型

存储会话的分层记忆（短期/中期/长期）
"""

from src.core.extensions import db
from datetime import datetime, UTC
import json


class ConversationMemoryRecord(db.Model):
    """
    会话记忆记录表

    存储每个会话的分层记忆状态
    """
    __tablename__ = 'conversation_memory_records'

    # 主键
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)

    # 会话 ID（关联到 chat_sessions）
    session_id = db.Column(db.String(100), unique=True, nullable=False, index=True)

    # 完整的 ConversationMemory JSON 载荷
    # 包含: short_term, mid_term_summary, long_term_summary, total_turns, last_summarized_turn
    memory_json = db.Column(db.Text, nullable=False)

    # 总对话轮数
    total_turns = db.Column(db.Integer, nullable=False, default=0)

    # 上次总结时的轮数
    last_summarized_turn = db.Column(db.Integer, nullable=False, default=0)

    # 时间戳
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<ConversationMemoryRecord session_id={self.session_id} turns={self.total_turns}>'

    def to_dict(self) -> dict:
        """转换为字典（用于 API 响应）"""
        return {
            'id': self.id,
            'session_id': self.session_id,
            'memory': json.loads(self.memory_json) if self.memory_json else None,
            'total_turns': self.total_turns,
            'last_summarized_turn': self.last_summarized_turn,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

    @staticmethod
    def from_memory(session_id: str, memory_dict: dict):
        """
        从 ConversationMemory 字典创建记录

        Args:
            session_id: 会话 ID
            memory_dict: 完整的 ConversationMemory 对象

        Returns:
            ConversationMemoryRecord 实例
        """
        return ConversationMemoryRecord(
            session_id=session_id,
            memory_json=json.dumps(memory_dict, ensure_ascii=False),
            total_turns=memory_dict.get('total_turns', 0),
            last_summarized_turn=memory_dict.get('last_summarized_turn', 0)
        )

    def update_memory(self, memory_dict: dict) -> None:
        """
        更新记忆内容

        Args:
            memory_dict: 新的 ConversationMemory 对象
        """
        self.memory_json = json.dumps(memory_dict, ensure_ascii=False)
        self.total_turns = memory_dict.get('total_turns', 0)
        self.last_summarized_turn = memory_dict.get('last_summarized_turn', 0)
        self.updated_at = datetime.now(UTC)
