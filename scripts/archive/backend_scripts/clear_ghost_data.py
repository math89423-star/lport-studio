#!/usr/bin/env python3
"""
清理幽灵数据脚本

清空以下表的数据：
- copilot_sessions (会话)
- copilot_messages (消息)
- conversation_memory_records (会话记忆)
- structured_intent_records (结构化意图)
"""

import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.core.extensions import db
from src.models.chat_model import CopilotSession, CopilotMessage
from src.models.conversation_memory_model import ConversationMemoryRecord
from src.models.copilot_models import StructuredIntentRecord
from app import create_app

def clear_ghost_data():
    """清空所有幽灵数据"""
    app = create_app()

    with app.app_context():
        try:
            # 统计清理前的数据量
            sessions_count = CopilotSession.query.count()
            messages_count = CopilotMessage.query.count()
            memory_count = ConversationMemoryRecord.query.count()
            intent_count = StructuredIntentRecord.query.count()

            print(f"📊 清理前统计:")
            print(f"  - 会话数: {sessions_count}")
            print(f"  - 消息数: {messages_count}")
            print(f"  - 会话记忆数: {memory_count}")
            print(f"  - 意图记录数: {intent_count}")
            print()

            # 清空数据
            print("🗑️  开始清理...")

            # 1. 清空会话（会级联删除消息）
            CopilotSession.query.delete()
            print("  ✓ 已清空 copilot_sessions")

            # 2. 清空会话记忆
            ConversationMemoryRecord.query.delete()
            print("  ✓ 已清空 conversation_memory_records")

            # 3. 清空意图记录
            StructuredIntentRecord.query.delete()
            print("  ✓ 已清空 structured_intent_records")

            # 提交事务
            db.session.commit()

            print()
            print("✅ 清理完成！所有幽灵数据已删除。")

        except Exception as e:
            db.session.rollback()
            print(f"❌ 清理失败: {str(e)}")
            import traceback
            traceback.print_exc()
            sys.exit(1)

if __name__ == '__main__':
    print("=" * 60)
    print("清理 AI 副驾幽灵数据")
    print("=" * 60)
    print()

    confirm = input("⚠️  此操作将删除所有会话、消息、记忆和意图数据，是否继续？(yes/no): ")

    if confirm.lower() == 'yes':
        clear_ghost_data()
    else:
        print("❌ 已取消操作")
