"""测试 Blueprint Builder - JSON 解析 → IR 构造"""

import pytest

from app.plugins.functional.visual_blueprint_system.vision_blueprint.core.blueprint_builder import (
    _extract_json,
    build_ir,
    _build_fact_card,
    _build_narratives,
    _build_provenance,
)
from app.plugins.functional.visual_blueprint_system.vision_blueprint.schemas import VisualBlueprintIR


SAMPLE_LLM_RESPONSE = """```json
{
  "panoramic_narrative": {
    "cn": "夕阳下的花海中，右侧前景一位粉发少女侧身伫立，蓝色眼眸望向远方。左侧中景一位少年在花田中行走。远景发光门状结构矗立在地平线上。",
    "en": "In a sunset flower field, a pink-haired girl stands in side profile at the right foreground, blue eyes gazing into the distance. A boy walks through the flower field at left midground. A glowing door-shaped structure stands on the horizon."
  },
  "dimension_narratives": {
    "entity_count": {"cn": "画面中有两位人物，少女为主体，少年为次要角色", "en": "2 characters, girl as primary subject, boy as secondary"},
    "character": {"cn": "右侧少女浅粉白短发，蓝色眼睛，气质温柔", "en": "Right foreground girl with pale pink hair, blue eyes, gentle demeanor"},
    "composition": {"cn": "横构图，右侧前景主体，左侧中景次主体，远景聚焦发光门", "en": "Horizontal composition, primary subject at right foreground, secondary at left midground"},
    "pose": {"cn": "少女侧身站立，一手靠近耳侧，一手提包", "en": "Girl in side standing pose, one hand near ear, one holding handbag"},
    "outfit": {"cn": "米色短外套搭配白色层叠长裙", "en": "Beige short jacket with white layered dress"},
    "scene": {"cn": "黄昏花海，前中后景层次分明", "en": "Sunset flower field with clear depth layers"},
    "lighting": {"cn": "夕阳逆光，金色暖调", "en": "Sunset backlight, warm golden tone"},
    "style": {"cn": "日系二次元商业插画", "en": "Anime-style commercial illustration"},
    "director_notes": {"cn": "", "en": ""}
  },
  "fact_card": {
    "subjects": [
      {
        "id": "right_foreground_girl",
        "role": "primary",
        "position": "right_foreground",
        "subject_type": "girl",
        "face_classification": "A",
        "face_classification_reason": "侧脸清晰可见，眼睛、鼻梁、嘴唇、下巴均完整",
        "occluder_name": null,
        "back_view": false,
        "visible_features": ["eye", "nose_bridge", "lips", "chin"],
        "safe_face_description_zh": "少女侧脸清晰，蓝色眼眸明亮，鼻梁精致，嘴唇柔和，下巴轮廓分明",
        "safe_face_description_sdxl": [
          "clear side profile",
          "visible blue eye",
          "delicate nose line",
          "small soft lips",
          "clear chin line"
        ],
        "appearance": {
          "hair": "浅粉白短发",
          "outfit": "米色短外套，白色层叠长裙",
          "accessories": ["红色花朵发饰"]
        },
        "pose": {
          "body_pose": "侧身站立",
          "hand_strategy": "一手靠近耳侧，一手提黑色手提包"
        },
        "props": ["黑色手提包"]
      },
      {
        "id": "midground_boy",
        "role": "secondary",
        "position": "left_midground",
        "subject_type": "boy",
        "face_classification": "C",
        "face_classification_reason": "中景人物，面部不作为主要细节展开",
        "occluder_name": null,
        "back_view": false,
        "visible_features": [],
        "safe_face_description_zh": "中景少年面部不展开为主要细节，以整体轮廓呈现",
        "safe_face_description_sdxl": [],
        "appearance": {"hair": "", "outfit": "休闲装", "accessories": []},
        "pose": {"body_pose": "行走中", "hand_strategy": ""},
        "props": []
      }
    ],
    "scene": {
      "type": "flower_field_at_sunset",
      "foreground_elements": ["前景花卉", "红色花瓣"],
      "midground_elements": ["中景少年", "广阔花田"],
      "background_elements": ["发光门状结构", "黄昏天空", "紫灰色云层"],
      "focal_background": "发光门状结构",
      "depth_structure": "前景花卉 → 中景人物 → 远景发光门扉"
    },
    "lighting": {
      "source": "夕阳",
      "direction": "地平线逆光",
      "affected_objects": ["少女侧脸", "发丝边缘", "花瓣"],
      "mood": "浪漫柔和的奇幻氛围",
      "allowed_blur_targets": ["前景花卉虚化", "远景花田柔化", "空气透视"]
    },
    "style": {
      "medium": "日系二次元插画",
      "rendering": "柔和 cel 阴影 + 平滑渐变",
      "lineart": "干净精致的线条",
      "color_palette": "暖金色夕阳、浅粉白发丝、米白裙装",
      "quality_tier": "商业级主视觉"
    }
  }
}
```"""


class TestExtractJson:
    def test_extract_pure_json(self):
        result = _extract_json('{"a": 1}')
        assert result == {"a": 1}

    def test_extract_json_with_markdown_fence(self):
        result = _extract_json('```json\n{"a": 1}\n```')
        assert result == {"a": 1}

    def test_extract_json_without_lang_specifier(self):
        result = _extract_json('```\n{"a": 1}\n```')
        assert result == {"a": 1}

    def test_extract_json_with_surrounding_text(self):
        result = _extract_json('这是一些文本\n{"a": 1}\n还有一些文本')
        assert result == {"a": 1}

    def test_extract_invalid_json_raises(self):
        with pytest.raises(ValueError, match="无法解析 LLM 响应中的 JSON"):
            _extract_json("这不是 JSON")


class TestBuildFactCard:
    def test_build_fact_card_complete(self):
        data = {
            "fact_card": {
                "subjects": [
                    {
                        "id": "test_subject",
                        "role": "primary",
                        "position": "center",
                        "subject_type": "woman",
                        "face_classification": "A",
                        "face_classification_reason": "正面清晰可见",
                        "occluder_name": None,
                        "back_view": False,
                        "visible_features": ["eye", "nose", "mouth"],
                        "safe_face_description_zh": "正面清晰",
                        "safe_face_description_sdxl": ["clear front face"],
                        "appearance": {"hair": "black", "outfit": "dress", "accessories": []},
                        "pose": {"body_pose": "standing", "hand_strategy": ""},
                        "props": [],
                    }
                ],
                "scene": {},
                "lighting": {},
                "style": {},
            }
        }
        fc = _build_fact_card(data)
        assert len(fc.subjects) == 1
        assert fc.subjects[0].id == "test_subject"
        assert fc.subjects[0].face_classification == "A"

    def test_build_fact_card_empty(self):
        fc = _build_fact_card({})
        assert len(fc.subjects) == 0


class TestBuildNarratives:
    def test_build_narratives_complete(self):
        data = {
            "panoramic_narrative": {"cn": "中文全景", "en": "English panoramic"},
            "dimension_narratives": {
                "entity_count": {"cn": "一人", "en": "1 person"},
                "character": {"cn": "", "en": ""},
                "composition": {"cn": "", "en": ""},
                "pose": {"cn": "", "en": ""},
                "outfit": {"cn": "", "en": ""},
                "scene": {"cn": "", "en": ""},
                "lighting": {"cn": "", "en": ""},
                "style": {"cn": "", "en": ""},
                "director_notes": {"cn": "", "en": ""},
            },
        }
        panoramic, dimensions = _build_narratives(data)
        assert panoramic.cn == "中文全景"
        assert dimensions.entity_count.cn == "一人"


class TestBuildIr:
    def test_build_ir_from_full_response(self):
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        assert ir.meta.source_type == "image"
        assert ir.meta.producer_node == "vision_blueprint_node"
        assert ir.meta.task_mode == "general"
        assert ir.fact_card is not None
        assert len(ir.fact_card.subjects) == 2
        assert ir.fact_card.subjects[0].face_classification == "A"
        assert ir.fact_card.subjects[1].face_classification == "C"
        assert ir.panoramic_narrative.cn != ""
        assert ir.panoramic_narrative.en != ""
        assert len(ir.provenance.visual_observed_fields) > 0

    def test_build_ir_passes_pydantic_validation(self):
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        assert isinstance(ir, VisualBlueprintIR)
        # 确保可以通过 model_dump
        dumped = ir.model_dump()
        assert dumped["meta"]["source_type"] == "image"
        assert dumped["fact_card"] is not None

    def test_build_ir_vision_node_requires_fact_card(self):
        """Vision Node IR 必须有 fact_card（_check_fact_card_presence 校验）。"""
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        assert ir.fact_card is not None


class TestBuildProvenance:
    def test_provenance_has_observed_fields(self):
        data = {
            "fact_card": {
                "subjects": [
                    {
                        "id": "s1",
                        "role": "primary",
                        "position": "center",
                        "subject_type": "person",
                        "face_classification": "A",
                        "face_classification_reason": "visible",
                        "occluder_name": None,
                        "back_view": False,
                        "visible_features": ["eye", "nose"],
                        "safe_face_description_zh": "visible",
                        "safe_face_description_sdxl": [],
                        "appearance": {"hair": "brown", "outfit": "shirt", "accessories": []},
                        "pose": {"body_pose": "standing", "hand_strategy": ""},
                        "props": [],
                    }
                ],
                "scene": {"type": "indoor", "foreground_elements": ["table"], "background_elements": ["wall"]},
                "lighting": {"source": "window", "direction": "left"},
                "style": {},
            }
        }
        fc = _build_fact_card(data)
        provenance = _build_provenance(data, fc)
        assert "fact_card.subjects[0].face_classification" in provenance.visual_observed_fields
        assert "fact_card.subjects[0].position" in provenance.visual_observed_fields
        assert "style.medium" in provenance.inferred_fields
        # 无冲突（互斥）
        all_paths = (
            provenance.user_stated_fields
            + provenance.visual_observed_fields
            + provenance.inferred_fields
            + provenance.defaulted_fields
            + provenance.low_confidence_fields
        )
        assert len(all_paths) == len(set(all_paths))
