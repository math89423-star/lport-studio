# backend/app/services/ai/copilot/schema_converter.py
"""
SchemaConverter - Schema 转换层
 
职责:
- 统一管理 LLM 输出 schema 定义（EightDimensionsOutput）
- 统一管理 schema 转换逻辑（LLM 输出 → dimensions 格式）
- 消除 refiner.py、sdxl_ingester.py 对 expander.py 的循环依赖
 
v3.0 Pass B-1 改造:
  - EightDimensionsOutput 新增 user_stated_fields 字段（LLM 自报用户原话命中的字段路径）
  - SchemaConverter.convert_to_dimensions 改造 Provenance 判定为三层优先级：
    ① LLM 自报（最高）② 空值 llm_default ③ Python 字符串匹配 fallback ④ llm_inferred
  - 修复 BUG-202：Python 字符串匹配的双语漏报/虚高问题，由 LLM 自报优先解决
"""
 
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
 
 
# ============================================
# Pydantic Schema for LLM Output
# ============================================
 
class EntityCountOutput(BaseModel):
    tag: str = Field(description="solo/1girl/1boy/2girls/1girl_1boy/multiple_girls/crowd")
    explicit_characters: Optional[list[str]] = Field(default=None, description="明确的角色名列表")
    narrative_cn: str = Field(description="中文叙述短句，如'画面中只有一位女性角色'")
    narrative_en: str = Field(description="英文叙述短句，如'a solo female character'")
 
class ModificationOutput(BaseModel):
    """改造指令（双语输出）"""
    target: str = Field(description="改造目标: outfit/hair/expression/pose/accessory/setting/other")
    content_cn: str = Field(description="中文自然语言描述，如'穿女仆装'")
    content_semantic: str = Field(description="英文规范化表达，如'maid dress' 或 'wearing maid outfit'")
 
class CharacterOutput(BaseModel):
    anchor_mode: str = Field(description="lora_anchored/model_native/described/reference_anchored")
    anchored_identity: Optional[str] = Field(default=None, description="角色名称，如'雷电将军'")
    modifications: list[ModificationOutput] = Field(default_factory=list, description="改造指令列表（双语）")
    expression_primary: str = Field(default="smile", description="英文表情，如'calm_dignified'")
    expression_primary_cn: str = Field(default="微笑", description="中文表情，如'冷峻威严'")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class CompositionOutput(BaseModel):
    shot_type: str = Field(default="medium", description="英文镜头类型: full_body/medium/bust/close_up")
    shot_type_cn: str = Field(default="中景", description="中文镜头类型: 全身/中景/半身/特写")
    camera_angle: str = Field(default="eye_level", description="相机角度: eye_level/low/high")
    aspect_ratio: str = Field(default="portrait_3_4", description="画幅比例")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class PoseOutput(BaseModel):
    static_pose: str = Field(default="standing", description="英文静态姿势，如'sitting'")
    static_pose_cn: str = Field(default="站立", description="中文静态姿势，如'坐着'")
    hand_strategy: str = Field(default="arms_at_sides", description="手部策略")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class OutfitOutput(BaseModel):
    type: str = Field(description="英文服装类型，如'maid_outfit'")
    type_cn: Optional[str] = Field(default=None, description="中文服装类型，如'女仆装'")
    exposure_level: str = Field(default="standard", description="暴露程度: modest/standard/revealing")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class SceneOutput(BaseModel):
    background: str = Field(description="英文背景描述，如'classroom interior'")
    background_cn: Optional[str] = Field(default=None, description="中文背景描述")
    atmosphere: str = Field(description="英文氛围")
    atmosphere_cn: Optional[str] = Field(default=None, description="中文氛围")
    props: list[str] = Field(default_factory=list, description="道具列表")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class LightingOutput(BaseModel):
    time: str = Field(default="afternoon", description="时间: morning/afternoon/evening/night")
    time_cn: str = Field(default="午后", description="中文时间")
    direction: str = Field(description="英文光线方向")
    direction_cn: Optional[str] = Field(default=None, description="中文光线方向")
    mood: str = Field(description="英文光影氛围")
    mood_cn: Optional[str] = Field(default=None, description="中文光影氛围")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class StyleOutput(BaseModel):
    medium: str = Field(default="digital painting", description="英文媒介")
    medium_cn: str = Field(default="数字绘画", description="中文媒介")
    art_movement: str = Field(default="anime", description="艺术流派")
    skill_hints: list[str] = Field(default_factory=list, description="技法提示")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
class CustomOutput(BaseModel):
    """自定义维度（xp/癖好/约束）"""
    preferences: list[str] = Field(default_factory=list, description="用户偏好列表")
    constraints: list[str] = Field(default_factory=list, description="硬性约束列表")
    meta_requirements: list[str] = Field(default_factory=list, description="元要求列表")
    narrative_cn: str = Field(description="中文叙述短句")
    narrative_en: str = Field(description="英文叙述短句")
 
 
class EightDimensionsOutput(BaseModel):
    """LLM 输出的八维数据 + 全景叙事 + user_stated_fields 自报。
 
    v3.0 Pass B-1 新增 user_stated_fields 字段（LLM 自报用户原话命中）。
    v3 起不再含引擎语言层（sdxl_direct_prompt 已废弃，改由 Stage 2 LLM 翻译）。
    """
    panoramic_narrative_cn: str = Field(description="150-300字中文全景叙事")
    panoramic_narrative_en: str = Field(description="对应英文翻译")
    entity_count: EntityCountOutput
    character: CharacterOutput
    composition: CompositionOutput
    pose: PoseOutput
    outfit: OutfitOutput
    scene: SceneOutput
    lighting: LightingOutput
    style: StyleOutput
    custom: CustomOutput
 
    # 🆕 v3.0 Pass B-1: LLM 自报的 user_stated 字段路径列表
    user_stated_fields: list[str] = Field(
        default_factory=list,
        description=(
            "用户原话中明确出现的字段路径列表。"
            "格式：['character.anchored_identity', 'outfit.type_cn', 'lighting.time_cn']。"
            "判定标准（严格）："
            "① 用户原话中必须有直接对应的词（同义词不算）；"
            "② 词长 ≥ 2 字（单字如\"光\"不算）；"
            "③ 对应字段填的值必须直接来自用户原话；"
            "④ 空列表表示本次填充全部为推断，下游会兜底。"
            "下游 Diff-Approval 依赖此字段判断\"画师意图硬约束\"。"
            "铁律：宁可漏报，不可虚高。"
        )
    )
 
    reasoning: str = Field(description="推理过程说明")
 
    def __init__(self, **data: Any):
        # LLM 有时把八维数据嵌套在 "dimensions" 里，自动展平
        if "dimensions" in data and "entity_count" not in data:
            dims = data.pop("dimensions")
            if isinstance(dims, dict):
                data.update(dims)
        # LLM 有时给每个维度多包一层 "values"，自动展平
        dim_keys = [
            "entity_count", "character", "composition", "pose",
            "outfit", "scene", "lighting", "style", "custom",
        ]
        for dk in dim_keys:
            if dk in data and isinstance(data[dk], dict) and "values" in data[dk]:
                inner = data[dk]["values"]
                if isinstance(inner, dict):
                    data[dk] = inner
 
        # 🆕 v3.0 Pass B-1: 兼容老 LLM 漏吐 user_stated_fields 的情况
        if "user_stated_fields" not in data:
            data["user_stated_fields"] = []
 
        super().__init__(**data)
 
 
# ============================================
# Schema 转换器（v3.0 Pass B-1 重构）
# ============================================
 
class SchemaConverter:
    """Schema 转换器 - 统一管理 LLM 输出到 dimensions 的转换逻辑"""
 
    @staticmethod
    def convert_to_dimensions(llm_output: EightDimensionsOutput, user_text: str) -> Dict[str, Any]:
        """将 LLM 输出转换为 dimensions 格式。
 
        v3.0 Pass B-1 改造：Provenance 判定采用三层优先级
        ① LLM 自报 user_stated_fields（最可靠）
        ② 空值 → llm_default
        ③ Python 字符串匹配 fallback（双语，保留以防 LLM 漏报）
        ④ 默认 llm_inferred
        """
        # 🆕 解析 LLM 自报的 user_stated_fields（fallback 到空集合）
        user_stated_fields = set(getattr(llm_output, 'user_stated_fields', []) or [])
 
        user_text_lower = user_text.lower()
 
        def get_provenance(field_path: str, field_value: Any, field_value_cn: Any = None) -> str:
            """分层级 Provenance 判定。
 
            Args:
                field_path: 完整字段路径，如 "character.anchored_identity"
                field_value: 字段英文值
                field_value_cn: 字段中文值（可选）
 
            Returns:
                provenance 标签字符串
            """
            # ========================================
            # 优先级 1：LLM 自报（信任 LLM 的判断）
            # ========================================
            if field_path in user_stated_fields:
                return "user_stated"
 
            # ========================================
            # 优先级 2：空值标记
            # ========================================
            if not field_value:
                return "llm_default"
 
            # ========================================
            # 优先级 3：Python 字符串匹配 fallback
            # （LLM 漏报时的兜底，保留原双语匹配逻辑）
            # ========================================
            if str(field_value).lower() in user_text_lower:
                return "user_stated"
            if field_value_cn and str(field_value_cn) in user_text_lower:
                return "user_stated"
 
            # ========================================
            # 优先级 4：默认推断
            # ========================================
            return "llm_inferred"
 
        # ============ 维度转换（每处调用 get_provenance 都传入 field_path）============
        return {
            "entity_count": {
                "values": {
                    "tag": llm_output.entity_count.tag,
                    "explicit_characters": llm_output.entity_count.explicit_characters,
                    "narrative_cn": llm_output.entity_count.narrative_cn,
                    "narrative_en": llm_output.entity_count.narrative_en
                },
                "provenance": {
                    "tag": get_provenance(
                        "entity_count.tag",
                        llm_output.entity_count.tag
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "character": {
                "values": {
                    "anchor_mode": llm_output.character.anchor_mode,
                    "anchored_identity": llm_output.character.anchored_identity,
                    "modifications": [
                        {
                            "target": mod.target,
                            "content_cn": mod.content_cn,
                            "content_semantic": mod.content_semantic
                        }
                        for mod in llm_output.character.modifications
                    ],
                    "expression": {
                        "primary": llm_output.character.expression_primary,
                        "primary_cn": llm_output.character.expression_primary_cn
                    },
                    "narrative_cn": llm_output.character.narrative_cn,
                    "narrative_en": llm_output.character.narrative_en
                },
                "provenance": {
                    "anchor_mode": get_provenance(
                        "character.anchor_mode",
                        llm_output.character.anchor_mode
                    ),
                    "anchored_identity": get_provenance(
                        "character.anchored_identity",
                        llm_output.character.anchored_identity
                    ),
                    "modifications": (
                        "user_stated"
                        if llm_output.character.modifications
                        else "llm_default"
                    ),
                    "expression_primary": get_provenance(
                        "character.expression_primary",
                        llm_output.character.expression_primary,
                        llm_output.character.expression_primary_cn
                    ),
                    "expression_primary_cn": get_provenance(
                        "character.expression_primary_cn",
                        llm_output.character.expression_primary_cn
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "composition": {
                "values": {
                    "shot_type": llm_output.composition.shot_type,
                    "shot_type_cn": llm_output.composition.shot_type_cn,
                    "camera_angle": llm_output.composition.camera_angle,
                    "aspect_ratio": llm_output.composition.aspect_ratio,
                    "narrative_cn": llm_output.composition.narrative_cn,
                    "narrative_en": llm_output.composition.narrative_en
                },
                "provenance": {
                    "shot_type": get_provenance(
                        "composition.shot_type",
                        llm_output.composition.shot_type,
                        llm_output.composition.shot_type_cn
                    ),
                    "shot_type_cn": get_provenance(
                        "composition.shot_type_cn",
                        llm_output.composition.shot_type_cn
                    ),
                    "camera_angle": get_provenance(
                        "composition.camera_angle",
                        llm_output.composition.camera_angle
                    ),
                    "aspect_ratio": get_provenance(
                        "composition.aspect_ratio",
                        llm_output.composition.aspect_ratio
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "pose": {
                "values": {
                    "static_pose": llm_output.pose.static_pose,
                    "static_pose_cn": llm_output.pose.static_pose_cn,
                    "hand_strategy": llm_output.pose.hand_strategy,
                    "narrative_cn": llm_output.pose.narrative_cn,
                    "narrative_en": llm_output.pose.narrative_en
                },
                "provenance": {
                    "static_pose": get_provenance(
                        "pose.static_pose",
                        llm_output.pose.static_pose,
                        llm_output.pose.static_pose_cn
                    ),
                    "static_pose_cn": get_provenance(
                        "pose.static_pose_cn",
                        llm_output.pose.static_pose_cn
                    ),
                    "hand_strategy": get_provenance(
                        "pose.hand_strategy",
                        llm_output.pose.hand_strategy
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "outfit": {
                "values": {
                    "type": llm_output.outfit.type,
                    "type_cn": llm_output.outfit.type_cn,
                    "exposure_level": llm_output.outfit.exposure_level,
                    "narrative_cn": llm_output.outfit.narrative_cn,
                    "narrative_en": llm_output.outfit.narrative_en
                },
                "provenance": {
                    "type": get_provenance(
                        "outfit.type",
                        llm_output.outfit.type,
                        llm_output.outfit.type_cn
                    ),
                    "type_cn": get_provenance(
                        "outfit.type_cn",
                        llm_output.outfit.type_cn
                    ),
                    "exposure_level": get_provenance(
                        "outfit.exposure_level",
                        llm_output.outfit.exposure_level
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "scene": {
                "values": {
                    "background": llm_output.scene.background,
                    "background_cn": llm_output.scene.background_cn,
                    "atmosphere": llm_output.scene.atmosphere,
                    "atmosphere_cn": llm_output.scene.atmosphere_cn,
                    "props": llm_output.scene.props,
                    "narrative_cn": llm_output.scene.narrative_cn,
                    "narrative_en": llm_output.scene.narrative_en
                },
                "provenance": {
                    "background": get_provenance(
                        "scene.background",
                        llm_output.scene.background,
                        llm_output.scene.background_cn
                    ),
                    "background_cn": get_provenance(
                        "scene.background_cn",
                        llm_output.scene.background_cn
                    ),
                    "atmosphere": get_provenance(
                        "scene.atmosphere",
                        llm_output.scene.atmosphere,
                        llm_output.scene.atmosphere_cn
                    ),
                    "atmosphere_cn": get_provenance(
                        "scene.atmosphere_cn",
                        llm_output.scene.atmosphere_cn
                    ),
                    "props": (
                        "user_stated"
                        if "scene.props" in user_stated_fields
                        else "llm_inferred"
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "lighting": {
                "values": {
                    "time": llm_output.lighting.time,
                    "time_cn": llm_output.lighting.time_cn,
                    "direction": llm_output.lighting.direction,
                    "direction_cn": llm_output.lighting.direction_cn,
                    "mood": llm_output.lighting.mood,
                    "mood_cn": llm_output.lighting.mood_cn,
                    "narrative_cn": llm_output.lighting.narrative_cn,
                    "narrative_en": llm_output.lighting.narrative_en
                },
                "provenance": {
                    "time": get_provenance(
                        "lighting.time",
                        llm_output.lighting.time,
                        llm_output.lighting.time_cn
                    ),
                    "time_cn": get_provenance(
                        "lighting.time_cn",
                        llm_output.lighting.time_cn
                    ),
                    "direction": get_provenance(
                        "lighting.direction",
                        llm_output.lighting.direction,
                        llm_output.lighting.direction_cn
                    ),
                    "direction_cn": get_provenance(
                        "lighting.direction_cn",
                        llm_output.lighting.direction_cn
                    ),
                    "mood": get_provenance(
                        "lighting.mood",
                        llm_output.lighting.mood,
                        llm_output.lighting.mood_cn
                    ),
                    "mood_cn": get_provenance(
                        "lighting.mood_cn",
                        llm_output.lighting.mood_cn
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "style": {
                "values": {
                    "medium": llm_output.style.medium,
                    "medium_cn": llm_output.style.medium_cn,
                    "art_movement": llm_output.style.art_movement,
                    "skill_hints": llm_output.style.skill_hints,
                    "narrative_cn": llm_output.style.narrative_cn,
                    "narrative_en": llm_output.style.narrative_en
                },
                "provenance": {
                    "medium": get_provenance(
                        "style.medium",
                        llm_output.style.medium,
                        llm_output.style.medium_cn
                    ),
                    "medium_cn": get_provenance(
                        "style.medium_cn",
                        llm_output.style.medium_cn
                    ),
                    "art_movement": get_provenance(
                        "style.art_movement",
                        llm_output.style.art_movement
                    ),
                    "skill_hints": (
                        "user_stated"
                        if (
                            "style.skill_hints" in user_stated_fields
                            or (llm_output.style.skill_hints and any(
                                h.lower() in user_text_lower for h in llm_output.style.skill_hints
                            ))
                        )
                        else "llm_inferred"
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            },
            "custom": {
                "values": {
                    "preferences": llm_output.custom.preferences,
                    "constraints": llm_output.custom.constraints,
                    "meta_requirements": llm_output.custom.meta_requirements,
                    "narrative_cn": llm_output.custom.narrative_cn,
                    "narrative_en": llm_output.custom.narrative_en
                },
                "provenance": {
                    "preferences": (
                        "user_stated"
                        if (
                            "custom.preferences" in user_stated_fields
                            or llm_output.custom.preferences
                        )
                        else "llm_default"
                    ),
                    "constraints": (
                        "user_stated"
                        if (
                            "custom.constraints" in user_stated_fields
                            or llm_output.custom.constraints
                        )
                        else "llm_default"
                    ),
                    "meta_requirements": (
                        "user_stated"
                        if (
                            "custom.meta_requirements" in user_stated_fields
                            or llm_output.custom.meta_requirements
                        )
                        else "llm_default"
                    ),
                    "narrative": "llm_extracted_from_narrative"
                },
                "precision_pins": [],
                "reasoning": None
            }
        }
