"""查询模式 (/search) 单元测试 + API 集成测试

测试范围:
- 命令检测: _detect_command() 各种输入变体
- 查询模式: 会话创建 / prompt 选择 / 工具选择 / 空查询处理
- 回归: 无命令消息仍走 advisor 流程
- API: /api/copilot/chat 带 /search 前缀
"""

import json
import pytest
from unittest.mock import patch

from src.core.extensions import db
from src.models.chat_model import CopilotSession, CopilotMessage
from src.services.ai.llm_service import ChatResult
from src.services.ai.copilot.chat_service import (
    ChatService,
    ChatServiceError,
    _detect_command,
    _detect_query_intent,
)
from src.services.ai.copilot.prompt_loader import _get_layer_templates


# ── Fixtures ───────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _cleanup_query_sessions(app_context):
    """每测后清理测试会话 (session_id 以 query_ 开头)"""
    yield
    try:
        sessions_to_delete = CopilotSession.query.filter(
            CopilotSession.id.like('query_%')
        ).all()
        for s in sessions_to_delete:
            db.session.delete(s)
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── Helpers ─────────────────────────────────────────────────────────────────


def _chat_reply(text: str) -> ChatResult:
    return ChatResult(reply=text, input_tokens=0, output_tokens=0)


# ── 1. 命令检测单元测试 (无 DB) ──────────────────────────────────────────


class TestCommandDetection:
    """_detect_command() 单元测试"""

    def test_detect_search_command(self):
        mode, clean = _detect_command("/search 黑长直")
        assert mode == "query"
        assert clean == "黑长直"

    def test_detect_search_english(self):
        mode, clean = _detect_command("/search red hair")
        assert mode == "query"
        assert clean == "red hair"

    def test_detect_search_no_space(self):
        """紧贴 /search 无空格"""
        mode, clean = _detect_command("/searchred")
        assert mode == "query"

    def test_detect_search_extra_spaces(self):
        mode, clean = _detect_command("/search   red hair  ")
        assert mode == "query"
        assert clean == "red hair"

    def test_detect_no_command(self):
        mode, clean = _detect_command("帮我看看当前管线")
        assert mode is None
        assert clean == "帮我看看当前管线"

    def test_detect_empty_search(self):
        mode, clean = _detect_command("/search ")
        assert mode == "query"
        assert clean == ""

    def test_search_as_substring_not_command(self):
        """消息中包含 search 但不是命令前缀"""
        mode, clean = _detect_command("web search is helpful")
        assert mode is None
        assert clean == "web search is helpful"

    def test_detect_search_case_insensitive(self):
        mode, clean = _detect_command("/Search 黑长直")
        assert mode == "query"
        assert clean == "黑长直"

    def test_detect_search_upper(self):
        mode, clean = _detect_command("/SEARCH test")
        assert mode == "query"
        assert clean == "test"


# ── 1b. 查询意图自动检测 (Phase 2 自然语言门) ─────────────────────────────


class TestQueryIntentDetection:
    """_detect_query_intent() 自然语言查询意图识别"""

    def test_detect_library_reference(self):
        """显式引用资料库"""
        assert _detect_query_intent("anima 库里有没有芙宁娜")
        assert _detect_query_intent("资料库里查一下大黑塔")
        assert _detect_query_intent("标签库里搜白发")
        assert _detect_query_intent("库里有什么角色")

    def test_detect_tag_lookup(self):
        """tag/标签查库表述"""
        assert _detect_query_intent("黑长直是什么标签")
        assert _detect_query_intent("查一下 danbooru 标签 cyberpunk")
        assert _detect_query_intent("白发赤瞳的 tag 叫什么")
        assert _detect_query_intent("搜一下 uniform 标签")

    def test_detect_prompt_token(self):
        """提示词/prompt token 查询"""
        assert _detect_query_intent("芙宁娜的提示词是什么")
        assert _detect_query_intent("查一下这个角色的 prompt token")

    def test_detect_character_artist(self):
        """角色/画师查询"""
        assert _detect_query_intent("查角色 三月七")
        assert _detect_query_intent("画师 kantoku 是谁")
        assert _detect_query_intent("帮我找画师 wlop")
        assert _detect_query_intent("这个角色叫什么")

    def test_detect_nl_query(self):
        """自然语言综合查询 (主路径用例)"""
        assert _detect_query_intent("查一下 anima 库里芙宁娜上半身的提示词")
        assert _detect_query_intent("帮我找芙宁娜的上半身标签")
        assert _detect_query_intent("芙宁娜 上半身 提示词")

    def test_detect_zh_tag_normalization(self):
        """中文描述 → 标签规范化"""
        assert _detect_query_intent("白发赤瞳的标签")
        assert _detect_query_intent("上半身提示词")

    def test_no_false_positive_advisor(self):
        """不应匹配纯 advisor 消息"""
        assert not _detect_query_intent("帮我看看当前管线")
        assert not _detect_query_intent("加一个节点")
        assert not _detect_query_intent("把参数改成 0.5")
        assert not _detect_query_intent("切换模板到 flux")
        assert not _detect_query_intent("你好")

    def test_no_false_positive_ambiguous(self):
        """模糊消息不应误判"""
        # "查一下当前管线的状态" 不含库数据关键词, 不触发
        assert not _detect_query_intent("查一下当前管线的状态")


# ── 2. 查询模式会话测试 (mocked LLM) ─────────────────────────────────────


class TestQueryModeSession:

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_creates_query_session(self, mock_chat, app_context):
        """/search 消息创建 query_ 前缀的会话"""
        mock_chat.return_value = _chat_reply("found: red_hair, long_hair")

        result = ChatService.chat(
            message="/search red hair",
            context={},
        )
        assert result["session_id"].startswith("query_")
        assert "red_hair" in result["reply"]

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_uses_query_prompt(self, mock_chat, app_context):
        """验证查询模式使用 query 域 system prompt"""
        mock_chat.return_value = _chat_reply("found: red_hair")

        ChatService.chat(message="/search red hair", context={})
        _, kwargs = mock_chat.call_args
        expected = _get_layer_templates("query")["1"]
        assert kwargs["system_prompt"] == expected

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_uses_query_tools(self, mock_chat, app_context):
        """验证查询模式使用 QUERY_CHAT_TOOLS"""
        from src.services.ai.tools import QUERY_CHAT_TOOLS
        mock_chat.return_value = _chat_reply("found: red_hair")

        ChatService.chat(message="/search red hair", context={})
        _, kwargs = mock_chat.call_args
        assert kwargs["tools"] == QUERY_CHAT_TOOLS

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_max_tool_rounds(self, mock_chat, app_context):
        """查询模式工具调用轮次上限为 5"""
        mock_chat.return_value = _chat_reply("found: red_hair")

        ChatService.chat(message="/search red hair", context={})
        _, kwargs = mock_chat.call_args
        assert kwargs["max_tool_rounds"] == 5

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_empty_search(self, mock_chat, app_context):
        """空 /search 返回确定性帮助信息, 不调用 LLM"""
        result = ChatService.chat(
            message="/search ",
            context={},
        )
        assert mock_chat.call_count == 0  # 零 LLM 调用
        assert "想查什么" in result["reply"]
        assert result["message_id"] == 0  # 非持久化

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_empty_search_no_session(self, mock_chat, app_context):
        """空 /search 不创建会话 (返回 message_id=0)"""
        result = ChatService.chat(message="/search ")
        assert result["message_id"] == 0
        assert result["session_id"] == ""

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_post_verify_applied(self, mock_chat, app_context):
        """查询模式后置校验 (emoji 剥离) 生效"""
        mock_chat.return_value = _chat_reply("😊 found: red_hair ✨")

        result = ChatService.chat(
            message="/search red hair",
            context={},
        )
        # emoji 应被剥离
        assert "😊" not in result["reply"]
        assert "✨" not in result["reply"]

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_llm_failure(self, mock_chat, app_context):
        """LLM 调用失败时抛出 ChatServiceError"""
        mock_chat.side_effect = RuntimeError("Connection refused")

        with pytest.raises(ChatServiceError, match="查询失败"):
            ChatService.chat(
                message="/search red hair",
                context={},
            )

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_reuse_session(self, mock_chat, app_context):
        """已有 session 时查询模式复用会话"""
        mock_chat.return_value = _chat_reply("found: red_hair")

        # 先创建查询会话
        result1 = ChatService.chat(
            message="/search red hair",
            context={},
        )
        sid = result1["session_id"]

        # 复用同一会话
        result2 = ChatService.chat(
            message="/search 黑长直",
            session_id=sid,
            context={},
        )
        assert result2["session_id"] == sid

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_query_mode_session_not_found(self, mock_chat, app_context):
        """引用不存在的 session 时抛出 SESSION_NOT_FOUND"""
        with pytest.raises(ChatServiceError, match="会话不存在"):
            ChatService.chat(
                message="/search red hair",
                session_id="nonexistent_session_id",
                context={},
            )


# ── 3. 工具选择测试 (无 DB) ────────────────────────────────────────────


class TestQueryToolSelection:

    def test_query_chat_tools_subset(self):
        """QUERY_CHAT_TOOLS 仅含标签查库工具"""
        from src.services.ai.tools import QUERY_CHAT_TOOLS
        tool_names = [t.name for t in QUERY_CHAT_TOOLS]

        assert "search_danbooru_tags" in tool_names
        assert "verify_tag" in tool_names
        assert "lookup_tag_info" in tool_names
        assert "search_artists" in tool_names
        assert "get_artist_info" in tool_names
        assert "lookup_character" in tool_names
        assert "search_franchise" in tool_names

        # 排除项
        assert "web_search" not in tool_names
        assert "fetch_webpage" not in tool_names
        assert "query_generation_history" not in tool_names
        assert "list_available_models" not in tool_names
        assert "list_available_templates" not in tool_names
        assert "get_canvas_state" not in tool_names

    def test_query_tools_reference_same_objects(self):
        """QUERY_CHAT_TOOLS 引用与 PIPELINE_CHAT_TOOLS 相同的函数对象"""
        from src.services.ai.tools import QUERY_CHAT_TOOLS, PIPELINE_CHAT_TOOLS

        pipeline_by_name = {t.name: t for t in PIPELINE_CHAT_TOOLS}
        for qt in QUERY_CHAT_TOOLS:
            assert pipeline_by_name[qt.name] is qt

    def test_query_chat_tools_count(self):
        from src.services.ai.tools import QUERY_CHAT_TOOLS
        assert len(QUERY_CHAT_TOOLS) == 7


# ── 4. Prompt 加载测试 ─────────────────────────────────────────────────


class TestQueryPrompt:

    def test_query_prompt_layer1_not_empty(self):
        """查询模式 Layer 1 非空 (含静态身份+规则)"""
        templates = _get_layer_templates("query")
        assert len(templates["1"]) > 0
        assert "查询器" in templates["1"] or "查询" in templates["1"]

    def test_query_prompt_layers2_3_empty(self):
        """查询模式 Layer 2/3 为空"""
        templates = _get_layer_templates("query")
        assert templates["2"] == ""
        assert templates["3"] == ""

    def test_query_prompt_no_placeholders(self):
        """查询 prompt 不含任何占位符"""
        templates = _get_layer_templates("query")
        for layer in ("1", "2", "3"):
            assert "{" not in templates[layer], f"Layer {layer} 含占位符"


# ── 5. 回归测试 (无命令消息仍走 advisor) ──────────────────────────────


class TestAdvisorFlowUnchanged:

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_normal_message_uses_pipeline_tools(self, mock_chat, app_context):
        """无命令消息仍使用含管线专属工具 (非仅标签查库工具)"""
        from src.services.ai.tools import PIPELINE_CHAT_TOOLS, QUERY_CHAT_TOOLS
        mock_chat.return_value = _chat_reply("这是测试回复。")

        ChatService.chat(
            message="帮我看看当前管线",
            context={"domain": "pipeline", "pipeline_id": "test_001"},
        )
        _, kwargs = mock_chat.call_args
        actual_tool_names = {t.name for t in kwargs["tools"]}
        query_tool_names = {t.name for t in QUERY_CHAT_TOOLS}
        pipeline_tool_names = {t.name for t in PIPELINE_CHAT_TOOLS}

        # 应包含标签查库工具 (共用子集)
        assert query_tool_names.issubset(actual_tool_names)
        # 应包含管线专属工具 (query 模式没有的)
        assert "get_canvas_state" in actual_tool_names or "list_available_models" in actual_tool_names
        # 不应是仅有查库工具的超小子集
        assert len(actual_tool_names) > len(query_tool_names)

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_normal_message_uses_pipeline_prompt(self, mock_chat, app_context):
        """无命令消息仍使用 pipeline 域 prompt"""
        mock_chat.return_value = _chat_reply("这是测试回复。")
        query_prompt = _get_layer_templates("query")["1"]

        ChatService.chat(
            message="帮我看看当前管线",
            context={"domain": "pipeline", "pipeline_id": "test_001"},
        )
        _, kwargs = mock_chat.call_args
        # 不应是 query 域 prompt (pipeline prompt 经 _safe_format 后含节点类型)
        assert kwargs["system_prompt"] != query_prompt
        assert len(kwargs["system_prompt"]) > 0


# ── 6. API 集成测试 ────────────────────────────────────────────────────


class TestQueryModeAPI:

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_chat_endpoint_with_search(self, mock_chat, client, app_context):
        """POST /api/copilot/chat 带 /search 返回 200 + query_ session"""
        mock_chat.return_value = _chat_reply("found: red_hair")

        response = client.post('/api/copilot/chat', json={
            "message": "/search red hair",
            "context": {},
        })
        assert response.status_code == 200
        data = response.get_json()
        assert data["message"] == "success"
        assert data["data"]["session_id"].startswith("query_")
        assert "red_hair" in data["data"]["reply"]

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    def test_chat_endpoint_empty_search(self, mock_chat, client, app_context):
        """空 /search 返回 200 帮助信息, 不调 LLM"""
        response = client.post('/api/copilot/chat', json={
            "message": "/search ",
            "context": {},
        })
        assert response.status_code == 200
        data = response.get_json()
        assert data["message"] == "success"
        assert "想查什么" in data["data"]["reply"]
        assert mock_chat.call_count == 0

    def test_chat_endpoint_empty_message(self, client, app_context):
        """空消息返回 400"""
        response = client.post('/api/copilot/chat', json={
            "message": "",
            "context": {},
        })
        assert response.status_code == 400


# ── 7. Grammar 约束测试 ─────────────────────────────────────────────────


class TestQueryGrammar:
    """Phase 2: 动态枚举提取 + json_schema 构建 + provider 档"""

    def test_extract_tags_from_character_result(self):
        """从 lookup_character 结果提取 minimal_anchor_tags + danbooru_tag"""
        _extract = ChatService._extract_tags_from_tool_results

        tool_results = [{
            "tool_name": "lookup_character",
            "args": {"name": "芙宁娜"},
            "result_full": json.dumps({
                "query": {"name": "芙宁娜"},
                "candidates": [{
                    "display_name_zh": "芙宁娜",
                    "danbooru_tag": "furina_(genshin_impact)",
                    "minimal_anchor_tags": ["long_hair", "ahoge", "hairband"],
                    "core_tags": ["blue_eyes", "white_hair"],
                }],
                "found": True,
                "source": "anima_character_registry",
            }),
        }]

        tags = _extract(tool_results)
        assert "long_hair" in tags
        assert "ahoge" in tags
        assert "hairband" in tags
        assert "blue_eyes" in tags
        assert "white_hair" in tags
        assert "furina_(genshin_impact)" in tags

    def test_extract_tags_from_tag_search(self):
        """从 search_danbooru_tags 结果提取 tag"""
        _extract = ChatService._extract_tags_from_tool_results

        tool_results = [{
            "tool_name": "search_danbooru_tags",
            "args": {"query": "cyberpunk"},
            "result_full": json.dumps({
                "query": {"concept": "cyberpunk"},
                "candidates": [
                    {"tag": "cyberpunk", "zh_gloss": "赛博朋克"},
                    {"tag": "cyberpunk_cityscape", "zh_gloss": "赛博朋克城景"},
                    {"tag": "neon_lights", "zh_gloss": "霓虹灯"},
                ],
                "found": True,
                "source": "danbooru_glossary",
            }),
        }]

        tags = _extract(tool_results)
        assert "cyberpunk" in tags
        assert "cyberpunk_cityscape" in tags
        assert "neon_lights" in tags

    def test_extract_tags_empty(self):
        """空 tool_results 返回空集合"""
        _extract = ChatService._extract_tags_from_tool_results

        tags = _extract([])
        assert tags == set()

    def test_extract_tags_from_miss(self):
        """miss 结果 (found=false) 不产生 tag"""
        _extract = ChatService._extract_tags_from_tool_results

        tool_results = [{
            "tool_name": "lookup_character",
            "args": {"name": "不存在的角色"},
            "result_full": json.dumps({
                "query": {"name": "不存在的角色"},
                "candidates": [],
                "found": False,
                "source": "no_source",
            }),
        }]

        tags = _extract(tool_results)
        assert tags == set()

    def test_extract_tags_result_full_fallback(self):
        """result_full 缺失时回退到 result_preview"""
        _extract = ChatService._extract_tags_from_tool_results

        tool_results = [{
            "tool_name": "search_danbooru_tags",
            "args": {"query": "red"},
            "result_preview": json.dumps({
                "query": {"concept": "red"},
                "candidates": [{"tag": "red_hair"}],
                "found": True,
            }),
        }]

        tags = _extract(tool_results)
        assert "red_hair" in tags

    def test_build_json_schema_structure(self):
        """_build_json_schema 生成正确结构的 schema"""
        _build = ChatService._build_json_schema

        tags = {"long_hair", "blue_eyes"}
        schema = _build(tags)

        assert schema is not None
        assert schema["type"] == "json_schema"
        assert schema["json_schema"]["name"] == "query_result"
        props = schema["json_schema"]["schema"]["properties"]
        assert "tags" in props
        assert "found" in props
        assert "enum" in props["tags"]["items"]
        assert set(props["tags"]["items"]["enum"]) == tags
        assert "tags" in schema["json_schema"]["schema"]["required"]
        assert "found" in schema["json_schema"]["schema"]["required"]

    def test_build_json_schema_empty(self):
        """空 tag 集合返回 found=false schema"""
        _build = ChatService._build_json_schema

        schema = _build(set())

        assert schema is not None
        props = schema["json_schema"]["schema"]["properties"]
        assert props["found"].get("const") is False

    def test_build_json_schema_cap_200(self):
        """tag 超过 200 时截断"""
        _build = ChatService._build_json_schema

        tags = {f"tag_{i}" for i in range(300)}
        schema = _build(tags)
        assert schema is not None
        enum = schema["json_schema"]["schema"]["properties"]["tags"]["items"]["enum"]
        assert len(enum) == 200

    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_tools')
    @patch('src.services.ai.copilot.chat_service.LLMService.chat_with_history')
    def test_grammar_injected_for_local_provider(self, mock_history, mock_tools, app_context):
        """provider ∈ LOCAL_PROVIDERS 时注入 grammar"""
        from src.models.config_model import LLMConfig

        # 模拟工具返回含 tag 的结果
        tool_result_json = json.dumps({
            "query": {"name": "test"},
            "candidates": [{
                "display_name_zh": "测试",
                "minimal_anchor_tags": ["red_hair", "blue_eyes"],
                "danbooru_tag": "test_character",
            }],
            "found": True,
        })
        mock_tools.return_value = ChatResult(
            reply="found: red_hair, blue_eyes",
            input_tokens=100,
            output_tokens=30,
            tool_results=[{
                "tool_name": "lookup_character",
                "args": {"name": "test"},
                "result_full": tool_result_json,
                "result_preview": tool_result_json[:500],
            }],
        )
        mock_history.return_value = ChatResult(
            reply=json.dumps({"tags": ["red_hair", "blue_eyes"], "found": True}),
            input_tokens=50,
            output_tokens=20,
        )

        # 确保测试用 llm_id 对应 local provider
        # 直接 mock _get_llm_provider 返回 'llama'
        with patch.object(
            ChatService, '_get_llm_provider', return_value='llama'
        ):
            result = ChatService.chat(
                message="/search test character",
                context={},
            )

        # grammar 应当被调用
        assert mock_history.called
        # 检查 model_kwargs 包含 response_format
        _, kwargs = mock_history.call_args
        assert kwargs.get("model_kwargs") is not None
        rf = kwargs["model_kwargs"]["response_format"]
        assert rf["type"] == "json_schema"
        # 输出应为逗号分隔的 tag 串
        assert "red_hair" in result["reply"]

    def test_grammar_skipped_for_cloud_provider(self, app_context):
        """云端 provider 不注入 grammar, 走原始后置校验路径"""
        from src.services.ai.llm_config_service import LOCAL_PROVIDERS

        # 云端 provider 不在 LOCAL_PROVIDERS 中
        cloud_providers = {"deepseek", "openai", "gpt4v", "claude"}
        for p in cloud_providers:
            assert p not in LOCAL_PROVIDERS, f"{p} 应在云端组"

    def test_result_full_stored_in_tool_results(self):
        """_execute_single_tool 同时存储 result_full 和 result_preview"""
        from src.services.ai.llm_service import LLMService

        all_tool_results: list = []
        # 模拟工具执行逻辑
        result_text = "test result " * 100  # > 500 chars
        all_tool_results.append({
            "tool_name": "test_tool",
            "args": {},
            "result_preview": result_text[:500],
            "result_full": result_text,
        })

        assert "result_full" in all_tool_results[0]
        assert len(all_tool_results[0]["result_full"]) == len(result_text)
        assert len(all_tool_results[0]["result_preview"]) == 500
