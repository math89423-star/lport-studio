"""SemanticPlan — TagAligner 的结构化输出契约。

这是 LLM 唯一一次调用的产出格式，后续 Assembler / Linter / TokenChunker
全部消费此结构，不再调用 LLM。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ─── Sub-models ───────────────────────────────────────────────────────

class SubjectSpec(BaseModel):
    """单个主体的标签规格"""
    anchor: str = Field(default="", description="主体锚点描述，用于后续 chunk 重复")
    tags: List[str] = Field(default_factory=list, description="主体标签序列（特征→外观→装备）")
    count: int = Field(default=1, description="该类型主体数量")


class CompositionSpec(BaseModel):
    """构图标签"""
    viewpoint: str = Field(default="", description="视角 (from above / from below / from side / ...)")
    framing: str = Field(default="", description="取景 (full body / upper body / close-up / ...)")
    arrangement: str = Field(default="", description="排列 (solo / group / symmetrical / ...)")


class SceneSpec(BaseModel):
    """场景标签"""
    location: str = Field(default="", description="地点 (outdoors / classroom / beach / ...)")
    time: str = Field(default="", description="时间 (day / night / sunset / ...)")
    atmosphere: List[str] = Field(default_factory=list, description="氛围 (rain / fog / cherry blossoms / ...)")
    props: List[str] = Field(default_factory=list, description="场景道具")


class LightingSpec(BaseModel):
    """光影标签"""
    primary: str = Field(default="", description="主光源 (sunlight / moonlight / neon lights / ...)")
    quality: str = Field(default="", description="光质 (soft lighting / harsh lighting / cinematic / ...)")
    effects: List[str] = Field(default_factory=list, description="光效 (god rays / rim lighting / lens flare / ...)")


class StyleSpec(BaseModel):
    """风格标签"""
    medium: str = Field(default="", description="媒介 (anime style / watercolor / oil painting / ...)")
    rendering: str = Field(default="", description="渲染 (flat color / cel shading / realistic / ...)")
    lineart: str = Field(default="", description="线稿 (thick lines / thin lines / no lines / ...)")
    color_palette: str = Field(default="", description="色彩 (vivid colors / muted colors / monochrome / ...)")


class TextElementSpec(BaseModel):
    """图上文字（硬数据，不得改写）"""
    content: str = Field(default="", description="文字内容，逐字保留")
    location: str = Field(default="", description="文字位置")
    typography: str = Field(default="", description="字体/风格描述")
    legibility: str = Field(default="clear", description="清晰度要求")


class HardConstraints(BaseModel):
    """不可改写的约束"""
    safe_face_description_sdxl: List[str] = Field(
        default_factory=list,
        description="safe_face_description_sdxl 原样保留列表"
    )
    text_elements_content: List[str] = Field(
        default_factory=list,
        description="text_elements.content 逐字保留列表"
    )
    lora_triggers: List[str] = Field(
        default_factory=list,
        description="LoRA 触发词列表（逐字节保留，不翻译/不加权）"
    )
    must_not_include: List[str] = Field(
        default_factory=list,
        description="必须排除的词（危险词根、与意图冲突的标签等）"
    )


class PrioritySummary(BaseModel):
    """优先级摘要 — 供 Assembler 排序使用"""
    p0_highest: List[str] = Field(default_factory=list, description="P0 最高优先级 (custom 约束、LoRA trigger)")
    p1_primary: List[str] = Field(default_factory=list, description="P1 主体描述")
    p2_context: List[str] = Field(default_factory=list, description="P2 场景/光影/氛围")
    p3_enhancement: List[str] = Field(default_factory=list, description="P3 风格/质量/特效")


# ─── SemanticPlan ──────────────────────────────────────────────────────

class SemanticPlan(BaseModel):
    """TagAligner 产出的完整语义标签计划。

    LLM 调用一次产出此结构，后续 Assembler / Linter / TokenChunker 全部消费它。
    """

    main_subjects: List[SubjectSpec] = Field(
        default_factory=list,
        description="主体列表（按画面重要性排序）"
    )
    composition: CompositionSpec = Field(
        default_factory=CompositionSpec,
        description="构图"
    )
    scene: SceneSpec = Field(
        default_factory=SceneSpec,
        description="场景"
    )
    lighting: LightingSpec = Field(
        default_factory=LightingSpec,
        description="光影"
    )
    style: StyleSpec = Field(
        default_factory=StyleSpec,
        description="风格"
    )
    text_elements: List[TextElementSpec] = Field(
        default_factory=list,
        description="图上文字（硬数据）"
    )
    hard_constraints: HardConstraints = Field(
        default_factory=HardConstraints,
        description="不可改写约束"
    )
    priority_summary: PrioritySummary = Field(
        default_factory=PrioritySummary,
        description="优先级摘要"
    )

    quality_tags: List[str] = Field(
        default_factory=list,
        description="画质标签 (masterpiece, highres, ...)"
    )
    negative_tags: List[str] = Field(
        default_factory=list,
        description="负向标签建议（由 LLM 基于 task_mode 推断，供 NegativeBuilder 参考）"
    )
