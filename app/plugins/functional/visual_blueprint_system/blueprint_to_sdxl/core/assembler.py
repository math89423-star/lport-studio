"""Assembler — SemanticPlan → tag 序列 → prompt.

确定性代码，不调用 LLM。按优先级排序 tag，融入 LoRA trigger，
产出 positive prompt 与 text_g / text_l 分流。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .semantic_plan import SemanticPlan

# CLIP text encoder max tokens (SDXL standard)
CLIP_TOKEN_LIMIT = 75


def assemble(
    plan: SemanticPlan,
    selected_loras: Optional[List[Dict[str, Any]]] = None,
    *,
    split_encoders: bool = False,
) -> Dict[str, str]:
    """将 SemanticPlan 组装为 prompt。

    Args:
        plan: TagAligner 产出的 SemanticPlan。
        selected_loras: LoRA 列表（注入 trigger 用）。
        split_encoders: 若 True，text_g 与 text_l 语义差异化。
            默认 False（text_g == text_l）。

    Returns:
        {
            "positive": str,        # 完整正向 prompt（合并）
            "positive_text_g": str,  # CLIP-G 正向
            "positive_text_l": str,  # CLIP-L 正向
        }
    """
    selected_loras = selected_loras or []

    # ── 1. 按优先级收集 tag ──
    tag_blocks: Dict[str, List[str]] = {
        "p0": [],  # 最高优先级（custom 约束等）
        "p1": [],  # 主体
        "p2": [],  # 场景/光影
        "p3": [],  # 风格/质量
    }

    # P0: hard_constraints (safe_face, text_elements — 不可改写，最高优先级)
    tag_blocks["p0"].extend(plan.hard_constraints.safe_face_description_sdxl)
    for te in plan.text_elements:
        if te.content:
            tag_blocks["p0"].append(te.content)
    # P0: hard_constraints fallback (text_elements_content from ContextPrep)
    tag_blocks["p0"].extend(plan.hard_constraints.text_elements_content)

    # P0: quality tags
    tag_blocks["p0"].extend(plan.quality_tags)

    # P1: main_subjects
    for subj in plan.main_subjects:
        tag_blocks["p1"].append(subj.anchor)
        tag_blocks["p1"].extend(subj.tags)

    # P1: composition (framing/viewpoint)
    comp = plan.composition
    if comp.framing:
        tag_blocks["p1"].append(comp.framing)
    if comp.viewpoint:
        tag_blocks["p1"].append(comp.viewpoint)

    # P2: scene
    scene = plan.scene
    if scene.location:
        tag_blocks["p2"].append(scene.location)
    if scene.time:
        tag_blocks["p2"].append(scene.time)
    tag_blocks["p2"].extend(scene.atmosphere)
    tag_blocks["p2"].extend(scene.props)

    # P2: lighting
    lighting = plan.lighting
    if lighting.primary:
        tag_blocks["p2"].append(lighting.primary)
    if lighting.quality:
        tag_blocks["p2"].append(lighting.quality)
    tag_blocks["p2"].extend(lighting.effects)

    # P3: style
    style = plan.style
    if style.medium:
        tag_blocks["p3"].append(style.medium)
    if style.rendering:
        tag_blocks["p3"].append(style.rendering)
    if style.lineart:
        tag_blocks["p3"].append(style.lineart)
    if style.color_palette:
        tag_blocks["p3"].append(style.color_palette)

    # P3: composition arrangement
    if comp.arrangement:
        tag_blocks["p3"].append(comp.arrangement)

    # ── 2. 合并 tag 序列（去重，保持优先级顺序）──
    seen: set[str] = set()
    ordered_tags: List[str] = []
    for prio in ["p0", "p1", "p2", "p3"]:
        for tag in tag_blocks[prio]:
            key = tag.lower().strip()
            if key and key not in seen:
                seen.add(key)
                ordered_tags.append(tag)

    # ── 3. 拼接为基础 prompt ──
    base_prompt = ", ".join(ordered_tags)

    # ── 4. LoRA trigger 注入 ──
    lora_g: List[str] = []
    lora_l: List[str] = []
    lora_both: List[str] = []

    for lora in selected_loras:
        if lora.get("trigger_mode") != "explicit":
            continue
        triggers: List[str] = []
        if lora.get("primary_trigger"):
            triggers.append(lora["primary_trigger"])
        triggers.extend(lora.get("alternative_triggers", []))

        placement = lora.get("trigger_placement", "both")
        for t in triggers:
            if not t:
                continue
            if placement == "text_g":
                lora_g.append(t)
            elif placement == "text_l":
                lora_l.append(t)
            else:
                lora_both.append(t)

    # ── 5. 构建 text_g / text_l ──
    # 默认：text_g == text_l == base_prompt + all triggers
    # split_encoders=True 时：text_g 侧重全局语义（场景/风格），text_l 侧重局部（主体）
    lora_g_all = lora_g + lora_both
    lora_l_all = lora_l + lora_both

    if split_encoders:
        # experimental: 语义分流
        tags_g = _collect_global_tags(ordered_tags, plan) + lora_g_all
        tags_l = _collect_local_tags(ordered_tags, plan) + lora_l_all
        positive_text_g = ", ".join(tags_g) if tags_g else base_prompt
        positive_text_l = ", ".join(tags_l) if tags_l else base_prompt
    else:
        trigger_str_g = ", ".join(lora_g_all) if lora_g_all else ""
        trigger_str_l = ", ".join(lora_l_all) if lora_l_all else ""
        positive_text_g = _join_parts(base_prompt, trigger_str_g)
        positive_text_l = _join_parts(base_prompt, trigger_str_l)

    # ── 6. 完整 positive（合并）──
    positive = positive_text_g  # 默认 text_g 即完整 prompt

    return {
        "positive": positive,
        "positive_text_g": positive_text_g,
        "positive_text_l": positive_text_l,
    }


def _join_parts(base: str, extra: str) -> str:
    if not extra:
        return base
    if not base:
        return extra
    return extra + ", " + base  # trigger 前置于 prompt


def _collect_global_tags(tags: List[str], plan: SemanticPlan) -> List[str]:
    """提取全局语义 tag（场景/光影/风格/构图）→ text_g。"""
    global_keys: set[str] = set()
    for field in [
        plan.scene.location, plan.scene.time,
        plan.lighting.primary, plan.lighting.quality,
        plan.style.medium, plan.style.rendering, plan.style.lineart, plan.style.color_palette,
        plan.composition.viewpoint, plan.composition.framing, plan.composition.arrangement,
    ]:
        if field:
            global_keys.add(field.lower().strip())
    global_keys.update(t.lower().strip() for t in plan.scene.atmosphere)
    global_keys.update(t.lower().strip() for t in plan.scene.props)
    global_keys.update(t.lower().strip() for t in plan.lighting.effects)
    global_keys.update(t.lower().strip() for t in plan.quality_tags)
    return [t for t in tags if t.lower().strip() in global_keys]


def _collect_local_tags(tags: List[str], plan: SemanticPlan) -> List[str]:
    """提取局部细节 tag（主体/特征）→ text_l。"""
    local_keys: set[str] = set()
    for subj in plan.main_subjects:
        local_keys.add(subj.anchor.lower().strip())
        local_keys.update(t.lower().strip() for t in subj.tags)
    return [t for t in tags if t.lower().strip() in local_keys]
