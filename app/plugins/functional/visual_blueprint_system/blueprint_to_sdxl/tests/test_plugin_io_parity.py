"""测试 Blueprint to SDXL Plugin 的单跑 IO ≡ 节点图 IO

按 visual_blueprint_system_plan.md §14.6 要求。
Phase 5: 结构测试 + 错误路径 + IR 序列化测试 + 风险词扫描测试。
完整 byte-equal 测试需要真实 LLM 后端，在集成测试阶段完成。
"""

import json

import pytest


IR_MINIMAL = {
    "meta": {
        "source_type": "intent",
        "task_mode": "general",
        "language": "zh",
        "version": "1.0.0",
        "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "intent_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "夕阳花海中的少女，温柔微笑",
        "en": "A girl in a sunset flower field, gentle smile",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1 girl"},
        "character": {"cn": "浅粉白短发少女，蓝色眼眸", "en": "girl with pale pink short hair, blue eyes"},
        "composition": {"cn": "横构图，少女位于右侧前景", "en": "horizontal, girl at right foreground"},
        "pose": {"cn": "侧身站立", "en": "standing in side profile"},
        "outfit": {"cn": "米色短外套配白色长裙", "en": "beige jacket with white dress"},
        "scene": {"cn": "黄昏花海场景", "en": "sunset flower field"},
        "lighting": {"cn": "夕阳逆光，金色暖调", "en": "sunset backlight, warm golden tone"},
        "style": {"cn": "日系二次元插画", "en": "anime-style illustration"},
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


# =============================================================================
# Plugin 结构测试
# =============================================================================

def test_plugin_loadable():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    assert plugin is not None
    assert plugin.metadata.name == "blueprint_to_sdxl"


def test_input_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLInput
    fields = BlueprintToSDXLInput.model_fields
    assert "visual_blueprint" in fields
    assert "llm_config_id" in fields
    assert "task_mode_override" in fields
    assert "language" in fields
    assert "enable_post_check" in fields


def test_output_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLOutput
    fields = BlueprintToSDXLOutput.model_fields
    assert "positive_text_g" in fields
    assert "positive_text_l" in fields
    assert "negative_text_g" in fields
    assert "negative_text_l" in fields
    assert "safety_report" in fields


def test_plugin_metadata():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    meta = plugin.metadata
    assert meta.name == "blueprint_to_sdxl"
    assert meta.version == "1.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    config = plugin.get_parameter_config()
    assert "visual_blueprint" in config
    assert config["visual_blueprint"].importance == 10
    assert config["visual_blueprint"].default_pinned is True


def test_error_output_structure():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    result = plugin._error_output("test error")
    assert result["positive_text_g"] == ""
    assert result["positive_text_l"] == ""
    assert result["negative_text_g"] == ""
    assert result["negative_text_l"] == ""
    assert "safety_report" in result
    assert result["safety_report"]["status"] == "fail"


# =============================================================================
# IR 序列化测试
# =============================================================================

def test_build_user_prompt_intent_ir():
    """Intent Node IR (fact_card=None) 序列化为英文标签导向格式。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    result = plugin._build_user_prompt(IR_MINIMAL, "zh")
    assert "Panoramic Narrative" in result
    assert "A girl in a sunset" in result
    assert "Dimension Narratives" in result
    assert "entity_count" in result
    assert "Fact Card: null" in result
    assert "提取标签" in result


def test_build_user_prompt_vision_ir():
    """Vision Node IR (含 fact_card) 序列化包含 safe_face_description_sdxl。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    ir = json.loads(json.dumps(IR_MINIMAL))
    ir["fact_card"] = {
        "subjects": [
            {
                "id": "s1",
                "role": "primary",
                "safe_face_description_sdxl": "pale pink short hair, blue eyes, gentle smile",
                "appearance": {"hair_color": "pale pink", "eye_color": "blue"},
                "pose": {"body_pose": "standing"},
                "outfit": {"top": "beige jacket", "bottom": "white dress"},
            }
        ],
        "scene": {"type": "flower field", "foreground_elements": "flowers", "midground_elements": "field", "background_elements": "horizon", "depth_structure": "layered"},
        "lighting": {"source": "sunset", "direction": "backlight", "mood": "warm"},
        "style": {"medium": "anime", "rendering": "cel shading", "lineart": "clean", "quality_tier": "high"},
    }
    plugin = BlueprintToSDXLPlugin()
    result = plugin._build_user_prompt(ir, "zh")
    assert "Fact Card" in result
    assert "safe_face_description_sdxl" in result
    assert "pale pink short hair, blue eyes" in result
    assert "appearance" in result
    assert "pose" in result
    assert "outfit" in result


# =============================================================================
# 错误路径测试
# =============================================================================

@pytest.mark.asyncio
async def test_execute_empty_blueprint():
    """空 visual_blueprint 返回错误，不调用 LLM。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    result = await plugin.execute({"visual_blueprint": {}}, {})
    assert result["positive_text_g"] == ""
    assert result["safety_report"]["status"] == "fail"
    assert "visual_blueprint 为空" in result["safety_report"]["message"]


@pytest.mark.asyncio
async def test_execute_missing_blueprint():
    """缺少 visual_blueprint 键返回错误。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin
    plugin = BlueprintToSDXLPlugin()
    result = await plugin.execute({}, {})
    assert result["positive_text_g"] == ""
    assert result["safety_report"]["status"] == "fail"


# =============================================================================
# SDXL 风险词扫描测试
# =============================================================================

def test_scan_clean_prompt():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
    result = scan_prompt("1girl, pale pink hair, blue eyes, gentle smile, detailed")
    assert result["status"] == "pass"
    assert result["clean"] is True
    assert result["hits"] == []


def test_scan_polluted_prompt_blurred():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
    result = scan_prompt("1girl, blurred face, beautiful dress")
    assert result["status"] == "fail"
    assert result["clean"] is False
    assert len(result["hits"]) >= 1


def test_scan_polluted_prompt_obscured():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
    result = scan_prompt("1girl, obscured features, hidden details")
    assert result["status"] == "fail"
    assert len(result["hits"]) >= 2


def test_scan_polluted_prompt_negation():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
    result = scan_prompt("1girl, not blurred face, not covered eyes")
    assert result["status"] == "fail"
    assert len(result["hits"]) >= 1


def test_scan_polluted_prompt_chinese():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
    result = scan_prompt("1girl, 模糊脸部, 不清晰五官")
    assert result["status"] == "fail"
    assert len(result["hits"]) >= 1


def test_regeneration_hint():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import build_regeneration_hint
    hint = build_regeneration_hint([r"\bblurred\b", r"\bobscured\b"])
    assert "blurred" in hint or "obscured" in hint
    assert "重新生成" in hint or "replace" in hint.lower()
