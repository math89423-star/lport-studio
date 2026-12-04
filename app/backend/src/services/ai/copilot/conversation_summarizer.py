# backend/app/services/ai/copilot/conversation_summarizer.py
"""
ConversationSummarizer - 会话总结器

职责:
- 定期总结会话历史，压缩上下文
- 分层记忆：短期（完整）、中期（总结）、长期（压缩）
- 跳过图片，保留 VLM 描述
- 提取用户偏好、关键决策、约束条件
"""

import json
from datetime import datetime
from typing import Dict, Any, List, Optional

from pydantic import BaseModel, Field
from src.services.ai.llm_service import LLMService
from src.utils.logger import global_logger
import tiktoken


# ============================================
# Pydantic Schema
# ============================================

class ConversationSummary(BaseModel):
    """会话总结输出"""
    user_preferences: List[str] = Field(
        default_factory=list,
        description="用户偏好列表，如['喜欢厚涂风格', '偏好温暖色调']"
    )
    key_decisions: List[str] = Field(
        default_factory=list,
        description="关键决策列表，如['选择了雷电将军', '背景改为教室窗边']"
    )
    constraints: List[str] = Field(
        default_factory=list,
        description="硬性约束列表，如['SFW', '不要露肩', '必须白丝']"
    )
    asset_history: List[str] = Field(
        default_factory=list,
        description="资产使用历史，如['lora: ghibli_style', 'checkpoint: animagine-xl-3.1']"
    )
    modification_history: List[str] = Field(
        default_factory=list,
        description="修改历史，如['背景从教室改为雪景', '光影从午后改为黄昏']"
    )
    current_intent_id: Optional[str] = Field(
        default=None,
        description="当前正在编辑的 intent_id"
    )
    reasoning: str = Field(
        description="总结推理过程，说明为什么提取这些信息"
    )


class ConversationMemory(BaseModel):
    """分层会话记忆"""
    short_term: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="短期记忆：最近 2-3 轮完整保留"
    )
    mid_term_summary: Optional[ConversationSummary] = Field(
        default=None,
        description="中期记忆：3-6 轮前的总结"
    )
    long_term_summary: Optional[ConversationSummary] = Field(
        default=None,
        description="长期记忆：6 轮前的高度压缩"
    )
    total_turns: int = Field(
        default=0,
        description="总对话轮数"
    )
    last_summarized_turn: int = Field(
        default=0,
        description="上次总结时的轮数"
    )


# ============================================
# ConversationSummarizer
# ============================================

class ConversationSummarizer:
    """会话总结器"""

    # 触发阈值
    MIN_TURNS_THRESHOLD = 6  # 最少 6 轮对话
    TOKEN_SOFT_THRESHOLD = 5000  # 软阈值：5000 tokens
    TOKEN_HARD_THRESHOLD = 12000  # 硬阈值：12000 tokens（强制总结）

    # 短期记忆保留轮数
    SHORT_TERM_KEEP_TURNS = 2

    @classmethod
    def should_summarize(
        cls,
        conversation_history: List[Dict[str, Any]],
        memory: ConversationMemory
    ) -> bool:
        """
        判断是否需要总结

        触发条件:
        1. (轮数 >= 6 且 token > 5000) 或
        2. token > 12000（强制）

        Args:
            conversation_history: 会话历史
            memory: 当前记忆状态

        Returns:
            是否需要总结
        """
        turn_count = len(conversation_history)
        token_count = cls._estimate_token_count(conversation_history)

        global_logger.info(
            f"📊 [Summarizer] 检查总结条件 | turns={turn_count} | "
            f"tokens={token_count} | last_summarized={memory.last_summarized_turn}"
        )

        # 条件 1: 轮数 + token 混合触发
        if turn_count >= cls.MIN_TURNS_THRESHOLD and token_count > cls.TOKEN_SOFT_THRESHOLD:
            global_logger.info(f"✅ [Summarizer] 触发总结（混合条件）")
            return True

        # 条件 2: token 硬阈值强制触发
        if token_count > cls.TOKEN_HARD_THRESHOLD:
            global_logger.info(f"✅ [Summarizer] 触发总结（token 硬阈值）")
            return True

        return False

    @classmethod
    def summarize(
        cls,
        conversation_history: List[Dict[str, Any]],
        current_memory: ConversationMemory,
        llm_id: Optional[int] = None
    ) -> ConversationMemory:
        """
        总结会话历史

        Args:
            conversation_history: 完整会话历史
            current_memory: 当前记忆状态
            llm_id: LLM 配置 ID

        Returns:
            更新后的记忆状态
        """
        global_logger.info(f"🔄 [Summarizer] 开始总结会话 | turns={len(conversation_history)}")

        # 1. 分离短期记忆（最近 2 轮完整保留）
        short_term = conversation_history[-cls.SHORT_TERM_KEEP_TURNS:]

        # 2. 需要总结的部分（除了短期记忆）
        to_summarize = conversation_history[:-cls.SHORT_TERM_KEEP_TURNS]

        if not to_summarize:
            global_logger.info(f"⚠️ [Summarizer] 没有需要总结的内容")
            return current_memory

        # 3. 调用 LLM 生成总结
        try:
            summary = cls._generate_summary(to_summarize, current_memory, llm_id)

            # 4. 更新记忆结构
            new_memory = ConversationMemory(
                short_term=short_term,
                mid_term_summary=summary,
                long_term_summary=current_memory.mid_term_summary,  # 旧的中期变为长期
                total_turns=len(conversation_history),
                last_summarized_turn=len(conversation_history)
            )

            global_logger.info(f"✅ [Summarizer] 总结完成")
            return new_memory

        except Exception as e:
            global_logger.error(f"❌ [Summarizer] 总结失败: {e}", exc_info=True)
            # 降级：保持原记忆
            return current_memory

    @classmethod
    def _generate_summary(
        cls,
        conversation_history: List[Dict[str, Any]],
        current_memory: ConversationMemory,
        llm_id: Optional[int] = None
    ) -> ConversationSummary:
        """
        调用 LLM 生成总结

        Args:
            conversation_history: 需要总结的会话历史
            current_memory: 当前记忆状态
            llm_id: LLM 配置 ID

        Returns:
            会话总结
        """
        # 构建 system prompt
        system_prompt = """你是 L-Port 的会话总结助手。你的任务是从对话历史中提取关键信息。

## 提取目标

1. **用户偏好**: 用户喜欢的风格、技法、氛围等
   - 例: "喜欢厚涂风格", "偏好温暖色调", "喜欢轻小说插画感"

2. **关键决策**: 用户做出的重要选择
   - 例: "选择了雷电将军作为角色", "背景设定为教室窗边", "选择了变体 2"

3. **硬性约束**: 用户明确的禁止或必须项
   - 例: "SFW", "不要露肩", "必须白丝", "不要过度文艺化的命名"

4. **资产历史**: 用户使用过的 LoRA、checkpoint、风格预设
   - 例: "lora: ghibli_style", "checkpoint: animagine-xl-3.1"

5. **修改历史**: 用户对意图的修改轨迹
   - 例: "背景从教室改为雪景", "光影从午后改为黄昏"

6. **当前 intent_id**: 用户当前正在编辑的意图 ID（如果有）

## 注意事项

- **跳过图片内容**，但保留图片的 VLM 描述（如果有）
- 只提取**明确的、可操作的**信息，不要推测
- 如果某个类别没有信息，返回空列表
- 优先提取用户**主动表达**的信息，而不是 AI 建议的内容

## 输出格式

必须严格按照 ConversationSummary schema 输出 JSON。
"""

        # 构建 user message
        user_message = cls._build_summary_prompt(conversation_history, current_memory)

        # 调用 LLM
        summary = LLMService.call_with_schema(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=ConversationSummary,
            temperature=0.3,  # 低温度，保证总结稳定
            max_retries=2,
            llm_id=llm_id
        )

        return summary

    @classmethod
    def _build_summary_prompt(
        cls,
        conversation_history: List[Dict[str, Any]],
        current_memory: ConversationMemory
    ) -> str:
        """构建总结 prompt"""
        lines = ["## 对话历史\n"]

        for i, turn in enumerate(conversation_history):
            role = turn.get("role", "unknown")
            content = turn.get("content", "")

            # 跳过图片，但保留 VLM 描述
            if turn.get("type") == "image":
                vlm_desc = turn.get("vlm_description", "")
                if vlm_desc:
                    lines.append(f"[Turn {i+1}] {role}: [图片] VLM 描述: {vlm_desc}")
                else:
                    lines.append(f"[Turn {i+1}] {role}: [图片]")
            else:
                lines.append(f"[Turn {i+1}] {role}: {content}")

        # 添加已有的长期记忆（如果有）
        if current_memory.long_term_summary:
            lines.append("\n## 已有的长期记忆\n")
            lines.append(f"用户偏好: {', '.join(current_memory.long_term_summary.user_preferences)}")
            lines.append(f"关键决策: {', '.join(current_memory.long_term_summary.key_decisions)}")
            lines.append(f"约束条件: {', '.join(current_memory.long_term_summary.constraints)}")

        lines.append("\n请提取上述对话的关键信息。")

        return "\n".join(lines)

    @classmethod
    def _estimate_token_count(cls, conversation_history: List[Dict[str, Any]]) -> int:
        """
        估算会话历史的 token 数量

        使用 tiktoken 估算（基于 GPT-4 tokenizer）
        """
        try:
            encoding = tiktoken.encoding_for_model("gpt-4")
            total_tokens = 0

            for turn in conversation_history:
                content = turn.get("content", "")
                # 跳过图片内容，只计算文本
                if turn.get("type") != "image":
                    total_tokens += len(encoding.encode(content))

            return total_tokens

        except Exception as e:
            global_logger.warning(f"⚠️ [Summarizer] Token 估算失败: {e}")
            # 降级：粗略估算（1 token ≈ 4 字符）
            total_chars = sum(len(turn.get("content", "")) for turn in conversation_history)
            return total_chars // 4

    @classmethod
    def format_memory_for_context(cls, memory: ConversationMemory) -> str:
        """
        将记忆格式化为上下文字符串（用于注入到 LLM prompt）

        Args:
            memory: 会话记忆

        Returns:
            格式化的上下文字符串
        """
        lines = []

        # 长期记忆
        if memory.long_term_summary:
            lines.append("## 长期记忆（早期对话）")
            if memory.long_term_summary.user_preferences:
                lines.append(f"- 用户偏好: {', '.join(memory.long_term_summary.user_preferences)}")
            if memory.long_term_summary.constraints:
                lines.append(f"- 约束条件: {', '.join(memory.long_term_summary.constraints)}")
            if memory.long_term_summary.asset_history:
                lines.append(f"- 资产历史: {', '.join(memory.long_term_summary.asset_history)}")
            lines.append("")

        # 中期记忆
        if memory.mid_term_summary:
            lines.append("## 中期记忆（近期对话总结）")
            if memory.mid_term_summary.key_decisions:
                lines.append(f"- 关键决策: {', '.join(memory.mid_term_summary.key_decisions)}")
            if memory.mid_term_summary.modification_history:
                lines.append(f"- 修改历史: {', '.join(memory.mid_term_summary.modification_history)}")
            if memory.mid_term_summary.current_intent_id:
                lines.append(f"- 当前 intent_id: {memory.mid_term_summary.current_intent_id}")
            lines.append("")

        # 短期记忆
        if memory.short_term:
            lines.append("## 短期记忆（最近对话）")
            for turn in memory.short_term:
                role = turn.get("role", "unknown")
                content = turn.get("content", "")
                lines.append(f"- {role}: {content}")

        return "\n".join(lines)

    @classmethod
    def compress_session(
        cls,
        session_id: str,
        llm_id: Optional[int] = None,
    ) -> dict:
        """压缩一个会话的对话历史。

        加载全部消息，生成 ConversationMemory 摘要，
        持久化到 ConversationMemoryRecord，返回操作结果。

        Args:
            session_id: 会话 ID
            llm_id: LLM 配置 ID (None 时用活跃配置)

        Returns:
            {
                "compressed": bool,
                "total_messages": int,
                "summarized_messages": int (仅 compressed=True),
                "short_term_kept": int (仅 compressed=True),
            }
        """
        from src.models.chat_model import CopilotMessage
        from src.models.conversation_memory_model import ConversationMemoryRecord
        from src.core.extensions import db as _db

        # 1. 加载全部消息
        raw_messages: list = CopilotMessage.query.filter_by(
            session_id=session_id
        ).order_by(CopilotMessage.created_at.asc()).all()

        if len(raw_messages) < cls.MIN_TURNS_THRESHOLD:
            return {
                "compressed": False,
                "reason": (
                    f"至少需要 {cls.MIN_TURNS_THRESHOLD} 条消息才能压缩，"
                    f"当前只有 {len(raw_messages)} 条"
                ),
                "total_messages": len(raw_messages),
            }

        # 2. 转换为 conversation_history 格式
        history: List[Dict[str, Any]] = [
            {
                "role": m.role,
                "content": m.content or "",
                "type": getattr(m, "type", "text"),
            }
            for m in raw_messages
        ]

        # 3. 加载或创建记忆记录
        memory_record: Optional[ConversationMemoryRecord] = (
            ConversationMemoryRecord.query.filter_by(session_id=session_id).first()
        )
        if memory_record:
            memory_dict = json.loads(memory_record.memory_json)
            current_memory = ConversationMemory(**memory_dict)
        else:
            current_memory = ConversationMemory()

        # 4. 运行总结
        new_memory: ConversationMemory = cls.summarize(history, current_memory, llm_id)

        # 5. 持久化
        try:
            if memory_record:
                memory_dict = json.loads(memory_record.memory_json)
                memory_dict.update(new_memory.model_dump())
                memory_record.memory_json = json.dumps(memory_dict, ensure_ascii=False)
                memory_record.total_turns = new_memory.total_turns
                memory_record.last_summarized_turn = new_memory.last_summarized_turn
                memory_record.updated_at = datetime.utcnow()
            else:
                memory_record = ConversationMemoryRecord.from_memory(
                    session_id, new_memory.model_dump()
                )
                _db.session.add(memory_record)
            _db.session.commit()
        except Exception:
            _db.session.rollback()
            raise

        summarized_count: int = len(history) - cls.SHORT_TERM_KEEP_TURNS
        global_logger.info(
            f"✅ [Summarizer] 会话压缩完成 | session={session_id} | "
            f"summarized={summarized_count} | kept={cls.SHORT_TERM_KEEP_TURNS}"
        )

        return {
            "compressed": True,
            "total_messages": len(history),
            "summarized_messages": summarized_count,
            "short_term_kept": cls.SHORT_TERM_KEEP_TURNS,
        }
