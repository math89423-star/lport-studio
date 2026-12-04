"""
Intent Blueprint · IR 构造器 (v3.0 structurer)

负责从 LLM JSON 响应构造 SlimBlueprintIR，包含：
- JSON 解析（处理 markdown 代码块包裹）
- 字段映射与默认值填充
- Pydantic 校验
- 15 维叙事 + key_concepts 构造

v3.0: 职责收窄为纯结构化。输入叙事文本已由前置发散节点完成。
v2.0: 移除 panoramic_narrative / provenance / safety / model_targets / asset_mentions。
这些职责已移交 Agent 系统。
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from ..schemas import (
    SlimBlueprintIR,
    Meta,
    DimensionNarrative,
    DimensionNarratives,
    KeyConcept,
    KeyConceptDimension,
)


# ─── dimension repair: director-level → 11-class mapping ───────────────

# 非法 dimension 值（来自 director-level 串扰）→ 允许 repair
_REPAIRABLE_DIMENSION_VALUES = {
    "custom", "director_notes", "art_direction_notes",
    "visual_premise", "emotional_thesis", "restraint", "tension",
}

# 直接 dimension → dimension 映射（无需通过 prompt_role 间接推断）
_DIRECT_DIMENSION_REPAIR = {}

# prompt_role → 合法 KeyConceptDimension 映射表
_PROMPT_ROLE_TO_DIMENSION = {
    "main_subject": "character",
    "appearance": "body",
    "clothing": "clothing",
    "pose_action": "pose",
    "expression_mood": "expression",
    "composition_camera": "composition",
    "scene_weather": "scene",
    "lighting_mood": "lighting",
    "style_rendering": "style",
    "detail_modifier": "object",
    "negative_constraint": "composition",
    "value_structure": "lighting",
    "color_script": "lighting",
    "focal_hierarchy": "composition",
    "spatial_staging": "scene",
    "restraint": "composition",
    "visual_theme": "composition",
    "emotional_thesis": "lighting",
    "object_interaction": "object",
}


def _repair_dimension(concept_id: str, raw: Dict[str, Any], i: int) -> Dict[str, Any]:
    """尝试修复 key_concepts 中的非法 dimension 值。

    只修复已知的 director-level 串扰值（custom / director_notes /
    visual_premise / emotional_thesis / restraint / tension）。
    无法安全映射时抛出 ValueError，不静默吞噬。

    Returns:
        (repaired_data, repair_meta) — repaired_data 是修正后的 raw dict 副本。
    """
    dim = raw.get("dimension", "")
    if dim not in _REPAIRABLE_DIMENSION_VALUES:
        # 不在可修复列表中的非法值 → 不修复，让 Pydantic 报错
        return raw

    # 优先直接映射（dimension→dimension，不依赖 prompt_role）
    direct_mapped = _DIRECT_DIMENSION_REPAIR.get(dim, "")
    if direct_mapped:
        repaired = dict(raw)
        repaired["dimension"] = direct_mapped
        existing_notes = repaired.get("notes", "") or ""
        repaired["notes"] = f"{existing_notes} [dim:{dim}→{direct_mapped}]".strip()
        return repaired

    prompt_role = raw.get("prompt_role", "")
    mapped = _PROMPT_ROLE_TO_DIMENSION.get(prompt_role, "")

    if not mapped:
        # prompt_role 为空时，用 concept_layer 推断目标 dimension
        concept_layer = raw.get("concept_layer", "")
        _layer_to_dim = {
            "assembly_guidance": "composition",
            "soft_director": "other",
            "hard_visual": "other",
        }
        mapped = _layer_to_dim.get(concept_layer, "other")

    # 验证 mapped 值在合法枚举中
    valid_dims = set(KeyConceptDimension.__args__)
    if mapped not in valid_dims:
        raise ValueError(
            f"key_concepts[{i}] ({concept_id}): 映射目标 '{mapped}' 不在 "
            f"KeyConceptDimension 枚举中。内部映射表错误。"
        )

    repaired = dict(raw)
    repaired["dimension"] = mapped

    # 记录修复 trace (v1.2: 精简格式)
    existing_notes = repaired.get("notes", "") or ""
    if existing_notes:
        repaired["notes"] = f"{existing_notes} [dim:{dim}→{mapped}]"
    else:
        repaired["notes"] = f"[dim:{dim}→{mapped}]"

    return repaired


# ─── color script misclassification repair ───────────────────────────────
# 8B 模型常将色彩脚本（color script）误分类到 other + soft_director。
# 按 skill 定义: lighting 覆盖"色彩脚本", assembly_guidance 覆盖"色彩脚本/风格约束"。

_COLOR_SCRIPT_INDICATORS = [
    "主调", "辅色", "点缀色", "主色", "配色",
    "饱和度", "冷暖", "明度", "色调", "色彩",
    "对比柔和", "对比强烈", "暖调", "冷调",
]


def _is_color_script(text_cn: str) -> bool:
    """检测 text_cn 是否为整体色彩脚本（非单一属性的颜色描述）。

    色彩脚本描述整体配色方案（主色/辅色/点缀色/饱和度/冷暖关系），
    区别于单一属性颜色（如"粉发"属于 body, "红裙"属于 clothing）。
    需命中 ≥2 个指示词以避免误判。
    """
    if not text_cn:
        return False
    score = 0
    for kw in _COLOR_SCRIPT_INDICATORS:
        if kw in text_cn:
            score += 1
    return score >= 2


def _repair_color_misclassification(
    raw: Dict[str, Any], concept_id: str = "", i: int = 0
) -> Dict[str, Any]:
    """修复色彩脚本被误分类到 other / soft_director 的问题。

    色彩脚本应:
      dimension = lighting (skill: lighting 覆盖色彩脚本)
      concept_layer = assembly_guidance (skill: assembly_guidance 覆盖色彩脚本)

    常见 8B 误分类:
      - dimension=other → lighting
      - concept_layer=soft_director → assembly_guidance
    """
    global _repair_warnings
    text_cn = raw.get("text_cn", "")

    if not _is_color_script(text_cn):
        return raw

    repaired = dict(raw)
    dim = repaired.get("dimension", "")
    layer = repaired.get("concept_layer", "")
    notes_parts = [repaired.get("notes", "") or ""]
    changed = False

    if dim == "other":
        repaired["dimension"] = "lighting"
        notes_parts.append("[dim:other→lighting]")
        changed = True

    if layer == "soft_director":
        repaired["concept_layer"] = "assembly_guidance"
        notes_parts.append("[layer:soft_director→assembly_guidance]")
        changed = True

    if changed:
        repaired["notes"] = " ".join(p for p in notes_parts if p).strip()
        _repair_warnings.append({
            "concept_id": concept_id,
            "field": "dimension+concept_layer",
            "old_dim": dim,
            "old_layer": layer,
            "new_dim": repaired.get("dimension"),
            "new_layer": repaired.get("concept_layer"),
            "reason": "color_script_misclassification_repaired",
            "severity": "warn",
        })

    return repaired


# ─── importance + must_cover 组合修复 (C6 E2E Bug Hotfix) ─────────────────

# 非法 importance 值（LLM 常输出这些非标准值）→ canonical 映射
# RULING C6-HOTFIX-Q2: support/supportive/secondary/auxiliary → important (not decorative)
#   - support 语义是"辅助但应保留的画面支撑项"，不是"装饰性可丢弃"
_IMPORTANCE_REPAIR_MAP = {
    "support": "important",        # ← HOTFIX: was "decorative"
    "supportive": "important",     # ← HOTFIX: new
    "secondary": "important",
    "auxiliary": "important",      # ← HOTFIX: was "decorative"
    "optional": "decorative",
    "background": "decorative",
    "minor": "decorative",
    "detail": "decorative",
    "supplementary": "decorative",
    "primary": "core",
    "critical": "core",
    "essential": "core",
    "key": "core",
    "major": "important",
}

# Accumulated repair warnings for audit trace (cleared per build_ir call)
_repair_warnings: list = []


def get_repair_warnings() -> list:
    """Return accumulated repair warnings and clear the buffer."""
    global _repair_warnings
    w = list(_repair_warnings)
    _repair_warnings = []
    return w


def _repair_importance_and_must_cover(
    raw: Dict[str, Any], concept_id: str = "", i: int = 0
) -> Dict[str, Any]:
    """组合修复 importance 和 must_cover 的冲突。

    RULING C6-HOTFIX-Q2: 语义化软修复，不硬阻断。

    规则:
      1. support/supportive/secondary/auxiliary → importance=important
      2. support + must_cover=True → importance=important, must_cover=True
      3. true decorative + must_cover=True + inferred/defaulted → must_cover=False
      4. decorative + must_cover=True + user_stated hard constraint → importance=important
      5. core + must_cover=False + hard_visual/user_stated → must_cover=True (existing)
    """
    global _repair_warnings
    repaired = dict(raw)
    imp = repaired.get("importance", "")
    mc = repaired.get("must_cover", False)
    source = repaired.get("source", "")
    layer = repaired.get("concept_layer", "")
    text_cn = repaired.get("text_cn", "")[:80]

    notes_parts = [repaired.get("notes", "") or ""]

    # ── Step 1: Repair non-canonical importance (v1.2: 精简 notes) ──
    valid_imp = {"core", "important", "decorative"}
    if imp not in valid_imp:
        mapped = _IMPORTANCE_REPAIR_MAP.get(imp, "decorative")
        old_imp = imp
        repaired["importance"] = mapped
        notes_parts.append(f"[imp:{old_imp}→{mapped}]")
        _repair_warnings.append({
            "concept_id": concept_id,
            "field": "importance",
            "old_value": old_imp,
            "new_value": mapped,
            "reason": "non_canonical_importance_mapped",
            "severity": "warn",
        })
        imp = mapped

    # ── Step 2: must_cover + decorative 冲突修复 (v1.2: must_cover 已废弃，精简) ──
    if mc is True and imp == "decorative":
        is_user_constraint = (
            source == "user_stated"
            or "不要" in text_cn
            or "禁止" in text_cn
            or "避免" in text_cn
            or "无" in text_cn
            or "不得" in text_cn
            or "必须" in text_cn
            or "保持" in text_cn
        )
        if is_user_constraint:
            repaired["importance"] = "important"
            notes_parts.append("[imp:decorative→important]")
            _repair_warnings.append({
                "concept_id": concept_id,
                "field": "importance",
                "old_value": "decorative",
                "new_value": "important",
                "reason": "decorative_upgraded_for_user_constraint",
                "severity": "warn",
            })
        else:
            repaired["must_cover"] = False
            _repair_warnings.append({
                "concept_id": concept_id,
                "field": "must_cover",
                "old_value": True,
                "new_value": False,
                "reason": "must_cover_false_for_decorative",
                "severity": "warn",
            })

    # ── Step 3: core + must_cover=False → must_cover=True (v1.2: 静默修复) ──
    if imp == "core" and mc is False:
        if layer == "hard_visual" and source == "user_stated":
            repaired["must_cover"] = True
            _repair_warnings.append({
                "concept_id": concept_id,
                "field": "must_cover",
                "old_value": False,
                "new_value": True,
                "reason": "must_cover_true_for_core_hard_visual",
                "severity": "info",
            })

    # ── Final: merge notes ──
    repaired["notes"] = " ".join(p for p in notes_parts if p).strip()
    return repaired


# ── Backward compatibility wrapper ──────────────────────────────────────────

def _repair_importance(raw: Dict[str, Any], concept_id: str, i: int) -> Dict[str, Any]:
    """Backward-compat wrapper — delegates to combined repair function."""
    return _repair_importance_and_must_cover(raw, concept_id, i)


def _extract_json(raw_text: str) -> Dict[str, Any]:
    """从 LLM 响应中提取 JSON 对象。

    处理以下情况：
    - 纯 JSON
    - markdown ```json ... ``` 代码块
    - markdown ``` ... ``` 代码块
    """
    text = raw_text.strip()

    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"无法解析 LLM 响应中的 JSON: {e}\n原始响应前 500 字符: {raw_text[:500]}")


def _build_meta(task_mode: str, language: str) -> Meta:
    """构造 Meta 对象。"""
    return Meta(
        source_type="intent",
        task_mode=task_mode,
        language=language,
        version="1.1.0",
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        producer_node="intent_blueprint_node",
    )


def _build_narratives(data: Dict[str, Any]) -> DimensionNarratives:
    """从 LLM 数据构造 15 维叙事（仅 DimensionNarratives，不含全景叙事）。"""
    dn_data = data.get("dimension_narratives", {})
    if not isinstance(dn_data, dict):
        dn_data = {}
    dim_names = [
        "character", "body", "clothing", "pose", "expression",
        "composition", "scene", "lighting", "object", "style", "quality",
        "artist", "franchise", "other", "director_notes",
        # 关系层（v3.4 新增）：要素之间的关系，补偿 director_notes 被压缩时的语义损失
        "relationship",
    ]

    # 向后兼容：旧数据中用 "custom" 键 → 映射到 "director_notes"
    if "custom" in dn_data and "director_notes" not in dn_data:
        dn_data = dict(dn_data)
        dn_data["director_notes"] = dn_data.pop("custom")

    def _make_dim(name: str) -> DimensionNarrative:
        dim = dn_data.get(name, {})
        if isinstance(dim, str):
            # 8B 模型常忽略 {"cn": "..."} 嵌套格式，直接输出平铺字符串。
            # 此时将字符串内容视为 cn 值，不再静默丢弃。
            return DimensionNarrative(cn=dim, en="")
        if not isinstance(dim, dict):
            dim = {}
        return DimensionNarrative(
            cn=dim.get("cn", ""),
            en=dim.get("en", ""),
        )

    narratives = DimensionNarratives(**{name: _make_dim(name) for name in dim_names})

    # ── other ↔ director_notes 去重 ──
    # 8B 模型常将 director_notes 内容同时写入 other 维度（"宁多勿少"策略副作用）。
    # 当 other.cn 与 director_notes.cn 完全相同时，清空 other.cn。
    if narratives.other.cn.strip() and narratives.other.cn.strip() == narratives.director_notes.cn.strip():
        narratives.other.cn = ""

    return narratives


def _infer_concept_layer(raw: Dict[str, Any]) -> str:
    """v1.3 backward-compat: infer concept_layer from text content.

    Heuristics (in priority order):
      1. text_cn/text_en contains assembly keywords → assembly_guidance
      2. text_cn/text_en contains soft director keywords → soft_director
      3. Default → hard_visual

    This allows pre-v1.3 LLM outputs to still produce valid IR.
    """
    text = (raw.get("text_cn", "") + " " + raw.get("text_en", "")).lower()

    _assembly_keywords = {
        "构图", "层次", "对比", "裁剪", "编排", "中心", "前景",
        "动态", "平衡", "对称", "框架", "视角", "composition",
        "layer", "contrast", "crop", "framing", "balance",
    }
    _director_keywords = {
        "感", "氛围", "梦境", "邂逅", "惊艳", "宿命", "喧嚣",
        "浪漫", "唯美", "宏大", "诗意", "静谧", "张力", "隔绝",
        "红尘", "时光", "私密", "mood", "atmosphere", "dream",
        "destiny", "fate", "romance", "poetry", "tension",
    }

    for kw in _assembly_keywords:
        if kw in text:
            return "assembly_guidance"
    for kw in _director_keywords:
        if kw in text:
            return "soft_director"
    return "hard_visual"


def _build_key_concepts(data: Dict[str, Any]) -> List[KeyConcept]:
    """从 LLM 数据构造 KeyConcept 列表。

    期望格式（LLM JSON 输出）：
      "key_concepts": [
        {
          "concept_id": "kc_001",
          "text_cn": "一位少女",
          "text_en": "a young girl",
          "dimension": "character",
          "source": "user_stated",
          "importance": "core",
          "prompt_role": "main_subject",
          "must_cover": true,
          "evidence": "用户原文: '女孩'",
          "notes": ""
        },
        ...
      ]

    Returns:
        KeyConcept 对象列表。如果数据中不存在 key_concepts 键或为空，返回空列表。

    Raises:
        ValueError: 某个概念条目无法通过 Pydantic 校验时抛出，含索引信息。
    """
    raw_concepts = data.get("key_concepts", [])
    if not raw_concepts:
        return []

    concepts = []
    for i, raw in enumerate(raw_concepts):
        # Traceable repair: 修复 director-level 串扰（custom/director_notes/...）
        repaired = _repair_dimension(raw.get("concept_id", f"kc_{i:03d}"), raw, i)
        # Traceable repair: 修复 non-canonical importance 值（support/secondary/...）
        repaired = _repair_importance(repaired, repaired.get("concept_id", f"kc_{i:03d}"), i)
        # v1.3 backward compat: infer concept_layer if LLM output doesn't have it
        if "concept_layer" not in repaired:
            repaired["concept_layer"] = _infer_concept_layer(repaired)
        # Repair: color script misclassified to other/soft_director → lighting/assembly_guidance
        repaired = _repair_color_misclassification(
            repaired, repaired.get("concept_id", f"kc_{i:03d}"), i
        )
        # Strip redundant evidence (skill: evidence 仅在与 text_cn 不同时输出)
        if repaired.get("evidence", "").strip() == repaired.get("text_cn", "").strip():
            repaired["evidence"] = ""
        try:
            concept = KeyConcept(**repaired)
            concepts.append(concept)
        except Exception as e:
            raise ValueError(
                f"key_concepts[{i}] 解析失败: {e}\n"
                f"原始数据: {json.dumps(raw, ensure_ascii=False)[:200]}"
            )
    return concepts


def build_ir(
    raw_llm_response: str,
    task_mode: str,
    language: str,
    reference_blueprint: Optional[Dict[str, Any]] = None,
) -> SlimBlueprintIR:
    """从 LLM 原始响应构造 SlimBlueprintIR (v3.0 structurer).

    Args:
        raw_llm_response: LLM 返回的原始文本（含 JSON）— LLM 已按纯结构化 skill 输出
        task_mode: 任务模式
        language: 输出语言
        reference_blueprint: 上游蓝图作为约束（保留参数兼容性，不在 IR 层合并）

    Returns:
        校验通过的 SlimBlueprintIR 实例 (meta + 15 维叙事 + key_concepts)

    Raises:
        ValueError: JSON 解析失败或 Pydantic 校验失败
    """
    data = _extract_json(raw_llm_response)

    # ── 防御性类型检查 ──
    if not isinstance(data, dict):
        raise ValueError(f"LLM JSON 解析结果不是 dict: {type(data).__name__}")

    # 修复 dimension_narratives 的类型错误
    if "dimension_narratives" in data and not isinstance(data["dimension_narratives"], dict):
        data["dimension_narratives"] = {}

    meta = _build_meta(task_mode, language)
    dimensions = _build_narratives(data)
    key_concepts = _build_key_concepts(data)

    ir = SlimBlueprintIR(
        meta=meta,
        dimension_narratives=dimensions,
        key_concepts=key_concepts,
    )

    return ir
