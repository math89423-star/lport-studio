"""ContextPrep — 确定性准备 TagAligner 的输入上下文。

从 input1 (selected_loras) 和 input2 (visual_blueprint IR) 提取所有
结构化信息，包括 LoRA 约束、IR 叙事、可选词库预检索结果，组装为
TagAligner 的输入。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# ─── ContextPrep ───────────────────────────────────────────────────────

def prepare_context(
    visual_blueprint: Dict[str, Any],
    selected_loras: List[Dict[str, Any]],
    *,
    enable_glossary: bool = True,
    language: str = "zh",
    effective_task_mode: str = "general",
) -> Dict[str, Any]:
    """组装 TagAligner 的输入上下文。

    Returns a dict with:
        ir_summary: str — 结构化 IR 摘要（供 LLM 阅读）
        lora_constraints: list — 每个 LoRA 的约束信息
        hard_constraints: dict — 不可改写的内容列表
        glossary_hints: list | None — 预检索词库建议（若 enable_glossary=True）
        task_mode: str — 有效 task_mode
    """
    ir_summary = _build_ir_summary(visual_blueprint, effective_task_mode)
    lora_constraints = _extract_lora_constraints(selected_loras)
    hard_constraints = _build_hard_constraints(visual_blueprint, selected_loras)
    glossary_hints = _pre_search_glossary(ir_summary) if enable_glossary else None

    return {
        "ir_summary": ir_summary,
        "lora_constraints": lora_constraints,
        "hard_constraints": hard_constraints,
        "glossary_hints": glossary_hints,
        "task_mode": effective_task_mode,
        "language": language,
    }


# ─── IR 摘要 ──────────────────────────────────────────────────────────

def _build_ir_summary(ir: Dict[str, Any], task_mode: str) -> str:
    """将 SlimBlueprintIR v2.0 转为结构化文本摘要，供 LLM 消费。

    SlimBlueprintIR 仅含 meta + dimension_narratives + key_concepts。
    全景叙事已由 director_notes 维度替代；fact_card 已由 key_concepts 替代。
    """
    parts: List[str] = []

    dims = ir.get("dimension_narratives", {})

    # 1. 创作概要 — director_notes 承载导演级抽象信息（P0 最高优先级）
    director_notes = dims.get("director_notes", {})
    if director_notes and (director_notes.get("cn") or director_notes.get("en")):
        parts.append("## 创作概要 (Director Notes) [P0·最高优先级]")
        cn = director_notes.get("cn", "")
        en = director_notes.get("en", "")
        if cn:
            parts.append(f"CN: {cn}")
        if en:
            parts.append(f"EN: {en}")
        parts.append("")

    # 2. 维度叙事 — 15 维按固定顺序
    if dims:
        parts.append("## 维度叙事 (Dimension Narratives)")
        dim_order = [
            ("character", "角色/外观"),
            ("body", "身体特征"),
            ("clothing", "服装/装备"),
            ("pose", "姿势/动作"),
            ("expression", "表情"),
            ("composition", "构图"),
            ("scene", "场景"),
            ("lighting", "光影"),
            ("object", "物品/道具"),
            ("style", "风格"),
            ("quality", "画质"),
            ("artist", "画师"),
            ("franchise", "IP/系列"),
            ("other", "其他"),
            ("director_notes", "导演备注"),
        ]
        for key, label in dim_order:
            d = dims.get(key, {})
            cn = d.get("cn", "") if d else ""
            en = d.get("en", "") if d else ""
            if cn or en:
                parts.append(f"### {label}")
                if cn:
                    parts.append(f"CN: {cn}")
                if en:
                    parts.append(f"EN: {en}")
                parts.append("")

    # 3. 关键概念 — SlimBlueprintIR v2.0 核心字段，替代旧 fact_card
    kcs = ir.get("key_concepts", [])
    if kcs:
        parts.append("## 关键概念 (Key Concepts)")
        # 按维度分组
        by_dim: Dict[str, list] = {}
        DIM_LABEL: Dict[str, str] = {
            "character": "角色", "body": "体型", "clothing": "服装",
            "pose": "姿态", "expression": "表情", "composition": "构图",
            "scene": "场景", "lighting": "光影", "object": "道具",
            "style": "风格", "quality": "画质", "artist": "画师",
            "franchise": "IP", "other": "其他", "director_notes": "导演备注",
        }
        for kc in kcs:
            dim = kc.get("dimension", "other")
            by_dim.setdefault(dim, []).append(kc)

        for dim in dim_order:
            concepts = by_dim.get(dim[0], [])
            if not concepts:
                continue
            parts.append(f"\n### {dim[1]}")
            for c in concepts:
                cn = c.get("text_cn", "")
                en = c.get("text_en", "")
                importance = c.get("importance", "")
                source = c.get("source", "")
                layer = c.get("concept_layer", "")
                line_parts = [f"- [{importance}]"]
                if layer:
                    line_parts.append(f"[{layer}]")
                line_parts.append(cn)
                if en:
                    line_parts.append(f"(EN: {en})")
                if source:
                    line_parts.append(f"[来源:{source}]")
                parts.append(" ".join(line_parts))
    else:
        parts.append("\n## 关键概念: 无")

    # 4. Meta
    meta = ir.get("meta", {})
    parts.append(f"\n## Meta")
    parts.append(f"- source_type: {meta.get('source_type', 'unknown')}")
    parts.append(f"- task_mode: {task_mode}")

    return "\n".join(parts)


# ─── LoRA 约束提取 ────────────────────────────────────────────────────

def _extract_lora_constraints(selected_loras: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """从 selected_loras 提取每个 LoRA 的约束信息。

    按 trigger_mode 分类处理：
    - explicit: 提取 trigger（不可改写），加 concept_tags 作为概念提示
    - concept_only: 提取 concept_tags 作为激活线索
    - none: 仅提供 concept_tags 作为弱提示（若有）
    """
    constraints: List[Dict[str, Any]] = []
    for lora in selected_loras:
        info: Dict[str, Any] = {
            "filename": lora.get("filename", ""),
            "trigger_mode": lora.get("trigger_mode", "none"),
            "trigger_placement": lora.get("trigger_placement", "both"),
            "must_not_rewrite": [],
            "activation_hints": [],
            "architecture_family": lora.get("architecture_family"),
        }

        if lora.get("trigger_mode") == "explicit":
            if lora.get("primary_trigger"):
                info["must_not_rewrite"].append(lora["primary_trigger"])
            for t in lora.get("alternative_triggers", []):
                if t:
                    info["must_not_rewrite"].append(t)
            # concept_tags 作为辅助上下文（可被规范化）
            info["activation_hints"] = lora.get("concept_tags", [])

        elif lora.get("trigger_mode") == "concept_only":
            info["activation_hints"] = lora.get("concept_tags", [])

        elif lora.get("trigger_mode") == "none":
            info["activation_hints"] = lora.get("concept_tags", [])

        constraints.append(info)
    return constraints


# ─── 硬约束 ────────────────────────────────────────────────────────────

def _build_hard_constraints(
    ir: Dict[str, Any],
    selected_loras: List[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """构建不可改写内容清单 (SlimBlueprintIR v2.0)。

    v2.0: fact_card 已移除。safe_face_description_sdxl 不再可用
    (intent_blueprint 不做人脸分析)。text 硬约束从 key_concepts
    的 user_stated + core 概念推导。
    """
    # 从 key_concepts 提取用户明确声明且标记为核心的概念作为硬约束
    kcs = ir.get("key_concepts", [])
    user_stated_core: List[str] = []
    for kc in kcs:
        if kc.get("source") == "user_stated" and kc.get("importance") == "core":
            cn = kc.get("text_cn", "")
            if cn:
                user_stated_core.append(cn)

    lora_triggers: List[str] = []
    for lora in selected_loras:
        if lora.get("trigger_mode") == "explicit":
            if lora.get("primary_trigger"):
                lora_triggers.append(lora["primary_trigger"])
            for t in lora.get("alternative_triggers", []):
                if t:
                    lora_triggers.append(t)

    return {
        "safe_face_description_sdxl": [],          # SlimBlueprintIR: intent 节点不做人脸分析
        "text_elements_content": user_stated_core,  # v2.0: user_stated core 概念作为硬约束
        "lora_triggers": lora_triggers,
    }


# ─── 词库预检索 ───────────────────────────────────────────────────────

def _pre_search_glossary(ir_summary: str) -> Optional[List[Dict[str, Any]]]:
    """对 IR 中的关键概念预检索词库。

    从 IR 摘要中提取候选概念词，批量检索 glossary，
    将结果直接嵌入 prompt 上下文（不依赖 LLM tool use）。
    """
    try:
        from sdxl_assets.glossary.src.retriever import search as glossary_search
    except ImportError:
        return None

    # 从 IR 摘要中提取候选查询词
    candidate_queries = _extract_candidate_queries(ir_summary)
    if not candidate_queries:
        return None

    hints: List[Dict[str, Any]] = []
    seen_tags: set[str] = set()

    for query in candidate_queries[:12]:  # 最多 12 个查询
        results = glossary_search(query, top_k=4)
        for r in results:
            tag = r["en"]
            if tag not in seen_tags:
                seen_tags.add(tag)
                zh_raw = r.get("zh_aliases") or r.get("zh", [])
                hints.append({
                    "tag": tag,
                    "zh": r.get("zh_gloss", ", ".join(zh_raw) if isinstance(zh_raw, list) else str(zh_raw)),
                    "zh_aliases": zh_raw if isinstance(zh_raw, list) else [zh_raw],
                    "category": r.get("category", ""),
                    "subcategory": r.get("subcategory", ""),
                    "tier": r.get("tier", ""),
                    "query": query,
                })

    return hints if hints else None


def _extract_candidate_queries(ir_summary: str) -> List[str]:
    """从 IR 摘要中提取候选概念词作为 glossary 查询。

    提取策略：按维度标签提取其后的关键词。
    """
    queries: List[str] = []
    # 按章节分割，每个维度作为独立查询
    sections = ir_summary.split("### ")
    for section in sections:
        # 提取 EN: 后面的内容作为候选
        en_start = section.find("EN: ")
        if en_start >= 0:
            en_text = section[en_start + 4:]
            # 取第一行作为查询
            en_line = en_text.split("\n")[0].strip()
            if en_line and len(en_line) > 3:
                # 取前 80 字符作为查询
                queries.append(en_line[:80])
    return queries
