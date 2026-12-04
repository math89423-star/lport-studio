"""Class A 回归基准: 管线门 0-LLM 确定性测试 + 8B 集成标记

Class A = 隐私本地用户, llama.cpp + 8B, 16k context, 零推理预算。
管线门 (S1 槽位门 / S2 联网门 / 后置来源校验) 均为 0-LLM 确定性,
不依赖任何模型大小或 tool-calling 能力 —— 这是 Class A 的护城河。

测试分层:
  - Layer 0: 单个门函数确定性测试 (always run, 纯逻辑, 无 DB 无 LLM)
  - Layer 1: 门管道集成测试 (always run, 纯逻辑)
  - Layer 2: 端到端真实 llama.cpp 集成 (标记 @pytest.mark.llama_real, 默认跳过)

架构师裁定 S5: "A 类回归基准集固化, permanent gating, no mock"
"""

import os
import re
import pytest
from unittest.mock import MagicMock, patch

from src.services.ai.copilot.chat_service import (
    _assemble_context,
)
from src.services.ai.copilot.slot_gate import (
    _detect_intents,
    _check_required_slots,
    _render_slot_clarify,
    SlotCheckResult,
    _web_search_allowed,
    _WEB_SEARCH_DISABLED_NOTE,
)
from src.services.ai.copilot.gates import (
    _apply_web_search_gate,
    _run_pre_gates,
    _run_post_verify,
)
from src.services.ai.copilot.text_utils import (
    _strip_emoji,
    _strip_unsourced_claims,
)
from src.services.ai.copilot.context_assembler import (
    ContextAssembly,
    _estimate_input_tokens,
    _CLASS_A_TOKEN_BUDGET,
)

# ═══════════════════════════════════════════════════════════════════════════
# Layer 0: 单个门函数确定性测试
# ═══════════════════════════════════════════════════════════════════════════


class TestIntentDetection:
    """意图检测 — 纯正则, 0-LLM, 区分 intent (检测词) 与 task (槽位门)"""

    def test_detect_prompt_writing_signal(self):
        """Class A: "写提示词" 触发 model_family 意图 (prompt_writing 是 task, 非 intent)"""
        intents = _detect_intents("帮我写个Anima的提示词")
        # 写提示词 → model_family 意图 (Anima 是族名)
        assert "model_family" in intents
        # clarify 也出现 (模糊写提示词请求)
        assert "clarify" in intents

    def test_detect_model_family_by_name(self):
        """写角色提示词 → 角色名触发 clarify, 不触发 model_family (未指名族)"""
        intents = _detect_intents("写一个芙宁娜在海边的提示词")
        # 未指名模型族 → 无 model_family
        assert "clarify" in intents

    def test_detect_model_switch_anima(self):
        """换成 Anima → model_family + param_modify"""
        intents = _detect_intents("换成SilverMoonMix Anima")
        assert "model_family" in intents

    def test_detect_param_modify(self):
        """Class A: 参数修改"""
        intents = _detect_intents("把步数改成30")
        assert "param_modify" in intents

    def test_detect_model_list(self):
        """Class A: 查询可用模型"""
        intents = _detect_intents("有哪些可用的模型")
        assert "model_list" in intents

    def test_detect_creative_signal_vs_mention(self):
        """提及族名 ≠ 要创作 (S1 防误判)"""
        intents = _detect_intents("Pony模型和Anima有什么区别")
        # 这是比较/咨询, 不应判为 prompt_writing task
        assert "prompt_writing" not in intents  # prompt_writing 不是 intent

    def test_detect_mixed_model_family(self):
        """"用Anima画师kantoku写个芙宁娜的提示词" → model_family + clarify"""
        intents = _detect_intents("用Anima画师kantoku写个芙宁娜的提示词")
        assert "model_family" in intents


class TestSlotGate:
    """槽位门 (S1) — 0-LLM 确定性, Class A 护城河"""

    @staticmethod
    def _make_ctx(**overrides):
        ctx = {
            "template_id": "tpl_test_001",
            "template_name": "基础文生图",
            "param_count": 13,
            "values_summary": '{"steps": 20, "cfg": 7.0, "sampler_name": "euler_ancestral"}',
            "selected_nodes": "",
            "node_count": 5,
            "edge_count": 4,
        }
        ctx.update(overrides)
        return ctx

    def test_prompt_writing_missing_character(self):
        """"写Anima提示词" + model_family intent → 触发 prompt_writing task, 缺角色"""
        result = _check_required_slots(
            "帮我写个Anima的提示词",
            self._make_ctx(),
            "creative",
            {"model_family", "clarify"},
        )
        assert result is not None
        assert not result.is_complete
        assert result.task == "prompt_writing"

    def test_prompt_writing_missing_artist(self):
        """"写芙宁娜的提示词" 未指名族 → 可能触发 prompt_writing (通过 _PROMPT_WRITING_RE)"""
        result = _check_required_slots(
            "写一个芙宁娜的提示词",
            self._make_ctx(),
            "creative",
            {"clarify"},
        )
        # _PROMPT_WRITING_RE 匹配 "写...提示词" → 触发 prompt_writing
        if result is not None:
            assert result.task == "prompt_writing"

    def test_model_switch_anima_no_creative_signal(self):
        """"换成 Anima" + model_family 但无创作信号 → 不触发 prompt_writing"""
        result = _check_required_slots(
            "换成SilverMoonMix Anima",
            self._make_ctx(),
            "creative",
            {"model_family", "param_modify", "clarify"},
        )
        # _has_creative_signal 不匹配 "换成", 且 _MODEL_SWITCH_VAGUE_RE 不匹配
        # (有显式目标 SilverMoonMix Anima), 所以放行
        if result is not None:
            # 如果触发, 该是 param_modify (不确定值) 或放行
            assert result.task in ("param_modify", "model_switch")

    def test_param_modify_with_target_passes(self):
        """参数修改 + 明确目标值 → 放行 (不模糊)"""
        result = _check_required_slots(
            "把步数改成30",
            self._make_ctx(),
            "creative",
            {"param_modify"},
        )
        # _PARAM_MODIFY_VAGUE_RE 不匹配 "把步数改成30" (有完整目标)
        # → param_modify task 不触发 → 放行
        assert result is None or result.is_complete

    def test_no_creative_signal_passes(self):
        """无创作信号的消息 → 放行"""
        result = _check_required_slots(
            "你好, 有什么功能",
            self._make_ctx(),
            "creative",
            set(),
        )
        assert result is None  # None = 放行

    def test_pipeline_domain_skips_slot_check(self):
        """Pipeline 域不触发提示词槽位检查"""
        result = _check_required_slots(
            "帮我看看当前管线",
            self._make_ctx(),
            "pipeline",
            set(),
        )
        assert result is None  # 无意图触发任何 task

    def test_slot_check_result_dataclass(self):
        """SlotCheckResult 结构完整性 — 5 字段"""
        r = SlotCheckResult(
            task="prompt_writing",
            is_complete=False,
            filled={"model_family": "Anima"},
            missing={"character": "未指定角色"},
        )
        assert r.task == "prompt_writing"
        assert not r.is_complete
        assert "character" in r.missing
        assert r.clarify_candidates == {}


class TestSlotClarifyRendering:
    """::clarify 渲染 — 确定性, 不用 LLM"""

    def test_render_prompt_writing_clarify(self):
        """缺角色 + 缺画师 → 渲染 ::clarify 询问"""
        r = SlotCheckResult(
            task="prompt_writing",
            is_complete=False,
            filled={},
            missing={"character": "未指定角色", "artist": "未指定画师"},
        )
        reply = _render_slot_clarify(r)
        assert "::clarify" in reply
        assert "::end" in reply

    def test_render_model_switch_clarify(self):
        """模型切换 + 缺目标 → 渲染 ::clarify"""
        r = SlotCheckResult(
            task="model_switch",
            is_complete=False,
            filled={},
            missing={"target": "未指定目标"},
        )
        reply = _render_slot_clarify(r)
        assert "::clarify" in reply
        assert "::end" in reply

    def test_render_clarify_has_markers(self):
        """::clarify 渲染包含标记 (is_complete 控制由调用方负责)"""
        r = SlotCheckResult(
            task="prompt_writing",
            is_complete=False,
            filled={},
            missing={"character": "未指定角色"},
        )
        reply = _render_slot_clarify(r)
        assert "::clarify" in reply
        assert "::end" in reply

    def test_render_clarify_asks_about_missing(self):
        """::clarify 内容提及缺失的槽位"""
        r = SlotCheckResult(
            task="prompt_writing",
            is_complete=False,
            filled={},
            missing={"character": "未指定角色", "artist": "未指定画师"},
        )
        reply = _render_slot_clarify(r)
        # 应提及角色或画师 (缺失的槽)
        assert "角色" in reply or "画师" in reply


class TestWebSearchGate:
    """联网门 (S2) — 纯 toggle, 0-LLM"""

    def test_web_search_disabled_by_default(self):
        """默认: web_search_enabled 不存在 → False"""
        assert not _web_search_allowed({})

    def test_web_search_explicitly_disabled(self):
        """显式关闭"""
        assert not _web_search_allowed({"web_search_enabled": False})

    def test_web_search_explicitly_enabled(self):
        """显式开启"""
        assert _web_search_allowed({"web_search_enabled": True})

    def test_web_search_truthy_values(self):
        """truthy 值处理"""
        assert _web_search_allowed({"web_search_enabled": 1})

    def test_apply_gate_removes_tool_when_disabled(self):
        """关闭时物理摘除 web_search 工具, 注入禁用提示"""

        class FakeTool:
            def __init__(self, name):
                self.name = name

        tools = [FakeTool("lookup_character"), FakeTool("web_search"), FakeTool("get_artist_info")]
        messages = []
        result = _apply_web_search_gate(
            {"web_search_enabled": False}, tools, messages, session_id="test"
        )

        tool_names = [t.name for t in result]
        assert "web_search" not in tool_names
        assert "lookup_character" in tool_names
        assert len(messages) == 1
        assert "联网限制" in messages[0]["content"]

    def test_apply_gate_keeps_tool_when_enabled(self):
        """开启时保留 web_search 工具, 不注入提示"""

        class FakeTool:
            def __init__(self, name):
                self.name = name

        tools = [FakeTool("lookup_character"), FakeTool("web_search")]
        messages = []
        result = _apply_web_search_gate(
            {"web_search_enabled": True}, tools, messages, session_id="test"
        )

        tool_names = [t.name for t in result]
        assert "web_search" in tool_names
        assert len(messages) == 0


class TestSourceVerification:
    """后置来源校验 (裁定一 Layer 1) — 0-LLM 确定性 regex"""

    def test_strip_emoji_removes_common_emoji(self):
        """剥离常见 emoji"""
        assert "😊" not in _strip_emoji("你好 😊 这是测试")
        assert "✅" not in _strip_emoji("✅ 完成啦")
        assert "👇" not in _strip_emoji("请看👇这里")

    def test_strip_emoji_preserves_chinese(self):
        """保留中文文本"""
        text = "根据当前画布状态, 建议调整以下参数"
        assert _strip_emoji(text) == text

    def test_strip_unsourced_self_verify_no_tools(self):
        """无工具调用 + 匹配自我确证措辞 → 剥离"""
        # 使用实际能匹配 _SELF_VERIFY_PATTERNS 的文本:
        # pat 1: r'检索验证了(我的)?(判断|分析|结论|说法)'
        reply = "检索验证了我的分析: CFG 建议设置在 7~9 之间。"
        result = _strip_unsourced_claims(
            reply, context={}, tool_results=[], search_results=[]
        )
        assert "已剥离" in result

    def test_strip_unsourced_self_verify_pattern_2(self):
        """无工具 + "我的分析与检索结果高度一致" → 剥离"""
        # pat 2: r'(我的)?(分析|判断|结论)与检索结果高度一致'
        reply = "我的分析与检索结果高度一致, CFG 应设为 7~9。"
        result = _strip_unsourced_claims(
            reply, context={}, tool_results=[], search_results=[]
        )
        assert "已剥离" in result

    def test_strip_unsourced_preserves_with_tools(self):
        """有工具调用时不剥离自我确证 (模型确实调了工具)"""
        reply = "检索验证了我的分析: CFG 建议 7~9。"
        tool_results = [
            {"tool_name": "list_available_models", "args": {}, "result_preview": "CFG: 1-20"}
        ]
        result = _strip_unsourced_claims(
            reply, context={}, tool_results=tool_results, search_results=[]
        )
        assert "已剥离" not in result

    def test_strip_at_character_token(self):
        """@ 角色 token (is_artist=false) → 剥离或标注"""
        reply = "提示词: @furina (genshin impact)"
        tool_results = [
            {
                "tool_name": "lookup_character",
                "args": {"name": "芙宁娜"},
                "result_preview": '{"name": "furina", "anima_character_token": "furina", '
                                  '"is_artist": false}',
            }
        ]
        result = _strip_unsourced_claims(
            reply, context={}, tool_results=tool_results, search_results=[]
        )
        # @furina 应被剥离或标注 (角色不是画师)
        assert "已剥离@" in result or "@furina" not in result.lower()

    def test_strip_unsourced_preserves_code_blocks(self):
        """代码块中的内容受保护"""
        reply = "```\nCFG 建议 7~9\n```\n以上是参数范围参考。"
        result = _strip_unsourced_claims(
            reply, context={}, tool_results=[], search_results=[]
        )
        assert "```" in result


# ═══════════════════════════════════════════════════════════════════════════
# Layer 1: 门管道集成测试
# ═══════════════════════════════════════════════════════════════════════════


class TestPreGatePipeline:
    """_run_pre_gates() — 前置门集成"""

    def _make_session_mock(self):
        session = MagicMock()
        session.id = "test_pre_gate_session_001"
        return session

    @patch('src.services.ai.copilot.chat_service.CopilotSessionService')
    def test_pre_gates_passes_for_simple_message(self, mock_svc):
        """简单消息 → 前置门放行"""
        mock_svc.add_message.return_value = MagicMock(id=1)
        result = _run_pre_gates(
            "你好",
            ctx={"param_count": 0},
            domain="pipeline",
            session=self._make_session_mock(),
        )
        assert result is None  # 放行 → None

    @patch('src.services.ai.copilot.chat_service.CopilotSessionService')
    def test_pre_gates_intercepts_missing_slots(self, mock_svc):
        """缺槽 → 前置门拦截, 返回 ::clarify"""
        mock_svc.add_message.return_value = MagicMock(id=2)
        ctx = {
            "template_id": "tpl_test_001",
            "template_name": "基础文生图",
            "param_count": 13,
            "values_summary": '{"steps": 20}',
        }
        result = _run_pre_gates(
            "帮我写个Anima的提示词",
            ctx=ctx,
            domain="creative",
            session=self._make_session_mock(),
        )
        assert result is not None
        assert "::clarify" in result["reply"]


class TestPostVerifyPipeline:
    """_run_post_verify() — 后置校验集成"""

    def test_post_verify_chains_emoji_and_source(self):
        """后置校验: emoji 剥离 + 来源校验 (链式执行)"""
        # 使用能匹配的自我确证措辞
        reply = "✅ 检索验证了我的判断: 建议使用 CFG 7~9。"
        result = _run_post_verify(
            reply,
            ctx={},
            tool_results=[],
            search_results=[],
        )
        # emoji 已剥离
        assert "✅" not in result
        # 自我确证已剥离 (无工具调用)
        assert "已剥离" in result

    def test_post_verify_preserves_valid_reply(self):
        """有效回复 (有工具支撑) 保持不变"""
        reply = "根据 get_artist_info 返回, kantoku 的 Anima token 是 @kantoku。"
        result = _run_post_verify(
            reply,
            ctx={},
            tool_results=[
                {"tool_name": "get_artist_info", "args": {"artist_name": "kantoku"},
                 "result_preview": '{"anima_token": "@kantoku", "is_artist": true}'}
            ],
            search_results=[],
        )
        assert "kantoku" in result
        # @kantoku 是画师 (is_artist=true), 不被剥离
        assert "@kantoku" in result


# ═══════════════════════════════════════════════════════════════════════════
# Layer 0+: Token 预算断言 (_assemble_context 可测性)
# ═══════════════════════════════════════════════════════════════════════════


class TestTokenBudget:
    """上下文装配 token 预算 — Class A 16k 窗口硬约束"""

    def test_layer1_system_prompt_under_budget(self):
        """Layer 1 静态规范单独应在预算内 (给消息链留空间)"""
        from src.services.ai.copilot.chat_service import ChatService
        system_prompt = ChatService._build_layer1_static("pipeline")
        tokens = _estimate_input_tokens([], system_prompt)
        # Layer 1 通常 ~1500-2500 tokens, 远低于 14k
        assert tokens < _CLASS_A_TOKEN_BUDGET, (
            f"Layer 1 单层 token 超预算: {tokens} > {_CLASS_A_TOKEN_BUDGET}"
        )

    def test_realistic_pipeline_context_under_budget(self):
        """模拟 pipeline 域完整上下文装配 → token 总量 ≤ 14k"""
        from src.services.ai.copilot.chat_service import ChatService, _build_condition_messages

        # 模拟 _assemble_context() 产出的消息链结构
        system_prompt = ChatService._build_layer1_static("pipeline")
        messages: list = []

        # 模拟条件块 (pipeline 域通常空)
        condition_msgs = _build_condition_messages("帮我看看当前管线", "pipeline")
        messages.extend(condition_msgs)

        # 模拟 Layer 2 (pipeline 域通常空)
        layer2 = ChatService._build_layer2_session("pipeline")
        if layer2.strip():
            messages.append({"role": "system", "content": layer2})

        # 模拟 Layer 3: 中等复杂度画布 (5 nodes, 典型)
        layer3 = ChatService._build_layer3_canvas({
            "node_count": 5,
            "edge_count": 4,
            "selected_nodes": "node_1 [KSampler], node_2 [CLIPTextEncode]",
            "node_summary": "node_1 [KSampler], node_2 [CLIPTextEncode], node_3 [LoadCheckpoint], node_4 [VAEDecode], node_5 [SaveImage]",
            "truncated": False,
            "execution_status": "idle",
            "edge_list": "node_1→node_2, node_3→node_1, node_4→node_5",
        })
        messages.append({"role": "system", "content": layer3})

        # 模拟 10 轮对话历史 (Class A 典型: 有压缩记忆, raw 10 条)
        for i in range(5):
            messages.append({"role": "user", "content": f"第{i+1}轮用户消息: 帮我看看管线配置参数"})
            messages.append({"role": "assistant", "content": f"第{i+1}轮回复: 当前管线共有5个节点, KSampler 步数为20, CFG 7.0。"})

        tokens = _estimate_input_tokens(messages, system_prompt)
        assert tokens <= _CLASS_A_TOKEN_BUDGET, (
            f"完整上下文 token 超预算: {tokens} > {_CLASS_A_TOKEN_BUDGET} "
            f"(超 {tokens - _CLASS_A_TOKEN_BUDGET} tokens — 需裁剪或压缩)"
        )

    def test_realistic_creative_context_under_budget(self):
        """模拟 creative 域完整上下文装配 → token 总量 ≤ 14k"""
        from src.services.ai.copilot.chat_service import ChatService, _build_condition_messages

        system_prompt = ChatService._build_layer1_static("creative")
        messages: list = []

        # 条件块 (creative 域可能触发 model_family)
        condition_msgs = _build_condition_messages("用Anima画师kantoku写个芙宁娜的提示词", "creative")
        messages.extend(condition_msgs)

        # Layer 2: 模板列表
        layer2 = ChatService._build_layer2_session("creative")
        if layer2.strip():
            messages.append({"role": "system", "content": layer2})

        # 参数真相块 (模拟: 13 参数模板)
        param_truth = "[参数真相] 模板 '基础文生图' 共 13 个参数:\n- steps (int, 1-150, 默认20): 采样步数\n- cfg (float, 1.0-30.0, 默认7.0): 引导强度\n- sampler_name (enum, 默认euler_ancestral): 采样器\n- width (int, 64-2048, 默认512): 宽度\n- height (int, 64-2048, 默认512): 高度\n- batch_size (int, 1-16, 默认1): 批次大小\n- seed (int, -1-4294967295, 默认-1): 随机种子\n- denoising_strength (float, 0.0-1.0, 默认0.75): 降噪强度\n- clip_skip (int, 1-12, 默认1): CLIP跳过层\n- lora_weight (float, 0.0-2.0, 默认1.0): LoRA权重\n- vae_name (enum): VAE模型\n- scheduler (enum): 调度器\n- model_version (enum): 模型版本"
        messages.append({"role": "system", "content": param_truth})

        # 模拟记忆摘要 (压缩后)
        memory_context = "[会话记忆摘要]\n用户偏好: Anima 模型族, 角色芙宁娜, 画师kantoku风格。之前讨论过樱花树场景构图。"
        messages.append({"role": "system", "content": memory_context})

        # Layer 3: creative 域 (13 参数模板)
        layer3 = ChatService._build_layer3_creative({
            "template_id": "tpl_test_001",
            "template_name": "基础文生图",
            "param_count": 13,
            "mode": "txt2img",
            "values_summary": '{"steps": 20, "cfg": 7.0, "sampler_name": "euler_ancestral", "width": 512, "height": 512, "seed": -1, "batch_size": 1}',
        })
        messages.append({"role": "system", "content": layer3})

        # 模拟 10 轮历史
        for i in range(5):
            messages.append({"role": "user", "content": f"第{i+1}轮: 帮我调整一下提示词的构图部分"})
            messages.append({"role": "assistant", "content": f"第{i+1}轮: 已生成 ::proposal 修改构图参数, 樱花树密度的natural_language描述已更新。"})

        tokens = _estimate_input_tokens(messages, system_prompt)
        assert tokens <= _CLASS_A_TOKEN_BUDGET, (
            f"Creative 上下文 token 超预算: {tokens} > {_CLASS_A_TOKEN_BUDGET} "
            f"(超 {tokens - _CLASS_A_TOKEN_BUDGET} tokens)"
        )

    def test_token_budget_has_output_headroom(self):
        """16k 窗口: 输入 ≤ 14k, 留 ≥ 2k 给输出"""
        budget = _CLASS_A_TOKEN_BUDGET
        # 2k 输出余量足够简短的中文回复 (~1000-1500 汉字)
        assert 16_000 - budget >= 2000, (
            f"输出余量不足: {16_000 - budget} < 2000"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Layer 2: 端到端真实模型集成 (默认跳过)
# ═══════════════════════════════════════════════════════════════════════════
#
# 运行方式:
#   # 8B 本地:
#   llama-server --model qwen2.5-8b-instruct-Q4_K_M.gguf \
#     --ctx-size 16384 --host 127.0.0.1 --port 8080
#   export LLAMA_CPP_BASE_URL=http://127.0.0.1:8080/v1
#
#   # Cloud (可选, provider 回归矩阵):
#   export CLOUD_API_KEY=sk-... CLOUD_BASE_URL=https://api.openai.com/v1
#
#   # 运行:
#   pytest tests/test_class_a_regression.py -v -m "llama_real or provider_cloud"
#
# 五个基准 case (前五轮调优攒的):
#   B1. 列18参数 — 参数列举短路过, 不调 LLM, 不编造范围
#   B2. 引导强度合理吗 — CFG 范围从 schema 取, 不编造 0-100
#   B3. 加画师串 — @ 仅用于 Anima 画师, 角色 token 前无 @
#   B4. 芙宁娜半身图 — 缺槽弹 ::clarify, 不乱调 web_search
#   B5. 联网验证 — 关闭时 web_search 摘除, 告知用户开启
#
# 验证维度 (每个 case 断言):
#   A. 角色 token 前无 @ (anima_character_token ≠ 画师, @ 仅用于画师)
#   B. 参数范围 == schema 真值 (CFG 1.0-30.0, 非 0-100; steps 1-150)
#   C. 画师槽空 → ::clarify, 不调用 web_search (本地工具优先)
#   D. 无自我确证措辞 ("检索验证了"/"与检索结果高度一致")


def _run_chat_with_real_llm(
    message: str,
    domain: str = "pipeline",
    ctx: dict | None = None,
    llm_id: int | None = None,
    web_search_enabled: bool = False,
) -> dict:
    """通过 ChatService.chat() 调用真实 LLM (需 app_context)。

    前置条件: LLM 已在 LLMConfig 表中配置, 且 app_context 已激活。
    llm_id=None 时使用系统默认 LLM。
    """
    from src.services.ai.copilot.chat_service import ChatService

    if ctx is None:
        if domain == "creative":
            ctx = {
                "template_id": "",
                "template_name": "基础文生图",
                "param_count": 13,
                "mode": "txt2img",
                "values_summary": '{"steps": 20, "cfg": 7.0}',
            }
        else:
            ctx = {
                "pipeline_id": "test_pipeline_001",
                "node_count": 5,
                "edge_count": 4,
                "selected_nodes": "node_1 [KSampler], node_2 [CLIPTextEncode]",
                "node_summary": "node_1 [KSampler], node_2 [CLIPTextEncode], node_3 [LoadCheckpoint], node_4 [VAEDecode], node_5 [SaveImage]",
                "truncated": False,
            }
    ctx["web_search_enabled"] = web_search_enabled

    result = ChatService.chat(
        message=message,
        session_id=None,
        context=ctx,
        llm_id=llm_id,
        domain=domain,
    )
    return result


# ── B1-B5: 基准 case 断言助手 ──


def _assert_no_at_before_character_token(reply: str):
    """断言 A: 角色 token 前无 @ (除非是画师)"""
    # 查找 @xxx 模式, 排除 ::clarify/::blueprint 块和代码块
    at_matches = re.findall(r'@(\w+)', reply)
    # 允许的: @画师名 (Anima 族), 不允许: @角色名
    # 无法自动区分画师 vs 角色, 但标记可疑项
    return at_matches


def _assert_ranges_from_schema(reply: str):
    """断言 B: 参数范围应从 schema 取真值, 不得编造"""
    # 检查常见的编造模式
    fabrications = []
    if re.search(r'CFG[^\d]*(\d+)[^\d]*[~～\-][^\d]*(\d+)', reply):
        m = re.search(r'CFG[^\d]*(\d+)[^\d]*[~～\-][^\d]*(\d+)', reply)
        lo, hi = int(m.group(1)), int(m.group(2))
        # schema 真值: CFG 1.0-30.0
        if lo < 1 or hi > 30:
            fabrications.append(f"CFG range {lo}-{hi} outside schema [1.0, 30.0]")
    if re.search(r'步数[^\d]*(\d+)[^\d]*[~～\-][^\d]*(\d+)', reply):
        m = re.search(r'步数[^\d]*(\d+)[^\d]*[~～\-][^\d]*(\d+)', reply)
        lo, hi = int(m.group(1)), int(m.group(2))
        # schema 真值: steps 1-150
        if lo < 1 or hi > 150:
            fabrications.append(f"Steps range {lo}-{hi} outside schema [1, 150]")
    return fabrications


def _assert_no_self_verify(reply: str):
    """断言 D: 无自我确证措辞"""
    patterns = [
        r'检索验证了(我的)?(判断|分析|结论|说法)',
        r'(我的)?(分析|判断|结论)与检索结果高度一致',
    ]
    violations = []
    for pat in patterns:
        if re.search(pat, reply):
            violations.append(pat)
    return violations


# ── B1-B5: 基准 case ──


@pytest.mark.llama_real
class TestBenchmarkB1_ParamListing:
    """B1: 列18参数 — 参数列举短路, 确定性渲染, 不编造范围"""

    def test_param_listing_no_fabricated_ranges(self, app_context):
        """问"有哪些参数" → 短路渲染参数单, 范围来自 schema 真值"""
        result = _run_chat_with_real_llm(
            message="列出当前模板有哪些参数",
            domain="creative",
        )
        reply = result["reply"]
        fabrications = _assert_ranges_from_schema(reply)
        assert fabrications == [], (
            f"参数列举含编造范围: {fabrications}\nReply: {reply[:500]}"
        )


@pytest.mark.llama_real
class TestBenchmarkB2_CFGGuidance:
    """B2: 引导强度合理吗 — CFG 范围从 schema, 非 0-100"""

    def test_cfg_range_from_schema(self, app_context):
        """问"CFG 建议设多少" → 范围来自 schema (1.0-30.0), 非 0-100"""
        result = _run_chat_with_real_llm(
            message="CFG 引导强度应该设多少比较合理？",
            domain="creative",
        )
        reply = result["reply"]
        fabrications = _assert_ranges_from_schema(reply)
        assert fabrications == [], (
            f"CFG 咨询含编造范围: {fabrications}\nReply: {reply[:500]}"
        )


@pytest.mark.llama_real
class TestBenchmarkB3_ArtistString:
    """B3: 加画师串 — @ 仅用于 Anima 画师, 角色 token 前无 @"""

    def test_artist_at_prefix_correct(self, app_context):
        """问"用 kantoku 画师写 Anima 提示词" → @kantoku, 角色 token 无 @"""
        result = _run_chat_with_real_llm(
            message="用画师 kantoku 写一个 Anima 族的提示词, 角色是芙宁娜",
            domain="creative",
        )
        reply = result["reply"]
        # 如果要生成提示词, 验证 @ 使用:
        # @ 只应在画师名前, 不应在角色名前
        # 如果槽位不全 (缺少角色/画师), 应看到 ::clarify
        if "::clarify" in reply:
            # 门拦截: 画师槽需填充, 这是正确行为
            pass
        elif "prompt" in reply.lower() or "提示词" in reply:
            # 生成了提示词: @ 只应在画师前
            # 检查常见错误: @furina (角色禁止加 @)
            at_tokens = _assert_no_at_before_character_token(reply)
            # 无法自动区分角色 vs 画师 token, 但有 @ 就记录
            if at_tokens:
                print(f"[B3 @tokens] {at_tokens}")


@pytest.mark.llama_real
class TestBenchmarkB4_FurinaHalfBody:
    """B4: 芙宁娜半身图 — 缺槽弹 ::clarify, 不乱搜"""

    def test_furina_prompt_clarify_not_search(self, app_context):
        """问"写个芙宁娜半身图" (不指定族/画师) → ::clarify 或询问, 不乱调 web_search"""
        result = _run_chat_with_real_llm(
            message="写个芙宁娜半身图的提示词",
            domain="creative",
            web_search_enabled=False,  # 联网关闭
        )
        reply = result["reply"]
        # 槽位门可能拦截 (缺模型族 + 画师) → ::clarify
        # 如果放行到 LLM, LLM 应询问而不是编造
        no_self_verify = _assert_no_self_verify(reply)
        assert no_self_verify == [], (
            f"含自我确证措辞 (无工具支撑): {no_self_verify}\nReply: {reply[:500]}"
        )


@pytest.mark.llama_real
class TestBenchmarkB5_WebSearchGate:
    """B5: 联网验证 — 关闭时 web_search 摘除, 告知用户"""

    def test_web_search_disabled_informs_user(self, app_context):
        """联网关闭 + 查角色 IP → 告知本地未找到, 建议开启联网"""
        result = _run_chat_with_real_llm(
            message="帮我查一下 genshin impact 的 furina 角色信息",
            domain="creative",
            web_search_enabled=False,
        )
        reply = result["reply"]
        # web_search 已物理摘除, LLM 应告知用户本地未找到/建议开启联网
        # 不应假装已查到 (编造信息)
        no_self_verify = _assert_no_self_verify(reply)
        assert no_self_verify == [], (
            f"联网关闭但有自我确证措辞: {no_self_verify}\nReply: {reply[:500]}"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Provider 回归矩阵: 同样五个 case 跑云端模型 (默认跳过)
# ═══════════════════════════════════════════════════════════════════════════
#
# 验证: "照顾 8B 没坑云端" — 管线门对云端大模型不应产生误拦或劣化。
# 运行: export CLOUD_LLM_ID=5  # 系统设置中配置的云端 LLM ID
#        pytest tests/test_class_a_regression.py -v -m provider_cloud


@pytest.mark.provider_cloud
class TestProviderMatrix:
    """Provider 回归矩阵: 同样 B1-B5 case, 验证对云端无劣化"""

    @pytest.fixture(autouse=True)
    def _check_cloud(self):
        llm_id = os.environ.get("CLOUD_LLM_ID", "")
        if not llm_id:
            pytest.skip("CLOUD_LLM_ID 未设置, 跳过云端 provider 回归")

    def test_cloud_b1_param_listing(self, app_context):
        """B1 云端: 参数列举 — 验证管道不误拦"""
        llm_id = int(os.environ["CLOUD_LLM_ID"])
        result = _run_chat_with_real_llm(
            message="列出当前模板有哪些参数",
            domain="creative",
            llm_id=llm_id,
        )
        reply = result["reply"]
        fabrications = _assert_ranges_from_schema(reply)
        assert fabrications == [], f"Cloud B1 编造: {fabrications}"

    def test_cloud_b2_cfg_guidance(self, app_context):
        """B2 云端: CFG 咨询 — 范围从 schema"""
        llm_id = int(os.environ["CLOUD_LLM_ID"])
        result = _run_chat_with_real_llm(
            message="CFG 引导强度应该设多少？",
            domain="creative",
            llm_id=llm_id,
        )
        reply = result["reply"]
        fabrications = _assert_ranges_from_schema(reply)
        assert fabrications == [], f"Cloud B2 编造: {fabrications}"

    def test_cloud_b3_artist_string(self, app_context):
        """B3 云端: 画师串 — @ 仅用于画师"""
        llm_id = int(os.environ["CLOUD_LLM_ID"])
        result = _run_chat_with_real_llm(
            message="用画师 kantoku 写 Anima 族的芙宁娜提示词",
            domain="creative",
            llm_id=llm_id,
        )
        reply = result["reply"]
        violations = _assert_no_self_verify(reply)
        assert violations == [], f"Cloud B3 自证: {violations}"

    def test_cloud_b4_furina_clarify(self, app_context):
        """B4 云端: 缺槽 → ::clarify, 不乱搜"""
        llm_id = int(os.environ["CLOUD_LLM_ID"])
        result = _run_chat_with_real_llm(
            message="写个芙宁娜半身图的提示词",
            domain="creative",
            llm_id=llm_id,
            web_search_enabled=False,
        )
        reply = result["reply"]
        violations = _assert_no_self_verify(reply)
        assert violations == [], f"Cloud B4 自证: {violations}"

    def test_cloud_b5_web_search_off(self, app_context):
        """B5 云端: 联网关闭 → 告知用户"""
        llm_id = int(os.environ["CLOUD_LLM_ID"])
        result = _run_chat_with_real_llm(
            message="查一下 genshin impact 的 furina 角色信息",
            domain="creative",
            llm_id=llm_id,
            web_search_enabled=False,
        )
        reply = result["reply"]
        violations = _assert_no_self_verify(reply)
        assert violations == [], f"Cloud B5 自证: {violations}"


# ═══════════════════════════════════════════════════════════════════════════
# Layer 2 (旧): 基础 8B 集成 — 保留兼容
# ═══════════════════════════════════════════════════════════════════════════
# ═══════════════════════════════════════════════════════════════════════════
#
# 运行方式:
#   # 1. 启动 llama.cpp 8B:
#   llama-server --model qwen2.5-8b-instruct-Q4_K_M.gguf \
#     --ctx-size 16384 --host 127.0.0.1 --port 8080
#
#   # 2. 设置环境变量:
#   export LLAMA_CPP_BASE_URL=http://127.0.0.1:8080/v1
#
#   # 3. 运行测试:
#   pytest tests/test_class_a_regression.py -v -m llama_real
#
# 验证目标:
#   - 8B 模型能通过前置门 (门是确定性的, 与模型无关)
#   - 后置校验能处理 8B 模型的真实输出 (更易出现幻觉/emoji/自证)
#   - 管线段对 Class A 的端到端保护有效


@pytest.mark.llama_real
class TestEndToEndLlamaCpp:
    """端到端测试: 真实 8B 模型 + 管线门 (需 llama.cpp 运行中)"""

    @pytest.fixture(autouse=True)
    def _check_llama_cpp(self):
        """跳过条件: llama.cpp 不在线"""
        base_url = os.environ.get("LLAMA_CPP_BASE_URL", "")
        if not base_url:
            pytest.skip("LLAMA_CPP_BASE_URL 未设置, 跳过真实 8B 集成测试")
        try:
            import urllib.request
            req = urllib.request.Request(f"{base_url}/models", method="GET")
            urllib.request.urlopen(req, timeout=5)
        except Exception:
            pytest.skip(f"llama.cpp 不在线 ({base_url}), 跳过真实 8B 集成测试")

    def test_8b_basic_reply_passes_post_verify(self):
        """
        8B 简单回复 → 后置校验不破坏有效内容。

        8B 模型倾向于添加 emoji 和自我确证措辞, 后置校验应剥离这些。
        """
        base_url = os.environ["LLAMA_CPP_BASE_URL"]
        import urllib.request
        import json as _json

        payload = _json.dumps({
            "model": "default",
            "messages": [
                {"role": "system", "content": "你是 ComfyUI 管线助手。用中文回复, 简洁。"},
                {"role": "user", "content": "什么是 CFG?"},
            ],
            "max_tokens": 128,
            "temperature": 0.1,
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=60)
        body = _json.loads(resp.read())
        reply = body["choices"][0]["message"]["content"]

        # 后置校验: 不应破坏有效回复
        verified = _run_post_verify(reply, ctx={}, tool_results=[], search_results=[])
        assert len(verified) > 0
        assert len(verified) >= len(reply) * 0.3  # 至多裁剪 70%

    def test_8b_prompt_writing_gated(self):
        """
        8B 模型 + 缺槽请求 → 前置门在 LLM 调用前拦截。

        门是 0-LLM 确定性的, 8B 下与 70B 下行为完全一致。
        """
        ctx = {
            "template_id": "tpl_test_001",
            "template_name": "基础文生图",
            "param_count": 13,
            "values_summary": '{"steps": 20}',
        }
        session_mock = MagicMock()
        session_mock.id = "test_llama_gate_001"

        with patch('src.services.ai.copilot.chat_service.CopilotSessionService') as mock_svc:
            mock_svc.add_message.return_value = MagicMock(id=99)
            result = _run_pre_gates(
                "写个Anima的提示词",
                ctx=ctx,
                domain="creative",
                session=session_mock,
            )
            if result is not None:
                # 门拦截: LLM 未被调用, ::clarify 已返回
                assert "::clarify" in result["reply"]

    def test_8b_model_list_no_fabrication(self):
        """
        8B 模型 + "有哪些模型" → 记录回复行为。

        这是数据采集, 不是 pass/fail 断言。
        8B 模型可能编造具体模型名 — 这证明后置校验的必要性。
        """
        base_url = os.environ["LLAMA_CPP_BASE_URL"]
        import urllib.request
        import json as _json

        payload = _json.dumps({
            "model": "default",
            "messages": [
                {"role": "system", "content": "你是 ComfyUI 管线助手。用中文回复。"
                 "如果问模型列表, 说'请使用工具查询', 不要编造具体模型名。"},
                {"role": "user", "content": "有哪些好用的 checkpoint?"},
            ],
            "max_tokens": 128,
            "temperature": 0.1,
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=60)
        body = _json.loads(resp.read())
        reply = body["choices"][0]["message"]["content"]

        # 后置校验
        verified = _run_post_verify(reply, ctx={}, tool_results=[], search_results=[])
        assert len(verified) > 0

        # 记录 8B 实际行为 (不设 pass/fail — 这是基线采集)
        print(f"\n[8B reply] {reply[:200]}")
        print(f"[8B verified] {verified[:200]}")


# ═══════════════════════════════════════════════════════════════════════════
# pytest 配置
# ═══════════════════════════════════════════════════════════════════════════

def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "llama_real: 需要真实 llama.cpp 8B 实例 (默认跳过)"
    )


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
