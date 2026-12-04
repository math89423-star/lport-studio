# backend/tests/test_streaming.py
"""T2: Agent 流式输出 — 单元测试 + 集成测试

测试目标:
1. StreamCallback 事件队列正确性
2. format_sse 输出规范
3. stream_chat 后台线程 + 生成器
4. chat_with_tools callback 工具事件触发
5. SSE 端点 /api/copilot/chat/stream 集成

Mock 边界: LLMService.get_llm + bind_tools + invoke (工具调用层),
           httpx (VLM 层)。callback 本身不做 mock。
"""

import json
import time
import pytest
from unittest.mock import patch, MagicMock, PropertyMock


# ═══════════════════════════════════════════════════════════════
# 单元测试: StreamCallback 事件队列
# ═══════════════════════════════════════════════════════════════


class TestStreamCallback:
    """StreamCallback 内部行为: 事件入队、迭代、关闭信号"""

    def test_iter_events_empty(self):
        """未放事件时直接 close → iter_events 立即结束 (不阻塞)"""
        from src.services.ai.streaming_service import StreamCallback

        cb = StreamCallback()
        cb._close()
        events = list(cb.iter_events())
        assert events == []

    def test_cancel_closes_stream(self):
        """cancel() 置取消标记并让等待中的迭代立即结束"""
        from src.services.ai.streaming_service import StreamCallback

        cb = StreamCallback()
        cb.cancel()
        assert cb.cancelled is True
        assert list(cb.iter_events()) == []

    def test_iter_events_idle_disconnect_stops(self):
        """idle 检查返回 True 时应取消并结束生成器"""
        from src.services.ai.streaming_service import StreamCallback

        cb = StreamCallback()
        events = list(
            cb.iter_events(
                idle_timeout=0.01,
                on_idle=lambda: True,
            )
        )
        assert events == []
        assert cb.cancelled is True

    def test_single_event_flow(self):
        """放入一个事件 → close → 迭代得到一个事件"""
        from src.services.ai.streaming_service import (
            StreamCallback, StreamEvent, StreamEventType,
        )

        cb = StreamCallback()
        cb.on_section("loading")
        cb._close()

        events = list(cb.iter_events())
        assert len(events) == 1
        assert events[0].type == StreamEventType.SECTION
        assert events[0].data == {"section": "loading"}

    def test_full_lifecycle(self):
        """模拟完整对话: tool_start → tool_end → done"""
        from src.services.ai.streaming_service import (
            StreamCallback, StreamEventType,
        )

        cb = StreamCallback()
        cb.on_section("正在思考...")
        cb.on_tool_start("web_search", {"query": "test"})
        cb.on_tool_end("web_search", "results here")
        cb.on_done({"reply": "hello", "session_id": "s1"})

        events = list(cb.iter_events())
        types = [e.type for e in events]

        assert types == [
            StreamEventType.SECTION,
            StreamEventType.TOOL_START,
            StreamEventType.TOOL_END,
            StreamEventType.DONE,
        ]
        assert events[1].data["tool"] == "web_search"
        assert events[1].data["args"] == {"query": "test"}
        assert events[2].data["tool"] == "web_search"
        assert events[2].data["result_preview"] == "results here"
        assert events[3].data["reply"] == "hello"

    def test_tool_error_event(self):
        """工具执行失败 → on_tool_error"""
        from src.services.ai.streaming_service import (
            StreamCallback, StreamEventType,
        )

        cb = StreamCallback()
        cb.on_tool_start("bad_tool", {})
        cb.on_tool_error("bad_tool", "connection refused")
        cb.on_done({"reply": "fallback"})

        events = list(cb.iter_events())
        assert events[1].type == StreamEventType.TOOL_ERROR
        assert events[1].data["tool"] == "bad_tool"
        assert events[1].data["error"] == "connection refused"

    def test_multiple_tool_rounds(self):
        """多轮工具调用: 2 轮 tool_start/end → done"""
        from src.services.ai.streaming_service import (
            StreamCallback, StreamEventType,
        )

        cb = StreamCallback()
        cb.on_tool_start("t1", {"a": 1})
        cb.on_tool_end("t1", "ok")
        cb.on_tool_start("t2", {"b": 2})
        cb.on_tool_end("t2", "ok")
        cb.on_done({"reply": "done"})

        events = list(cb.iter_events())
        tool_starts = [e for e in events if e.type == StreamEventType.TOOL_START]
        tool_ends = [e for e in events if e.type == StreamEventType.TOOL_END]

        assert len(tool_starts) == 2
        assert len(tool_ends) == 2
        assert tool_starts[0].data["tool"] == "t1"
        assert tool_starts[1].data["tool"] == "t2"

    def test_on_error_closes_stream(self):
        """on_error → 流关闭, 后续事件被丢弃"""
        from src.services.ai.streaming_service import (
            StreamCallback, StreamEventType,
        )

        cb = StreamCallback()
        cb.on_error("fatal error")
        # 流已关闭, 后续 put 被忽略
        cb.on_section("should be ignored")
        cb.on_done({"reply": "should be ignored"})

        events = list(cb.iter_events())
        assert len(events) == 1
        assert events[0].type == StreamEventType.ERROR
        assert events[0].data["error"] == "fatal error"

    def test_done_closes_stream(self):
        """on_done → 流关闭, 后续 put 被忽略"""
        from src.services.ai.streaming_service import StreamCallback

        cb = StreamCallback()
        cb.on_done({"reply": "done"})
        cb.on_section("should be ignored")

        events = list(cb.iter_events())
        assert len(events) == 1


# ═══════════════════════════════════════════════════════════════
# 单元测试: format_sse
# ═══════════════════════════════════════════════════════════════


class TestFormatSse:
    """SSE 格式化 — 符合 text/event-stream 协议"""

    def test_format_basic(self):
        """format_sse 输出 'data: <json>\n\n'"""
        from src.services.ai.streaming_service import (
            StreamEvent, StreamEventType, format_sse,
        )

        event = StreamEvent(type=StreamEventType.SECTION, data={"section": "thinking"})
        result = format_sse(event)

        assert result.startswith("data: ")
        assert result.endswith("\n\n")

        # 解析 JSON 验证
        lines = result.strip().split("\n")
        assert len(lines) == 1  # 只有一个 data: 行
        payload = json.loads(lines[0][6:])  # 去掉 "data: " 前缀
        assert payload["type"] == "section"
        assert payload["section"] == "thinking"

    def test_format_with_unicode(self):
        """中文内容正确编码"""
        from src.services.ai.streaming_service import (
            StreamEvent, StreamEventType, format_sse,
        )

        event = StreamEvent(
            type=StreamEventType.TOOL_START,
            data={"tool": "网页搜索", "args": {"query": "你好世界"}},
        )
        result = format_sse(event)
        payload = json.loads(result[6:].strip())
        assert payload["tool"] == "网页搜索"
        assert payload["args"]["query"] == "你好世界"

    def test_format_done_event(self):
        """done 事件包含完整 reply"""
        from src.services.ai.streaming_service import (
            StreamEvent, StreamEventType, format_sse,
        )

        event = StreamEvent(
            type=StreamEventType.DONE,
            data={
                "reply": "这是回复",
                "session_id": "s1",
                "message_id": 42,
                "token_usage": {"used": 1000, "total": 32000},
            },
        )
        result = format_sse(event)
        payload = json.loads(result[6:].strip())
        assert payload["type"] == "done"
        assert payload["reply"] == "这是回复"
        assert payload["token_usage"]["used"] == 1000


# ═══════════════════════════════════════════════════════════════
# 单元测试: stream_chat 后台线程 + 生成器
# ═══════════════════════════════════════════════════════════════


class TestStreamChat:
    """stream_chat() 生成器: 后台执行 + 主线程 SSE 输出"""

    def test_yields_sse_on_success(self):
        """chat_fn 成功 → 生成器产出 SSE 事件直到 done"""
        from src.services.ai.streaming_service import (
            StreamCallback, stream_chat, format_sse, StreamEventType,
        )

        def chat_fn(callback):
            callback.on_section("thinking")
            callback.on_done({"reply": "hello"})

        cb = StreamCallback()
        # 直接调用 stream_chat — 它会启动线程, 我们收集输出
        sse_lines = list(stream_chat(chat_fn, cb))

        assert len(sse_lines) == 2
        payloads = [json.loads(line[6:].strip()) for line in sse_lines]
        assert payloads[0]["type"] == "section"
        assert payloads[1]["type"] == "done"
        assert payloads[1]["reply"] == "hello"

    def test_yields_sse_on_error(self):
        """chat_fn 抛异常 → stream_chat 捕获并产生 error 事件"""
        from src.services.ai.streaming_service import StreamCallback, stream_chat

        def chat_fn(callback):
            raise RuntimeError("simulated failure")

        cb = StreamCallback()
        sse_lines = list(stream_chat(chat_fn, cb))

        assert len(sse_lines) == 1
        payload = json.loads(sse_lines[0][6:].strip())
        assert payload["type"] == "error"
        assert "simulated failure" in payload["error"]


# ═══════════════════════════════════════════════════════════════
# 集成测试: chat_with_tools callback 触发
# ═══════════════════════════════════════════════════════════════


class TestChatWithToolsCallback:
    """验证 LLMService.chat_with_tools 在工具调用时正确触发 callback"""

    def test_callback_tool_start_and_end(self):
        """mock LLM 返回 tool_calls → callback 收到 tool_start + tool_end"""
        from src.services.ai.streaming_service import StreamCallback, StreamEventType
        from src.services.ai.llm_service import LLMService

        callback = StreamCallback()

        # mock LLM: 第一轮返回 tool_call, 第二轮返回最终回复 (无 tool_calls)
        mock_llm = MagicMock()
        mock_llm.model_name = "test-model"
        mock_llm.openai_api_key = MagicMock()
        mock_llm.openai_api_key.get_secret_value.return_value = "sk-test12345678"

        # 第一轮: 有 tool_call
        round1_response = MagicMock()
        round1_response.content = ""
        round1_response.tool_calls = [
            {"name": "web_search", "args": {"query": "test"}, "id": "call_1"}
        ]
        # 第二轮: 最终回复
        round2_response = MagicMock()
        round2_response.content = "最终回答"
        round2_response.tool_calls = []
        round2_response.usage_metadata = {
            "input_tokens": 100, "output_tokens": 50,
        }

        mock_llm_with_tools = MagicMock()
        mock_llm_with_tools.invoke.side_effect = [round1_response, round2_response]

        with patch.object(LLMService, 'get_llm', return_value=mock_llm), \
             patch.object(mock_llm, 'bind_tools', return_value=mock_llm_with_tools):
            # 需要 mock 工具实际执行
            from src.services.ai.tools import PIPELINE_CHAT_TOOLS
            mock_tool = MagicMock()
            mock_tool.name = 'web_search'
            mock_tool.invoke.return_value = '搜索结果...'
            mock_tools = [mock_tool]

            LLMService.chat_with_tools(
                system_prompt="You are helpful",
                messages=[{"role": "user", "content": "test"}],
                tools=mock_tools,
                max_tool_rounds=5,
                callback=callback,
            )

        # callback 已通过 on_done 关闭流 (由 chat_with_tools 的调用方负责,
        # chat_with_tools 本身不调 on_done)
        # 这里我们手动 close
        callback._close()

        events = list(cb_iter_safe(callback))
        tool_starts = [e for e in events if e.type == StreamEventType.TOOL_START]
        tool_ends = [e for e in events if e.type == StreamEventType.TOOL_END]

        assert len(tool_starts) == 1, f"Expected 1 tool_start, got {len(tool_starts)}"
        assert tool_starts[0].data["tool"] == "web_search"
        assert tool_starts[0].data["args"] == {"query": "test"}
        assert len(tool_ends) == 1

    def test_no_tool_calls_no_events(self):
        """无 tool_call 的对话 → callback 无工具事件"""
        from src.services.ai.streaming_service import StreamCallback, StreamEventType
        from src.services.ai.llm_service import LLMService

        callback = StreamCallback()

        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.openai_api_key = MagicMock()
        mock_llm.openai_api_key.get_secret_value.return_value = "sk-test12345678"

        response = MagicMock()
        response.content = "直接回复"
        response.tool_calls = []
        response.usage_metadata = {"input_tokens": 50, "output_tokens": 30}

        mock_llm_with_tools = MagicMock()
        mock_llm_with_tools.invoke.return_value = response

        with patch.object(LLMService, 'get_llm', return_value=mock_llm), \
             patch.object(mock_llm, 'bind_tools', return_value=mock_llm_with_tools):
            LLMService.chat_with_tools(
                system_prompt="You are helpful",
                messages=[{"role": "user", "content": "hi"}],
                tools=[],
                callback=callback,
            )

        callback._close()
        events = list(cb_iter_safe(callback))
        tool_events = [e for e in events if e.type.startswith("tool_")]
        assert len(tool_events) == 0

    def test_callback_not_provided_no_error(self):
        """callback=None 时行为不变 (不抛异常)"""
        from src.services.ai.llm_service import LLMService

        mock_llm = MagicMock()
        mock_llm.model_name = "test"
        mock_llm.openai_api_key = MagicMock()
        mock_llm.openai_api_key.get_secret_value.return_value = "sk-test12345678"

        response = MagicMock()
        response.content = "ok"
        response.tool_calls = []
        response.usage_metadata = {"input_tokens": 10, "output_tokens": 5}

        mock_llm_with_tools = MagicMock()
        mock_llm_with_tools.invoke.return_value = response

        with patch.object(LLMService, 'get_llm', return_value=mock_llm), \
             patch.object(mock_llm, 'bind_tools', return_value=mock_llm_with_tools):
            result = LLMService.chat_with_tools(
                system_prompt="You are helpful",
                messages=[{"role": "user", "content": "hi"}],
                tools=[],
                callback=None,  # 显式 None
            )

        assert result.reply == "ok"


# ═══════════════════════════════════════════════════════════════
# 集成测试: SSE 端点 /api/copilot/chat/stream
# ═══════════════════════════════════════════════════════════════


class TestSseEndpoint:
    """Flask 测试客户端验证 SSE 端点响应格式和事件序列"""

    def test_stream_endpoint_returns_event_stream(self, app):
        """POST /api/copilot/chat/stream → 200 + text/event-stream"""
        # mock ChatService.chat 让它在后台线程中不执行实际逻辑
        with patch(
            "src.services.ai.copilot.chat_service.ChatService.chat",
            autospec=True,
        ) as mock_chat:
            # chat 被调时会调用 callback.on_done
            def side_effect(*args, **kwargs):
                cb = kwargs.get("callback")
                if cb:
                    cb.on_section("thinking")
                    cb.on_done({"reply": "test reply", "session_id": "s1", "message_id": 1})
                return {"reply": "test reply", "session_id": "s1", "message_id": 1}

            mock_chat.side_effect = side_effect

            with app.test_client() as client:
                resp = client.post(
                    "/api/copilot/chat/stream",
                    json={"message": "hello", "context": {}},
                )

            assert resp.status_code == 200
            assert resp.content_type.startswith("text/event-stream")
            assert "no-cache" in resp.headers.get("Cache-Control", "")

            # 解析 SSE body
            body = resp.data.decode("utf-8")
            assert "data: " in body
            lines = [l for l in body.strip().split("\n") if l.startswith("data: ")]
            assert len(lines) >= 1

    def test_stream_endpoint_missing_message(self, app):
        """缺少 message 字段 → 400"""
        with app.test_client() as client:
            resp = client.post(
                "/api/copilot/chat/stream",
                json={"context": {}},
            )
        assert resp.status_code == 400

    def test_stream_endpoint_sends_tool_events(self, app):
        """mock 工具调用 → SSE 流包含 tool_start / tool_end"""
        with patch(
            "src.services.ai.copilot.chat_service.ChatService.chat",
            autospec=True,
        ) as mock_chat:
            def side_effect(*args, **kwargs):
                cb = kwargs.get("callback")
                if cb:
                    cb.on_section("正在思考...")
                    cb.on_tool_start("web_search", {"query": "test"})
                    cb.on_tool_end("web_search", "结果预览")
                    cb.on_done({"reply": "根据搜索结果...", "session_id": "s1", "message_id": 1})
                return {"reply": "根据搜索结果...", "session_id": "s1", "message_id": 1}

            mock_chat.side_effect = side_effect

            with app.test_client() as client:
                resp = client.post(
                    "/api/copilot/chat/stream",
                    json={"message": "搜索一下", "context": {}},
                )

            body = resp.data.decode("utf-8")
            events = [json.loads(l[6:]) for l in body.strip().split("\n") if l.startswith("data: ")]

            types = [e["type"] for e in events]
            assert "section" in types
            assert "tool_start" in types
            assert "tool_end" in types
            assert "done" in types

    def test_stream_endpoint_error(self, app):
        """chat 失败 → SSE 流包含 error 事件"""
        with patch(
            "src.services.ai.copilot.chat_service.ChatService.chat",
            autospec=True,
        ) as mock_chat:
            def side_effect(*args, **kwargs):
                cb = kwargs.get("callback")
                if cb:
                    cb.on_error("LLM 调用失败: connection timeout")
                # 仍需要 raise 让 try/except 工作
                from src.services.ai.copilot.chat_service import ChatServiceError
                raise ChatServiceError("LLM 调用失败: connection timeout")

            mock_chat.side_effect = side_effect

            with app.test_client() as client:
                resp = client.post(
                    "/api/copilot/chat/stream",
                    json={"message": "hello", "context": {}},
                )

            body = resp.data.decode("utf-8")
            events = [json.loads(l[6:]) for l in body.strip().split("\n") if l.startswith("data: ")]
            types = [e["type"] for e in events]
            assert "error" in types


# ═══════════════════════════════════════════════════════════════
# helper
# ═══════════════════════════════════════════════════════════════


def cb_iter_safe(cb):
    """遍历 callback 中已有事件并 close, 避免阻塞。仅在已知流已结束时使用。"""
    events = []
    while True:
        evt = cb.get(timeout=0.05)
        if evt is None:
            break
        events.append(evt)
    return events
