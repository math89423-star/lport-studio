"""ChatService 单元测试 + API 集成测试

测试范围:
- Service: 会话自动创建+metadata / 历史窗口20条 / 上下文注入 / LLM 失败路径 (>=8)
- API: 200 / 400 / 502 / OPTIONS (>=4)

架构裁定约束:
- 无 workflow_mutations / healing / auto_execute / confidence
- System Prompt 不含变更指令
- LLM 失败 -> ChatServiceError -> 前端展示错误态
- 所有测试 LLM 调用被 mock, 不产生真实 API 消耗
"""

import json
import pytest
from unittest.mock import patch

from src.core.extensions import db
from src.models.chat_model import CopilotSession, CopilotMessage
from src.services.ai.copilot.session_service import CopilotSessionService
from src.services.ai.llm_service import ChatResult
from src.services.ai.copilot.chat_service import (
    ChatService,
    ChatServiceError,
    PIPELINE_SYSTEM_TEMPLATE,
    _patch_draw_tool_descriptions,
    _DRAW_PATCHED_DESCRIPTIONS,
)

# ── Fixtures ────────────────────────────────────────────────────────────
# app / app_context / client 由 conftest.py 自动发现, 无需显式导入


@pytest.fixture(autouse=True)
def _cleanup_sessions(app_context):
    """每测后清理测试会话 (session_id 以 pipeline_ 开头)

    autouse=True + yield 保证无论测试通过/失败都执行清理。
    """
    yield
    try:
        sessions_to_delete = CopilotSession.query.filter(
            CopilotSession.id.like('pipeline_%')
        ).all()
        for s in sessions_to_delete:
            db.session.delete(s)
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── Helpers ──────────────────────────────────────────────────────────────


def _chat_reply(text: str) -> ChatResult:
    """构造 mock ChatResult, 最小字段."""
    return ChatResult(reply=text, input_tokens=0, output_tokens=0)


def _make_context(**overrides):
    """构造最小合法 pipeline context"""
    ctx = {
        "source": "pipeline",
        "pipeline_id": "test_pipeline_001",
        "node_count": 5,
        "edge_count": 4,
        "selected_nodes": "node_1 [KSampler], node_2 [CLIPTextEncode]",
        "node_summary": "node_1 [KSampler], node_2 [CLIPTextEncode], node_3 [LoadCheckpoint], node_4 [VAEDecode], node_5 [SaveImage]",
        "truncated": False,
    }
    ctx.update(overrides)
    return ctx


# ── Service Tests ────────────────────────────────────────────────────────


class TestChatService:
    """ChatService.chat() 单元测试"""

    # ── 1. 会话自动创建 + metadata ──────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_auto_create_session_with_metadata(self, mock_chat):
        """session_id 为空时自动创建会话, metadata 含 source + pipeline_id"""
        mock_chat.return_value = _chat_reply('你好, 这是测试回复。')

        result = ChatService.chat(
            message="帮我看看当前管线",
            session_id=None,
            context=_make_context(),
        )

        assert result["session_id"].startswith("pipeline_")
        assert result["reply"] == "你好, 这是测试回复。"
        assert "message_id" in result

        # 验证 DB 中会话已创建且 metadata 正确
        session = CopilotSessionService.get_session(result["session_id"])
        assert session is not None
        assert session.title == "帮我看看当前管线"
        assert session.source_meta == {"source": "pipeline", "pipeline_id": "test_pipeline_001"}

    # ── 2. 会话复用 ────────────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_reuse_existing_session(self, mock_chat):
        """session_id 有效时复用已有会话"""
        mock_chat.return_value = _chat_reply('第二条回复。')

        ctx = _make_context()
        result1 = ChatService.chat("第一条消息", None, ctx)
        sid = result1["session_id"]

        result2 = ChatService.chat("第二条消息", sid, _make_context())
        assert result2["session_id"] == sid

        # 验证消息历史
        session = CopilotSessionService.get_session(sid)
        msgs = CopilotSessionService.get_recent_messages(session, limit=10)
        assert len(msgs) == 4  # 2 user + 2 assistant

    # ── 3. 消息持久化 ──────────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_messages_persisted(self, mock_chat):
        """用户消息 + AI 回复均持久化到 DB"""
        mock_chat.return_value = _chat_reply('已收到, 你的管线有5个节点。')

        result = ChatService.chat("我的管线怎么样?", None, _make_context())
        session = CopilotSessionService.get_session(result["session_id"])
        msgs = CopilotMessage.query.filter_by(session_id=session.id).order_by(
            CopilotMessage.created_at.asc()
        ).all()

        assert len(msgs) == 2
        assert msgs[0].role == "user"
        assert msgs[0].content == "我的管线怎么样?"
        assert msgs[1].role == "assistant"
        assert msgs[1].content == "已收到, 你的管线有5个节点。"

    # ── 4. 历史窗口 20 条 ──────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_history_window_20(self, mock_chat):
        """多轮对话时加载最近 20 条历史"""
        mock_chat.return_value = _chat_reply('第21轮回复')

        result = ChatService.chat("第0轮", None, _make_context())
        sid = result["session_id"]

        session = CopilotSessionService.get_session(sid)
        for i in range(1, 25):
            CopilotSessionService.add_message(session, "user", f"第{i}轮")
            CopilotSessionService.add_message(session, "assistant", f"回复第{i}轮")
        CopilotSessionService.save()

        mock_chat.reset_mock()
        ChatService.chat("第25轮", sid, _make_context())

        _, kwargs = mock_chat.call_args
        history_msgs = kwargs.get("messages", [])
        # messages 含条件块 + Layer 2 + 历史 + Layer 3, 历史部分应 ≤ 20
        user_count = sum(1 for m in history_msgs if m.get("role") == "user")
        assert user_count <= 21, f"用户消息数超限: {user_count}"

    # ── 5. 上下文注入存在性 ────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_context_injected_in_prompt(self, mock_chat):
        """System Prompt (Layer 1) 含规范; messages (Layer 3) 含画布上下文"""
        mock_chat.return_value = _chat_reply('好的。')

        ChatService.chat("测试上下文注入", None, _make_context())

        _, kwargs = mock_chat.call_args
        # Layer 1: 静态规范 (system_prompt 参数)
        system_prompt = kwargs.get("system_prompt", "")
        assert "防编造铁律" in system_prompt

        # Layer 3: 画布上下文在 messages 尾部
        messages = kwargs.get("messages", [])
        all_text = " ".join(m.get("content", "") for m in messages)
        assert "节点数量: 5" in all_text
        assert "连线数量: 4" in all_text
        assert "KSampler" in all_text
        assert "CLIPTextEncode" in all_text

    # ── 6. 截断标注 ────────────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_truncation_notice_in_prompt(self, mock_chat):
        """截断标志为 True 时上下文 (messages) 含截断提示"""
        mock_chat.return_value = _chat_reply('收到。')

        ctx = _make_context(truncated=True)
        ChatService.chat("测试截断", None, ctx)

        _, kwargs = mock_chat.call_args
        messages = kwargs.get("messages", [])
        all_text = " ".join(m.get("content", "") for m in messages)
        assert "截断" in all_text

    # ── 7. LLM 失败 -> ChatServiceError (禁止伪造回复) ────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_llm_failure_raises_structured_error(self, mock_chat):
        """LLM 调用失败时抛 ChatServiceError, 不静默吞错"""
        mock_chat.side_effect = ConnectionError("API 连接超时")

        with pytest.raises(ChatServiceError) as exc_info:
            ChatService.chat("测试失败路径", None, _make_context())

        assert exc_info.value.code == "LLM_ERROR"
        assert "连接超时" in exc_info.value.message

    # ── 8. LLM 空回复 -> 抛异常 ────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_llm_empty_reply_raises_error(self, mock_chat):
        """LLM 返回空字符串时抛 ChatServiceError"""
        mock_chat.return_value = _chat_reply('')

        with pytest.raises(ChatServiceError) as exc_info:
            ChatService.chat("测试空回复", None, _make_context())

        assert exc_info.value.code == "LLM_EMPTY_REPLY"

    # ── 9. 空消息 -> ValueError ─────────────────────────────────────

    def test_empty_message_raises_value_error(self):
        """空消息抛出 ValueError"""
        with pytest.raises(ValueError, match="不能为空"):
            ChatService.chat("", None, _make_context())

        with pytest.raises(ValueError, match="不能为空"):
            ChatService.chat("   ", None, _make_context())

    # ── 10. 会话不存在 -> ChatServiceError ─────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_session_not_found_raises_error(self, mock_chat):
        """传入不存在的 session_id 抛 ChatServiceError"""
        mock_chat.return_value = _chat_reply('不会执行到这里')

        with pytest.raises(ChatServiceError) as exc_info:
            ChatService.chat(
                "测试", session_id="nonexistent_session_999", context=_make_context()
            )

        assert exc_info.value.code == "SESSION_NOT_FOUND"

    # ── 11. System Prompt 不含禁止词汇 ─────────────────────────────

    def test_system_prompt_no_forbidden_tokens(self):
        """PIPELINE_SYSTEM_TEMPLATE 不含 mutations/healing/auto_execute/confidence"""
        forbidden = ["workflow_mutations", "healing_action", "auto_execute", "confidence"]
        for token in forbidden:
            assert token not in PIPELINE_SYSTEM_TEMPLATE, (
                f"System Prompt 含禁止词汇: {token}"
            )

    # ── 12. System Prompt 含可用节点清单 ────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_system_prompt_contains_node_types(self, mock_chat):
        """System Prompt 包含可用节点类型清单"""
        mock_chat.return_value = _chat_reply('收到。')

        ChatService.chat("测试节点清单", None, _make_context())

        args, kwargs = mock_chat.call_args
        system_prompt = kwargs.get("system_prompt", args[0] if args else "")
        assert "可用节点类型" in system_prompt


# ── API Tests ────────────────────────────────────────────────────────────


class TestChatServiceAPI:
    """POST /api/copilot/chat API 集成测试"""

    # ── 13. 200 成功 ────────────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_chat_200_success(self, mock_chat, client):
        """正常对话返回 200 + reply/session_id/message_id"""
        mock_chat.return_value = _chat_reply('管线看起来不错!')

        resp = client.post('/api/copilot/chat', json={
            "message": "我的管线怎么样?",
            "context": _make_context(),
        })

        assert resp.status_code == 200
        body = resp.get_json()
        assert body["message"] == "success"
        assert "reply" in body["data"]
        assert "session_id" in body["data"]
        assert "message_id" in body["data"]
        assert body["data"]["reply"] == "管线看起来不错!"

    # ── 14. 400 缺 message ─────────────────────────────────────────

    def test_chat_400_missing_message(self, client):
        """缺 message 字段返回 400"""
        resp = client.post('/api/copilot/chat', json={"context": _make_context()})
        assert resp.status_code == 400
        body = resp.get_json()
        assert body["message"] == "error"
        assert "message" in body["error"].lower()

    # ── 15. 400 空 message ─────────────────────────────────────────

    def test_chat_400_empty_message(self, client):
        """空 message 返回 400"""
        resp = client.post('/api/copilot/chat', json={"message": "   "})
        assert resp.status_code == 400

    # ── 16. 502 LLM 失败 ───────────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_chat_502_llm_failure(self, mock_chat, client):
        """LLM 调用失败返回 502 + 错误信息"""
        mock_chat.side_effect = ConnectionError("LLM API 不可达")

        resp = client.post('/api/copilot/chat', json={
            "message": "测试失败",
            "context": _make_context(),
        })

        assert resp.status_code == 502
        body = resp.get_json()
        assert body["message"] == "error"
        assert "error" in body

    # ── 17. OPTIONS 预检 ───────────────────────────────────────────

    def test_chat_options(self, client):
        """OPTIONS 预检请求返回 200"""
        resp = client.options('/api/copilot/chat')
        assert resp.status_code == 200

    # ── 18. 多轮对话保持上下文 ─────────────────────────────────────

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_multiple_rounds_share_session(self, mock_chat, client):
        """连续 3 轮对话共享同一会话"""
        mock_chat.return_value = _chat_reply('回复内容')

        r1 = client.post('/api/copilot/chat', json={
            "message": "第1轮消息", "context": _make_context()
        })
        sid = r1.get_json()["data"]["session_id"]

        r2 = client.post('/api/copilot/chat', json={
            "message": "第2轮消息", "session_id": sid, "context": _make_context()
        })
        assert r2.get_json()["data"]["session_id"] == sid

        r3 = client.post('/api/copilot/chat', json={
            "message": "第3轮消息", "session_id": sid, "context": _make_context()
        })
        assert r3.get_json()["data"]["session_id"] == sid

        # 验证 DB 中 session 有 6 条消息 (3 user + 3 assistant)
        session = CopilotSessionService.get_session(sid)
        msgs = CopilotSessionService.get_recent_messages(session, limit=50)
        assert len(msgs) == 6


# ── _patch_draw_tool_descriptions 单元测试 ────────────────────────────────

class TestPatchDrawToolDescriptions:
    """验证 /draw 命令工具描述修补函数。"""

    @staticmethod
    def _make_mock_tool(name: str, description: str):
        """创建一个具备 .name 和 .description 属性的模拟工具对象。

        不使用 MagicMock 因为 copy.deepcopy 需要真实对象。
        """
        class MockTool:
            pass
        tool = MockTool()
        tool.name = name
        tool.description = description
        return tool

    def test_patches_expand_intent_description(self):
        """expand_intent 工具描述应替换为去除了确认门的版本。"""
        original_desc = "⚠️ 硬规则: 调用本工具前，你必须先获得用户明确同意。"
        tools = [self._make_mock_tool("expand_intent", original_desc)]
        patched = _patch_draw_tool_descriptions(tools)
        assert len(patched) == 1
        assert patched[0].name == "expand_intent"
        assert "ir_confirm=granted" in patched[0].description
        assert "无需再次确认" in patched[0].description
        assert "先获得用户明确同意" not in patched[0].description

    def test_patches_analyze_image_description(self):
        """analyze_image 工具描述应替换为去除了确认门的版本。"""
        original_desc = "分析用户上传的参考图片——需要先确认。"
        tools = [self._make_mock_tool("analyze_image", original_desc)]
        patched = _patch_draw_tool_descriptions(tools)
        assert len(patched) == 1
        assert patched[0].name == "analyze_image"
        assert "ir_confirm=granted" in patched[0].description
        assert "无需再次确认" in patched[0].description

    def test_leaves_other_tools_untouched(self):
        """非 intent 工具不应被修改。"""
        tools = [
            self._make_mock_tool("lookup_character", "查找角色信息"),
            self._make_mock_tool("search_artists", "搜索画师"),
        ]
        patched = _patch_draw_tool_descriptions(tools)
        assert len(patched) == 2
        # 原始 tool 引用未变 (非 intent 工具不需要 copy)
        assert patched[0].description == "查找角色信息"
        assert patched[1].description == "搜索画师"

    def test_original_tool_not_mutated(self):
        """deepcopy 路径: 原始工具对象不应被修改。"""
        original_desc = "⚠️ 硬规则: 先获得用户明确同意"
        original_tool = self._make_mock_tool("expand_intent", original_desc)
        tools = [original_tool]
        patched = _patch_draw_tool_descriptions(tools)
        # 原始工具描述不变
        assert original_tool.description == original_desc
        # 返回的工具是副本 (或降级后的同一引用)
        assert len(patched) == 1

    def test_mixed_tool_list(self):
        """混合工具列表: intent 工具被修补, 其他保持原样。"""
        tools = [
            self._make_mock_tool("expand_intent", "原始 expand_intent 描述"),
            self._make_mock_tool("lookup_character", "查找角色信息"),
            self._make_mock_tool("analyze_image", "原始 analyze_image 描述"),
            self._make_mock_tool("search_danbooru_tags", "搜索标签"),
        ]
        patched = _patch_draw_tool_descriptions(tools)
        assert len(patched) == 4
        # expand_intent 被修补
        assert patched[0].description == _DRAW_PATCHED_DESCRIPTIONS["expand_intent"]
        # lookup_character 不变
        assert patched[1].description == "查找角色信息"
        # analyze_image 被修补
        assert patched[2].description == _DRAW_PATCHED_DESCRIPTIONS["analyze_image"]
        # search_danbooru_tags 不变
        assert patched[3].description == "搜索标签"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
