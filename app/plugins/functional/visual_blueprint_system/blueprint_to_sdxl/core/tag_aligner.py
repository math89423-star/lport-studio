"""TagAligner — 唯一的 LLM 调用步骤。

消费 ContextPrep 产出的上下文，加载 tag_aligner skill，
调用 LLM（带或不带 glossary），产出 SemanticPlan。
"""

from __future__ import annotations

import json as _json
import logging
from typing import Any, Dict, Optional

from .semantic_plan import SemanticPlan
from .context_prep import prepare_context

_logger = logging.getLogger(__name__)


async def run_tag_aligner(
    visual_blueprint: Dict[str, Any],
    selected_loras: list,
    *,
    llm_config: Dict[str, Any],
    skill_loader,
    llm_client,
    enable_glossary: bool = True,
    language: str = "zh",
    task_mode_override: str = "",
) -> SemanticPlan:
    """执行 TagAligner — LLM 翻译 IR 为 SemanticPlan。

    Args:
        visual_blueprint: Visual Blueprint IR dict.
        selected_loras: LoRA 列表（LoraCard 投影）。
        llm_config: LLM 配置（api_key, base_url, model 等）。
        skill_loader: SkillLoader 实例。
        llm_client: LLMClient 实例。
        enable_glossary: 是否启用词库预检索。
        language: 输出语言（zh/en）。
        task_mode_override: 覆盖 IR 的 task_mode（空=继承）。

    Returns:
        解析后的 SemanticPlan。

    Raises:
        ValueError: LLM 响应无法解析为合法 SemanticPlan。
    """
    # 1. 确定有效 task_mode
    ir_task_mode = visual_blueprint.get("meta", {}).get("task_mode", "general")
    effective_task_mode = task_mode_override.strip() if task_mode_override else ir_task_mode

    # 2. ContextPrep — 准备上下文
    ctx = prepare_context(
        visual_blueprint,
        selected_loras,
        enable_glossary=enable_glossary,
        language=language,
        effective_task_mode=effective_task_mode,
    )

    # 3. 加载 TagAligner skill
    skill_content = skill_loader.load_skill("tag_aligner", language, tier="strong")
    if skill_content is None:
        # Fallback: try without language suffix
        skill_content = skill_loader.load_skill("tag_aligner", "zh", tier="strong")
    if skill_content is None:
        raise RuntimeError("tag_aligner skill 文件未找到")
    system_prompt = skill_content.replace("{language}", language)

    # 4. 构建 user prompt（结构化上下文）
    user_prompt = _build_user_prompt(ctx)

    # 5. 调用 LLM（json_mode 强制 JSON 输出）
    _logger.info(
        "[TagAligner] 调用 LLM — task_mode=%s glossary=%s lora_count=%d",
        effective_task_mode, enable_glossary, len(selected_loras),
    )
    raw_response, truncation_info, _ = await llm_client.call_api(
        llm_config=llm_config,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        requested_max_tokens=1200,
        json_mode=True,
    )

    # 6. 解析为 SemanticPlan
    plan = _parse_response(raw_response)

    # 7. 将 hard_constraints 从上下文注入（确保 LoRA trigger 等不漏）
    _inject_hard_constraints(plan, ctx.get("hard_constraints", {}))

    return plan


def _build_user_prompt(ctx: Dict[str, Any]) -> str:
    """将 ContextPrep 产出组装为 LLM user prompt。"""
    parts: list[str] = []

    # LoRA 约束摘要
    lora_constraints = ctx.get("lora_constraints", [])
    if lora_constraints:
        parts.append("## LoRA 约束（已知约束，触发词不进你的输出，仅列在 hard_constraints）")
        for lc in lora_constraints:
            parts.append(f"\n### {lc['filename']}")
            parts.append(f"- trigger_mode: {lc['trigger_mode']}")
            parts.append(f"- trigger_placement: {lc['trigger_placement']}")
            if lc.get("must_not_rewrite"):
                parts.append(f"- **不可改写·逐字节保留**: {', '.join(lc['must_not_rewrite'])}")
            if lc.get("activation_hints"):
                parts.append(f"- 概念线索（可规范化为 tag）: {', '.join(lc['activation_hints'])}")
        parts.append("")

    # 硬约束
    hc = ctx.get("hard_constraints", {})
    if any(hc.values()):
        parts.append("## 硬约束（必须原样进入 hard_constraints 对应字段）")
        if hc.get("safe_face_description_sdxl"):
            parts.append(f"- safe_face_description_sdxl: {hc['safe_face_description_sdxl']}")
        if hc.get("text_elements_content"):
            parts.append(f"- text_elements_content: {hc['text_elements_content']}")
        if hc.get("lora_triggers"):
            parts.append(f"- lora_triggers: {hc['lora_triggers']}")
        parts.append("")

    # 词库预检索提示
    glossary_hints = ctx.get("glossary_hints")
    if glossary_hints:
        parts.append("## 词库提示（优先使用以下规范 tag，若无匹配可自行补充）")
        # 按 category 分组
        by_cat: Dict[str, list] = {}
        for h in glossary_hints:
            cat = h.get("category", "other")
            by_cat.setdefault(cat, []).append(h)
        for cat, items in by_cat.items():
            tag_list = ", ".join(h["tag"] for h in items[:8])
            parts.append(f"- {cat}: {tag_list}")
        parts.append("")

    # IR 摘要
    parts.append("## 待对齐的 Visual Blueprint IR")
    parts.append(ctx.get("ir_summary", ""))
    parts.append("")

    # Task mode
    parts.append(f"task_mode: {ctx.get('task_mode', 'general')}")

    return "\n".join(parts)


def _parse_response(raw: str) -> SemanticPlan:
    """从 LLM 原始响应解析 SemanticPlan。"""
    s = raw.strip()

    # 去除可能的 markdown 代码块
    if s.startswith("```"):
        lines = s.split("\n")
        # 去掉首行 ```json 和末行 ```
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()

    # 尝试找第一个 { 到最后一个 }
    brace_start = s.find("{")
    brace_end = s.rfind("}")
    if brace_start >= 0 and brace_end > brace_start:
        s = s[brace_start:brace_end + 1]

    try:
        data = _json.loads(s)
    except _json.JSONDecodeError as e:
        _logger.error("[TagAligner] JSON 解析失败: %s\nraw=%s", e, raw[:500])
        raise ValueError(f"TagAligner 输出无法解析为 JSON: {e}") from e

    try:
        return SemanticPlan(**data)
    except Exception as e:
        _logger.error("[TagAligner] SemanticPlan 校验失败: %s\ndata=%s", e, data)
        raise ValueError(f"SemanticPlan 校验失败: {e}") from e


def _inject_hard_constraints(plan: SemanticPlan, hc: Dict[str, Any]) -> None:
    """将 ContextPrep 提取的硬约束注入 SemanticPlan（防止 LLM 遗漏）。"""
    if hc.get("safe_face_description_sdxl"):
        plan.hard_constraints.safe_face_description_sdxl = list(hc["safe_face_description_sdxl"])
    if hc.get("text_elements_content"):
        plan.hard_constraints.text_elements_content = list(hc["text_elements_content"])
    if hc.get("lora_triggers"):
        plan.hard_constraints.lora_triggers = list(hc["lora_triggers"])
