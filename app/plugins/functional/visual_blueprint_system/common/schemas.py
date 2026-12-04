"""Visual Blueprint IR v1.3 Pydantic Schema — CANONICAL (single source of truth)

按 visual_blueprint_ir_v1.md 实现。
本文件是 VisualBlueprintIR 的唯一权威 schema 定义。
所有插件（intent_blueprint / vision_blueprint / blueprint_critic /
blueprint_to_sdxl / blueprint_to_flux / blueprint_to_cloud）均从此文件导入，
不再维护独立副本。

v1.3: KeyConcept 新增 concept_layer 三层分层。
v1.1: FactCard 新增 text_elements + typography 维度。
"""

from pydantic import BaseModel, Field, model_validator
from typing import Optional, List, Literal
import logging

_logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════
# §2 Meta
# ═══════════════════════════════════════════════════
SourceType = Literal["intent", "image"]
TaskMode = Literal[
    "general",
    "character_design",
    "composition_pose",
    "style_reference",
    "scene_environment",
    "edit_base",
    "comic",
]
Language = Literal["zh", "en"]
ProducerNode = Literal[
    "intent_blueprint_node",
    "vision_blueprint_node",
]


class Meta(BaseModel):
    source_type: SourceType
    task_mode: TaskMode = "general"
    language: Language = "zh"
    version: str = "1.2.0"
    created_at: str
    producer_node: ProducerNode


# ═══════════════════════════════════════════════════
# §3 PanoramicNarrative
# ═══════════════════════════════════════════════════
class PanoramicNarrative(BaseModel):
    cn: str = Field
    en: str = Field(default="", max_length=4000)  # v1.4: en 已废弃，仅保留向后兼容


# ═══════════════════════════════════════════════════
# §4 DimensionNarratives
# ═══════════════════════════════════════════════════
class DimensionNarrative(BaseModel):
    cn: str = ""
    en: str = Field(default="", description="[v1.2 废弃] 不再生成。仅保留向后兼容，新输出不得包含此字段")


class DimensionNarratives(BaseModel):
    """15 维叙事 + director_notes 导演备注 (SDXL_Translator_Rearchitecture_Plan §2.6).

    维度与本地词库 11 大类对齐，利好分维召回:
      character / body / clothing / pose / expression /
      composition / scene / lighting / object / style / quality /
      artist / franchise / other
    director_notes 承载导演级抽象信息（visual_premise / emotional_thesis / tension / restraint），
    不属于普通维度，不作为 key_concepts 的 dimension 值。
    """
    character: DimensionNarrative = Field(default_factory=DimensionNarrative)
    body: DimensionNarrative = Field(default_factory=DimensionNarrative)
    clothing: DimensionNarrative = Field(default_factory=DimensionNarrative)
    pose: DimensionNarrative = Field(default_factory=DimensionNarrative)
    expression: DimensionNarrative = Field(default_factory=DimensionNarrative)
    composition: DimensionNarrative = Field(default_factory=DimensionNarrative)
    scene: DimensionNarrative = Field(default_factory=DimensionNarrative)
    lighting: DimensionNarrative = Field(default_factory=DimensionNarrative)
    object: DimensionNarrative = Field(default_factory=DimensionNarrative)
    style: DimensionNarrative = Field(default_factory=DimensionNarrative)
    # [停止生成] 画质栈归各引擎 skill 自持（模型族差异大，LLM 生成只会漂成 photorealistic 之类错配）；
    # 字段保留仅为向后兼容，新链路不得填充。
    quality: DimensionNarrative = Field(default_factory=DimensionNarrative)
    artist: DimensionNarrative = Field(default_factory=DimensionNarrative)
    franchise: DimensionNarrative = Field(default_factory=DimensionNarrative)
    # [收紧] 仅收纳「确实不属于任何维度、但画面必须出现」的具体视觉元素；
    # 抽象情绪/氛围一律归 director_notes，不得进这里（垃圾桶维度是 tag 噪声主要来源）。
    other: DimensionNarrative = Field(default_factory=DimensionNarrative)
    director_notes: DimensionNarrative = Field(default_factory=DimensionNarrative)
    # [新增] 关系层：要素之间的关系（主体×光、主体×环境、情绪×构图等）。
    # 其余维度装的是「要素」，只有这一维装「要素之间」，它是 director_notes 被压成 tag 时的补偿。
    relationship: DimensionNarrative = Field(default_factory=DimensionNarrative)
    # v1.0 兼容位：vision_blueprint/规则引擎/旧测试仍读写 entity_count（单/多人）。
    # v2.0 新链路可忽略；保留避免 Rule Engine 取值崩溃。
    entity_count: DimensionNarrative = Field(default_factory=DimensionNarrative)


# ═══════════════════════════════════════════════════
# §5 FactCard
# ═══════════════════════════════════════════════════
FaceClassification = Literal["A", "B", "C"]
SubjectRole = Literal["primary", "secondary", "background_reference"]


class SubjectAppearance(BaseModel):
    hair: str = ""
    outfit: str = ""
    accessories: List[str] = Field(default_factory=list)


class SubjectPose(BaseModel):
    body_pose: str = ""
    hand_strategy: str = ""


class Subject(BaseModel):
    id: str
    role: SubjectRole
    position: str
    subject_type: str

    face_classification: FaceClassification
    face_classification_reason: str
    occluder_name: Optional[str] = None
    back_view: bool = False
    visible_features: List[str] = Field(default_factory=list)

    safe_face_description_zh: str = ""
    safe_face_description_sdxl: List[str] = Field(default_factory=list)

    appearance: SubjectAppearance = Field(default_factory=SubjectAppearance)
    pose: SubjectPose = Field(default_factory=SubjectPose)
    props: List[str] = Field(default_factory=list)


class SceneFact(BaseModel):
    type: str = ""
    foreground_elements: List[str] = Field(default_factory=list)
    midground_elements: List[str] = Field(default_factory=list)
    background_elements: List[str] = Field(default_factory=list)
    focal_background: str = ""
    depth_structure: str = ""


class LightingFact(BaseModel):
    source: str = ""
    direction: str = ""
    affected_objects: List[str] = Field(default_factory=list)
    mood: str = ""
    allowed_blur_targets: List[str] = Field(default_factory=list)


class StyleFact(BaseModel):
    medium: str = ""
    rendering: str = ""
    lineart: str = ""
    color_palette: str = ""
    quality_tier: str = ""


# §5.5 TextElement（v1.1 新增）
Legibility = Literal["clear", "partial", "unreadable"]


class TextElement(BaseModel):
    content: str = ""
    location: str = ""
    language: str = ""
    typography: str = ""
    legibility: Legibility = "clear"


class FactCard(BaseModel):
    subjects: List[Subject] = Field(default_factory=list)
    text_elements: List[TextElement] = Field(default_factory=list)
    scene: SceneFact = Field(default_factory=SceneFact)
    lighting: LightingFact = Field(default_factory=LightingFact)
    style: StyleFact = Field(default_factory=StyleFact)


# ═══════════════════════════════════════════════════
# §6 Provenance
# ═══════════════════════════════════════════════════
class Provenance(BaseModel):
    user_stated_fields: List[str] = Field(default_factory=list)
    visual_observed_fields: List[str] = Field(default_factory=list)
    inferred_fields: List[str] = Field(default_factory=list)
    defaulted_fields: List[str] = Field(default_factory=list)
    low_confidence_fields: List[str] = Field(default_factory=list)


# ═══════════════════════════════════════════════════
# §7 Safety
# ═══════════════════════════════════════════════════
SafetyStatus = Literal["pass", "warn", "fail"]


class FaceGuard(BaseModel):
    status: SafetyStatus = "pass"
    issues: List[str] = Field(default_factory=list)


class BlurScopeGuard(BaseModel):
    status: SafetyStatus = "pass"
    issues: List[str] = Field(default_factory=list)


class StoryRiskGuard(BaseModel):
    status: SafetyStatus = "pass"
    terms: List[str] = Field(default_factory=list)


class SDXLPollutionGuard(BaseModel):
    status: SafetyStatus = "pass"
    terms: List[str] = Field(default_factory=list)


class Safety(BaseModel):
    face_guard: FaceGuard = Field(default_factory=FaceGuard)
    blur_scope_guard: BlurScopeGuard = Field(default_factory=BlurScopeGuard)
    story_risk: StoryRiskGuard = Field(default_factory=StoryRiskGuard)
    sdxl_pollution_risk: SDXLPollutionGuard = Field(default_factory=SDXLPollutionGuard)


# ═══════════════════════════════════════════════════
# §8 ModelTargets
# ═══════════════════════════════════════════════════
class ModelTargets(BaseModel):
    cloud: Optional[str] = None
    flux: Optional[str] = None
    sdxl: Optional[str] = None


# ═══════════════════════════════════════════════════
# §9 KeyConcept (v1.3) — 结构化概念追踪
# ═══════════════════════════════════════════════════
KeyConceptDimension = Literal[
    "character", "body", "clothing", "pose", "expression",
    "composition", "scene", "lighting", "object", "style", "quality",
    "artist", "franchise", "other",
]
ConceptSource = Literal["user_stated", "inferred", "defaulted", "low_confidence"]
Importance = Literal["core", "important", "decorative"]
ConceptLayer = Literal[
    "hard_visual",       # 可视觉化的硬事实 — 应尽量进入 tag/carryover/ConceptUnit
    "soft_director",     # 抽象氛围/叙事命题 — 不应直接作为 canonical tag
    "assembly_guidance", # 构图策略/色彩脚本/风格约束 — 指导 PromptAssemble/renderer
]


class KeyConcept(BaseModel):
    """结构化视觉概念 — intent_blueprint 输出，供下游 coverage 追踪。

    每个概念是一个有独立 ID、来源、重要性、分层的语义单元。
    TagReviewIR / PromptAssemble 以此为 coverage contract。

    v1.3: 新增 concept_layer 三层分层 —
      - hard_visual: 可视觉化硬事实（粉发/琥珀眸/油纸伞/侧坐/画舫）
      - soft_director: 抽象氛围/叙事命题（宿命邂逅/惊艳时光/喧嚣隔绝）
      - assembly_guidance: 构图策略/色彩脚本（中心构图/暖宫灯与冷夜色对比）

    v1.2: 精简 — 移除 prompt_role / must_cover（由 importance 推导）；evidence/notes 改为条件输出。
    """
    concept_id: str = Field(description="稳定标识符，如 'kc_001'，供下游 trace 使用")
    text_cn: str = Field(description="中文理解 — 自然语言，非 Danbooru tag。必须是具体视觉描述")
    text_en: str = Field(default="", description="[v1.2 废弃] 英文锚点，不再生成，仅保留向后兼容")
    dimension: KeyConceptDimension = Field(description="概念归属的叙事维度")
    source: ConceptSource = Field(description="概念来源")
    importance: Importance = Field(description="重要性等级")
    concept_layer: ConceptLayer = Field(
        default="hard_visual",
        description="概念分层 (v1.3)。默认为 hard_visual 以兼容旧数据。"
    )
    prompt_role: str = Field(
        default="",
        description="[v1.2 废弃] 概念在下游 prompt 中的语义角色。不再生成，仅保留向后兼容"
    )
    must_cover: bool = Field(
        default=True,
        description="[v1.2 废弃] 覆盖契约。已由 importance 推导 (core→应覆盖, decorative→可丢弃)"
    )
    evidence: str = Field(
        default="",
        description="概念来源/依据的简短说明。v1.2: 仅在与 text_cn 明显不同时输出"
    )
    notes: str = Field(
        default="",
        description="可选的额外上下文。v1.2: 仅在非空时输出"
    )


# ═══════════════════════════════════════════════════
# §1 顶层结构 + §10 校验规则
# ═══════════════════════════════════════════════════
class VisualBlueprintIR(BaseModel):
    """Visual Blueprint IR v1.3 顶层模型 — 唯一权威 schema 定义。

    所有插件从此文件导入，不维护独立副本。
    """
    meta: Meta
    panoramic_narrative: PanoramicNarrative
    dimension_narratives: DimensionNarratives
    fact_card: Optional[FactCard] = None
    provenance: Provenance
    safety: Safety
    model_targets: ModelTargets = Field(default_factory=ModelTargets)
    key_concepts: List[KeyConcept] = Field(
        default_factory=list,
        description="结构化概念列表 (v1.2+)。向后兼容：空列表表示 pre-v1.2 数据。",
    )

    @model_validator(mode="after")
    def _check_key_concept_must_cover_consistency(self) -> "VisualBlueprintIR":
        """v1.3: hard_visual + user_stated + core 自动 must_cover=True.
        must_cover=True 的概念不能是 decorative."""
        for i, kc in enumerate(self.key_concepts):
            if (kc.concept_layer == "hard_visual"
                    and kc.source == "user_stated"
                    and kc.importance == "core"
                    and not kc.must_cover):
                kc.must_cover = True
            if kc.must_cover and kc.importance == "decorative":
                kc.must_cover = False
                import logging
                _logger = logging.getLogger(__name__)
                _logger.warning(
                    "[schema_recovery] key_concepts[%%d] (%%s): "
                    "must_cover=True+decorative -> must_cover=False (validator fallback)",
                    i, kc.concept_id,
                )
        return self

    @model_validator(mode="after")
    def _check_source_producer_pair(self) -> "VisualBlueprintIR":
        pairs = {
            "intent": "intent_blueprint_node",
            "image": "vision_blueprint_node",
        }
        if pairs[self.meta.source_type] != self.meta.producer_node:
            raise ValueError("source_type and producer_node mismatch")
        return self

    @model_validator(mode="after")
    def _check_fact_card_presence(self) -> "VisualBlueprintIR":
        if self.meta.source_type == "intent" and self.fact_card is not None:
            raise ValueError("Intent Node MUST set fact_card to None")
        if self.meta.source_type == "image" and self.fact_card is None:
            raise ValueError("Vision Node MUST provide non-null fact_card")
        return self

    @model_validator(mode="after")
    def _check_subject_face_classification(self) -> "VisualBlueprintIR":
        if self.fact_card is None:
            return self
        for s in self.fact_card.subjects:
            if s.face_classification == "B" and not s.occluder_name:
                raise ValueError(
                    f"Subject {s.id} is class B but occluder_name is empty"
                )
            if s.face_classification in ("A", "C") and s.occluder_name:
                raise ValueError(
                    f"Subject {s.id} class {s.face_classification} "
                    f"MUST NOT have occluder_name"
                )
        return self

    @model_validator(mode="after")
    def _check_provenance_exclusivity(self) -> "VisualBlueprintIR":
        buckets = [
            self.provenance.user_stated_fields,
            self.provenance.visual_observed_fields,
            self.provenance.inferred_fields,
            self.provenance.defaulted_fields,
        ]
        seen: dict = {}
        for i, bucket in enumerate(buckets):
            for path in list(bucket):
                if path in seen:
                    bucket.remove(path)
                    _logger.warning(
                        "Provenance dedup: %s removed from bucket[%d] (already in bucket[%d])",
                        path, i, seen[path]
                    )
                else:
                    seen[path] = i
        return self

    @model_validator(mode="after")
    def _check_low_confidence_integrity(self) -> "VisualBlueprintIR":
        lc = self.provenance.low_confidence_fields
        if len(lc) != len(set(lc)):
            dupes = sorted(set(p for p in lc if lc.count(p) > 1))
            raise ValueError(
                f"low_confidence_fields has duplicate entries: {dupes}"
            )

        source_all = (
            self.provenance.user_stated_fields
            + self.provenance.visual_observed_fields
            + self.provenance.inferred_fields
            + self.provenance.defaulted_fields
        )
        source_set = set(source_all)
        for path in lc:
            if path not in source_set:
                raise ValueError(
                    f"low_confidence_fields orphan path '{path}': "
                    f"must reference a field in one of the four source buckets"
                )
        return self

    @model_validator(mode="after")
    def _check_text_elements_integrity(self) -> "VisualBlueprintIR":
        """v1.1: text_elements 完整性校验."""
        if self.fact_card is None:
            return self
        for i, te in enumerate(self.fact_card.text_elements):
            if te.legibility == "clear" and not te.content.strip():
                raise ValueError(
                    f"text_elements[{i}]: legibility='clear' but content is empty. "
                    f"Vision Node MUST provide exact transcription for readable text."
                )
        return self


# ═══════════════════════════════════════════════════
# §11 SlimBlueprintIR (v2.0) — intent_blueprint 精简输出
# ═══════════════════════════════════════════════════
class SlimBlueprintIR(BaseModel):
    """Slim intent-only IR — meta + 15 dimension narratives + key_concepts.

    Produced by intent_blueprint for the agent system. 不包含:
    - panoramic_narrative (Agent 自行总结)
    - provenance (Agent 自行追踪来源)
    - safety (Agent 有独立 gating)
    - model_targets (从未被使用)
    - fact_card (intent 节点强制为 null, 无需携带)
    - character_anchors / franchise_* (Agent 直接调 character 工具)

    vision_blueprint 继续产出完整 VisualBlueprintIR (含 fact_card)。

    v1.2: 移除 must_cover validator — must_cover 已由 importance 推导。
    """

    meta: Meta
    dimension_narratives: DimensionNarratives
    key_concepts: List[KeyConcept] = Field(
        default_factory=list,
        description="结构化概念列表 (v1.2)。prompt_role / must_cover 已废弃。",
    )
