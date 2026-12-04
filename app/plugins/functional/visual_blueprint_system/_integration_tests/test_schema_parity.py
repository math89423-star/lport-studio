"""Schema 副本一致性交叉验证

验证 5 份 schemas.py 副本的 IR Pydantic 模型两两一致。
按 visual_blueprint_system_plan.md §13.3 要求。
"""

import itertools
from pathlib import Path

import pytest
from pydantic import BaseModel

PACKAGES = [
    "intent_blueprint",
    "vision_blueprint",
    "blueprint_to_cloud",
    "blueprint_to_flux",
    "blueprint_to_sdxl",
]


def _load_ir_model(pkg: str):
    """动态加载指定 plugin 包内的 VisualBlueprintIR 模型。"""
    import importlib

    mod = importlib.import_module(f"app.plugins.functional.visual_blueprint_system.{pkg}.schemas")
    return mod.VisualBlueprintIR


def _normalize_annotation(ann) -> str:
    """将 annotation 规范化为可比较的字符串。

    由于 5 份 schemas.py 副本各自独立，class 全限定名中的 module 路径不同。
    此处通过比对结构（字段名+子字段 annotation）来判断语义等价，而不是直接
    比较 class 的全限定字符串。
    """
    origin = getattr(ann, "__origin__", None)
    if origin is not None:
        # Generic type like List[str], Optional[str], Dict[str, Any]
        args = getattr(ann, "__args__", ())
        args_normalized = ",".join(_normalize_annotation(a) for a in args)
        origin_name = getattr(origin, "__name__", str(origin))
        return f"{origin_name}[{args_normalized}]"

    if isinstance(ann, type):
        if issubclass(ann, BaseModel):
            # 用 model_fields 的 key + annotation 来描述结构
            fields_desc = []
            for fname, finfo in sorted(ann.model_fields.items()):
                fields_desc.append(f"{fname}:{_normalize_annotation(finfo.annotation)}")
            return f"{{{ann.__name__}({';'.join(fields_desc)})}}"
        else:
            return ann.__name__

    return str(ann)


# =============================================================================
# 所有 package 可加载
# =============================================================================

@pytest.mark.parametrize("pkg", PACKAGES)
def test_schema_module_loadable(pkg: str):
    mod = __import__(f"app.plugins.functional.visual_blueprint_system.{pkg}.schemas", fromlist=["VisualBlueprintIR"])
    assert hasattr(mod, "VisualBlueprintIR")


# =============================================================================
# 字段名集合两两一致
# =============================================================================

def test_all_schema_field_names_identical():
    models = {pkg: _load_ir_model(pkg) for pkg in PACKAGES}
    ref_pkg = PACKAGES[0]
    ref_fields = set(models[ref_pkg].model_fields.keys())

    for pkg in PACKAGES[1:]:
        cur_fields = set(models[pkg].model_fields.keys())
        missing = ref_fields - cur_fields
        extra = cur_fields - ref_fields
        assert not missing, f"{pkg} 缺少字段: {missing}"
        assert not extra, f"{pkg} 多余字段: {extra}"


# =============================================================================
# 字段 annotation 两两一致
# =============================================================================

def test_all_schema_field_annotations_identical():
    models = {pkg: _load_ir_model(pkg) for pkg in PACKAGES}
    ref_pkg = PACKAGES[0]
    ref_fields = models[ref_pkg].model_fields

    for pkg in PACKAGES[1:]:
        cur_fields = models[pkg].model_fields
        for fname in ref_fields:
            ref_ann = _normalize_annotation(ref_fields[fname].annotation)
            cur_ann = _normalize_annotation(cur_fields[fname].annotation)
            assert ref_ann == cur_ann, (
                f"{pkg}.{fname} annotation 不一致:\n  ref: {ref_ann}\n  cur: {cur_ann}"
            )


# =============================================================================
# pairwise 全文比对（最严格）
# =============================================================================

def test_pairwise_field_by_field():
    models = {pkg: _load_ir_model(pkg) for pkg in PACKAGES}
    for pkg_a, pkg_b in itertools.combinations(PACKAGES, 2):
        ma = models[pkg_a]
        mb = models[pkg_b]
        assert set(ma.model_fields.keys()) == set(mb.model_fields.keys()), (
            f"{pkg_a} 与 {pkg_b} 字段名不一致"
        )
        for fname in ma.model_fields:
            fa_ann = _normalize_annotation(ma.model_fields[fname].annotation)
            fb_ann = _normalize_annotation(mb.model_fields[fname].annotation)
            assert fa_ann == fb_ann, (
                f"{pkg_a} vs {pkg_b}: {fname} annotation 不一致"
            )


# =============================================================================
# IR JSON 反序列化一致性 —— 所有副本对同一 JSON 产出一致
# =============================================================================

IR_JSON = {
    "meta": {
        "source_type": "intent",
        "task_mode": "general",
        "language": "zh",
        "version": "1.0.0",
        "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "intent_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "夕阳花海中的少女",
        "en": "A girl in a sunset flower field",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1girl"},
        "character": {"cn": "粉白短发少女", "en": "girl with pale pink hair"},
        "composition": {"cn": "横构图", "en": "horizontal composition"},
        "pose": {"cn": "侧身站立", "en": "standing in side profile"},
        "outfit": {"cn": "米色外套白色长裙", "en": "beige jacket white dress"},
        "scene": {"cn": "花海", "en": "flower field"},
        "lighting": {"cn": "夕阳逆光", "en": "sunset backlight"},
        "style": {"cn": "日系二次元", "en": "anime-style illustration"},
        "director_notes": {"cn": "", "en": ""},
    },
    "fact_card": None,
    "provenance": {
        "user_stated_fields": [],
        "visual_observed_fields": [],
        "inferred_fields": [],
        "defaulted_fields": [],
        "low_confidence_fields": [],
    },
    "safety": {
        "face_guard": {"status": "pass", "issues": []},
        "blur_scope_guard": {"status": "pass", "issues": []},
        "story_risk": {"status": "pass", "terms": []},
        "sdxl_pollution_risk": {"status": "pass", "terms": []},
    },
    "model_targets": {"cloud": None, "flux": None, "sdxl": None},
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_deserialize_intent_ir(pkg: str):
    """所有 schemas.py 副本对同一 Intent IR JSON 产出一致。"""
    model = _load_ir_model(pkg)
    ir = model(**IR_JSON)
    assert ir.meta.source_type == "intent"
    assert ir.meta.task_mode == "general"
    assert ir.panoramic_narrative.cn == "夕阳花海中的少女"
    assert ir.fact_card is None
    assert ir.safety.face_guard.status == "pass"


IR_JSON_WITH_FACT_CARD = {
    **IR_JSON,
    "meta": {**IR_JSON["meta"], "source_type": "image", "producer_node": "vision_blueprint_node"},
    "fact_card": {
        "subjects": [
            {
                "id": "s1",
                "role": "primary",
                "position": "center",
                "subject_type": "person",
                "face_classification": "A",
                "face_classification_reason": "face fully visible",
                "safe_face_description_zh": "粉白短发，蓝色眼眸",
                "safe_face_description_sdxl": ["pale pink short hair, blue eyes"],
                "appearance": {"hair": "pale pink", "outfit": "beige jacket", "accessories": []},
                "pose": {"body_pose": "standing", "hand_strategy": "hands at sides"},
                "props": [],
            }
        ],
        "scene": {
            "type": "flower field",
            "foreground_elements": ["flowers"],
            "midground_elements": ["field"],
            "background_elements": ["horizon"],
            "depth_structure": "layered",
        },
        "lighting": {"source": "sunset", "direction": "backlight", "mood": "warm"},
        "style": {"medium": "anime", "rendering": "cel shading", "lineart": "clean", "quality_tier": "high"},
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_deserialize_vision_ir(pkg: str):
    """所有 schemas.py 副本对同一 Vision IR JSON 产出一致。"""
    model = _load_ir_model(pkg)
    ir = model(**IR_JSON_WITH_FACT_CARD)
    assert ir.meta.source_type == "image"
    assert ir.fact_card is not None
    assert len(ir.fact_card.subjects) == 1
    assert "pale pink short hair" in ir.fact_card.subjects[0].safe_face_description_sdxl[0]
    assert ir.fact_card.scene.type == "flower field"
    assert ir.fact_card.lighting.source == "sunset"


# =============================================================================
# Provenance 二维语义验证（low_confidence 允许与 source bucket 重叠）
# =============================================================================

IR_JSON_WITH_LOW_CONFIDENCE_OVERLAP = {
    **IR_JSON,
    "meta": {**IR_JSON["meta"], "source_type": "image", "producer_node": "vision_blueprint_node"},
    "fact_card": {
        "subjects": [
            {
                "id": "s1",
                "role": "primary",
                "position": "right_foreground",
                "subject_type": "girl",
                "face_classification": "C",
                "face_classification_reason": "back view, face not visible",
                "back_view": True,
                "visible_features": ["hair", "shoulder line"],
                "safe_face_description_zh": "背影人物以发型、肩线和服装轮廓呈现",
                "safe_face_description_sdxl": ["back view", "hair visible", "shoulder line"],
                "appearance": {"hair": "long black hair", "outfit": "red dress", "accessories": []},
                "pose": {"body_pose": "standing back view", "hand_strategy": ""},
                "props": [],
            }
        ],
        "scene": {
            "type": "sunset street",
            "foreground_elements": ["pavement"],
            "midground_elements": ["street lamps"],
            "background_elements": ["sunset sky"],
            "depth_structure": "layered",
        },
        "lighting": {"source": "sunset", "direction": "front", "mood": "warm"},
        "style": {"medium": "anime", "rendering": "cel shading", "lineart": "clean", "quality_tier": "high"},
    },
    "provenance": {
        "user_stated_fields": [],
        "visual_observed_fields": [
            "fact_card.subjects[0].appearance.hair",
            "fact_card.subjects[0].appearance.outfit",
            "fact_card.subjects[0].visible_features",
        ],
        "inferred_fields": ["style.medium"],
        "defaulted_fields": [],
        "low_confidence_fields": [
            "fact_card.subjects[0].appearance.hair",  # ← 与 observed 重叠，C 类 subject 的典型场景
        ],
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_provenance_low_confidence_overlap_allowed(pkg: str):
    """low_confidence_fields 与 source bucket 重叠应通过校验。

    C 类 subject（背影/远景）中仍可见的特征（如发型）会同时进入
    visual_observed_fields 和 low_confidence_fields，语义为：
    "该字段来自视觉观察，但视觉置信度低"。
    """
    model = _load_ir_model(pkg)
    ir = model(**IR_JSON_WITH_LOW_CONFIDENCE_OVERLAP)
    assert "fact_card.subjects[0].appearance.hair" in ir.provenance.visual_observed_fields
    assert "fact_card.subjects[0].appearance.hair" in ir.provenance.low_confidence_fields


# =============================================================================
# Provenance：inferred 字段同步进入 low_confidence（Intent / Vision 均合法）
# =============================================================================

IR_JSON_INFERRED_WITH_LOW_CONFIDENCE = {
    **IR_JSON,
    "provenance": {
        "user_stated_fields": ["character.anchored_identity"],
        "visual_observed_fields": [],
        "inferred_fields": [
            "character.appearance.hair",
            "character.appearance.outfit",
            "composition.shot_type",
        ],
        "defaulted_fields": [],
        # inferred 中的视觉细节字段允许同时标记为低置信度
        "low_confidence_fields": [
            "character.appearance.hair",
            "character.appearance.outfit",
        ],
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_provenance_inferred_low_confidence_overlap_allowed(pkg: str):
    """inferred 中的字段可以同时出现在 low_confidence_fields 中。

    Intent builder 会从 inferred 中识别低置信度模式（如 hair/outfit），
    同一路径同时出现在 inferred_fields 和 low_confidence_fields 是合法的。
    """
    model = _load_ir_model(pkg)
    ir = model(**IR_JSON_INFERRED_WITH_LOW_CONFIDENCE)
    assert "character.appearance.hair" in ir.provenance.inferred_fields
    assert "character.appearance.hair" in ir.provenance.low_confidence_fields


# =============================================================================
# Provenance 来源维度互斥验证（4 source bucket 仍严格互斥）
# =============================================================================

IR_JSON_SOURCE_CONFLICT = {
    **IR_JSON,
    "provenance": {
        "user_stated_fields": ["character.anchored_identity"],
        "visual_observed_fields": [],
        "inferred_fields": ["character.anchored_identity"],  # ← 与 user_stated 冲突
        "defaulted_fields": [],
        "low_confidence_fields": [],
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_provenance_source_conflict_rejected(pkg: str):
    """来源维度 4 个桶中出现相同路径必须被拒绝。"""
    import pytest as pytest_mod
    model = _load_ir_model(pkg)
    with pytest_mod.raises(ValueError, match="multiple source buckets"):
        model(**IR_JSON_SOURCE_CONFLICT)


# =============================================================================
# Provenance：low_confidence 孤儿路径 + 自身重复校验
# =============================================================================

IR_JSON_ORPHAN_LOW_CONFIDENCE = {
    **IR_JSON,
    "provenance": {
        "user_stated_fields": ["character.anchored_identity"],
        "visual_observed_fields": [],
        "inferred_fields": [],
        "defaulted_fields": [],
        "low_confidence_fields": ["fact_card.subjects[999].ghost_field"],  # ← 不存在于任何来源桶
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_provenance_orphan_low_confidence_rejected(pkg: str):
    """low_confidence_fields 中不得出现孤儿路径（未在任何来源桶中出现的路径）。"""
    import pytest as pytest_mod
    model = _load_ir_model(pkg)
    with pytest_mod.raises(ValueError, match="orphan path"):
        model(**IR_JSON_ORPHAN_LOW_CONFIDENCE)


IR_JSON_DUPLICATE_LOW_CONFIDENCE = {
    **IR_JSON,
    "provenance": {
        "user_stated_fields": ["character.anchored_identity"],
        "visual_observed_fields": [],
        "inferred_fields": [],
        "defaulted_fields": [],
        "low_confidence_fields": [
            "character.anchored_identity",
            "character.anchored_identity",  # ← 重复
        ],
    },
}


@pytest.mark.parametrize("pkg", PACKAGES)
def test_provenance_duplicate_low_confidence_rejected(pkg: str):
    """low_confidence_fields 自身不得有重复路径。"""
    import pytest as pytest_mod
    model = _load_ir_model(pkg)
    with pytest_mod.raises(ValueError, match="duplicate"):
        model(**IR_JSON_DUPLICATE_LOW_CONFIDENCE)
