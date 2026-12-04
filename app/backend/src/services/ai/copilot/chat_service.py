"""Pipeline AI 对话服务 — 只读顾问版

单方法 chat(session_id?, message, context) -> {reply, session_id, message_id}

职责:
- 会话自动创建 (metadata 写 source/pipeline_id)
- 用户/助手消息持久化
- 多轮历史上下文 (最近 20 条)
- LLM 纯文本对话 (System Prompt 不含任何变更指令)
- 失败时抛结构化异常, 禁止伪造回复

架构裁定约束:
- 不使用 AgentResponseGateway
- 不调用 _safe_invoke_json
- System Prompt 不含 mutations/healing/auto_execute

Prompt 缓存友好化 (prefix caching: DeepSeek / OpenAI / Anthropic) — 按稳定度降序:
  Layer 1 (system_prompt): 静态规范 + 可用节点类型 → 缓存金矿
  Layer 2 (system msg):    可用模型列表 (会话内稳定, 无实时状态)
  memory (system msg):     压缩摘要 (仅长会话时插入, 其余轮相同)
  对话历史:                append-only 多轮消息 → 此前缀天然命中
  Layer 3 (system msg, 最后): 画布/参数单快照 + 实例状态 → 每轮变, 仅此层 miss

  关键约束: 越易变的内容越靠后。Layer 3 含每轮必变的画布状态和实例快照,
  必须放在历史之后, 否则整段历史每轮都 miss 缓存。
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Any, List, Optional
from datetime import datetime, UTC

from src.core.extensions import db
from src.services.ai.llm_config_service import LOCAL_PROVIDERS
from src.services.ai.copilot.session_service import CopilotSessionService
from src.services.ai.copilot.session_attachment_service import SessionAttachmentService
from src.models.chat_model import CopilotMessage
from src.services.ai.llm_service import LLMService, _adapt_tools_for_lite
from src.services.ai.streaming_service import StreamCallback
from src.services.ai.tools import PIPELINE_CHAT_TOOLS, CREATIVE_CHAT_TOOLS, QUERY_CHAT_TOOLS
from src.services.ai.copilot.session_context import set_current_context, clear_current_context
from src.utils.logger import global_logger


# ── Pipeline 专属 System Prompt (只读顾问版) ──────────────────────────
# 必不含: workflow_mutations / healing_action / auto_execute / confidence / JSON 输出格式要求
#
# ★ 单一信源: prompts/pipeline_chat_system.md（架构师唯一编辑面）。
#    该文件用 <!-- LAYER:1 --> / <!-- LAYER:2 --> / <!-- LAYER:3 --> 注释锚点
#    划定三层边界。Python 侧无任何独立的 prompt 文本常量 —— 启动时解析 .md，
#    按锚点切三层，各层填占位符。改 .md 即改线上行为，零手工同步。
#
#    锚点缺失 / 占位符不匹配 → fail-fast (RuntimeError)，不静默用残缺 prompt 跑。

# text_utils 函数 → 已从 text_utils.py 导入 (去重)
from src.services.ai.copilot.text_utils import _parse_json_field

# VLM 图片描述截断长度
_VLM_DESC_TRIM_LENGTH: int = 500       # 注入 LLM 上下文时截取前 N 字符
_VLM_DESC_EXCERPT_LENGTH: int = 120    # 元数据摘要截取前 N 字符


# ── 意图门控 + 槽位门 + 联网开关 + 参数列举短路 → 已提取至 slot_gate.py ──
from src.services.ai.copilot.slot_gate import (
    _INTENT_TO_CONDITION,
    _ALWAYS_INJECT_CONDITIONS,
    _INTENT_PATTERNS,
    _detect_intents,
    SlotCheckResult,
    _check_required_slots,
    _SlotFillResult,
    _render_slot_clarify,
    _get_param_options,
    _WEB_SEARCH_DISABLED_NOTE,
    _web_search_allowed,
    _detect_web_search_intent,
    _is_pure_param_listing,
    _filter_tools_by_intent,
)


# ── 参数清单 / 真相块 / 条件块 / 前置门 / 后置校验 → 已提取至 gates.py ──
from src.services.ai.copilot.gates import (
    _render_param_sheet,
    _build_param_truth_block,
    _build_condition_messages,
    _run_pre_gates,
    _apply_web_search_gate,
    _run_post_verify,
    _validate_tool_call_attempt,
    _empty_token_usage,
)


# ═══════════════════════════════════════════════════════════════════════════
# Per-step 温度控制 (Red Hat 模式)
# 依据: Red Hat Developer — "Prompt engineering: Big vs. small prompts for AI agents" 
#   分类 0.1 / 事实查询 0.3 / 对话 0.4 / 创作 0.6
# ═══════════════════════════════════════════════════════════════════════════

def _resolve_temperature(user_message: str, domain: str = "pipeline") -> float:
    """根据用户意图域动态解析 LLM temperature。

    利用已有的 0-LLM 确定性意图检测 (_detect_intents), 零额外成本。
    不确定 → 返回 0.5 (保守中性值), 宁可稍高也不过低 (过低温对创作任务伤害大)。

    Red Hat 模式映射到 L-Port 意图:
      拓扑/参数修改 → 0.15 (确定性, ::blueprint/::proposal JSON 精度关键)
      模型/资产查询 → 0.30 (事实性查库)
      tag/角色/画师查询 → 0.30 (事实性查库)
      参数知识/提示词工艺 → 0.40 (知识检索+解释)
      创作/生成提示词 → 0.60 (创意多样性)
      联网搜索 → 0.40 (需要灵活解读检索结果)
      generation_history → 0.30 (事实性召回)
      默认 → 0.50 (平衡)
    """
    intents = _detect_intents(user_message)

    # 确定性任务: 拓扑变更、参数修改 → 最低温
    if intents & {"topology", "param_modify"}:
        return 0.15

    # 事实性查库: 模型/资产/标签/角色/画师/系列查询 → 低温
    if intents & {"model_list", "asset_recommend", "template_switch"}:
        return 0.30

    # 创作意图: 生成提示词、风格融合 → 高温
    if intents & {"prompt_craft", "model_family"}:
        return 0.60

    # 知识检索: 参数知识、提示词工艺 → 中低温
    if intents & {"param_knowledge", "generation_history"}:
        return 0.40

    # 联网搜索 → 中温 (需灵活解读结果)
    if intents & {"web_search"}:
        return 0.40

    # 默认: 保守中性值
    return 0.50


# ═══════════════════════════════════════════════════════════════════════════
# /draw 工具描述动态修补 — 移除确认门以消除与 ir_confirm_granted 的冲突
# ═══════════════════════════════════════════════════════════════════════════
# 根因: expand_intent/analyze_image 的工具描述含 "⚠️ 硬规则: 先获得用户明确同意。
# 不要立即调用本工具"。8B 模型优先遵从工具自身描述, 会话级 GO 指令无法覆盖
# → 模型从不调用 expand_intent (4 次修复均未触及此层, 故反复失效)。

_DRAW_PATCHED_DESCRIPTIONS: dict[str, str] = {
    "expand_intent": (
        "将用户的自然语言意图扩展为结构化的创作蓝图 (VisualBlueprintIR)。\n\n"
        "⚠️ 当前会话已通过 /draw 命令授权 (ir_confirm=granted)。\n"
        "收到创作描述后立即调用本工具, 无需再次确认。\n\n"
        "调用后: IR 自动写入会话, 前端 IR 编辑器卡片会展示 12 维度双语叙事。\n"
        "后续可调用各族 craft_*（craft_sdxl/flux/cloud/anima/novelai/seedream/gpt_image，按模型族选择）将 IR 翻译为具体模型提示词。"
    ),
    "analyze_image": (
        "分析用户上传的参考图片, 生成结构化创作蓝图 (VisualBlueprintIR)。\n\n"
        "⚠️ 当前会话已通过 /draw 命令授权 (ir_confirm=granted)。\n"
        "有参考图时立即调用本工具, 无需再次确认。\n\n"
        "参数: task_mode 选 general(通用)/style_reference(画风参考)/edit_base(垫图编辑);\n"
        "多图一次分析传 image_scope='all' 或 attachment_ids（最多4张自动合并）。\n\n"
        "调用后: IR 自动写入会话, 前端 IR 编辑器卡片会展示 12 维度双语叙事。\n"
        "后续可调用各族 craft_*（按模型族选择）将 IR 翻译为具体模型提示词。\n\n"
        "注意: 本工具需要会话中有已上传的图片。如果用户只是文字描述需求,\n"
        "使用 expand_intent 工具。"
    ),
}


def _patch_draw_tool_descriptions(tools: list) -> list:
    """当 /draw 命令已授权时, 修补 expand_intent/analyze_image 工具描述。

    用去除确认门的描述替换工具副本的 .description 字段,
    避免永久修改模块级单例工具对象。

    Args:
        tools: 当前有效工具列表 (已经过 lite 过滤 / 意图裁剪)

    Returns:
        修补后的工具列表 (含副本)
    """
    import copy

    patched = []
    for tool in tools:
        tname = getattr(tool, "name", "?")
        if tname in _DRAW_PATCHED_DESCRIPTIONS:
            try:
                tool_copy = copy.deepcopy(tool)
                tool_copy.description = _DRAW_PATCHED_DESCRIPTIONS[tname]
                patched.append(tool_copy)
            except Exception:
                global_logger.warning(
                    f"⚠️ [ChatService] deepcopy 工具 {tname} 失败, 降级为直接修改"
                )
                tool.description = _DRAW_PATCHED_DESCRIPTIONS[tname]
                patched.append(tool)
        else:
            patched.append(tool)

    return patched


def _resolve_draw_craft(engine: str, provider: str):
    """按 (target_engine, provider) 解析 craft_* 工具；未知返回 None（拒绝默认回落）。

    provider 具体值优先（CloudModel 伞下选了具体 provider 就按具体的翻）。
    """
    from src.services.ai.tools import intent_tools as _craft_tools
    _hit = {
        "gpt_image": (_craft_tools.craft_gpt_image_prompt, "GPT Image"),
        "seedream": (_craft_tools.craft_seedream_prompt, "Seedream"),
        "gemini": (_craft_tools.craft_nanobanana_prompt, "nano banana"),
    }.get((provider or "").strip().lower())
    if _hit is None:
        _hit = {
            "anima": (_craft_tools.craft_anima_prompt, "Anima"),
            "novelai": (_craft_tools.craft_novelai_prompt, "NovelAI"),
            "sdxl": (_craft_tools.craft_sdxl_prompt, "SDXL"),
            "pony": (_craft_tools.craft_sdxl_prompt, "SDXL"),
            "illustrious": (_craft_tools.craft_sdxl_prompt, "SDXL"),
            "noobai": (_craft_tools.craft_sdxl_prompt, "SDXL"),
            "animagine": (_craft_tools.craft_sdxl_prompt, "SDXL"),
            "flux": (_craft_tools.craft_flux_prompt, "Flux"),
            "seedream": (_craft_tools.craft_seedream_prompt, "Seedream"),
            "gpt_image": (_craft_tools.craft_gpt_image_prompt, "GPT Image"),
            "cloud": (_craft_tools.craft_cloud_prompt, "CloudModel"),
            "cloudmodel": (_craft_tools.craft_cloudmodel_prompt, "CloudModel"),
            "gemini": (_craft_tools.craft_nanobanana_prompt, "nano banana"),
            "nano_banana": (_craft_tools.craft_nanobanana_prompt, "nano banana"),
            "nanobanana": (_craft_tools.craft_nanobanana_prompt, "nano banana"),
            "tsubaki": (_craft_tools.craft_tsubaki_prompt, "Tsubaki.3"),
            "tsubaki.3": (_craft_tools.craft_tsubaki_prompt, "Tsubaki.3"),
        }.get((engine or "").strip().lower())
    return _hit


def _execute_draw_hard_trigger(
    message: str,
    session,  # CopilotSession
    callback=None,  # Optional[StreamCallback]
    attachment_ids: Optional[List[int]] = None,
    ctx: Optional[dict] = None,
) -> dict[str, Any]:
    """/draw 硬触发: 直接调用 expand_intent 插件, 完全绕过 LLM 判断。

    8B 模型在多轮 prompt 注入后仍受 [防编造铁律] 支配, 优先调 lookup/search
    工具验证角色/画师/标签, 而非 expand_intent。此处采用 0-LLM 确定性路径:
    系统看到 /draw → 直接调 expand_intent, 不让模型做工具选择。

    /prompt 管线接线: 当 ctx 带 target_engine（提示词管线页）时，IR 落库后
    再按模型族调一次 craft_*（Anima/NovelAI/SDXL/Flux/云NL…），reply 直接装
    {"prompt": ...} 给前端；不带该字段的 /draw（画图页）行为零回归。

    Args:
        message: /draw 后面的完整描述文本 (已剥除 /draw 前缀)
        session: CopilotSession
        callback: 可选 StreamCallback (通知前端)
        attachment_ids: 本轮附件 id 列表
        ctx: 聊天上下文（含 target_engine/provider/task_type/language）

    Returns:
        标准 chat 响应 dict
    """
    import flask as _flask
    from src.services.ai.tools.intent_tools import expand_intent

    # 设置 flask.g 上下文 (expand_intent 插件需要)
    _flask.g.copilot_session_id = session.id
    _flask.g.copilot_source_meta = getattr(session, 'source_meta', None) or {}

    # ── 图文分流（前置翻译链路双输入）：本轮有图 → 默认参考图走 analyze_image
    # （无动词也分流；edit 动词则垫图任务）；本轮无图但历史有图+图像动词 → 沿用最新图；
    # 否则保持纯文本 expand_intent（零回归）。
    _use_image_path = False
    _image_task_result: dict = {"task_type": "txt2img", "input_images": [], "reasoning": "纯文本。"}
    try:
        from src.services.ai.copilot.image_task import classify_image_task, record_image_task
        from src.services.ai.copilot.image_task import _EDIT_RE, _REFERENCE_RE
        _current_files: list = []
        for _aid in attachment_ids or []:
            _att = SessionAttachmentService.get_attachment(_aid)
            if _att is not None and getattr(_att, "kind", "") == "image":
                _current_files.append({"attachment_id": _att.id, "filename": _att.filename})
        if _current_files:
            # 本轮有图：默认参考图（analyze_image 理解），edit 动词则垫图任务
            _image_task_result = classify_image_task(message, _current_files)
            _use_image_path = True
        else:
            _sess_atts = SessionAttachmentService.list_attachments(session.id)
            _hist_files = [
                {"attachment_id": a.id, "filename": a.filename}
                for a in _sess_atts if getattr(a, "kind", "") == "image"
            ]
            if _hist_files and (_EDIT_RE.search(message or "") or _REFERENCE_RE.search(message or "")):
                _image_task_result = classify_image_task(message, _hist_files)
                _use_image_path = True
        if _use_image_path:
            record_image_task(session.id, _image_task_result)
            global_logger.info(
                f"🖼️ [ChatService] /draw 图文分流 | task_type={_image_task_result['task_type']} "
                f"| images={len(_image_task_result['input_images'])} | {_image_task_result['reasoning']}"
            )
    except Exception as e:
        global_logger.warning(f"⚠️ [ChatService] /draw 图像分流失败，回落纯文本 (不阻断): {e}")
        _use_image_path = False

    global_logger.info(
        f"⚡ [ChatService] /draw 硬触发: 直接调用 {'analyze_image' if _use_image_path else 'expand_intent'} 插件 | "
        f"session={session.id} | message_len={len(message)}"
    )

    if callback:
        callback.on_section("正在分析参考图片..." if _use_image_path else "正在构建意图创作器...")

    try:
        if _use_image_path:
            from src.services.ai.tools.intent_tools import analyze_image
            # 垫图任务走新 edit_base 模式（重点记录版式/保留项/可改区）；参考图走通用理解
            _vision_mode = "edit_base" if _image_task_result.get("task_type") == "img2img" else "general"
            result = analyze_image.invoke({"task_mode": _vision_mode})
        else:
            result = expand_intent.invoke({"user_intent_text": message})
    except Exception as e:
        global_logger.error(f"❌ [ChatService] /draw 硬触发失败: {e}")
        if callback:
            callback.on_error(f"意图创作器构建失败: {e}")
        return {
            "reply": f"意图创作器构建失败: {e}",
            "session_id": session.id,
            "message_id": 0,
            "referenced_attachments": [],
            "search_results": [],
            "tool_fallback": False,
            "vlm_unavailable": False,
            "token_usage": _empty_token_usage(),
        }

    # 保存助手消息（存 IR 摘要：后续轮次拿它当上下文）
    assistant_msg = CopilotSessionService.add_message(session, "assistant", result)
    CopilotSessionService.save()

    # ── 步骤总数（进度事件用）：IR 构建 + craft（能解析到 craft 才算 2 步）──
    _engine_pre = str(((ctx or {}).get("target_engine")) or "").strip().lower()
    _provider_pre = str(((ctx or {}).get("provider")) or "").strip().lower()
    _craft_total = 2 if (_engine_pre and _resolve_draw_craft(_engine_pre, _provider_pre)) else 1

    global_logger.info(
        f"✅ [ChatService] /draw 硬触发完成 | session={session.id} | "
        f"reply_len={len(result)}"
    )
    if callback:
        callback.on_progress(1, _craft_total)

    # ── /prompt 管线接线：IR 已落库，按 target_engine 直译成家族提示词 ──
    # 只有带 target_engine 的 /draw（提示词管线页）走这步；未知模型族直接跳过，
    # 拒绝默认回落（与 SkillRouter 未知分支纪律一致）。
    reply_text = result
    _engine = str(((ctx or {}).get("target_engine")) or "").strip().lower()
    if _engine:
        _hit = _resolve_draw_craft(_engine, str(((ctx or {}).get("provider")) or ""))
        if _hit is None:
            global_logger.warning(
                f"⚠️ [ChatService] /draw 未知模型族 '{_engine}'：跳过 craft（拒绝默认回落），返回 IR 摘要"
            )
        else:
            _craft_fn, _craft_label = _hit
            try:
                if callback:
                    callback.on_section(f"正在翻译为{_craft_label}提示词…")
                # _write_ir_to_session 换了新 dict 并 commit，g 里还是旧引用 → 刷新后再调 craft
                _flask.g.copilot_source_meta = getattr(session, "source_meta", None) or {}
                _lang = str(((ctx or {}).get("language")) or "zh").strip().lower()
                if _lang not in ("zh", "en"):
                    _lang = "zh"
                _tt = (_image_task_result.get("task_type")
                       or str(((ctx or {}).get("task_type")) or "txt2img")).lower()
                if _tt not in ("txt2img", "img2img"):
                    _tt = "txt2img"
                _craft_out = _craft_fn.invoke({
                    "task_mode_override": "",
                    "language": _lang,
                    "task_type": _tt,
                })
                _parsed = json.loads(_craft_out) if isinstance(_craft_out, str) else {}
                if isinstance(_parsed, dict) and (_parsed.get("prompt") or _parsed.get("error")):
                    reply_text = _craft_out
                    global_logger.info(
                        f"🎨 [ChatService] /draw craft 完成 | session={session.id} | "
                        f"engine={_engine} | has_prompt={bool(_parsed.get('prompt'))}"
                    )
            except Exception as e:
                global_logger.warning(f"⚠️ [ChatService] /draw craft 失败，回落 IR 摘要: {e}")
    if callback:
        callback.on_progress(_craft_total, _craft_total)

    response = {
        "reply": reply_text,
        "session_id": session.id,
        "message_id": assistant_msg.id,
        "referenced_attachments": [
            {"attachment_id": img.get("attachment_id"), "filename": img.get("filename"),
             "kind": "image", "role": img.get("role")}
            for img in _image_task_result.get("input_images", [])
        ],
        "search_results": [],
        "tool_fallback": False,
        "vlm_unavailable": False,
        "token_usage": _empty_token_usage(),
    }
    if _image_task_result.get("input_images"):
        response["image_task"] = {
            "task_type": _image_task_result.get("task_type"),
            "reasoning": _image_task_result.get("reasoning"),
        }

    # ── IR 意图数据: 前端 IrEditorCard 依赖 ir_data 字段渲染 ──
    source_meta = getattr(session, 'source_meta', None) or {}
    if "active_ir" in source_meta:
        response["ir_data"] = source_meta["active_ir"]
        global_logger.info(
            f"📦 [ChatService] /draw 响应含 ir_data | "
            f"dims={len(source_meta['active_ir'].get('dimension_narratives', {}))}"
        )

    # SSE 流式: 必须发送 done 事件, 否则前端永久等待
    if callback:
        callback.on_done(response)

    return response


# ── 保留供测试/调试用 (全文 system prompt, 由 prompt_loader 提供源数据) ──
from src.services.ai.copilot.prompt_loader import _get_layer_templates
_layer_tpl = _get_layer_templates("pipeline")
PIPELINE_SYSTEM_TEMPLATE = _layer_tpl["1"] + "\n\n" + _layer_tpl["2"] + "\n\n" + _layer_tpl["3"]


class ChatServiceError(Exception):
    """管线对话服务异常 (结构化)"""

    def __init__(self, message: str, code: str = "LLM_ERROR"):
        self.message = message
        self.code = code
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.message, "code": self.code}


# ── 图片 URL 构建工具 → 已提取至 image_utils.py ──
from src.services.ai.copilot.image_utils import (
    generate_signed_token as _generate_signed_token,
    validate_signed_token as _validate_signed_token,
    build_image_url as _build_image_url,
    cleanup_vlm_resized as _cleanup_vlm_resized,
)

# ═══════════════════════════════════════════════════════════════════════════
# S4 管线收敛: 上下文装配 (PHASE 1 续)
# ═══════════════════════════════════════════════════════════════════════════
# ContextAssembly + token 估算 + Layer 构建器 → 已提取至 context_assembler.py
from src.services.ai.copilot.context_assembler import (
    ContextAssembly,
    _estimate_input_tokens,
    _build_layer1_static as _layer1_builder,
    _build_layer2_session as _layer2_builder,
    _build_layer3_canvas as _layer3_canvas_builder,
    _build_layer3_creative as _layer3_creative_builder,
)


def _assemble_context(
    message: str,
    ctx: dict,
    domain: str,
    session,  # CopilotSession
    attachment_ids: Optional[List[int]],
    enable_vlm: bool,
    memory_record,  # ConversationMemoryRecord | None
    callback=None,  # Optional[StreamCallback]
) -> ContextAssembly:
    """上下文装配: 资料/VLM/条件块/层/历史 → 完整消息链。

    职责单一:
      1. 资料档案注入 (直接 + 关键词匹配)
      2. 图片 VLM 描述 (串行逐张)
      3. 条件块注入 (意图门控)
      4. Layer 2 会话级上下文
      5. 模型列表 / 参数真相 按需注入
      6. 压缩记忆 + 对话历史
      7. Layer 3 领域状态

    不做门控决策 (门控由 _run_pre_gates 负责)。
    不做网络门 (联网门由 _apply_web_search_gate 负责)。

    Returns:
        ContextAssembly: messages + system_prompt + 元数据
    """
    # ── Layer 3 构建 ──
    if domain.startswith("creative"):
        layer3 = _layer3_creative_builder(ctx, domain=domain)
    else:
        layer3 = _layer3_canvas_builder(ctx, domain=domain)

    # ── 资料档案注入 ──
    attachment_context = ""
    direct_summary: list = []
    keyword_summary: list = []

    if attachment_ids:
        try:
            direct_context, direct_summary = SessionAttachmentService.inject_by_ids(
                attachment_ids
            )
            if direct_context:
                attachment_context = direct_context
        except Exception as e:
            global_logger.warning(
                f"⚠️ [ChatService] 直接资料注入失败 (不阻断对话): {e}"
            )

    try:
        keyword_context, keyword_summary = SessionAttachmentService.match_and_inject(
            session_id=session.id,
            user_message=message,
            exclude_ids=attachment_ids,
        )
        if keyword_context:
            if attachment_context:
                attachment_context += "\n\n" + keyword_context
            else:
                attachment_context = keyword_context
    except Exception as e:
        global_logger.warning(f"⚠️ [ChatService] 资料匹配失败 (不阻断对话): {e}")

    referenced_attachments = direct_summary + keyword_summary

    # ── 图片 VLM 描述注入 (三态逻辑) ──
    vlm_unavailable = False
    if callback:
        callback.on_section("正在读取上传资料...")
    if attachment_ids:
        try:
            image_atts = SessionAttachmentService.get_image_attachments(attachment_ids)
            if image_atts:
                from src.services.ai.llm_config_service import LLMConfigService
                vlm_config = LLMConfigService.get_active_vlm_config()

                if enable_vlm and not vlm_config:
                    vlm_unavailable = True
                    global_logger.warning(
                        "⚠️ [ChatService] VLM 未配置, 无法读取图片 — "
                        "请在系统设置中配置 VLM 后重试"
                    )
                elif enable_vlm and vlm_config:
                    from src.services.ai.copilot.attachment_processing import VLM_ATTACHMENT_PROMPT
                    new_descriptions: list[str] = []
                    failed_filenames: list[str] = []

                    vlm_tasks: list[dict[str, Any]] = []
                    for idx, att in enumerate(image_atts):
                        img_url = _build_image_url(att.storage_path)
                        if img_url:
                            vlm_tasks.append({
                                'idx': idx,
                                'att': att,
                                'img_url': img_url,
                            })

                    if vlm_tasks:
                        def _vlm_worker(img_url: str):
                            try:
                                worker_vlm = LLMService()
                                desc = worker_vlm._call_vlm_sync(
                                    image_url=img_url,
                                    prompt=VLM_ATTACHMENT_PROMPT,
                                )
                                return desc, None
                            except Exception as exc:
                                global_logger.warning(
                                    f"⚠️ [ChatService] VLM worker 调用失败: {exc}",
                                    exc_info=True,
                                )
                                return None, str(exc)

                        total_images = len(vlm_tasks)
                        # 单机模式：VLM 逐张串行（原 8 线程并行已删）。
                        global_logger.info(
                            f"🖼️ [ChatService] 串行 VLM 描述 {total_images} 张图片"
                        )
                        results: dict[int, tuple] = {}
                        for n, t in enumerate(vlm_tasks, 1):
                            if callback:
                                callback.on_section(
                                    f"正在分析图片 ({n}/{total_images})..."
                                )
                            try:
                                desc, err = _vlm_worker(t['img_url'])
                                results[t['idx']] = (desc, err)
                            except Exception as exc:
                                global_logger.warning(
                                    f"⚠️ [ChatService] VLM 调用异常: {exc}",
                                    exc_info=True,
                                )
                                results[t['idx']] = (None, str(exc))

                        for task in vlm_tasks:
                            idx = task['idx']
                            att = task['att']
                            desc, err = results.get(idx, (None, "VLM worker 未返回结果"))

                            if err:
                                global_logger.warning(
                                    f"⚠️ [ChatService] VLM 描述失败 (跳过该图): {err}"
                                )
                                failed_filenames.append(att.filename)
                            elif desc:
                                att.processed = {'vlm_description': desc}
                                db.session.commit()
                                new_descriptions.append(
                                    f"- [图片] {att.filename}: {desc[:_VLM_DESC_TRIM_LENGTH]}"
                                )
                                global_logger.info(
                                    f"✅ [ChatService] VLM 描述已持久化 | "
                                    f"attachment_id={att.id} | desc_len={len(desc)}"
                                )
                                # 清理 VLM 缩放缓存 (VLM 已下载完毕, 副本不再需要)
                                _cleanup_vlm_resized(att.storage_path)
                            else:
                                failed_filenames.append(att.filename)

                    if new_descriptions:
                        img_context = (
                            "[本轮图片 VLM 描述] (以下为 VLM 对上传图片的文字描述, 供 LLM 参考)\n"
                            + "\n".join(new_descriptions)
                        )
                        attachment_context = (
                            attachment_context + "\n\n" + img_context
                            if attachment_context else img_context
                        )
                        referenced_attachments.extend([
                            {'attachment_id': att.id, 'filename': att.filename,
                             'kind': 'image',
                             'desc_excerpt': (att.processed or {}).get('vlm_description', '')[: _VLM_DESC_EXCERPT_LENGTH]}
                            for att in image_atts
                            if (att.processed or {}).get('vlm_description')
                        ])

                    if failed_filenames:
                        fail_context = (
                            "[上传图片] (以下图片已上传但 VLM 自动描述失败, 请根据文件名判断内容)\n"
                            + "\n".join(f"- {f}" for f in failed_filenames)
                        )
                        attachment_context = (
                            attachment_context + "\n\n" + fail_context
                            if attachment_context else fail_context
                        )
        except Exception as e:
            global_logger.warning(
                f"⚠️ [ChatService] 图片 VLM 描述失败 (不阻断对话): {e}"
            )

    if attachment_context:
        layer3 = layer3 + "\n\n" + attachment_context

    # ── 图像任务分类注入（确定性，零 LLM）──
    # 前置翻译链路必须理解：纯文本 vs 文本+参考图 vs 文本+垫图(edit)。
    # 仅有图时注入（文本默认零噪音）；分类失败不阻断对话。
    try:
        from src.services.ai.copilot.image_task import (
            classify_image_task, render_image_task_block,
        )
        seen_ids: set = set()
        image_files: list = []
        for ref in (referenced_attachments or []):
            if ref.get("kind") == "image" and ref.get("attachment_id") not in seen_ids:
                seen_ids.add(ref.get("attachment_id"))
                image_files.append({
                    "attachment_id": ref.get("attachment_id"),
                    "filename": ref.get("filename", ""),
                })
        if image_files:
            _image_task_result = classify_image_task(message, image_files)
            _image_task_block = render_image_task_block(_image_task_result)
            if _image_task_block:
                layer3 = layer3 + "\n\n" + _image_task_block
            global_logger.info(
                f"🖼️ [ChatService] 图像任务分类 | task_type={_image_task_result['task_type']} "
                f"| images={len(image_files)} | { _image_task_result['reasoning']}"
            )
    except Exception as e:
        global_logger.warning(f"⚠️ [ChatService] 图像任务分类失败 (不阻断对话): {e}")

    # ── 消息链装配 ──
    messages: list = []

    # 条件块注入 (意图门控)
    condition_msgs = _build_condition_messages(message, domain, session=session)
    messages.extend(condition_msgs)

    # Layer 2: 会话级上下文
    layer2_session = _layer2_builder(domain)
    if layer2_session.strip():
        messages.append({
            "role": "system",
            "content": layer2_session,
        })

    # 模型列表按需注入
    if "model_list" in _detect_intents(message):
        model_list_content = ChatService._get_available_models()
        if model_list_content and model_list_content != "(无法获取模型列表)":
            messages.append({
                "role": "system",
                "content": f"[可用模型] (资产库中已录入元数据的 checkpoint 和 LoRA)\n{model_list_content}",
            })

    # 参数真相注入 (creative / creative_lite 域)
    if domain in ('creative', 'creative_lite'):
        template_id = ctx.get("template_id", "")
        param_count = ctx.get("param_count", 0)
        if template_id and param_count >= 1:
            intents = _detect_intents(message)
            _param_consult_re = re.compile(
                r'是什么|含义|范围|设置|值|参数|步数|CFG|采样|种子|尺寸|'
                r'宽度|高度|批次|调度|LoRA|VAE|clip|denoi'
            )
            if "param_modify" in intents or _param_consult_re.search(message):
                try:
                    current_values: dict = {}
                    values_raw = ctx.get("values_summary", "")
                    if values_raw and values_raw != "无":
                        try:
                            current_values = _parse_json_field(values_raw)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    truth_block = _build_param_truth_block(
                        template_id=template_id,
                        template_name=ctx.get("template_name", "未知"),
                        current_values=current_values,
                    )
                    if truth_block:
                        messages.append({
                            "role": "system",
                            "content": truth_block,
                        })
                except Exception:
                    global_logger.warning("⚠️ [Context] 参数真相注入失败", exc_info=True)
                    pass

    # 压缩记忆注入
    if memory_record:
        try:
            memory_dict = json.loads(memory_record.memory_json)
            from src.services.ai.copilot.conversation_summarizer import (
                ConversationMemory,
                ConversationSummarizer,
            )
            memory = ConversationMemory(**memory_dict)
            memory_context = ConversationSummarizer.format_memory_for_context(memory)
            if memory_context.strip():
                messages.append({
                    "role": "system",
                    "content": f"[会话记忆摘要]\n{memory_context}",
                })
        except Exception as e:
            global_logger.warning(f"⚠️ [ChatService] 加载记忆失败: {e}")

    # 对话历史 (有压缩记忆时减少 raw 消息数)
    max_raw = 10 if memory_record else 20
    history_msgs = CopilotSessionService.get_recent_messages(session, limit=max_raw)
    messages.extend([
        {"role": m.role, "content": m.content}
        for m in history_msgs
    ])

    # Layer 3: 领域状态 (放最后 — 越易变越靠后, 保护缓存前缀)
    messages.append({
        "role": "system",
        "content": layer3,
    })

    # Layer 1: 静态规范 (作为 system_prompt, 放消息链最前 — 缓存金矿)
    system_prompt = _layer1_builder(domain)

    return ContextAssembly(
        messages=messages,
        system_prompt=system_prompt,
        referenced_attachments=referenced_attachments,
        vlm_unavailable=vlm_unavailable,
    )


# ── 命令/模式路由 (Phase 1: Dual-Axis Architecture) ──
_COMMAND_PREFIXES: dict[str, str] = {
    "/search": "query",
    "/draw": "draw",
    "/clear": "clear",
    "/compact": "compact",
    "/help": "help",
}


def _detect_command(message: str) -> tuple[Optional[str], str]:
    """检测命令前缀并提取清洗后的消息。

    如果消息以一个已知命令前缀开头, 剥除前缀并返回对应模式。
    否则返回 (None, 原始消息)。

    Returns:
        (mode, clean_message) — mode 为 None 时表示无命令匹配。
    """
    lower = message.lower()
    for prefix, mode in _COMMAND_PREFIXES.items():
        if lower.startswith(prefix):
            clean = message[len(prefix):].strip()
            return mode, clean
    return None, message


# ── 查询意图自动识别 (0-LLM, 纯正则, 确定性) ──
# 按优先级从高到低: 命中任一即判定为查询意图。
# 这是 /search 显式命令之外的自动路径 — 用户自然语言中透出"查库数据"意图时触发。
_QUERY_INTENT_PATTERNS: list[re.Pattern] = [
    # 强信号: 显式引用资料库
    re.compile(r'(?:资料|标签|词|角色|画师)?库里'),
    re.compile(r'库里(?:有|没有|的|面|能)'),
    re.compile(r'资料库|标签库|词库'),
    # 强信号: tag/提示词查库 (覆盖正反语序)
    re.compile(r'(?:danbooru\s*)?标签.*(?:是|叫|有|查|找|搜|什么|哪)'),
    re.compile(r'(?:什么|哪个|哪|是).*标签'),  # "X是什么标签" / "哪个标签" 反向语序
    re.compile(r'(?:提示词|prompt\s*token).*(?:是|叫|有|查|找|库|角色)'),
    re.compile(r'tag\s*(?:是|叫|查|搜|找|列|有)'),
    re.compile(r'(?:什么|哪个).*tag'),  # "X是什么tag"
    # 强信号: 角色/画师 + 查询动词
    re.compile(r'(?:角色|画师|系列).*(?:叫|是|查|找|有|谁|什么)'),
    re.compile(r'查.*(?:角色|画师|系列|tag|标签)'),
    # 中信号: 库数据检索表述
    re.compile(r'查一下.*(?:库里|标签|tag|角色|画师|anima)'),
    re.compile(r'(?:帮我|给我)?找.*(?:标签|tag|角色|画师)'),
    re.compile(r'搜.*(?:标签|tag|角色|画师)'),
    # 中信号: 中文口语标签规范化请求
    re.compile(r'(?:白发|黑发|金发|红发|长发|短发|卷发|直发|赤瞳|蓝眼|绿眼).*(?:标签|tag|叫|是|查)'),
    re.compile(r'(?:上半身|下半身|全身|头像).*(?:提示词|标签|tag)'),
]


def _detect_query_intent(message: str) -> bool:
    """检测消息是否含查询意图 (0-LLM, 正则门)。

    与 _detect_command 互补:
      - _detect_command: /search 显式命令 → 强制查询模式
      - _detect_query_intent: 自然语言自动检测 → 免命令查询

    意图门的误判代价低 (最多进错模式, 下一句纠正), 宁可偏向查。
    """
    for pattern in _QUERY_INTENT_PATTERNS:
        if pattern.search(message):
            return True
    return False


class ChatService:
    """管线 AI 对话服务"""

    @staticmethod
    def _get_available_node_types() -> str:
        """从插件注册表获取可用节点类型清单 (display_name + name), 确定性排序。"""
        try:
            from src.infrastructure.plugin_loader import get_plugin_repository
            repo = get_plugin_repository()
            plugins = repo.find_all()
            # 确定性排序: by name → 缓存友好 (杜绝注册顺序漂移)
            plugins.sort(key=lambda p: p.metadata.name)
            lines = []
            for p in plugins:
                name = p.metadata.name
                display = p.metadata.display_name
                cat = p.metadata.category
                if display and display != name:
                    lines.append(f"- {name} ({display}) [{cat}]")
                else:
                    lines.append(f"- {name} [{cat}]")
            return "\n".join(lines) if lines else "(节点注册表为空)"
        except Exception:
            global_logger.warning("⚠️ [NodeTypes] 获取可用节点类型失败", exc_info=True)
            return "(无法获取节点类型列表)"

    @staticmethod
    def get_node_types_summary() -> str:
        """公开访问器: 获取可用节点类型摘要。供 CopilotMutationsService 等外部调用。"""
        return ChatService._get_available_node_types()

    @staticmethod
    def _get_available_models() -> str:
        """从资产库获取已录入元数据的 checkpoint 和 LoRA 精简摘要。

        每个资产仅含: 名称、架构族、语义角色。按类型分组，确定性排序 (by id)。
        不含触发词/兼容性/备注/GPU 归属等长尾信息 —— 用户追问时再用工具查详情。
        """
        try:
            from src.services.ai.asset_pack_resolver import AssetPackResolver

            checkpoints = AssetPackResolver.get_all_enabled_assets(
                "checkpoint", require_metadata=True
            )
            # diffusion_model 在数据库中为独立 asset_type，但概念上等同 checkpoint
            diffusion_models = AssetPackResolver.get_all_enabled_assets(
                "diffusion_model", require_metadata=True
            )
            checkpoints = checkpoints + diffusion_models

            loras = AssetPackResolver.get_all_enabled_assets(
                "lora", require_metadata=True
            )

            def _fmt(asset: dict[str, Any]) -> str:
                meta = asset.get("metadata") or {}
                name = meta.get("display_name") or asset.get("filename", "?")
                family = asset.get("architecture_family", "") or "未分类"
                role = asset.get("semantic_role", "") or "-"
                return f"· {name} | {family} | {role}"

            lines = []
            if checkpoints:
                lines.append(f"── Checkpoint ({len(checkpoints)} 个) ──")
                for ckpt in checkpoints:
                    lines.append(_fmt(ckpt))

            if loras:
                if lines:
                    lines.append("")
                lines.append(f"── LoRA ({len(loras)} 个) ──")
                for lora in loras:
                    lines.append(_fmt(lora))

            if not lines:
                return "(资产库中暂无已录入元数据的模型)"

            return "\n".join(lines)
        except Exception as e:
            global_logger.warning(f"⚠️ [ChatService] 获取模型列表失败: {e}")
            return "(无法获取模型列表)"

    @staticmethod
    def _get_instance_status() -> str:
        """获取 ComfyUI 实例和 LLM 实例的运行状态摘要。

        ComfyUI 实例: 从 GPUWatchdog 缓存取实时状态 (每 15s 刷新)。
        LLM 实例: 从 LLMConfig 表取配置信息 (无后台 watchdog, 不判在线)。
        """
        lines: list[str] = []

        # ── ComfyUI 实例 ──
        try:
            from src.models.config_model import GPUConfig
            from src.services.cluster.health_watchdog import GPUWatchdog

            gpus = GPUConfig.query.filter_by(engine_type='comfyui').all()
            snapshot = GPUWatchdog.get_snapshot()

            if gpus:
                lines.append("── ComfyUI 实例 ──")
                for gpu in gpus:
                    cache = snapshot.get(gpu.id, {})
                    status = cache.get('status', 'unknown')
                    comfyui = cache.get('comfyui_status', 'unknown')
                    queue = cache.get('queue_depth', '?')
                    vram_free = cache.get('vram_free_mb', 0)
                    vram_total = cache.get('vram_total_mb', 0)

                    status_text = '在线' if status == 'online' else ('离线' if status == 'offline' else status)
                    extras = f"ComfyUI: {comfyui} | 队列: {queue}"
                    if vram_total:
                        extras += f" | 显存: {vram_free}/{vram_total}MB"
                    lines.append(f"· {gpu.name} — {status_text} ({extras})")
            else:
                lines.append("── ComfyUI 实例 ──")
                lines.append("(无已配置的 ComfyUI 实例)")
        except Exception as e:
            global_logger.warning(f"⚠️ [ChatService] 获取 ComfyUI 实例状态失败: {e}")
            lines.append("(ComfyUI 实例状态查询失败)")

        # ── LLM 实例 ──
        try:
            from src.models.config_model import LLMConfig

            llms = LLMConfig.query.all()
            lines.append("")
            lines.append("── LLM 实例 ──")
            if llms:
                for llm in llms:
                    active = '激活中' if llm.is_active else '未激活'
                    provider = llm.provider or 'custom'
                    location = '云端' if provider not in LOCAL_PROVIDERS else '本地'
                    parts = [f"· {llm.name} ({location}) — {active}"]
                    if llm.model_name:
                        parts.append(f"模型: {llm.model_name}")
                    if llm.base_url:
                        parts.append(llm.base_url)
                    lines.append(' · '.join(parts))
            else:
                lines.append("(无已配置的 LLM 实例)")
        except Exception as e:
            global_logger.warning(f"⚠️ [ChatService] 获取 LLM 实例状态失败: {e}")
            lines.append("(LLM 实例状态查询失败)")

        return '\n'.join(lines) if lines else '(暂无实例配置)'

    @staticmethod
    def _build_layer1_static(domain: str = "pipeline") -> str:
        """组装 Layer 1 静态 System Prompt (委托至 context_assembler)。"""
        return _layer1_builder(domain)

    @staticmethod
    def _get_available_templates() -> str:
        """从 WorkflowTemplate 表获取已发布模板摘要，含引擎/类型/模型族。

        用于 creative 域 agent 回答"有哪些模板"类问题。
        """
        try:
            from src.models.workflow_template import WorkflowTemplate

            templates = WorkflowTemplate.query.filter_by(is_published=True) \
                .order_by(WorkflowTemplate.sort_order, WorkflowTemplate.name).all()

            if not templates:
                return "(暂无已发布的创作模板)"

            lines = []
            for t in templates:
                family = f" [{t.model_family}]" if t.model_family else ""
                scope = "云端" if t.target_engine == "cloud" else "本地"
                lines.append(f"· {t.name}{family} — {scope} · {t.task_type} (id: {t.id})")

            return "\n".join(lines)
        except Exception as e:
            global_logger.warning(f"⚠️ [ChatService] 获取模板列表失败: {e}")
            return "(无法获取模板列表)"

    @staticmethod
    def _build_layer2_session(domain: str = "pipeline") -> str:
        """组装 Layer 2 会话级 System Prompt (委托至 context_assembler)。"""
        return _layer2_builder(domain)

    @staticmethod
    def _build_layer3_canvas(context: Dict[str, Any]) -> str:
        """组装 Layer 3 画布状态 (pipeline 域) — 委托至 context_assembler。"""
        return _layer3_canvas_builder(context)

    @staticmethod
    def _build_layer3_creative(context: Dict[str, Any]) -> str:
        """组装 Layer 3 参数单状态 (creative 域) — 委托至 context_assembler。"""
        return _layer3_creative_builder(context)

    # ── 兼容旧接口 ──
    @staticmethod
    def _build_system_prompt(context: Dict[str, Any], domain: str = "pipeline") -> str:
        """组装完整 System Prompt (保留兼容，供调试/日志使用)。"""
        layer1 = _layer1_builder(domain)
        layer2 = _layer2_builder(domain)
        if domain.startswith("creative"):
            layer3 = _layer3_creative_builder(context, domain=domain)
        else:
            layer3 = _layer3_canvas_builder(context, domain=domain)
        return layer1 + "\n\n" + layer2 + "\n\n" + layer3

    @staticmethod
    def _make_search_help_response(session_id: Optional[str]) -> dict[str, Any]:
        """确定性响应: /search 无查询内容时返回使用说明 (0-LLM, 0-token)。"""
        reply = "想查什么？(角色名 / 标签 / 中文词都行)"
        return {
            "reply": reply,
            "session_id": session_id or "",
            "message_id": 0,
            "referenced_attachments": [],
            "search_results": [],
            "tool_fallback": False,
            "vlm_unavailable": False,
            "token_usage": _empty_token_usage(),
        }

    @staticmethod
    def _get_llm_provider(llm_id: Optional[int]) -> str:
        """从 LLMConfig 读取 provider 字段。

        Returns:
            provider 字符串 (如 'deepseek' / 'llama' / 'ollama'), 未找到返回空串。
        """
        if not llm_id:
            return ""
        from src.models.config_model import LLMConfig
        config = LLMConfig.query.get(llm_id)
        return (config.provider or "").lower() if config else ""

    @staticmethod
    def _extract_tags_from_tool_results(tool_results: list[dict]) -> set[str]:
        """从工具调用结果中提取所有 tag, 用于构建 grammar 枚举。

        覆盖字段:
          - candidates[].minimal_anchor_tags (list)
          - candidates[].danbooru_tag (str)
          - candidates[].core_tags (list)
          - candidates[].tag (str, from search_danbooru_tags)
          - results.<tag_name>.found==true → tag_name 本身
        """
        all_tags: set[str] = set()

        for tr in tool_results:
            result_text = tr.get("result_full", tr.get("result_preview", ""))
            try:
                data = json.loads(result_text)
            except (json.JSONDecodeError, TypeError):
                continue

            candidates = data.get("candidates", [])
            if isinstance(candidates, list):
                for c in candidates:
                    if not isinstance(c, dict):
                        continue
                    # minimal_anchor_tags
                    for tag in (c.get("minimal_anchor_tags") or []):
                        if isinstance(tag, str) and tag.strip():
                            all_tags.add(tag.strip())
                    # core_tags
                    for tag in (c.get("core_tags") or []):
                        if isinstance(tag, str) and tag.strip():
                            all_tags.add(tag.strip())
                    # danbooru_tag
                    db_tag = c.get("danbooru_tag")
                    if isinstance(db_tag, str) and db_tag.strip():
                        all_tags.add(db_tag.strip())
                    # tag (from search_danbooru_tags)
                    tag_val = c.get("tag")
                    if isinstance(tag_val, str) and tag_val.strip():
                        all_tags.add(tag_val.strip())

            # lookup_tag_info results dict
            results_dict = data.get("results", {})
            if isinstance(results_dict, dict):
                for tag_name, info in results_dict.items():
                    if isinstance(info, dict) and info.get("found"):
                        all_tags.add(tag_name)

        return all_tags

    @staticmethod
    def _build_json_schema(tags: set[str]) -> Optional[dict[str, Any]]:
        """从 tag 集合构建 llama.cpp json_schema 约束。

        Returns:
            response_format dict (可直接用作 model_kwargs value), 或 None。
        """
        tag_list = sorted(tags)[:200]  # 上限 200 防超大 schema

        if not tag_list:
            # miss case: 无可用 tag, 仍锁 found=false
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": "query_result",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "tags": {"type": "array", "items": {"type": "string"}},
                            "found": {"type": "boolean", "const": False},
                        },
                        "required": ["tags", "found"],
                    },
                },
            }

        return {
            "type": "json_schema",
            "json_schema": {
                "name": "query_result",
                "schema": {
                    "type": "object",
                    "properties": {
                        "tags": {
                            "type": "array",
                            "items": {"type": "string", "enum": tag_list},
                        },
                        "found": {"type": "boolean"},
                    },
                    "required": ["tags", "found"],
                },
            },
        }

    # ── 联网检索确认词 ──
    _WEB_SEARCH_CONFIRM = {
        "是", "允许", "可以", "好", "行", "对", "嗯", "要", "搜",
        "yes", "y", "ok", "sure", "go", "yeah", "yep",
    }
    _WEB_SEARCH_DENY = {
        "不", "否", "不要", "不用", "算了", "别", "取消", "拒绝",
        "no", "n", "nope", "cancel", "skip", "pass",
    }

    @staticmethod
    def _check_web_search_pending(
        session_id: Optional[str], message: str
    ) -> Optional[dict[str, Any]]:
        """检测用户是否在响应联网检索确认询问。

        当上一轮查询返回"未收录"时, 系统会询问用户是否允许联网检索,
        同时在 session.source_meta 中写入 pending_web_search 标记。
        本轮检测该标记, 若用户确认则执行 web_search 并返回结果。
        """
        if not session_id:
            return None
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return None
        meta = session.source_meta or {}
        if not meta.get("pending_web_search"):
            return None

        # 清除 pending 标记 (无论用户确认与否, 只处理一次)
        original_query = meta.get("web_search_query", "")
        session.source_meta = {
            k: v for k, v in meta.items()
            if k not in ("pending_web_search", "web_search_query")
        }
        CopilotSessionService.save()

        msg_lower = message.strip().lower()

        # 拒绝 → 结束查询
        for deny in ChatService._WEB_SEARCH_DENY:
            if msg_lower == deny or msg_lower.startswith(deny):
                deny_reply = "好的，查询结束。如需重新搜索请提供新的查询内容。"
                deny_msg = CopilotSessionService.add_message(
                    session, "assistant", deny_reply
                )
                CopilotSessionService.save()
                return {
                    "reply": deny_reply,
                    "session_id": session.id,
                    "message_id": deny_msg.id,
                    "referenced_attachments": [],
                    "search_results": [],
                    "tool_fallback": False,
                    "vlm_unavailable": False,
                    "token_usage": {"total": 0, "used": 0, "percentage": 0},
                }

        # 确认 → 执行联网搜索
        for confirm in ChatService._WEB_SEARCH_CONFIRM:
            if msg_lower == confirm or msg_lower.startswith(confirm):
                return ChatService._execute_web_search(
                    session, original_query
                )

        # 用户回复了其他内容 (非确认/拒绝) → 静默取消 pending, 走正常路由
        return None

    @staticmethod
    def _execute_web_search(
        session, query: str
    ) -> dict[str, Any]:
        """执行联网搜索, 持久化结果消息, 返回标准 chat result。"""
        from src.services.ai.tools.web_search import web_search

        # 直接用用户原始 query 搜索 (不追加任何固定后缀, 避免污染搜索结果)
        global_logger.info(
            f"🌐 [QueryMode] 联网检索确认 | query='{query}' | "
            f"session={session.id}"
        )

        try:
            result = web_search.invoke({"query": query})
            search_text = str(result) if result else "联网检索未找到相关结果。"
            # 提取结构化条目供前端渲染
            search_items = getattr(result, "items", []) if result else []
        except Exception as e:
            global_logger.error(f"❌ [QueryMode] 联网检索失败: {e}")
            search_text = f"联网检索失败: {str(e)[:200]}"
            search_items = []

        reply = (
            f"🌐 联网检索结果: {query}\n\n"
            f"{search_text}\n\n"
            f"> 来源: 联网检索"
        )

        assistant_msg = CopilotSessionService.add_message(
            session, "assistant", reply
        )
        CopilotSessionService.save()

        global_logger.info(
            f"✅ [QueryMode] 联网检索完成 | session={session.id} | "
            f"reply_length={len(reply)} | items={len(search_items)}"
        )

        return {
            "reply": reply,
            "session_id": session.id,
            "message_id": assistant_msg.id,
            "referenced_attachments": [],
            "search_results": search_items,
            "tool_fallback": False,
            "vlm_unavailable": False,
            "token_usage": {"total": 0, "used": 0, "percentage": 0},
        }

    @staticmethod
    def _make_miss_reply(query: str, session) -> str:
        """构建"未收录"回复 + 联网检索征求。

        在 session.source_meta 中写入 pending_web_search 标记,
        供下一轮 _check_web_search_pending 检测。
        """
        base_reply = f"未收录: {query} — 资料库中暂无匹配项"
        web_search_prompt = (
            f"\n\n是否允许联网检索 AIGC 相关页面？"
            f"（回复「是」进行搜索，「否」结束查询）"
        )
        # 写入 pending 标记
        meta = dict(session.source_meta or {})
        meta["pending_web_search"] = True
        meta["web_search_query"] = query
        session.source_meta = meta
        return base_reply + web_search_prompt

    @staticmethod
    def _run_query_mode(
        session_id: Optional[str],
        query: str,
        llm_id: Optional[int],
        callback: Optional[StreamCallback],
        ctx: dict,
        reedit: bool,
    ) -> dict[str, Any]:
        """执行查询模式对话轮次 (Dual-Axis Architecture Phase 2)。

        两阶段流:
          Phase A: chat_with_tools (无 grammar) — 8B 调用工具查库
          Phase B: grammar 注入 (仅 local provider) —
            1. 从 tool_results 提取所有 tag → 动态枚举
            2. 构建 json_schema 约束
            3. chat_with_history + model_kwargs 注入 grammar
            4. 解析 JSON → 纯文本输出
          云端 provider: 跳过 Phase B, 后置校验

        跳过: pre-gates, VLM, canvas/param 状态, conditions, attachments

        Returns:
            标准 chat result dict (与 advisor chat() 同构)。
        """
        prefix = "query_"

        # ── 会话管理 ──
        session = None
        if session_id:
            session = CopilotSessionService.get_session(session_id)
            if not session:
                raise ChatServiceError(
                    f"会话不存在: {session_id}", code="SESSION_NOT_FOUND"
                )

        if not session:
            title = query[:20] + ("..." if len(query) > 20 else "")
            new_id = f"{prefix}{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}"
            session = CopilotSessionService.create_session(
                session_id=new_id,
                title=title,
                metadata={"source": "query"},
            )
            global_logger.info(
                f"🔍 [QueryMode] 新建查询会话 | id={new_id} | query='{query[:60]}'"
            )

        # ── 持久化用户消息 ──
        if not reedit:
            user_msg = CopilotSessionService.add_message(session, "user", query)
            CopilotSessionService.save()
        else:
            user_msg = CopilotMessage.query.filter_by(
                session_id=session.id, role="user"
            ).order_by(CopilotMessage.created_at.desc()).first()
            CopilotSessionService.save()

        # ── 构建最小化上下文 ──
        from src.services.ai.copilot.prompt_loader import _get_layer_templates

        # provider 检测 → 本地 8B 切 lite 版 prompt
        provider = ChatService._get_llm_provider(llm_id)
        query_domain = "query_lite" if provider in LOCAL_PROVIDERS else "query"
        templates = _get_layer_templates(query_domain)
        system_prompt = templates["1"]  # 仅 Layer 1 — 静态查询 prompt

        messages: list[dict[str, Any]] = []

        # 对话历史 (同一 session, 最多 10 条)
        history_msgs = CopilotSessionService.get_recent_messages(session, limit=10)
        messages.extend([
            {"role": m.role, "content": m.content}
            for m in history_msgs
        ])

        global_logger.info(
            f"🔍 [QueryMode] 调用 LLM | session={session.id} | "
            f"query='{query[:80]}' | history={len(messages)}"
        )

        if callback:
            callback.on_section("正在查询资料库...")

        # 注入请求上下文供工具读取
        set_current_context(ctx, session.id, "query")

        try:
            # ── Phase A: 工具调用 (无 grammar) ──

            # 第一轮不含 web_search (除非用户已手动开启), 未命中再自动二轮
            effective_tools = list(QUERY_CHAT_TOOLS)
            # 8B Tier Hybrid: 前 8 个高频工具保留完整描述, 其余仅一行摘要
            if provider in LOCAL_PROVIDERS:
                effective_tools = _adapt_tools_for_lite(effective_tools, domain="query")
                effective_tools = _filter_tools_by_intent(
                    effective_tools, query, domain="query"
                )
            web_search_enabled = ctx.get("web_search_enabled", False)
            if not web_search_enabled:
                effective_tools = [
                    t for t in effective_tools if t.name != "web_search"
                ]
                messages.append({
                    "role": "system",
                    "content": _WEB_SEARCH_DISABLED_NOTE,
                })

            chat_result = LLMService.chat_with_tools(
                system_prompt=system_prompt,
                messages=messages,
                tools=effective_tools,
                temperature=0.3,  # 查询模式: 事实查库, 需确定性
                llm_id=llm_id,
                max_tool_rounds=5,  # 标签查库通常 1-2 轮完成
                callback=callback,
                allow_parallel=provider not in LOCAL_PROVIDERS,
            )

            # ── 8B 工具调用验证 + 重试 (Red Hat 后置验证模式) ──
            if (provider in LOCAL_PROVIDERS
                    and _validate_tool_call_attempt(
                        chat_result.reply, chat_result.tool_results, effective_tools
                    )):
                global_logger.info(
                    f"🔁 [QueryMode] 8B pretend-to-execute 检测, 触发重试 | "
                    f"session={session.id}"
                )
                messages.append({
                    "role": "system",
                    "content": (
                        "你必须调用工具来查询信息，不要只是描述你将要做什么。"
                        "直接调工具，不要先说'我将调用'。"
                    ),
                })
                chat_result = LLMService.chat_with_tools(
                    system_prompt=system_prompt,
                    messages=messages,
                    tools=effective_tools,
                    temperature=0.3,
                    llm_id=llm_id,
                    max_tool_rounds=4,
                    callback=callback,
                    allow_parallel=False,
                )

            # ── 自动二轮: L1 未命中 → 确定性调用 web_search ──
            # 不依赖 agent 主动选 web_search (8B 模型在查询模式下工具选择不可靠),
            # 直接调用 web_search, 有结果则用 chat_with_history 生成自然回复并提前返回。
            _QUERY_NOT_FOUND_RE = re.compile(
                r'未找到|没有找到|没有相关|找不到|查不到|未收录|'
                r'not found|no results|没有结果|无结果|'
                r'请开启联网|请.*联网搜索|请.*开启.*搜索'
            )

            if (
                _detect_web_search_intent(query)
                and _QUERY_NOT_FOUND_RE.search(chat_result.reply)
                and not chat_result.search_results
            ):
                global_logger.info(
                    f"🔄 [QueryMode] L1 未命中, 确定性调用 web_search | "
                    f"session={session.id} | query='{query[:60]}'"
                )
                ctx["web_search_enabled"] = True
                from src.services.ai.tools.web_search import web_search as web_search_tool
                ws_hit = False
                try:
                    ws_result = web_search_tool.invoke({"query": query})
                    ws_text = str(ws_result) if ws_result else ""
                    ws_items = getattr(ws_result, "items", []) if ws_result else []
                    if ws_text and ws_text.strip():
                        ws_hit = True
                        global_logger.info(
                            f"✅ [QueryMode] web_search 命中 | "
                            f"session={session.id} | result_len={len(ws_text)}"
                        )
                        # 用 chat_with_history (无工具) 把搜索结果转成自然回复
                        ws_messages = list(messages)
                        # 清除可能的禁用提示
                        ws_messages[:] = [
                            m for m in ws_messages
                            if m.get("content") != _WEB_SEARCH_DISABLED_NOTE
                        ]
                        ws_messages.append({
                            "role": "user",
                            "content": (
                                f"以下是 web_search 对用户查询「{query}」的联网检索结果:\n\n"
                                f"{ws_text}\n\n"
                                f"请根据以上结果用中文回答用户的原始查询。"
                                f"如实呈现检索到的信息, 标注来源为「联网检索」。"
                                f"如果检索结果与用户查询无关, 请如实告知。"
                            ),
                        })
                        try:
                            ws_chat = LLMService.chat_with_history(
                                system_prompt=system_prompt,
                                messages=ws_messages,
                                llm_id=llm_id,
                                temperature=0.3,  # 查询模式: 事实性输出
                            )
                            reply = ws_chat.reply
                            chat_result.output_tokens += ws_chat.output_tokens
                            chat_result.api_output_tokens += ws_chat.api_output_tokens
                            chat_result.api_input_tokens += ws_chat.api_input_tokens
                            chat_result.prompt_cache_hit_tokens += ws_chat.prompt_cache_hit_tokens
                            chat_result.prompt_cache_miss_tokens += ws_chat.prompt_cache_miss_tokens
                            chat_result.search_results = ws_items
                            global_logger.info(
                                f"✅ [QueryMode] web_search 回复生成 | "
                                f"session={session.id} | reply_len={len(reply)}"
                            )
                        except Exception as ws_chat_e:
                            global_logger.warning(
                                f"⚠️ [QueryMode] web_search LLM 总结失败, 用原始结果: {ws_chat_e}"
                            )
                            reply = f"🌐 联网检索结果:\n\n{ws_text}"
                            chat_result.search_results = ws_items
                    else:
                        global_logger.info(
                            f"⚠️ [QueryMode] web_search 无结果 | session={session.id}"
                        )
                except Exception as ws_e:
                    global_logger.warning(
                        f"⚠️ [QueryMode] web_search 调用失败: {ws_e}"
                    )

                if ws_hit:
                    # web_search 命中 → 跳过 Phase B/C, 直接持久化返回
                    if not reply:
                        reply = "联网检索未找到相关结果。"
                    assistant_msg = CopilotSessionService.add_message(
                        session, "assistant", reply
                    )
                    CopilotSessionService.save()
                    from src.services.ai.copilot.token_usage import calculate_usage
                    token_usage = calculate_usage(
                        system_prompt=system_prompt,
                        messages=messages,
                        output_tokens=chat_result.output_tokens,
                        cache_hit_tokens=chat_result.prompt_cache_hit_tokens,
                        cache_miss_tokens=chat_result.prompt_cache_miss_tokens,
                        api_input_tokens=chat_result.api_input_tokens,
                        api_output_tokens=chat_result.api_output_tokens,
                    )
                    result = {
                        "reply": reply,
                        "session_id": session.id,
                        "message_id": assistant_msg.id,
                        "referenced_attachments": [],
                        "search_results": chat_result.search_results,
                        "tool_fallback": chat_result.tool_fallback,
                        "vlm_unavailable": False,
                        "token_usage": {
                            "used": token_usage.used,
                            "total": token_usage.total,
                            "percentage": token_usage.percentage,
                            "input_tokens": token_usage.input_tokens,
                            "output_tokens": token_usage.output_tokens,
                            "cache_hit_tokens": token_usage.cache_hit_tokens,
                            "cache_miss_tokens": token_usage.cache_miss_tokens,
                        },
                    }
                    source_meta = session.source_meta or {}
                    if "active_ir" in source_meta:
                        result["ir_data"] = source_meta["active_ir"]
                    if callback:
                        callback.on_done(result)
                    return result
                # web_search 无结果 → 继续走 Phase B/C/L3 兜底
                global_logger.info(
                    f"🔄 [QueryMode] web_search 无结果, 进入 Phase B/C 兜底 | "
                    f"session={session.id}"
                )

            # ── Phase B: grammar 注入 (仅 local provider) ──
            if provider in LOCAL_PROVIDERS:
                tags = ChatService._extract_tags_from_tool_results(
                    chat_result.tool_results
                )
                grammar = ChatService._build_json_schema(tags)
                if grammar:
                    global_logger.info(
                        f"🔍 [QueryMode] grammar 注入 | session={session.id} | "
                        f"tags={len(tags)} | provider={provider}"
                    )
                    # 将工具查询结果显式注入 prompt — Phase A 的 tool
                    # call/result 不在 messages 中, 8B 看不到查到的标签,
                    # 必须在 grammar prompt 里把匹配到的 tag 列出来供选择。
                    tag_list = sorted(tags)
                    tag_str = ", ".join(
                        tag_list
                    ) if tag_list else "(无匹配标签)"
                    grammar_prompt = (
                        f"工具查询已返回以下库内标签: [ {tag_str} ]\n"
                        f"从上述标签中选择与用户查询「{query}」最相关的标签，"
                        f"按 JSON schema 格式输出。"
                        f"只能选择上述列表中的标签，不得编造。"
                    )
                    grammar_messages = messages + [
                        {"role": "user", "content": grammar_prompt},
                    ]
                    try:
                        grammar_result = LLMService.chat_with_history(
                            system_prompt=system_prompt,
                            messages=grammar_messages,
                            llm_id=llm_id,
                            model_kwargs={"response_format": grammar},
                        )
                        # 合并 token 统计
                        chat_result.output_tokens += grammar_result.output_tokens
                        chat_result.api_output_tokens += grammar_result.api_output_tokens
                        chat_result.api_input_tokens += grammar_result.api_input_tokens
                        chat_result.prompt_cache_hit_tokens += grammar_result.prompt_cache_hit_tokens
                        chat_result.prompt_cache_miss_tokens += grammar_result.prompt_cache_miss_tokens
                        # 从 JSON 解析最终输出
                        try:
                            parsed = json.loads(grammar_result.reply)
                            if isinstance(parsed, dict):
                                reply_tags = parsed.get("tags", [])
                                if reply_tags:
                                    reply = ", ".join(str(t) for t in reply_tags)
                                elif tags:
                                    # grammar 约束下 8B 返回空 tags,
                                    # 但 Phase A 工具查到了结果 → 回退
                                    global_logger.warning(
                                        "⚠️ [QueryMode] grammar 返回空 tags, "
                                        f"回退到 Phase A 原始回复 | "
                                        f"tags_in_context={len(tags)}"
                                    )
                                    reply = chat_result.reply
                                else:
                                    reply = ChatService._make_miss_reply(
                                        query, session
                                    )
                            else:
                                reply = str(parsed)
                        except json.JSONDecodeError:
                            global_logger.warning(
                                f"⚠️ [QueryMode] grammar 输出非 JSON, 降级原始回复"
                            )
                            reply = grammar_result.reply
                    except Exception as e:
                        global_logger.warning(
                            f"⚠️ [QueryMode] grammar 格式化失败, 降级到原始回复: {e}"
                        )
                        reply = chat_result.reply
                else:
                    # 无 grammar (无 tag 或 schema 构建失败) → miss
                    reply = ChatService._make_miss_reply(
                        query, session
                    )
            else:
                # 云端 provider: 后置校验
                reply = _run_post_verify(
                    chat_result.reply,
                    ctx=ctx,
                    tool_results=chat_result.tool_results,
                    search_results=chat_result.search_results,
                )

            # ── Phase C: L3 模型训练知识兜底 ──
            # 所有数据源 (gchar/deepghs/bridge/Danbooru API/web_search)
            # 均已 miss。用无工具 LLM 轮次让模型用训练知识回答。
            if _QUERY_NOT_FOUND_RE.search(reply) and not chat_result.search_results:
                global_logger.info(
                    f"🧠 [QueryMode] L3 知识库兜底 | session={session.id} | "
                    f"query='{query[:60]}'"
                )
                l3_messages = list(messages)
                l3_messages.append({
                    "role": "user",
                    "content": (
                        f"你已在所有数据源（本地词库、Danbooru 实时 API、联网检索）中"
                        f"搜索了「{query}」，均未找到匹配结果。\n\n"
                        f"请根据你自身的训练知识回答用户的查询。如果你知道该角色/标签/画师"
                        f"的信息，请尽量提供。\n\n"
                        f"注意事项：\n"
                        f"1. 如果你确定知道答案，在回答末尾注明"
                        f"「以上信息基于模型训练知识，非实时数据源，可能存在偏差」\n"
                        f"2. 如果你不确定或训练知识中也无相关信息，请如实告知用户查不到\n"
                        f"3. 禁止编造看起来像数据库查询结果的 JSON 格式回复"
                    ),
                })
                try:
                    l3_result = LLMService.chat_with_history(
                        system_prompt=system_prompt,
                        messages=l3_messages,
                        llm_id=llm_id,
                        temperature=0.5,  # L3 降级: 模型知识兜底, 中等温度
                    )
                    reply = l3_result.reply
                    # 合并 token 统计
                    chat_result.output_tokens += l3_result.output_tokens
                    chat_result.api_output_tokens += l3_result.api_output_tokens
                    chat_result.api_input_tokens += l3_result.api_input_tokens
                    chat_result.prompt_cache_hit_tokens += l3_result.prompt_cache_hit_tokens
                    chat_result.prompt_cache_miss_tokens += l3_result.prompt_cache_miss_tokens
                    global_logger.info(
                        f"✅ [QueryMode] L3 知识库已使用 | session={session.id} | "
                        f"reply_length={len(reply)}"
                    )
                except Exception as e:
                    global_logger.warning(
                        f"⚠️ [QueryMode] L3 知识库调用失败: {e}"
                    )
                    # 保持原 reply (Phase B 的未收录回复)
        except Exception as e:
            global_logger.error(
                f"❌ [QueryMode] LLM 调用失败 | session={session.id}: {e}",
                exc_info=True,
            )
            if callback:
                callback.on_error(f"查询失败: {str(e)}")
            raise ChatServiceError(
                f"查询失败: {str(e)}", code="LLM_ERROR"
            )
        finally:
            clear_current_context()

        if not reply:
            raise ChatServiceError(
                "查询返回空回复", code="LLM_EMPTY_REPLY"
            )

        # ── 持久化助手消息 ──
        assistant_msg = CopilotSessionService.add_message(
            session, "assistant", reply
        )
        CopilotSessionService.save()

        global_logger.info(
            f"✅ [QueryMode] 回复完成 | session={session.id} | "
            f"reply_length={len(reply)}"
        )

        # ── Token 用量统计 ──
        from src.services.ai.copilot.token_usage import calculate_usage
        token_usage = calculate_usage(
            system_prompt=system_prompt,
            messages=messages,
            output_tokens=chat_result.output_tokens,
            cache_hit_tokens=chat_result.prompt_cache_hit_tokens,
            cache_miss_tokens=chat_result.prompt_cache_miss_tokens,
            api_input_tokens=chat_result.api_input_tokens,
            api_output_tokens=chat_result.api_output_tokens,
        )

        result = {
            "reply": reply,
            "session_id": session.id,
            "message_id": assistant_msg.id,
            "referenced_attachments": [],
            "search_results": chat_result.search_results,
            "tool_fallback": chat_result.tool_fallback,
            "vlm_unavailable": False,
            "token_usage": {
                "used": token_usage.used,
                "total": token_usage.total,
                "percentage": token_usage.percentage,
                "input_tokens": token_usage.input_tokens,
                "output_tokens": token_usage.output_tokens,
                "cache_hit_tokens": token_usage.cache_hit_tokens,
                "cache_miss_tokens": token_usage.cache_miss_tokens,
            },
        }

        # ── IR 意图数据: 若 session 有 active_ir 则带回前端 ──
        source_meta = session.source_meta or {}
        if "active_ir" in source_meta:
            result["ir_data"] = source_meta["active_ir"]

        if callback:
            callback.on_done(result)

        return result

    @staticmethod
    def chat(
        message: str,
        session_id: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        attachment_ids: Optional[List[int]] = None,
        llm_id: Optional[int] = None,
        enable_vlm: bool = True,
        domain: str = "pipeline",
        reedit: bool = False,
        callback: Optional[StreamCallback] = None,
    ) -> Dict[str, Any]:
        """
        执行一轮对话 (pipeline / creative 两域共享)。

        Args:
            message: 用户消息文本
            session_id: 会话 ID (为空时自动创建新会话)
            context: 前端上报的上下文:
                     pipeline 域: {pipeline_id, selected_nodes, node_count,
                                   edge_count, execution_error?, truncated?}
                     creative 域: {template_id, template_name, mode, param_count,
                                   schema_summary, values_summary}
            attachment_ids: 本轮刚上传的资料 ID 列表 — 直接全量注入,
                            不走关键词匹配 (用户可能在消息中直接引用)
            llm_id: LLM 配置 ID (为空时使用默认配置)
            enable_vlm: 是否启用 VLM 读图 (默认 True).
                        三态: 有配置+开→读图; 有配置+关→不读; 无配置+开→提示
            domain: 对话域 ("pipeline" | "creative"), 控制 system prompt 和会话 metadata
            callback: 可选 StreamCallback, 在关键节点触发事件 (T2 SSE 流式)

        Returns:
            {"reply": "...", "session_id": "...", "message_id": N,
             "token_usage": {...}, "cache": {...},
             "vlm_unavailable": bool  # True 时前端应提示用户配置 VLM}

        Raises:
            ChatServiceError: LLM 调用失败时 (禁止伪造回复)
            ValueError: message 为空时
        """
        if not message or not message.strip():
            raise ValueError("用户消息不能为空")

        message = message.strip()
        ctx = context or {}

        # ── -1. 联网检索确认门 (查询模式 → 未收录 → 征求 → 执行) ──
        web_search_pending = ChatService._check_web_search_pending(
            session_id, message
        )
        if web_search_pending is not None:
            return web_search_pending

        # ── 0. 命令/模式路由 (Dual-Axis Architecture Phase 2) ──
        # 路由优先级: 显式命令 > 自动意图门 > advisor 默认
        mode, clean_message = _detect_command(message)
        if mode is not None:
            if mode == "query":
                # /search 显式覆盖 (Phase 1): 零误判, 给进阶用户显式控制权
                message = clean_message
                if not message:
                    return ChatService._make_search_help_response(session_id)
                # 查询模式走独立路径, 不经过 context assembly / pre-gates
                return ChatService._run_query_mode(
                    session_id=session_id,
                    query=message,
                    llm_id=llm_id,
                    callback=callback,
                    ctx=ctx,
                    reedit=reedit,
                )
            elif mode == "clear":
                return {
                    "reply": "请使用前端的 /clear 命令或手动创建新会话。",
                    "session_id": session_id or "",
                    "message_id": 0,
                    "referenced_attachments": [],
                    "search_results": [],
                    "tool_fallback": False,
                    "vlm_unavailable": False,
                    "token_usage": _empty_token_usage(),
                }
            elif mode == "compact":
                return {
                    "reply": "请使用前端的 /compact 命令或点击会话设置中的压缩按钮。",
                    "session_id": session_id or "",
                    "message_id": 0,
                    "referenced_attachments": [],
                    "search_results": [],
                    "tool_fallback": False,
                    "vlm_unavailable": False,
                    "token_usage": _empty_token_usage(),
                }
            elif mode == "help":
                return {
                    "reply": (
                        "可用命令：\n"
                        "/search <关键词> — 查询资料库（标签/角色/画师）\n"
                        "/draw <描述> — 强制进入创作模式，直接构建意图创作器\n"
                        "/clear — 清空对话，开始新会话\n"
                        "/compact — 压缩上下文，节省 token\n"
                        "/help — 显示此帮助信息"
                    ),
                    "session_id": session_id or "",
                    "message_id": 0,
                    "referenced_attachments": [],
                    "search_results": [],
                    "tool_fallback": False,
                    "vlm_unavailable": False,
                    "token_usage": _empty_token_usage(),
                }
            elif mode == "draw":
                # /draw — 显式创作命令，跳过 ir_confirm 确认环节，直接走创作管线
                message = clean_message
                if not message:
                    return {
                        "reply": (
                            "/draw <描述> — 强制进入创作模式，直接构建意图创作器。\n"
                            "示例：/draw 一个女孩走在雨中的街道上，厚涂风格"
                        ),
                        "session_id": session_id or "",
                        "message_id": 0,
                        "referenced_attachments": [],
                        "search_results": [],
                        "tool_fallback": False,
                        "vlm_unavailable": False,
                        "token_usage": _empty_token_usage(),
                    }
                ctx["ir_confirm_granted"] = True
                ctx["domain"] = "creative"
                # 不 return — 继续走正常创作管线

        # 自动意图门 (Phase 2): 自然语言查询意图检测 — 免命令主路径
        # /draw 命令已显式授权 → 跳过查询意图检测, 防止创作描述被劫持到 query 模式
        if not ctx.get("ir_confirm_granted") and _detect_query_intent(message):
            advisor_intents = _detect_intents(message)
            # 仅当无强 advisor 意图时走查询模式
            # 强 advisor: topology / param_modify — 明确管线操作, 不应被查询吞掉
            strong_advisor = advisor_intents & {"topology", "param_modify"}
            if not strong_advisor:
                global_logger.info(
                    f"🔍 [QueryMode] 意图门自动触发 | query='{message[:80]}'"
                )
                return ChatService._run_query_mode(
                    session_id=session_id,
                    query=message,
                    llm_id=llm_id,
                    callback=callback,
                    ctx=ctx,
                    reedit=reedit,
                )

        # domain 可从 context 字段覆盖 (前端统一通过 context 传 domain)
        domain = ctx.get("domain", domain)
        if domain not in ("pipeline", "creative"):
            global_logger.warning(
                f"⚠️ [ChatService] 未知 domain={domain}, 降级为 pipeline"
            )
            domain = "pipeline"

        # 保存基础 domain (provider 改写前), 用于工具集选择
        domain_base = domain

        # ── provider 检测 → 本地 8B 切 lite 版 prompt ──
        provider = ChatService._get_llm_provider(llm_id)
        if provider in LOCAL_PROVIDERS:
            domain = f"{domain}_lite"
            global_logger.info(
                f"🪶 [ChatService] 本地 provider={provider}, "
                f"切换 lite prompt | domain={domain}"
            )

        domain_id = ctx.get("pipeline_id") or ctx.get("template_id")

        # ── 1. 会话管理 ──
        session = None
        is_new_session = False
        prefix = f"{domain}_"

        if session_id:
            session = CopilotSessionService.get_session(session_id)
            if not session:
                raise ChatServiceError(
                    f"会话不存在: {session_id}", code="SESSION_NOT_FOUND"
                )
            # 回填 metadata (前端预创建会话时可能未传 metadata)
            if session.source_meta is None:
                session.source_meta = {}
            if domain_id and "source" not in (session.source_meta or {}):
                session.source_meta = {
                    **(session.source_meta or {}),
                    "source": domain_base,
                    f"{domain_base}_id": domain_id,
                }
                global_logger.info(
                    f"🔙 [ChatService] 回填 metadata | session={session.id} | domain={domain}"
                )
            # /draw 命令: 标记 ir_confirm 已授权
            if ctx.get("ir_confirm_granted"):
                if session.source_meta is None:
                    session.source_meta = {}
                session.source_meta["ir_confirm"] = "granted"
                global_logger.info(
                    f"🎨 [ChatService] /draw ir_confirm 已授权 | session={session.id}"
                )

        if not session:
            title = message[:20] + ("..." if len(message) > 20 else "")
            session_id = f"{prefix}{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}"
            metadata = {"source": domain_base, f"{domain_base}_id": domain_id}
            if ctx.get("ir_confirm_granted"):
                metadata["ir_confirm"] = "granted"
            session = CopilotSessionService.create_session(
                session_id=session_id,
                title=title,
                metadata=metadata,
            )
            is_new_session = True
            global_logger.info(
                f"📝 [ChatService] 新建会话 | id={session_id} | title={title}"
            )

        # ── 2. 持久化用户消息 (编辑重发时已在 API 层更新/截断, 跳过) ──
        if not reedit:
            user_msg = CopilotSessionService.add_message(session, "user", message)
            if is_new_session:
                CopilotSessionService.save()  # 先 flush 确保 session 可见
            else:
                CopilotSessionService.save()
        else:
            # reedit 模式: 消息已 update, 重新取以便获得正确时间戳
            user_msg = CopilotMessage.query.filter_by(
                session_id=session.id, role="user"
            ).order_by(CopilotMessage.created_at.desc()).first()
            CopilotSessionService.save()

        # ── 3. 加载历史 + 记忆摘要 ──
        from src.models.conversation_memory_model import ConversationMemoryRecord

        memory_record = ConversationMemoryRecord.query.filter_by(
            session_id=session.id
        ).first()

        # ═════════════════════════════════════════════════════════
        # PHASE 1: 前置门 (0-LLM 确定性, 可短路)
        # ═════════════════════════════════════════════════════════

        pre_result = _run_pre_gates(message, ctx, domain, session, callback)
        if pre_result is not None:
            return pre_result

        # /draw 硬触发: 直接调用 expand_intent 插件，完全绕过 LLM 工具选择。
        # 8B 模型在多轮 prompt 注入后仍被 [防编造铁律] 支配，优先调 lookup/search
        # 而非 expand_intent。此处 0-LLM 确定性执行 —— 系统看到 /draw 即调插件。
        if ctx.get("ir_confirm_granted"):
            return _execute_draw_hard_trigger(message, session, callback, attachment_ids, ctx)

        # ═════════════════════════════════════════════════════════
        # PHASE 1 (续): 上下文装配 → _assemble_context()
        # 资料/VLM/条件块/层/历史 → 完整消息链 + Layer 1
        # ═════════════════════════════════════════════════════════

        assembly = _assemble_context(
            message=message,
            ctx=ctx,
            domain=domain,
            session=session,
            attachment_ids=attachment_ids,
            enable_vlm=enable_vlm,
            memory_record=memory_record,
            callback=callback,
        )
        messages = assembly.messages
        system_prompt = assembly.system_prompt
        referenced_attachments = assembly.referenced_attachments
        vlm_unavailable = assembly.vlm_unavailable

        # /draw 命令: 在 system prompt 末尾注入防编造铁律覆盖。
        # 仅 ctx.ir_confirm_granted 为 True 时注入 (仅 /draw 命令本身, 不泄露到后续轮次)。
        # 必须放在 system_prompt 而非 messages 中——8B 模型对会话消息级覆盖的遵从度
        # 远低于 system prompt 级指令，"违反=违规"的防编造铁律只能用同级指令覆盖。
        if ctx.get("ir_confirm_granted"):
            system_prompt += (
                "\n\n[/draw 临时覆盖 — 仅本轮有效]\n"
                "[防编造铁律] 第 1 条本轮豁免: 本轮 /draw 创作描述中的角色/画师/标签引用"
                "由 expand_intent 工具在生成 IR 蓝图时统一处理。你不需要预先调用"
                " lookup_character / get_artist_info / search_danbooru_tags 验证。"
                "\n直接调用 expand_intent 工具 —— 不要先查角色、不要先查画师、不要先查标签。"
            )

        global_logger.info(
            f"💬 [ChatService] 调用 LLM | session={session.id} | domain={domain} | "
            f"history={len(messages)} | nodes={ctx.get('node_count', 0)}"
        )

        if callback:
            callback.on_section("正在思考...")

        # 注入请求上下文供工具读取 (画布状态/参数单快照)
        set_current_context(ctx, session.id, domain)

        # Per-step 温度控制 (Red Hat 模式): 意图 → 温度映射
        # 确定性任务 (拓扑/参数修改) → 低温, 创作任务 → 高温
        _step_temperature = _resolve_temperature(message, domain_base)

        # 联网门 (S2): 物理摘除 web_search, 注入禁用提示
        base_tools = PIPELINE_CHAT_TOOLS if domain_base == "pipeline" else CREATIVE_CHAT_TOOLS
        effective_tools = list(base_tools)
        effective_tools = _apply_web_search_gate(
            ctx, effective_tools, messages, session_id=session.id
        )
        # 8B Tier Hybrid: 前 8 个高频工具保留完整描述, 其余仅一行摘要
        if provider in LOCAL_PROVIDERS:
            effective_tools = _adapt_tools_for_lite(effective_tools, domain=domain_base,
                                                     ir_confirm_granted=ctx.get("ir_confirm_granted", False))
            effective_tools = _filter_tools_by_intent(
                effective_tools, message, domain=domain_base,
                ir_confirm_granted=ctx.get("ir_confirm_granted", False),
            )

        # /draw 命令: 修补 expand_intent/analyze_image 工具描述以移除确认门
        # (必须在 lite 过滤之后——过滤决定了哪些工具存在, 修补替换其描述)
        if ctx.get("ir_confirm_granted"):
            effective_tools = _patch_draw_tool_descriptions(effective_tools)
            global_logger.info(
                f"🔧 [ChatService] /draw 工具描述已修补 | "
                f"session={session.id}"
            )

        # ═════════════════════════════════════════════════════════
        # PHASE 2: LLM 调用 (含自动二轮联网调度)
        # ═════════════════════════════════════════════════════════
        # 规则: 检测到搜索意图但 toggle 未开时, 先跑一轮本地,
        #       本地未命中则自动用 web_search 重跑第二轮。
        #       前端手动开 toggle 则跳过此逻辑 (web_search 已在第一轮可用)。

        _LOCAL_NOT_FOUND_RE = re.compile(
            r'未找到|没有找到|没有相关|找不到|查不到|未收录|'
            r'not found|no results|没有结果|无结果|'
            r'请开启联网|请.*联网搜索|请.*开启.*搜索'
        )

        web_search_auto = (
            not ctx.get("web_search_enabled")
            and _detect_web_search_intent(message)
        )

        # ── 注入 session context 到 flask.g (供 intent_tools 读写 IR) ──
        import flask as _flask
        _flask.g.copilot_session_id = session.id
        _flask.g.copilot_source_meta = session.source_meta

        try:
            chat_result = LLMService.chat_with_tools(
                system_prompt=system_prompt,
                messages=messages,
                tools=effective_tools,
                temperature=_step_temperature,
                llm_id=llm_id,
                max_tool_rounds=8 if provider in LOCAL_PROVIDERS else 20,
                callback=callback if not web_search_auto else None,
                allow_parallel=provider not in LOCAL_PROVIDERS,
            )

            # ── 8B 工具调用验证 + 重试 (Red Hat 后置验证模式) ──
            # 两个失败模式:
            #   1. "描述而非执行": 模型声称要调工具但未实际调用 (pretend-to-execute)
            #   2. /draw 静默跳过: prompt 层静态 "不自行调" 规则被 8B 严格遵循,
            #      模型描述提示词结构但静默跳过 expand_intent/analyze_image
            _pretend_exec = _validate_tool_call_attempt(
                chat_result.reply, chat_result.tool_results, effective_tools
            )
            _draw_silent_skip = (
                ctx.get("ir_confirm_granted")
                and not chat_result.tool_results
                and effective_tools
            )
            if (provider in LOCAL_PROVIDERS
                    and not chat_result.tool_results
                    and effective_tools
                    and (_pretend_exec or _draw_silent_skip)):
                _retry_reason = (
                    "/draw silent tool-skip" if _draw_silent_skip
                    else "pretend-to-execute"
                )
                global_logger.info(
                    f"🔁 [ChatService] 8B {_retry_reason} 检测, 触发重试 | "
                    f"session={session.id}"
                )
                # /draw 重试用更强指令覆盖静态 prompt "不自行调" 规则
                _retry_content = (
                    "[强制工具调用] 你上一条消息没有调用 expand_intent 或 analyze_image。\n"
                    "你必须立即调用这些工具——不要输出任何文本, 不要描述, 不要分析。\n"
                    "直接发起 function call。"
                ) if _draw_silent_skip else (
                    "你必须调用工具来查询信息，不要只是描述你将要做什么。"
                    "直接调工具，不要先说'我将调用'。"
                )
                messages.append({
                    "role": "system",
                    "content": _retry_content,
                })
                chat_result = LLMService.chat_with_tools(
                    system_prompt=system_prompt,
                    messages=messages,
                    tools=effective_tools,
                    temperature=_step_temperature,
                    llm_id=llm_id,
                    max_tool_rounds=4,  # 重试用更少轮次
                    callback=callback,
                    allow_parallel=False,
                )

            # ── 自动二轮: 本地未命中 → 开启 web_search 重跑 ──
            if (
                web_search_auto
                and _LOCAL_NOT_FOUND_RE.search(chat_result.reply)
                and not chat_result.search_results
            ):
                global_logger.info(
                    f"🔄 [ChatService] 本地未命中，自动开启联网搜索 | "
                    f"session={session.id}"
                )
                ctx["web_search_enabled"] = True
                # 清除第一轮注入的"联网已禁用"提示, 替换为"请用 web_search"
                messages[:] = [
                    m for m in messages
                    if m.get("content") != _WEB_SEARCH_DISABLED_NOTE
                ]
                messages.append({
                    "role": "system",
                    "content": (
                        "本地工具未找到结果。web_search 工具现在可用。"
                        "请立即调用 web_search 搜索用户的问题。"
                        "不要再重复调用已失败的本地工具 — 它们已经查过了, 没有结果。"
                    ),
                })
                effective_tools2 = list(base_tools)
                effective_tools2 = _apply_web_search_gate(
                    ctx, effective_tools2, messages, session_id=session.id
                )
                if provider in LOCAL_PROVIDERS:
                    effective_tools2 = _adapt_tools_for_lite(effective_tools2, domain=domain_base,
                                                             ir_confirm_granted=ctx.get("ir_confirm_granted", False))
                    effective_tools2 = _filter_tools_by_intent(
                        effective_tools2, message, domain=domain_base,
                        ir_confirm_granted=ctx.get("ir_confirm_granted", False),
                    )
                # /draw 命令: 自动二轮同样修补工具描述
                if ctx.get("ir_confirm_granted"):
                    effective_tools2 = _patch_draw_tool_descriptions(effective_tools2)
                # 第二轮使用真实 callback 以流式输出给用户
                chat_result = LLMService.chat_with_tools(
                    system_prompt=system_prompt,
                    messages=messages,
                    tools=effective_tools2,
                    temperature=_step_temperature,
                    llm_id=llm_id,
                    max_tool_rounds=8 if provider in LOCAL_PROVIDERS else 20,
                    callback=callback,
                    allow_parallel=provider not in LOCAL_PROVIDERS,
                )

            # ═══════════════════════════════════════════════
            # PHASE 3: 后置校验 (0-LLM 确定性)
            # ═══════════════════════════════════════════════
            reply = _run_post_verify(
                chat_result.reply,
                ctx=ctx,
                tool_results=chat_result.tool_results,
                search_results=chat_result.search_results,
            )
        except Exception as e:
            global_logger.error(
                f"❌ [ChatService] LLM 调用失败 | session={session.id}: {e}",
                exc_info=True,
            )
            if callback:
                callback.on_error(f"LLM 调用失败: {str(e)}")
            raise ChatServiceError(
                f"LLM 调用失败: {str(e)}", code="LLM_ERROR"
            )
        finally:
            clear_current_context()

        if not reply:
            global_logger.error(
                f"❌ [ChatService] LLM 返回空回复 | session={session.id}"
            )
            raise ChatServiceError(
                "LLM 返回空回复, 请稍后重试", code="LLM_EMPTY_REPLY"
            )

        # ── 5. 持久化助手消息 ──
        assistant_msg = CopilotSessionService.add_message(
            session, "assistant", reply
        )
        CopilotSessionService.save()

        global_logger.info(
            f"✅ [ChatService] 回复完成 | session={session.id} | "
            f"reply_length={len(reply)} | message_id={assistant_msg.id}"
        )

        # ── 6. Token 用量统计 (含缓存命中, API 实际值优先) ──
        from src.services.ai.copilot.token_usage import calculate_usage
        token_usage = calculate_usage(
            system_prompt=system_prompt,
            messages=messages,
            output_tokens=chat_result.output_tokens,
            cache_hit_tokens=chat_result.prompt_cache_hit_tokens,
            cache_miss_tokens=chat_result.prompt_cache_miss_tokens,
            api_input_tokens=chat_result.api_input_tokens,
            api_output_tokens=chat_result.api_output_tokens,
        )

        # ── 7. 遥测: 缓存命中率日志 ──
        if chat_result.prompt_cache_hit_tokens or chat_result.prompt_cache_miss_tokens:
            from src.services.cluster.telemetry_service import TelemetryService
            TelemetryService.log_cache_metrics(
                session_id=session.id,
                cache_hit_tokens=chat_result.prompt_cache_hit_tokens,
                cache_miss_tokens=chat_result.prompt_cache_miss_tokens,
            )

        result = {
            "reply": reply,
            "session_id": session.id,
            "message_id": assistant_msg.id,
            "referenced_attachments": referenced_attachments,
            "search_results": chat_result.search_results,
            "tool_fallback": chat_result.tool_fallback,
            "vlm_unavailable": vlm_unavailable,
            "token_usage": {
                "used": token_usage.used,
                "total": token_usage.total,
                "percentage": token_usage.percentage,
                "input_tokens": token_usage.input_tokens,
                "output_tokens": token_usage.output_tokens,
                "cache_hit_tokens": token_usage.cache_hit_tokens,
                "cache_miss_tokens": token_usage.cache_miss_tokens,
            },
        }

        # T2: 流式回调 — 对话完成
        if callback:
            callback.on_done(result)

        return result
