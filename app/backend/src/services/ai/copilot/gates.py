"""管线收敛门控: 前置门 / 后置校验 / 参数清单渲染 / 条件块构建 — 从 chat_service.py 提取。

职责:
- 前置门 (_run_pre_gates): 参数列举短路 + 槽位门 (0-LLM 确定性)
- 联网门 (_apply_web_search_gate): web_search 工具摘除 + 系统提示注入
- 后置校验 (_run_post_verify): emoji 剥离 + 来源声明校验
- 参数渲染 (_render_param_sheet / _build_param_truth_block): 确定性参数清单/真相块
- 条件块构建 (_build_condition_messages): 意图→条件块映射

依赖:
- slot_gate: 意图检测 + 槽位门 + 联网开关 + 列举判定
- prompt_loader: 条件块模板
- text_utils: emoji 过滤 + 来源校验 + JSON 解析
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Any, List, Optional

from src.utils.logger import global_logger
from src.services.ai.copilot.session_service import CopilotSessionService

# 同包子模块
from src.services.ai.copilot.slot_gate import (
    _detect_intents,
    _INTENT_TO_CONDITION,
    _ALWAYS_INJECT_CONDITIONS,
    _check_required_slots,
    _render_slot_clarify,
    _is_pure_param_listing,
    _web_search_allowed,
    _WEB_SEARCH_DISABLED_NOTE,
)
from src.services.ai.copilot.prompt_loader import _get_condition_blocks
from src.services.ai.copilot.text_utils import (
    _parse_json_field,
    _strip_emoji,
    _strip_unsourced_claims,
)


# ═══════════════════════════════════════════════════════════════════════════
# 参数清单 / 真相块渲染 (确定性, 零 LLM)
# ═══════════════════════════════════════════════════════════════════════════

def _render_param_sheet(
    template_name: str,
    effective_params: list[dict[str, Any]],
    current_values: dict[str, Any],
) -> str:
    """从权威源对象渲染参数清单 — 零 LLM 生成, 零编造面。

    Args:
        template_name: 模板显示名
        effective_params: WorkflowTemplate.get_effective_params() 返回的完整字段列表
        current_values: 从 values_summary JSON 解析的当前值 dict

    Returns:
        格式化参数清单 (Markdown)
    """
    visible = [p for p in effective_params if not p.get('hidden')]
    params = visible if visible else effective_params

    lines = [f"当前模板「{template_name}」共 {len(params)} 个参数：", ""]
    for p in params:
        lines.append(_render_param_line(p, current_values))
    return '\n'.join(lines)


def _render_param_line(
    p: dict[str, Any],
    current_values: dict[str, Any],
) -> str:
    """渲染单个参数行 — 从 _render_param_sheet 提取以降低嵌套。"""
    key = p.get('key', '?')
    label = p.get('label', key)
    ptype = p.get('type', '')
    desc = p.get('description', '')
    current = current_values.get(key)

    line = f"- **{label}**"
    if key != label:
        line += f" (`{key}`)"

    if ptype:
        line += f" — *{ptype}*"

    if current is not None and current != '':
        line += f" | 当前值: `{current}`"
    else:
        line += f" | 当前值: *未设置*"

    constraints = _build_param_constraints(p)
    if constraints:
        line += f" ({'; '.join(constraints)})"

    if desc and desc.strip():
        line += f" — {desc}"

    return line


def _build_param_constraints(p: dict[str, Any]) -> list[str]:
    """构建参数约束文本列表 (范围/枚举)。"""
    constraints: list[str] = []
    pmin = p.get('min')
    pmax = p.get('max')
    options = p.get('options')
    if pmin is not None and pmax is not None:
        constraints.append(f"范围 {pmin}–{pmax}")
    if options:
        if isinstance(options, list) and len(options) <= 6:
            constraints.append(f"可选: {', '.join(str(o) for o in options)}")
        elif isinstance(options, list):
            constraints.append(f"可选 ({len(options)} 项)")
    return constraints


def _build_param_truth_block(template_id: str, template_name: str, current_values: dict[str, Any]) -> str:
    """从 DB 取全量 schema 构建紧凑的"参数真相"块, 注入 LLM 上下文。

    LLM 路径下, schema_summary 是压缩的 label(type) 串 (无 min/max/description),
    模型只能凭训练记忆编造范围。此函数提供权威值, 消除"0–100"类编造动机。

    Args:
        template_id: 模板 ID
        template_name: 模板显示名
        current_values: 从 values_summary 解析的当前值 dict

    Returns:
        格式化的参数真相块, 或空字符串 (DB 读失败时静默降级)
    """
    try:
        from src.models.workflow_template import WorkflowTemplate
        template = WorkflowTemplate.query.get(template_id)
        if not template:
            return ""
        params = template.get_effective_params()
        if not params:
            return ""

        visible = [p for p in params if not p.get('hidden')]
        source = visible if visible else params

        lines = [
            "[参数真相] (权威值, 来自模板定义 — 所有范围/类型/说明以此为准, 禁止凭记忆编造)",
            f"模板: {template_name} | 参数数: {len(source)}",
            "",
        ]
        for p in source:
            key = p.get('key', '?')
            label = p.get('label', key)
            ptype = p.get('type', '')
            desc = p.get('description', '')
            current = current_values.get(key)
            pmin = p.get('min')
            pmax = p.get('max')
            options = p.get('options')

            parts = [f"- {key} ({label}): {ptype}" if ptype else f"- {key} ({label})"]

            if pmin is not None and pmax is not None:
                parts.append(f"范围 {pmin}–{pmax}")
            if options and isinstance(options, list):
                parts.append(f"可选: {', '.join(str(o) for o in options[:10])}")

            if current is not None and current != '':
                parts.append(f"当前值: {current}")
            else:
                parts.append(f"当前值: 未设置")

            if desc and desc.strip():
                parts.append(f"— {desc}")

            lines.append(" | ".join(parts))

        return '\n'.join(lines)
    except Exception:
        global_logger.warning("⚠️ [ParamTruth] 参数真相块构建失败", exc_info=True)
        return ""


def _build_condition_messages(
    user_message: str,
    domain: str = "pipeline",
    session=None,  # Optional[CopilotSession] — 检查 ir_confirm 状态
) -> list[dict[str, str]]:
    """根据用户意图构建条件块系统消息列表。

    条件块放在核心 (Layer 1) 之后、历史之前, 与 Layer 1
    共同构成缓存前缀。判漏 → 最多少注入一块, 用户追问时补上,
    不会导致安全/正确性问题。
    """
    detected = _detect_intents(user_message)
    all_conditions = _get_condition_blocks(domain)
    messages: list[dict[str, str]] = []

    # 检查 session 是否已通过 /draw 命令授权 ir_confirm
    ir_already_granted = False
    if session is not None:
        meta = getattr(session, 'source_meta', None) or {}
        ir_already_granted = meta.get("ir_confirm") == "granted"

    # 先注入始终开启的条件 (clarify, ir_confirm)
    for name in sorted(_ALWAYS_INJECT_CONDITIONS):
        if name == "ir_confirm" and ir_already_granted:
            # /draw 命令已通过硬触发生成 IR 蓝图。后续轮次模型不应再调 expand_intent，
            # 而应聚焦 IR 维度的修改和提示词翻译 (craft_sdxl_prompt / craft_flux_prompt)。
            messages.append({
                "role": "system",
                "content": (
                    "[IR 意图创作器已生成]\n"
                    "当前会话已通过 /draw 命令生成 IR 意图创作器蓝图。\n"
                    "- 用户要求修改特定维度 (如光影/风格/构图) → 分析需求, 给出具体修改建议\n"
                    "- 用户要求生成提示词 → 调用各族 craft_*（按模型族选择：craft_sdxl/flux/cloud/anima/novelai/seedream/gpt_image）\n"
                    "- 用户要求大幅重新创作 → 告知用户重新使用 /draw 命令\n"
                    "- 遵守 [防编造铁律]: 角色/画师/标签引用仍需工具查证"
                ),
            })
            continue
        content = all_conditions.get(name)
        if content:
            messages.append({"role": "system", "content": content})

    # 再注入意图触发的条件 (按名称确定性排序)
    for intent_name in sorted(detected - _ALWAYS_INJECT_CONDITIONS):
        cond_name = _INTENT_TO_CONDITION.get(intent_name)
        if not cond_name:
            continue
        content = all_conditions.get(cond_name)
        if content:
            messages.append({"role": "system", "content": content})

    return messages


# ═══════════════════════════════════════════════════════════════════════════
# 前置门 (阶段一 S1+S3): 0-LLM 确定性短路检查
# ═══════════════════════════════════════════════════════════════════════════

def _empty_token_usage() -> dict[str, int]:
    """零 token 用量 (门控短路时未调 LLM)。"""
    return {
        "used": 0, "total": 0, "percentage": 0,
        "input_tokens": 0, "output_tokens": 0,
        "cache_hit_tokens": 0, "cache_miss_tokens": 0,
    }


def _make_gate_response(reply: str, session_id: str, message_id: str) -> dict[str, Any]:
    """构建门控短路响应 dict。"""
    return {
        "reply": reply,
        "session_id": session_id,
        "message_id": message_id,
        "referenced_attachments": [],
        "search_results": [],
        "tool_fallback": False,
        "vlm_unavailable": False,
        "token_usage": _empty_token_usage(),
    }


def _notify_callback(
    callback,  # Optional[StreamCallback]
    section: str,
    reply: str,
    session_id: str,
    message_id: str,
) -> None:
    """通知 SSE 回调 (若有)。"""
    if callback:
        callback.on_section(section)
        callback.on_done({
            "reply": reply,
            "session_id": session_id,
            "message_id": message_id,
        })


def _run_param_listing_gate(
    message: str,
    ctx: dict[str, Any],
    domain: str,
    session,  # CopilotSession
    callback,  # Optional[StreamCallback]
) -> Optional[Dict[str, Any]]:
    """Gate 1: 纯参数列举短路 — 从 _run_pre_gates 提取以降低嵌套。

    Returns: dict 若拦截, None 若放行。
    """
    _SC_ENABLED = os.environ.get('FEATURE_SHORT_CIRCUIT_PARAM_LISTING', 'true').lower() == 'true'
    # creative_lite (本地 8B) 也必须走短路 — 否则 8B 自由编造参数值
    if not (_SC_ENABLED and domain in ('creative', 'creative_lite') and _is_pure_param_listing(message)):
        return None

    template_id = ctx.get("template_id", "")
    if not (template_id and ctx.get("param_count", 0) >= 1):
        return None

    try:
        from src.models.workflow_template import WorkflowTemplate
        template = WorkflowTemplate.query.get(template_id)
        if not template:
            return None

        effective_params = template.get_effective_params()
        if not effective_params:
            return None

        current_values = _parse_current_values(ctx)
        reply = _render_param_sheet(
            template_name=ctx.get("template_name", "未知"),
            effective_params=effective_params,
            current_values=current_values,
        )

        assistant_msg = CopilotSessionService.add_message(session, "assistant", reply)
        CopilotSessionService.save()

        global_logger.info(
            f"⚡ [ChatService] 参数列举短路命中 | session={session.id} | "
            f"params={len(effective_params)} | reply_length={len(reply)}"
        )

        _notify_callback(callback, "参数列举 (确定性渲染)", reply, session.id, assistant_msg.id)
        return _make_gate_response(reply, session.id, assistant_msg.id)

    except Exception as e:
        global_logger.warning(
            f"⚡ [ChatService] 参数列举短路失败, fall through 到 LLM: {e}"
        )
        return None


def _parse_current_values(ctx: dict[str, Any]) -> dict[str, Any]:
    """从 context 解析当前参数值 dict (安全降级)。"""
    values_raw = ctx.get("values_summary", "")
    if not values_raw or values_raw == "无":
        return {}
    try:
        return _parse_json_field(values_raw)
    except (json.JSONDecodeError, TypeError):
        return {}


def _run_slot_gate(
    message: str,
    ctx: dict[str, Any],
    domain: str,
    session,  # CopilotSession
    callback,  # Optional[StreamCallback]
) -> Optional[Dict[str, Any]]:
    """Gate 2: 槽位门 (S1) — 从 _run_pre_gates 提取以降低嵌套。

    Returns: dict 若拦截, None 若放行。
    """
    # /draw 命令已显式授权 — 不拦截, 放行到 LLM
    if ctx.get("ir_confirm_granted"):
        return None

    _SG_ENABLED = os.environ.get('FEATURE_SLOT_GATE', 'true').lower() == 'true'
    if not _SG_ENABLED:
        return None

    try:
        intents_sg = _detect_intents(message)
        slot_result = _check_required_slots(message, ctx, domain, intents_sg)
        if not (slot_result and not slot_result.is_complete):
            return None

        reply = _render_slot_clarify(slot_result)
        assistant_msg = CopilotSessionService.add_message(session, "assistant", reply)
        CopilotSessionService.save()

        global_logger.info(
            f"🛑 [ChatService] 槽位门拦截 | session={session.id} | "
            f"task={slot_result.task} | missing={list(slot_result.missing.keys())}"
        )

        _notify_callback(callback, "槽位检查 (确定性)", reply, session.id, assistant_msg.id)
        return _make_gate_response(reply, session.id, assistant_msg.id)

    except Exception as e:
        global_logger.warning(
            f"⚡ [ChatService] 槽位门异常, fall through 到 LLM: {e}"
        )
        return None


def _run_pre_gates(
    message: str,
    ctx: dict[str, Any],
    domain: str,
    session,  # CopilotSession
    callback=None,  # Optional[StreamCallback]
) -> Optional[Dict[str, Any]]:
    """前置门 (阶段一 S1+S3): 0-LLM 确定性短路检查。

    门顺序:
      1. 参数列举短路 — 纯列举意图 → 确定性渲染, 跳过 LLM
      2. 槽位门 — 必填槽缺失 → 确定性 ::clarify, 跳过 LLM

    Returns:
        dict — 门拦截, 调用方应直接返回 (early return)
        None — 所有门放行, 继续 LLM 路径
    """
    result = _run_param_listing_gate(message, ctx, domain, session, callback)
    if result is not None:
        return result

    result = _run_slot_gate(message, ctx, domain, session, callback)
    if result is not None:
        return result

    return None


# ═══════════════════════════════════════════════════════════════════════════
# 联网门 (阶段一 S2): web_search 摘除 + 系统提示注入
# ═══════════════════════════════════════════════════════════════════════════

def _apply_web_search_gate(
    ctx: dict[str, Any],
    effective_tools: list[Any],
    messages: list[dict[str, Any]],
    session_id: str = "",
) -> list[Any]:
    """联网门 (阶段一 S2): 物理摘除 web_search + 注入系统提示。

    用户未开启联网按钮时:
      - 从 effective_tools 中摘除 web_search (模型调不动)
      - 注入 _WEB_SEARCH_DISABLED_NOTE (提示模型告知用户开启)

    Returns:
        effective_tools (可能已摘除 web_search)
    """
    if not _web_search_allowed(ctx):
        effective_tools = [t for t in effective_tools if t.name != "web_search"]
        messages.append({
            "role": "system",
            "content": _WEB_SEARCH_DISABLED_NOTE,
        })
        global_logger.debug(
            f"🔒 [ChatService] 联网关闭: web_search 已摘除 | session={session_id}"
        )
    return effective_tools


# ═══════════════════════════════════════════════════════════════════════════
# 后置校验 (裁定一 Layer 1): emoji 剥离 + 来源校验
# ═══════════════════════════════════════════════════════════════════════════

def _run_post_verify(
    reply: str,
    ctx: dict[str, Any],
    tool_results: list[dict[str, Any]],
    search_results: list[dict[str, Any]],
) -> str:
    """后置校验 (裁定一 Layer 1): emoji 剥离 + 来源校验。

    Pipeline: emoji 剥离 → 来源校验 (0-LLM, 确定性 regex)
    """
    reply = _strip_emoji(reply)
    reply = _strip_unsourced_claims(
        reply,
        context=ctx,
        tool_results=tool_results,
        search_results=search_results,
    )
    return reply


# ═══════════════════════════════════════════════════════════════════════════
# 8B 工具调用验证 + 重试 (Red Hat validate + retry 模式)
# ═══════════════════════════════════════════════════════════════════════════
# 行业依据: Red Hat Small Prompt §4.5 #2 — "post-validation + retry up to 2"
#           LangGraph §6.5 — 小模型典型失败: "描述而非执行"
# 8B 经常输出 "我将调用 lookup_character" 但不实际发起 function call.
# 此函数检测此模式, 上层在 chat_with_tools() 返回后调用.

# 复用 text_utils._strip_unsourced_claims 的 pretend-to-execute 检测正则
_PRETEND_TO_EXECUTE_RE = re.compile(
    r'我将(调用|使用|查询|搜索|检索|查找|查|搜)'
    r'|(让|允许)我(查|搜|调|找|检索|查询)'
    r'|I will (use|call|search|look up|query|fetch)'
    r'|let me (search|look|check|query|fetch)'
    r'|(?<!\.)\s*(?:正在|马上|现在)(?:查|搜|调|检索|查询)'
)


def _validate_tool_call_attempt(
    reply: str,
    tool_results: list[dict[str, Any]],
    effective_tools: list,
) -> bool:
    """检测 8B '描述而非执行' 失败模式 (Red Hat 后置验证).

    当模型回复声称要调用工具但实际未调时, 返回 True 触发重试.

    Args:
        reply: LLM 文本回复
        tool_results: chat_with_tools 返回的实际工具调用结果
        effective_tools: 当前可用的工具列表

    Returns:
        True = 需要重试 (模型描述了工具调用但未实际执行)
    """
    # 已有实际工具调用 → 正常, 不重试
    if tool_results:
        return False

    # 无可用工具 → 模型不可能调用工具, 不重试
    if not effective_tools:
        return False

    # 检测 pretend-to-execute 语言模式
    return bool(_PRETEND_TO_EXECUTE_RE.search(reply))
