"""意图与翻译 Agent 工具 — 插件桥接层

提示词生成管线（只产文本提示词，不生图）：
  Input: 1张或多张图像（最多4张）+ 文本描述 + 模型族类型
    模型族: NovelAI / Tsubaki.3 / SDXL(含pony/illustrious/noobai/animagine) /
            flux / Anima / CloudModel伞(GPT Image / nano banana / seedream 等吃自然语言)
  Output: 文本提示词 {"prompt": ..., "negative_prompt": ..., "safety_report": ...}

工具命名约定:
  analyze_image      — 图片(1-4张)→ IR (vision_blueprint)
  expand_intent      — 意图发散 → IR 结构化 (intent_divergence → intent_blueprint)
  craft_sdxl_prompt  — IR → SDXL 标签提示词 (blueprint_to_sdxl)
  craft_flux_prompt  — IR → Flux 自然语言提示词 (blueprint_to_flux)
  craft_cloud_prompt — IR → 云端导演提示词 (blueprint_to_cloud)
  craft_anima_prompt — IR → Anima 族提示词 (blueprint_to_anima)
  craft_novelai_prompt — IR → NovelAI Anime 提示词 (blueprint_to_novelai)
  craft_seedream_prompt — IR → Seedream 通用自然语言提示词 (blueprint_to_seedream)
  craft_gpt_image_prompt — IR → GPT Image 通用自然语言提示词 (blueprint_to_gpt_image)
  craft_cloudmodel_prompt — IR → CloudModel伞通用自然语言提示词 (blueprint_to_cloud)
  craft_nanobanana_prompt — IR → nano banana 通用自然语言提示词 (blueprint_to_gpt_image)
  craft_tsubaki_prompt — IR → Tsubaki.3 提示词（入口暂未开放，门禁返回）

遵循 B7: args_schema 字段是插件 input schema 的子集派生 (过滤 LLM 不可传字段如
  image_path / llm_config_id / visual_blueprint), 不手写与插件无关的冗余字段。
遵循 G6: 插件 LLM 调用走现有 llm_client.py 路径, 本层不做额外拦截。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import BaseModel, Field
from langchain_core.tools import tool as langchain_tool
from flask import g, has_app_context

from ._plugin_adapter import run_async_in_sync

logger = logging.getLogger(__name__)

# ── 正/负向拆分：家族翻译 LLM 常自带 **Positive Prompt:** / **Negative Prompt:**
#    及其变体（Undesired Content / Negative / UC），尾部还常跟 Notes/自检清单 ──
_NEG_SPLIT_RE = re.compile(
    r"(?im)^[ \t]*\*{0,2}\s*(?:"
    r"negative(?:\s+prompt)?(?:\s*/\s*(?:uc|negative))?"
    r"|undesired\s+content(?:\s*/\s*negative)?"
    r"|neg(?:ative)?\.?"
    r"|负向(?:提示词)?"
    r")\s*\*{0,2}\s*[:：]\s*\*{0,2}\s*",
)
_POS_HEAD_RE = re.compile(
    r"(?im)^[ \t]*\*{0,2}\s*(?:"
    r"positive(?:\s+prompt)?(?:\s*[-–—]\s*[\w\u4e00-\u9fff]+)?"
    r"|正向(?:提示词)?"
    r")\s*\*{0,2}\s*[:：]\s*\*{0,2}\s*",
)
_SELF_CHECK_RE = re.compile(
    r"(?im)^[ \t]*\*{0,2}\s*(?:自检|自查|self[\s-]*check|check[\s-]*list)\s*\*{0,2}\s*[:：]?.*$",
)
_QUOTE_LINE_RE = re.compile(r"(?m)^[ \t]*>.*(?:\n|$)")
_STRAY_HEAD_RE = re.compile(r"(?m)^[ \t]*\*{2,}.{1,80}?\*{2,}[ \t]*$")
_FENCE_RE = re.compile(r"(?m)^[ \t]*```[a-zA-Z]*[ \t]*$")


def _clean_part(part: str) -> str:
    """去自检尾巴/引用行/残留标题行/首尾杂质：只留可用提示词。"""
    part = _SELF_CHECK_RE.split(part, maxsplit=1)[0]
    part = _QUOTE_LINE_RE.sub("", part)
    part = _STRAY_HEAD_RE.sub("", part)
    return part.strip(" \t\n-–—*")


def split_pos_neg(text: str) -> tuple[str, str]:
    """把翻译输出拆成 (正向, 负向)：去围栏/去标题行；无负向标记则负向为空。"""
    raw = _FENCE_RE.sub("", text or "").strip()
    m = _NEG_SPLIT_RE.search(raw)
    if not m:
        return _clean_part(_POS_HEAD_RE.sub("", raw)), ""
    pos = _clean_part(_POS_HEAD_RE.sub("", raw[: m.start()]))
    neg = _clean_part(raw[m.end():])
    return pos, neg

# ── 插件实例缓存 (延迟初始化, 避免启动时加载) ──
_intent_divergence_plugin: Any = None
_intent_blueprint_plugin: Any = None
_vision_blueprint_plugin: Any = None
_translator_plugins: dict[str, Any] = {}

# IR 15 维度顺序
_IR_DIMENSION_KEYS = [
    "character", "body", "clothing", "pose", "expression",
    "composition", "scene", "lighting", "object", "style", "quality",
    "artist", "franchise", "other", "director_notes",
]


def _get_plugin_by_name(name: str) -> Any:
    """从插件仓储按名称获取插件实例 (PluginBase 子类, 含 execute 方法)。"""
    # 内联 import 避免启动时循环依赖
    from src.infrastructure.plugin_loader import get_plugin_repository
    repo = get_plugin_repository()
    entity = repo.find_by_name(name)
    if entity is None:
        return None
    return entity.create_instance()


def _get_intent_divergence() -> Any:
    """获取 intent_divergence 插件实例 (缓存)。"""
    global _intent_divergence_plugin
    if _intent_divergence_plugin is None:
        _intent_divergence_plugin = _get_plugin_by_name("intent_divergence")
    return _intent_divergence_plugin


def _get_intent_blueprint() -> Any:
    """获取 intent_blueprint 插件实例 (缓存)。"""
    global _intent_blueprint_plugin
    if _intent_blueprint_plugin is None:
        _intent_blueprint_plugin = _get_plugin_by_name("intent_blueprint")
    return _intent_blueprint_plugin


def _get_vision_blueprint() -> Any:
    """获取 vision_blueprint 插件实例 (缓存)。"""
    global _vision_blueprint_plugin
    if _vision_blueprint_plugin is None:
        _vision_blueprint_plugin = _get_plugin_by_name("vision_blueprint")
    return _vision_blueprint_plugin


def _get_translator(name: str) -> Any:
    """获取翻译器插件实例 (缓存)。"""
    if name not in _translator_plugins:
        _translator_plugins[name] = _get_plugin_by_name(name)
    return _translator_plugins[name]


def _read_ir_from_session() -> dict[str, Any] | None:
    """从 Flask g 或数据库读取当前会话的 active IR。"""
    if has_app_context():
        source_meta: dict[str, Any] = g.get("copilot_source_meta") or {}
        ir = source_meta.get("active_ir")
        if ir:
            return ir

    # 回退: 通过 session_id 直接查 DB
    session_id: str | None = g.get("copilot_session_id") if has_app_context() else None
    if not session_id:
        return None

    from src.models.chat_model import CopilotSession
    from src.core.extensions import db
    session = db.session.get(CopilotSession, session_id)
    if session and session.source_meta:
        return (session.source_meta or {}).get("active_ir")
    return None


def _write_ir_to_session(ir: dict[str, Any]) -> bool:
    """将 IR 写入当前会话的 source_meta.active_ir。"""
    session_id: str | None = g.get("copilot_session_id") if has_app_context() else None
    if not session_id:
        logger.error("[intent_tools] 无法写入 IR: 缺少 session_id")
        return False

    from src.models.chat_model import CopilotSession
    from src.core.extensions import db
    session = db.session.get(CopilotSession, session_id)
    if not session:
        logger.error("[intent_tools] 会话不存在: %s", session_id)
        return False

    meta: dict[str, Any] = dict(session.source_meta or {})
    meta["active_ir"] = ir
    session.source_meta = meta
    db.session.commit()
    logger.info(
        "[intent_tools] IR 已写入 session %s (%d 维度)",
        session_id, len(ir.get("dimension_narratives", {})),
    )
    return True


def _find_latest_image_attachment(session_id: str) -> dict[str, Any] | None:
    """查找当前会话中最近上传的图片附件, 返回其 storage_path 与元信息。"""
    from src.models.chat_model import SessionAttachment
    from src.core.extensions import db
    att = (
        db.session.query(SessionAttachment)
        .filter_by(session_id=session_id, kind="image")
        .order_by(SessionAttachment.created_at.desc(), SessionAttachment.id.desc())
        .first()
    )
    if not att:
        return None
    import os as _os
    return {
        "id": att.id,
        "filename": att.filename,
        "storage_path": att.storage_path,
        "exists": _os.path.exists(att.storage_path),
    }


def _find_session_image_attachments(session_id: str) -> list[dict[str, Any]]:
    """查找当前会话中全部图片附件（上传顺序升序）。"""
    from src.models.chat_model import SessionAttachment
    from src.core.extensions import db
    atts = (
        db.session.query(SessionAttachment)
        .filter_by(session_id=session_id, kind="image")
        .order_by(SessionAttachment.created_at.asc(), SessionAttachment.id.asc())
        .all()
    )
    import os as _os
    return [
        {
            "id": att.id,
            "filename": att.filename,
            "storage_path": att.storage_path,
            "exists": _os.path.exists(att.storage_path),
        }
        for att in atts
    ]


def _find_image_attachments_by_ids(attachment_ids: list) -> list[dict[str, Any]]:
    """按 ID 取图片附件（保持传入顺序，过滤非图片/不存在）。"""
    from src.models.chat_model import SessionAttachment
    from src.core.extensions import db
    result = []
    import os as _os
    for aid in attachment_ids or []:
        try:
            att = db.session.get(SessionAttachment, int(aid))
        except (TypeError, ValueError):
            continue
        if att is None or getattr(att, "kind", "") != "image":
            continue
        result.append({
            "id": att.id,
            "filename": att.filename,
            "storage_path": att.storage_path,
            "exists": _os.path.exists(att.storage_path),
        })
    return result


# 多图分析上限（防上下文爆炸与成本失控；超出时取最新 N 张并在摘要中声明）
_MULTI_IMAGE_CAP = 4


def _merge_vision_irs(irs: list[dict[str, Any]], filenames: list[str]) -> dict[str, Any]:
    """合并多张图的 vision IR（确定性拼接，各图来源可追溯）。

    策略：首图 IR 为基底；其余图的全景叙事与各维度叙事以
    “[图N filename] …”形式追加；key_concepts 拼接；provenance 取并集。
    下游 craft_* 读取 dimension_narratives cn/en，可直接消费合并串。
    """
    import copy
    merged = copy.deepcopy(irs[0])

    def _append_text(container: dict, key: str, addition: str) -> None:
        if not addition:
            return
        existing = (container.get(key) or "").strip()
        container[key] = (existing + "\n" + addition).strip() if existing else addition

    for idx in range(1, len(irs)):
        tag = f"[图{idx + 1} {filenames[idx]}]"
        other = irs[idx]
        for section in ("panoramic_narrative",):
            sec = other.get(section, {})
            base_sec = merged.get(section, {})
            if isinstance(sec, dict) and isinstance(base_sec, dict):
                if (sec.get("cn") or "").strip():
                    _append_text(base_sec, "cn", f"{tag} {sec['cn'].strip()}")
                if (sec.get("en") or "").strip():
                    _append_text(base_sec, "en", f"{tag} {sec['en'].strip()}")
        other_dims = other.get("dimension_narratives", {})
        base_dims = merged.get("dimension_narratives", {})
        for dim_key, dim_val in other_dims.items():
            if not isinstance(dim_val, dict):
                continue
            base_dim = base_dims.get(dim_key)
            if not isinstance(base_dim, dict):
                base_dims[dim_key] = copy.deepcopy(dim_val)
                continue
            if (dim_val.get("cn") or "").strip():
                _append_text(base_dim, "cn", f"{tag} {dim_val['cn'].strip()}")
            if (dim_val.get("en") or "").strip():
                _append_text(base_dim, "en", f"{tag} {dim_val['en'].strip()}")
        for kc in other.get("key_concepts", []) or []:
            merged.setdefault("key_concepts", []).append(kc)
        for prov_key in ("visual_observed_fields", "inferred_fields", "low_confidence_fields"):
            base_list = (merged.get("provenance", {}) or {}).get(prov_key, [])
            other_list = (other.get("provenance", {}) or {}).get(prov_key, [])
            merged.setdefault("provenance", {})[prov_key] = sorted(set(base_list) | set(other_list))

    return merged


# ═══════════════════════════════════════════════════════════════
# analyze_image — 图片 → IR (vision_blueprint)
# ═══════════════════════════════════════════════════════════════

class AnalyzeImageInput(BaseModel):
    """分析已上传的参考图片, 生成结构化创作蓝图 (VisualBlueprintIR)。"""
    task_mode: str = Field(
        default="general",
        description="任务模式: general(通用) / character_design(角色设计) / composition_pose(构图姿态) / style_reference(画风参考) / scene_environment(场景环境) / edit_base(垫图编辑：重点记录版式/主体/可编辑区)",
    )
    language: str = Field(
        default="zh",
        description="输出语言: zh(中文) / en(English)",
    )
    image_scope: str = Field(
        default="latest",
        description="分析范围: latest(仅最近一张，默认) / all(会话全部图片逐张分析并合并，最多4张)",
    )
    attachment_ids: list[int] = Field(
        default_factory=list,
        description="指定分析的图片附件 ID 列表（精确多图）。为空时按 image_scope 在会话中选取。",
    )


@langchain_tool(args_schema=AnalyzeImageInput)
def analyze_image(
    task_mode: str = "general",
    language: str = "zh",
    image_scope: str = "latest",
    attachment_ids: list[int] | None = None,
) -> str:
    """分析用户上传的参考图片, 生成结构化创作蓝图 (VisualBlueprintIR)。

    何时调用:
    - 用户上传图片后, 要求 '生成创作蓝图' 或 '分析这张图并创建意图'
    - 用户提供参考图并说 '参照这个风格/构图/角色来创作'
    - 用户选择 '接收并生成意图创作器' 且有图片附件
    - 垫图编辑任务：task_mode="edit_base"，重点理解垫图的版式/主体/可编辑区

    多图：image_scope="all" 或传入 attachment_ids（多张参考图一次分析，
    逐张产出后合并为一份 IR，各图来源以 [图N filename] 标注可追溯）。

    调用后: IR 自动写入会话, 前端 IR 编辑器卡片会展示 15 维度叙事。
    后续可调用各族 craft_*（按模型族选择）将 IR 翻译为具体模型提示词。

    注意: 本工具需要会话中有已上传的图片。如果用户只是文字描述需求,
    使用 expand_intent 工具。
    """
    session_id: str | None = g.get("copilot_session_id") if has_app_context() else None
    if not session_id:
        return json.dumps({"error": "无法获取当前会话, 请重试"}, ensure_ascii=False)

    # ── 解析目标图片列表 ──
    if attachment_ids:
        targets = _find_image_attachments_by_ids(attachment_ids)
        if not targets:
            return json.dumps({
                "error": "指定的图片附件不存在或不是图片。请确认附件 ID 后重试。"
            }, ensure_ascii=False)
    elif (image_scope or "latest").lower().strip() == "all":
        targets = [t for t in _find_session_image_attachments(session_id) if t["exists"]]
        if not targets:
            return json.dumps({
                "error": "当前会话中没有已上传的图片。请先上传参考图, 或使用 expand_intent 工具从文字描述生成蓝图。"
            }, ensure_ascii=False)
    else:
        latest = _find_latest_image_attachment(session_id)
        if not latest:
            return json.dumps({
                "error": "当前会话中没有已上传的图片。请先上传一张参考图, 或使用 expand_intent 工具从文字描述生成蓝图。"
            }, ensure_ascii=False)
        targets = [latest]

    missing = [t["filename"] for t in targets if not t["exists"]]
    if missing:
        return json.dumps({
            "error": f"图片文件已失效: {', '.join(missing)}。请重新上传。"
        }, ensure_ascii=False)

    truncated_note = ""
    if len(targets) > _MULTI_IMAGE_CAP:
        targets = targets[-_MULTI_IMAGE_CAP:]
        truncated_note = f"（会话图片超过 {_MULTI_IMAGE_CAP} 张，仅分析最新 {_MULTI_IMAGE_CAP} 张）"

    plugin = _get_vision_blueprint()
    if not plugin:
        return json.dumps({"error": "vision_blueprint 插件未注册"}, ensure_ascii=False)

    # ── 逐张分析 ──
    irs: list[dict[str, Any]] = []
    filenames: list[str] = []
    safety_warnings: list[str] = []
    per_image_lines: list[str] = []
    for n, att_info in enumerate(targets, 1):
        try:
            result = run_async_in_sync(
                plugin.execute(
                    {
                        "image_path": att_info["storage_path"],
                        "llm_config_id": "",
                        "task_mode": task_mode,
                        "language": language,
                        "strict_face_guard": True,
                        "allow_style_abstraction": True,
                        "enable_image_resize": False,
                        "enable_post_check": True,
                        "requested_max_tokens": None,
                        "skill_tier": "auto",
                    },
                    {},
                )
            )
        except Exception as e:
            logger.exception("[analyze_image] 插件执行失败")
            return json.dumps({"error": f"图片分析失败: {str(e)}"}, ensure_ascii=False)

        ir = result.get("visual_blueprint")
        if not ir:
            obs_errors = result.get("vision_observation_report", {}).get("errors", [])
            err_detail = "; ".join(obs_errors) if obs_errors else "插件未返回 visual_blueprint"
            return json.dumps({"error": f"图片分析未产出蓝图: {err_detail}"}, ensure_ascii=False)

        plugin_errors = result.get("errors", [])
        if plugin_errors:
            logger.error("[analyze_image] 插件返回错误: %s", plugin_errors)
            return json.dumps({
                "error": "图片分析失败",
                "details": plugin_errors,
            }, ensure_ascii=False)

        # 空 IR 检测（逐张）
        pn = ir.get("panoramic_narrative", {})
        dim_narratives = ir.get("dimension_narratives", {})
        non_empty_dims = sum(
            1 for k, v in dim_narratives.items()
            if isinstance(v, dict) and (v.get("cn", "").strip() or v.get("en", "").strip())
        )
        if (not pn.get("cn", "").strip() and not pn.get("en", "").strip()) and non_empty_dims == 0:
            logger.error("[analyze_image] 空 IR: panoramic_narrative 和所有 dimension 均为空")
            return json.dumps({
                "error": "图片分析蓝图生成失败：模型返回了空内容。",
                "suggestions": [
                    "重试一次",
                    "在系统设置中切换到更强的云端模型",
                ],
            }, ensure_ascii=False)

        irs.append(ir)
        filenames.append(att_info["filename"])
        per_image_lines.append(
            f"  图{n} {att_info['filename']}: {(pn.get('cn', '') or '')[:100]}"
        )

        safety = result.get("safety_report", {})
        if safety:
            for guard_name in ("face_guard", "blur_scope_guard", "sdxl_pollution_risk"):
                guard = safety.get(guard_name, {})
                if guard.get("status") != "pass" and guard.get("issues"):
                    safety_warnings.append(
                        f"⚠️ {att_info['filename']} {guard_name}: {', '.join(guard['issues'])}"
                    )

    # ── 合并（单图即原样，多图拼接可追溯）──
    merged_ir = irs[0] if len(irs) == 1 else _merge_vision_irs(irs, filenames)

    # 写入 session source_meta
    written = _write_ir_to_session(merged_ir)

    # 构建摘要
    dims = merged_ir.get("dimension_narratives", {})
    dim_summary: list[str] = []
    for key in _IR_DIMENSION_KEYS:
        cn = dims.get(key, {}).get("cn", "")
        if cn:
            dim_summary.append(f"  {key}: {cn[:80]}")

    panoramic = merged_ir.get("panoramic_narrative", {}).get("cn", "")[:200]
    provenance = merged_ir.get("provenance", {})
    visual_observed = provenance.get("visual_observed_fields", [])
    inferred = provenance.get("inferred_fields", [])
    low_conf = provenance.get("low_confidence_fields", [])

    summary_parts = [
        f"✅ 图片创作蓝图已生成" + (" 并写入会话" if written else "") + truncated_note,
        f"🖼️ 来源图片 ({len(filenames)} 张, task_mode={task_mode}):",
    ] + per_image_lines + [
        f"📖 全景叙事: {panoramic}",
        f"📐 维度概要 ({len(dim_summary)} 维):",
    ] + dim_summary + [
        f"👁️ 视觉观测: {', '.join(visual_observed) if visual_observed else '(无)'}",
        f"🟡 AI 推断: {', '.join(inferred) if inferred else '(无)'}",
        f"🟠 低置信度: {', '.join(low_conf) if low_conf else '(无)'}",
    ]
    if safety_warnings:
        summary_parts.append("\n".join(safety_warnings))

    return "\n".join(summary_parts)



# ═══════════════════════════════════════════════════════════════
# expand_intent — 意图发散 → IR 结构化 (两段串联)
# ═══════════════════════════════════════════════════════════════

class ExpandIntentInput(BaseModel):
    """将自然语言意图发散为全景叙事，再结构化为创作蓝图 (SlimBlueprintIR)。"""
    user_intent_text: str = Field(
        description="用户的自然语言意图文本，比如 '一个女孩站在樱花树下，夕阳逆光'"
    )
    skill_tier: str = Field(
        default="auto",
        description="模型选择: auto=自动检测, strong=云端强模型, lite=本地8B",
    )


@langchain_tool(args_schema=ExpandIntentInput)
def expand_intent(
    user_intent_text: str = "",
    skill_tier: str = "auto",
) -> str:
    """将用户的自然语言意图扩展为结构化的创作蓝图 (SlimBlueprintIR)。

    内部流程 (两段串联):
    1. intent_divergence: 原始意图 → 全景视觉叙事文本 (发散)
    2. intent_blueprint:  叙事文本 → SlimBlueprintIR (15 维 + key_concepts)

    ⚠️ 硬规则: 调用本工具前，你必须先获得用户明确同意。
    具体做法:
    1. 识别到绘画/图像生成意图时，不要立即调用本工具
    2. 先回复用户询问，使用 ::clarify 格式提供两个选项:
       - 接收并生成意图创作器
       - 不需要，直接给我建议
    3. 仅当用户选择"接收"后，才调用本工具

    何时调用 (用户确认后):
    - 用户明确选择了"接收并生成意图创作器"
    - 用户说 '帮我生成意图' 或 '生成创作蓝图' 等明确指示

    调用后: IR 自动写入会话, 前端 IR 编辑器卡片会展示 15 维度双语叙事。
    后续可调用各族 craft_*（按模型族选择）将 IR 翻译为具体模型提示词。
    """
    if not user_intent_text.strip():
        return json.dumps({"error": "user_intent_text 不能为空"}, ensure_ascii=False)

    # ── Phase 1: 意图发散 (intent_divergence) ──
    divergence_plugin = _get_intent_divergence()
    if not divergence_plugin:
        return json.dumps({"error": "intent_divergence 插件未注册"}, ensure_ascii=False)

    try:
        div_result = run_async_in_sync(
            divergence_plugin.execute(
                {
                    "user_intent_text": user_intent_text,
                    "skill_tier": skill_tier,
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[expand_intent] 意图发散失败")
        return json.dumps({"error": f"意图发散失败: {str(e)}"}, ensure_ascii=False)

    narrative_text: str = div_result.get("narrative_text", "") or ""
    div_report: dict = div_result.get("divergence_report", {}) or {}
    div_errors: list = div_report.get("errors", []) or []

    if not narrative_text.strip():
        err_detail = "; ".join(div_errors) if div_errors else "发散插件返回空叙事文本"
        logger.error("[expand_intent] 意图发散产出为空: %s", err_detail)
        return json.dumps({"error": f"意图发散失败: {err_detail}"}, ensure_ascii=False)

    logger.info(
        "[expand_intent] 意图发散完成: narrative_text=%d chars, strategy=%s",
        len(narrative_text), div_report.get("divergence_strategy", "?"),
    )

    # ── Phase 2: IR 结构化 (intent_blueprint) ──
    blueprint_plugin = _get_intent_blueprint()
    if not blueprint_plugin:
        return json.dumps({"error": "intent_blueprint 插件未注册"}, ensure_ascii=False)

    try:
        bp_result = run_async_in_sync(
            blueprint_plugin.execute(
                {
                    "narrative_text": narrative_text,
                    "skill_tier": skill_tier,
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[expand_intent] IR 结构化失败")
        return json.dumps({"error": f"IR 结构化失败: {str(e)}"}, ensure_ascii=False)

    ir = bp_result.get("visual_blueprint")
    bp_errors: list = bp_result.get("errors", []) or []

    if not ir:
        err_detail = "; ".join(bp_errors) if bp_errors else "插件未返回 visual_blueprint"
        return json.dumps({"error": f"IR 构造失败: {err_detail}"}, ensure_ascii=False)

    # 空 IR 检测
    dim_narratives = ir.get("dimension_narratives", {})
    non_empty_dims = sum(
        1 for k, v in dim_narratives.items()
        if isinstance(v, dict) and (v.get("cn", "").strip() or v.get("en", "").strip())
    )
    if non_empty_dims == 0:
        logger.error("[expand_intent] 空 IR: 所有 dimension 均为空")
        return json.dumps({
            "error": "意图蓝图生成失败：模型返回了空内容。",
            "suggestions": [
                "重试一次（8B 模型偶尔产出空 JSON）",
                "简化意图描述",
                "在系统设置中切换到更强的云端模型",
            ],
        }, ensure_ascii=False)

    # 写入 session source_meta
    written = _write_ir_to_session(ir)

    # 构建摘要返回给 LLM
    dims = ir.get("dimension_narratives", {})
    dim_summary: list[str] = []
    for key in _IR_DIMENSION_KEYS:
        cn = dims.get(key, {}).get("cn", "")
        if cn:
            dim_summary.append(f"  {key}: {cn[:80]}")

    key_concepts = ir.get("key_concepts", [])
    kc_core = sum(1 for kc in key_concepts if kc.get("importance") == "core")
    kc_important = sum(1 for kc in key_concepts if kc.get("importance") == "important")
    kc_total = len(key_concepts)

    summary_parts = [
        f"✅ 创作蓝图已生成" + (" 并写入会话" if written else ""),
        f"📐 维度概要 ({len(dim_summary)} 维):",
    ] + dim_summary + [
        f"🏷️ 结构化概念: {kc_total} 个 (core={kc_core}, important={kc_important})",
    ]

    # 发散阶段有非致命警告 → 附加提醒
    if div_errors:
        summary_parts.append(f"⚠️ 发散阶段存在警告: {'; '.join(div_errors)}")

    return "\n".join(summary_parts)


# ═══════════════════════════════════════════════════════════════
# craft_sdxl_prompt — IR → SDXL 标签提示词
# ═══════════════════════════════════════════════════════════════

class CraftSDXLPromptInput(BaseModel):
    """将创作蓝图翻译为 SDXL Danbooru 标签提示词。"""
    task_mode_override: str = Field(
        default="",
        description="覆盖蓝图 task_mode: general / character_design / composition_pose / style_reference / scene_environment。空字符串表示继承蓝图设置",
    )
    language: str = Field(
        default="zh",
        description="输出语言: zh(中文) / en(English)",
    )
    enable_glossary_tool: bool = Field(
        default=True,
        description="启用 Danbooru 词库预检索，提升标签准确度",
    )


@langchain_tool(args_schema=CraftSDXLPromptInput)
def craft_sdxl_prompt(
    task_mode_override: str = "",
    language: str = "zh",
    enable_glossary_tool: bool = True,
) -> str:
    """将当前创作蓝图 (IR) 翻译为 SDXL Danbooru 标签风格的提示词。

    何时调用:
    - 用户明确要求 '转成 SDXL 提示词' 或 '生成标签'
    - 前端 IR 卡片 '传递给工具 → SDXL' 按钮触发
    - 需要 Danbooru 标签格式的正负向提示词

    前提: 会话中必须有活跃的创作蓝图 (通过 expand_intent 或图片入口生成)。
    """
    ir = _read_ir_from_session()
    if not ir:
        return json.dumps({
            "error": "当前会话没有活跃的创作蓝图。请先通过 expand_intent 工具生成 IR，或上传图片让 agent 分析。"
        }, ensure_ascii=False)

    plugin = _get_translator("blueprint_to_sdxl")
    if not plugin:
        return json.dumps({"error": "blueprint_to_sdxl 插件未注册"}, ensure_ascii=False)

    try:
        result = run_async_in_sync(
            plugin.execute(
                {
                    "visual_blueprint": ir,
                    "llm_config_id": "",
                    "task_mode_override": task_mode_override,
                    "language": language,
                    "enable_glossary_tool": enable_glossary_tool,
                    "enable_post_check": True,
                    "selected_loras": [],
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[craft_sdxl_prompt] 插件执行失败")
        return json.dumps({"error": f"SDXL 翻译失败: {str(e)}"}, ensure_ascii=False)

    # 提取 4 个文本端口
    return json.dumps({
        "positive_text_g": result.get("positive_text_g", ""),
        "positive_text_l": result.get("positive_text_l", ""),
        "negative_text_g": result.get("negative_text_g", ""),
        "negative_text_l": result.get("negative_text_l", ""),
        "linter_report": result.get("linter_report"),
    }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# craft_flux_prompt — IR → Flux 自然语言提示词
# ═══════════════════════════════════════════════════════════════

class CraftFluxPromptInput(BaseModel):
    """将创作蓝图翻译为 Flux 自然语言提示词。"""
    task_mode_override: str = Field(
        default="",
        description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置",
    )
    language: str = Field(
        default="zh",
        description="输出语言: zh(中文) / en(English)",
    )


@langchain_tool(args_schema=CraftFluxPromptInput)
def craft_flux_prompt(
    task_mode_override: str = "",
    language: str = "zh",
) -> str:
    """将当前创作蓝图 (IR) 翻译为 Flux 模型的自然语言叙事提示词。

    何时调用:
    - 用户明确要求 '转成 Flux 提示词' 或 '生成自然语言'
    - 前端 IR 卡片 '传递给工具 → Flux' 按钮触发

    前提: 会话中必须有活跃的创作蓝图。
    """
    ir = _read_ir_from_session()
    if not ir:
        return json.dumps({
            "error": "当前会话没有活跃的创作蓝图。请先通过 expand_intent 工具生成 IR。"
        }, ensure_ascii=False)

    plugin = _get_translator("blueprint_to_flux")
    if not plugin:
        return json.dumps({"error": "blueprint_to_flux 插件未注册"}, ensure_ascii=False)

    try:
        result = run_async_in_sync(
            plugin.execute(
                {
                    "visual_blueprint": ir,
                    "llm_config_id": "",
                    "task_mode_override": task_mode_override,
                    "language": language,
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[craft_flux_prompt] 插件执行失败")
        return json.dumps({"error": f"Flux 翻译失败: {str(e)}"}, ensure_ascii=False)

    return json.dumps({
        "prompt": result.get("prompt", ""),
        "negative_prompt": result.get("negative_prompt", ""),
        "director_notes": result.get("director_notes", ""),
    }, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# craft_cloud_prompt — IR → 云端导演提示词
# ═══════════════════════════════════════════════════════════════

class CraftCloudPromptInput(BaseModel):
    """将创作蓝图翻译为云端导演提示词。"""
    task_mode_override: str = Field(
        default="",
        description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置",
    )
    language: str = Field(
        default="zh",
        description="输出语言: zh(中文) / en(English)",
    )


@langchain_tool(args_schema=CraftCloudPromptInput)
def craft_cloud_prompt(
    task_mode_override: str = "",
    language: str = "zh",
) -> str:
    """将当前创作蓝图 (IR) 翻译为云端模型的导演级指令提示词。

    何时调用:
    - 用户明确要求 '转成云端提示词' 或 '生成导演指令'
    - 前端 IR 卡片 '传递给工具 → 云端' 按钮触发

    前提: 会话中必须有活跃的创作蓝图。
    """
    ir = _read_ir_from_session()
    if not ir:
        return json.dumps({
            "error": "当前会话没有活跃的创作蓝图。请先通过 expand_intent 工具生成 IR。"
        }, ensure_ascii=False)

    plugin = _get_translator("blueprint_to_cloud")
    if not plugin:
        return json.dumps({"error": "blueprint_to_cloud 插件未注册"}, ensure_ascii=False)

    try:
        result = run_async_in_sync(
            plugin.execute(
                {
                    "visual_blueprint": ir,
                    "llm_config_id": "",
                    "task_mode_override": task_mode_override,
                    "language": language,
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[craft_cloud_prompt] 插件执行失败")
        return json.dumps({"error": f"云端翻译失败: {str(e)}"}, ensure_ascii=False)

    return json.dumps({
        "prompt": result.get("prompt", ""),
        "negative_prompt": result.get("negative_prompt", ""),
        "director_notes": result.get("director_notes", ""),
    }, ensure_ascii=False)


def _craft_family_prompt(
    plugin_name: str,
    family_label: str,
    task_mode_override: str = "",
    language: str = "zh",
    task_type: str = "txt2img",
) -> str:
    """各族 craft_* 的统一桥接实现（IR → 家族提示词）。

    插槽语义：task_type=txt2img 走生成形态，img2img 走编辑形态
    （tag 族形态不变、垫图由模板侧承载；NL 族输出 Edit 指令）。
    """
    ir = _read_ir_from_session()
    if not ir:
        return json.dumps({
            "error": "当前会话没有活跃的创作蓝图。请先通过 expand_intent 工具生成 IR，或上传图片让 agent 分析。"
        }, ensure_ascii=False)

    task_type = (task_type or "txt2img").lower().strip()
    if task_type not in ("txt2img", "img2img"):
        return json.dumps({"error": f"非法 task_type: {task_type}"}, ensure_ascii=False)

    plugin = _get_translator(plugin_name)
    if not plugin:
        return json.dumps({"error": f"{plugin_name} 插件未注册"}, ensure_ascii=False)

    try:
        result = run_async_in_sync(
            plugin.execute(
                {
                    "visual_blueprint": ir,
                    "llm_config_id": "",
                    "task_mode_override": task_mode_override,
                    "task_type": task_type,
                    "language": language,
                },
                {},
            )
        )
    except Exception as e:
        logger.exception("[craft_%s] 插件执行失败", plugin_name)
        return json.dumps({"error": f"{family_label}翻译失败: {str(e)}"}, ensure_ascii=False)

    pos, neg = split_pos_neg(str(result.get("prompt", "") or ""))
    return json.dumps({
        "prompt": pos,
        "negative_prompt": neg,
        "safety_report": result.get("safety_report"),
    }, ensure_ascii=False)


class CraftAnimaPromptInput(BaseModel):
    """将创作蓝图翻译为 Anima 族提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成) / img2img(垫图编辑，tag 形态不变)")


@langchain_tool(args_schema=CraftAnimaPromptInput)
def craft_anima_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 Anima 族提示词（官方顺序 + @画师 + 外观绑定句）。

    何时调用: 用户明确要求 '转成 Anima 提示词'，或目标模型族为 Anima/SilverMoonMix。
    前提: 会话中必须有活跃的创作蓝图。
    """
    return _craft_family_prompt("blueprint_to_anima", "Anima", task_mode_override, language, task_type)


class CraftNovelaiPromptInput(BaseModel):
    """将创作蓝图翻译为 NovelAI Anime 提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成) / img2img(垫图编辑，tag 形态不变)")


@langchain_tool(args_schema=CraftNovelaiPromptInput)
def craft_novelai_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 NovelAI Anime tag 提示词（NovelAI 质量栈 + by 画师）。

    何时调用: 用户明确要求 '转成 NovelAI 提示词'，或目标模型族为 NovelAI。
    前提: 会话中必须有活跃的创作蓝图。
    """
    return _craft_family_prompt("blueprint_to_novelai", "NovelAI", task_mode_override, language, task_type)


class CraftSeedreamPromptInput(BaseModel):
    """将创作蓝图翻译为 Seedream 通用自然语言提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成段落) / img2img(Edit 指令)")


@langchain_tool(args_schema=CraftSeedreamPromptInput)
def craft_seedream_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 Seedream 通用自然语言提示词（只拿提示词，不管云参数）。

    何时调用: 用户明确要求 '转成 Seedream 提示词'，或目标为 Seedream 云端生成。
    前提: 会话中必须有活跃的创作蓝图。
    """
    return _craft_family_prompt("blueprint_to_seedream", "Seedream", task_mode_override, language, task_type)


class CraftMango3PromptInput(BaseModel):
    """将创作蓝图翻译为 Mango 3（mage 平台）提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成段落) / img2img(Edit 指令)")


@langchain_tool(args_schema=CraftMango3PromptInput)
def craft_mango3_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 Mango 3（mage 平台 mango-v3）自然语言提示词。

    何时调用: 用户明确要求 '转成 Mango 3 提示词'，或目标模型族为 Mango 3 / mango-v3 / Mage。
    前提: 会话中必须有活跃的创作蓝图。
    输出: 文本提示词 {"prompt": ..., "safety_report": ...}，不生图。
    """
    return _craft_family_prompt("blueprint_to_mango3", "Mango 3", task_mode_override, language, task_type)


class CraftGptImagePromptInput(BaseModel):
    """将创作蓝图翻译为 GPT Image 通用自然语言提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成段落) / img2img(Edit 指令)")


@langchain_tool(args_schema=CraftGptImagePromptInput)
def craft_gpt_image_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 GPT Image 通用自然语言提示词（只拿提示词，不管云参数）。

    何时调用: 用户明确要求 '转成 GPT 提示词'，或目标为 GPT Image 云端生成/编辑。
    前提: 会话中必须有活跃的创作蓝图。
    """
    return _craft_family_prompt("blueprint_to_gpt_image", "GPT Image", task_mode_override, language, task_type)


class CraftCloudmodelPromptInput(BaseModel):
    """将创作蓝图翻译为 CloudModel伞通用自然语言提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成段落) / img2img(Edit 指令)")


@langchain_tool(args_schema=CraftCloudmodelPromptInput)
def craft_cloudmodel_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 CloudModel伞通用自然语言提示词（只拿提示词，不管云参数）。

    何时调用: 用户明确要求 '转成 CloudModel/云模型通用提示词'，或目标为
      GPT Image / nano banana / seedream 等吃自然语言的云模型但未指明具体 provider。
    前提: 会话中必须有活跃的创作蓝图。
    输出: 文本提示词 {"prompt": ..., "safety_report": ...}，不生图。
    """
    return _craft_family_prompt("blueprint_to_cloud", "CloudModel", task_mode_override, language, task_type)


class CraftNanobananaPromptInput(BaseModel):
    """将创作蓝图翻译为 nano banana 通用自然语言提示词。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成段落) / img2img(Edit 指令)")


@langchain_tool(args_schema=CraftNanobananaPromptInput)
def craft_nanobanana_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 nano banana 通用自然语言提示词（只拿提示词，不管云参数）。

    何时调用: 用户明确要求 '转成 nano banana 提示词'，或目标模型族为 nano banana / banana / Gemini 系生图。
    前提: 会话中必须有活跃的创作蓝图。
    输出: 文本提示词 {"prompt": ..., "safety_report": ...}，不生图。
    """
    return _craft_family_prompt("blueprint_to_gpt_image", "nano banana", task_mode_override, language, task_type)


class CraftTsubakiPromptInput(BaseModel):
    """将创作蓝图翻译为 Tsubaki.3 提示词（入口暂未开放）。"""
    task_mode_override: str = Field(default="", description="覆盖蓝图 task_mode。空字符串表示继承蓝图设置")
    language: str = Field(default="zh", description="输出语言: zh(中文) / en(English)")
    task_type: str = Field(default="txt2img", description="提示词形态: txt2img(生成) / img2img(垫图编辑)")


@langchain_tool(args_schema=CraftTsubakiPromptInput)
def craft_tsubaki_prompt(task_mode_override: str = "", language: str = "zh", task_type: str = "txt2img") -> str:
    """将当前创作蓝图 (IR) 翻译为 Tsubaki.3 提示词。

    何时调用: 用户明确要求 '转成 Tsubaki 提示词'，或目标模型族为 Tsubaki.3/tsubaki。
    当前状态: 入口暂未开放（与 SkillRouter.GATED_FAMILIES 同步），直接返回门禁说明。
    前提: 会话中必须有活跃的创作蓝图（门禁优先于 IR 检查）。
    """
    return json.dumps({
        "error": "模型族 'tsubaki' 入口暂未开放（skill/translator 文件保留，待实测开放）。请先用 SDXL/Anima/NovelAI/Flux/CloudModel 族出提示词。"
    }, ensure_ascii=False)
