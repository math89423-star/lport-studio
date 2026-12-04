"""测试 Blueprint Builder - JSON 解析 → SlimBlueprintIR 构造 (v2.0)"""

import pytest

from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
    _extract_json,
    build_ir,
    _build_narratives,
)
from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import SlimBlueprintIR


SAMPLE_LLM_RESPONSE = """```json
{
  "dimension_narratives": {
    "character": {"cn": "右侧少女浅粉白短发，蓝色眼睛，气质温柔", "en": "Girl with pale pink short hair, blue eyes"},
    "composition": {"cn": "横构图，右侧前景主体，远景聚焦发光门状结构", "en": "Horizontal composition, distant focal point at glowing door"},
    "pose": {"cn": "少女侧身站立，一手靠近耳侧，一手提黑色手提包", "en": "Girl in side standing pose, holding black handbag"},
    "clothing": {"cn": "米色短外套搭配白色层叠长裙，红色花朵发饰", "en": "Beige short jacket with white layered dress"},
    "scene": {"cn": "黄昏花海场景，远景发光门状结构", "en": "Sunset flower field, distant glowing door"},
    "lighting": {"cn": "夕阳逆光，金色暖调，发丝边缘受光", "en": "Sunset backlight, warm golden tone"},
    "style": {"cn": "日系二次元商业插画，柔和 cel 阴影", "en": "Anime-style illustration, soft cel shading"},
    "body": {"cn": "", "en": ""},
    "expression": {"cn": "", "en": ""},
    "object": {"cn": "", "en": ""},
    "quality": {"cn": "", "en": ""},
    "artist": {"cn": "", "en": ""},
    "franchise": {"cn": "", "en": ""},
    "other": {"cn": "", "en": ""},
    "director_notes": {"cn": "", "en": ""}
  },
  "key_concepts": [
    {
      "concept_id": "kc_001",
      "text_cn": "浅粉白短发少女",
      "text_en": "girl with pale pink short hair",
      "dimension": "character",
      "source": "user_stated",
      "importance": "core",
      "concept_layer": "hard_visual",
      "prompt_role": "main_subject",
      "must_cover": true,
      "evidence": "用户原文: '女孩'",
      "notes": ""
    },
    {
      "concept_id": "kc_002",
      "text_cn": "黄昏花海",
      "text_en": "sunset flower field",
      "dimension": "scene",
      "source": "user_stated",
      "importance": "important",
      "concept_layer": "hard_visual",
      "prompt_role": "scene_weather",
      "must_cover": true,
      "evidence": "用户原文: '花海'",
      "notes": ""
    },
    {
      "concept_id": "kc_003",
      "text_cn": "蓝色眼睛",
      "text_en": "blue eyes",
      "dimension": "body",
      "source": "user_stated",
      "importance": "core",
      "concept_layer": "hard_visual",
      "prompt_role": "appearance",
      "must_cover": true,
      "evidence": "用户原文: '蓝色眼眸'",
      "notes": ""
    }
  ]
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
        result = _extract_json('some text\n{"a": 1}\nmore text')
        assert result == {"a": 1}

    def test_extract_invalid_json_raises(self):
        with pytest.raises(ValueError, match="无法解析 LLM 响应中的 JSON"):
            _extract_json("not json at all")


class TestBuildNarratives:
    def test_build_narratives_complete(self):
        data = {
            "dimension_narratives": {
                "character": {"cn": "一人", "en": "1 person"},
                "composition": {"cn": "", "en": ""},
                "pose": {"cn": "", "en": ""},
                "clothing": {"cn": "", "en": ""},
                "scene": {"cn": "", "en": ""},
                "lighting": {"cn": "", "en": ""},
                "style": {"cn": "", "en": ""},
                "body": {"cn": "", "en": ""},
                "expression": {"cn": "", "en": ""},
                "object": {"cn": "", "en": ""},
                "quality": {"cn": "", "en": ""},
                "artist": {"cn": "", "en": ""},
                "franchise": {"cn": "", "en": ""},
                "other": {"cn": "", "en": ""},
                "director_notes": {"cn": "", "en": ""},
            },
        }
        dimensions = _build_narratives(data)
        assert dimensions.character.cn == "一人"

    def test_build_narratives_empty_defaults(self):
        """空数据时所有维度默认为空字符串。"""
        data = {}
        dimensions = _build_narratives(data)
        assert dimensions.character.cn == ""
        assert dimensions.character.en == ""

    def test_build_narratives_custom_backcompat(self):
        """旧数据 'custom' 键映射到 'director_notes'。"""
        data = {
            "dimension_narratives": {
                "custom": {"cn": "导演备注内容", "en": "director notes"},
            },
        }
        dimensions = _build_narratives(data)
        assert dimensions.director_notes.cn == "导演备注内容"


class TestBuildIr:
    def test_build_ir_from_full_response(self):
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        assert ir.meta.source_type == "intent"
        assert ir.meta.producer_node == "intent_blueprint_node"
        assert ir.meta.task_mode == "general"
        assert ir.dimension_narratives.character.cn != ""
        assert ir.dimension_narratives.scene.cn != ""
        assert len(ir.key_concepts) >= 3

    def test_build_ir_passes_pydantic_validation(self):
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        assert isinstance(ir, SlimBlueprintIR)
        dumped = ir.model_dump()
        assert dumped["meta"]["source_type"] == "intent"
        # SlimBlueprintIR 不含 panoramic_narrative
        assert "panoramic_narrative" not in dumped
        assert "provenance" not in dumped
        assert "safety" not in dumped
        assert "fact_card" not in dumped
        assert "model_targets" not in dumped

    def test_build_ir_key_concepts_fields(self):
        """验证 key_concepts 核心字段。"""
        ir = build_ir(SAMPLE_LLM_RESPONSE, "general", "zh")
        kc = ir.key_concepts[0]
        assert kc.concept_id == "kc_001"
        assert kc.dimension == "character"
        assert kc.source == "user_stated"
        assert kc.importance == "core"
        assert kc.concept_layer == "hard_visual"
        assert kc.must_cover is True

    def test_build_ir_empty_key_concepts(self):
        """key_concepts 可以为空列表。"""
        data = '{"dimension_narratives": {"character": {"cn": "测试", "en": "test"}}}'
        ir = build_ir(data, "general", "zh")
        assert ir.key_concepts == []

    def test_build_ir_invalid_json_raises(self):
        with pytest.raises(ValueError, match="无法解析 LLM 响应中的 JSON"):
            build_ir("not json", "general", "zh")

    def test_build_ir_non_dict_raises(self):
        with pytest.raises(ValueError, match="不是 dict"):
            build_ir("[1, 2, 3]", "general", "zh")
