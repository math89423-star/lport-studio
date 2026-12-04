"""
Vision Blueprint · IR 构造器

负责从 LLM JSON 响应构造 VisualBlueprintIR，包含：
- JSON 解析（处理 markdown 代码块包裹）
- 字段映射与默认值填充
- Pydantic 校验
- Provenance 自动标注
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from ..schemas import (
    VisualBlueprintIR,
    Meta,
    PanoramicNarrative,
    DimensionNarrative,
    DimensionNarratives,
    FactCard,
    Subject,
    SubjectAppearance,
    SubjectPose,
    SceneFact,
    LightingFact,
    StyleFact,
    TextElement,
    Provenance,
    Safety,
    FaceGuard,
    BlurScopeGuard,
    StoryRiskGuard,
    SDXLPollutionGuard,
    ModelTargets,
)


def _extract_json(raw_text: str) -> Dict[str, Any]:
    """从 LLM 响应中提取 JSON 对象。

    处理以下情况：
    - 纯 JSON
    - markdown ```json ... ``` 代码块
    - markdown ``` ... ``` 代码块
    """
    text = raw_text.strip()

    # 尝试匹配 ```json ... ```
    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()

    # 尝试找到第一个 { 到最后一个 }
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
        source_type="image",
        task_mode=task_mode,
        language=language,
        version="1.1.0",
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        producer_node="vision_blueprint_node",
    )


def _build_narratives(data: Dict[str, Any]) -> Tuple[PanoramicNarrative, DimensionNarratives]:
    """从 LLM 数据构造全景叙事和维度叙事。"""
    pn_data = data.get("panoramic_narrative", {})
    panoramic = PanoramicNarrative(
        cn=pn_data.get("cn", ""),
        en=pn_data.get("en", ""),
    )

    dn_data = data.get("dimension_narratives", {})
    dim_names = [
        "character", "body", "clothing", "pose", "expression",
        "composition", "scene", "lighting", "object", "style", "quality", "director_notes",
        "entity_count",
    ]

    def _make_dim(name: str) -> DimensionNarrative:
        dim = dn_data.get(name, {}) or {}
        return DimensionNarrative(
            cn=dim.get("cn", "") or "",
            en=dim.get("en", "") or "",
        )

    dimensions = DimensionNarratives(**{name: _make_dim(name) for name in dim_names})

    # v1.0 兼容：模型有时把服装叙事写在旧键 outfit 下，并入 clothing（仅当 clothing 为空）。
    _outfit = dn_data.get("outfit") or {}
    if _outfit and not (dimensions.clothing.cn or dimensions.clothing.en):
        dimensions.clothing = DimensionNarrative(
            cn=_outfit.get("cn", "") or "",
            en=_outfit.get("en", "") or "",
        )

    return panoramic, dimensions


def is_thin_ir(ir) -> bool:
    """叙事空洞判定（VLM 偶发 thin 输出时触发重试；只看叙事不看事实卡）。"""
    try:
        pn = ir.panoramic_narrative
        dn = ir.dimension_narratives
        texts = [pn.cn, pn.en, dn.character.cn, dn.character.en,
                 dn.clothing.cn, dn.clothing.en]
        return not any((t or "").strip() for t in texts)
    except Exception:
        return True


def _nn_dict(d: dict) -> dict:
    """LLM-null 加固：None→""（bool/None-Optional 键原样保留），递归处理嵌套。"""
    keep_none = {"occluder_name"}
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, bool) or k in keep_none:
            out[k] = v
        elif v is None:
            out[k] = ""
        elif isinstance(v, dict):
            out[k] = _nn_dict(v)
        elif isinstance(v, list):
            out[k] = ["" if x is None else x for x in v]
        else:
            out[k] = v
    return out


def _build_fact_card(data: Dict[str, Any]) -> FactCard:
    """从 LLM 数据构造 FactCard。"""
    fc_data = _nn_dict(data.get("fact_card", {}) or {})

    subjects = []
    for s in (fc_data.get("subjects") or []):
        s = _nn_dict(s) if isinstance(s, dict) else {}
        appearance = SubjectAppearance(
            hair=s.get("appearance", {}).get("hair", ""),
            outfit=s.get("appearance", {}).get("outfit", ""),
            accessories=s.get("appearance", {}).get("accessories", []),
        )
        spose = SubjectPose(
            body_pose=s.get("pose", {}).get("body_pose", ""),
            hand_strategy=s.get("pose", {}).get("hand_strategy", ""),
        )
        subjects.append(Subject(
            id=s.get("id", f"subject_{len(subjects)}"),
            role=s.get("role", "primary"),
            position=s.get("position", ""),
            subject_type=s.get("subject_type", ""),
            face_classification=s.get("face_classification", "C"),
            face_classification_reason=s.get("face_classification_reason", ""),
            occluder_name=s.get("occluder_name"),
            back_view=s.get("back_view", False),
            visible_features=s.get("visible_features", []),
            safe_face_description_zh=s.get("safe_face_description_zh", ""),
            safe_face_description_sdxl=s.get("safe_face_description_sdxl", []),
            appearance=appearance,
            pose=spose,
            props=s.get("props", []),
        ))

    scene_data = fc_data.get("scene", {}) or {}
    scene = SceneFact(
        type=scene_data.get("type", ""),
        foreground_elements=scene_data.get("foreground_elements", []),
        midground_elements=scene_data.get("midground_elements", []),
        background_elements=scene_data.get("background_elements", []),
        focal_background=scene_data.get("focal_background", ""),
        depth_structure=scene_data.get("depth_structure", ""),
    )

    lighting_data = fc_data.get("lighting", {}) or {}
    lighting = LightingFact(
        source=lighting_data.get("source", ""),
        direction=lighting_data.get("direction", ""),
        affected_objects=lighting_data.get("affected_objects", []),
        mood=lighting_data.get("mood", ""),
        allowed_blur_targets=lighting_data.get("allowed_blur_targets", []),
    )

    style_data = fc_data.get("style", {}) or {}
    style = StyleFact(
        medium=style_data.get("medium", ""),
        rendering=style_data.get("rendering", ""),
        lineart=style_data.get("lineart", ""),
        color_palette=style_data.get("color_palette", ""),
        quality_tier=style_data.get("quality_tier", ""),
    )

    text_elements = []
    for te in (fc_data.get("text_elements") or []):
        te = _nn_dict(te) if isinstance(te, dict) else {}
        text_elements.append(TextElement(
            content=te.get("content", ""),
            location=te.get("location", ""),
            language=te.get("language", ""),
            typography=te.get("typography", ""),
            legibility=te.get("legibility", "clear"),
        ))

    return FactCard(subjects=subjects, text_elements=text_elements, scene=scene, lighting=lighting, style=style)


def _build_provenance(data: Dict[str, Any], fact_card: FactCard) -> Provenance:
    """自动标注 provenance 分桶。

    基于 Vision Node 视角：
    - visual_observed_fields: 图片中直接观察到的（大部分 fact_card 字段）
    - inferred_fields: 风格/质量等需要推断的
    - low_confidence_fields: 小物体/远景等低置信度
    """
    observed = []
    inferred = []
    low_conf = []

    fc_data = data.get("fact_card", {}) or {}
    subjects = fc_data.get("subjects") or []

    for i, s in enumerate(subjects):
        prefix = f"fact_card.subjects[{i}]"
        observed.append(f"{prefix}.face_classification")
        observed.append(f"{prefix}.position")
        observed.append(f"{prefix}.subject_type")
        if s.get("appearance", {}).get("hair"):
            observed.append(f"{prefix}.appearance.hair")
        if s.get("appearance", {}).get("outfit"):
            observed.append(f"{prefix}.appearance.outfit")
        if s.get("pose", {}).get("body_pose"):
            observed.append(f"{prefix}.pose.body_pose")
        if s.get("visible_features"):
            observed.append(f"{prefix}.visible_features")

        # 远景/小物体归入低置信度（仅当对应字段已出现在 observed 时才标记）
        if s.get("face_classification") == "C" and s.get("appearance", {}).get("hair"):
            low_conf.append(f"{prefix}.appearance.hair")
        if s.get("role") == "background_reference":
            if s.get("appearance", {}).get("hair"):
                low_conf.append(f"{prefix}.appearance.hair")
            if s.get("appearance", {}).get("outfit"):
                low_conf.append(f"{prefix}.appearance.outfit")

    # scene 字段：直接观察
    if fc_data.get("scene", {}).get("type"):
        observed.append("fact_card.scene.type")
    if fc_data.get("scene", {}).get("foreground_elements"):
        observed.append("fact_card.scene.foreground_elements")
    if fc_data.get("scene", {}).get("background_elements"):
        observed.append("fact_card.scene.background_elements")

    # lighting 字段：直接观察
    if fc_data.get("lighting", {}).get("source"):
        observed.append("fact_card.lighting.source")
    if fc_data.get("lighting", {}).get("direction"):
        observed.append("fact_card.lighting.direction")

    # style 字段：推断
    inferred.append("style.medium")
    inferred.append("style.rendering")
    inferred.append("style.quality_tier")

    text_elements = fc_data.get("text_elements") or []
    for i, te in enumerate(text_elements):
        if te.get("content"):
            observed.append(f"fact_card.text_elements[{i}].content")
        if te.get("location"):
            observed.append(f"fact_card.text_elements[{i}].location")
        # 不可读文字 → 低置信度
        if te.get("legibility") in ("partial", "unreadable"):
            low_conf.append(f"fact_card.text_elements[{i}].content")

    return Provenance(
        user_stated_fields=[],
        visual_observed_fields=observed,
        inferred_fields=inferred,
        defaulted_fields=[],
        low_confidence_fields=low_conf,
    )


def build_ir(
    raw_llm_response: str,
    task_mode: str,
    language: str,
) -> VisualBlueprintIR:
    """从 LLM 原始响应构造完整的 VisualBlueprintIR。

    Args:
        raw_llm_response: LLM 返回的原始文本（含 JSON）
        task_mode: 任务模式
        language: 输出语言

    Returns:
        校验通过的 VisualBlueprintIR 实例

    Raises:
        ValueError: JSON 解析失败或 Pydantic 校验失败
    """
    data = _extract_json(raw_llm_response)

    # 形状归一（VLM 常把 subjects 写成单数 subject 对象）：
    fc = data.get("fact_card")
    if isinstance(fc, dict) and not fc.get("subjects") and isinstance(fc.get("subject"), dict):
        fc["subjects"] = [fc.pop("subject")]

    meta = _build_meta(task_mode, language)
    panoramic, dimensions = _build_narratives(data)
    fact_card = _build_fact_card(data)
    provenance = _build_provenance(data, fact_card)
    safety = Safety()
    model_targets = ModelTargets()

    ir = VisualBlueprintIR(
        meta=meta,
        panoramic_narrative=panoramic,
        dimension_narratives=dimensions,
        fact_card=fact_card,
        provenance=provenance,
        safety=safety,
        model_targets=model_targets,
    )

    return ir
