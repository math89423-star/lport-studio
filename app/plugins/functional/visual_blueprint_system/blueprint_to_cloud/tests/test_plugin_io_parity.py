"""测试 Blueprint to Cloud Plugin 的单跑 IO ≡ 节点图 IO

按 visual_blueprint_system_plan.md §14.6 要求。
Phase 5: 结构测试 + 错误路径 + IR 序列化测试。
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


def test_plugin_loadable():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    assert plugin is not None
    assert plugin.metadata.name == "blueprint_to_cloud"


def test_input_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudInput
    fields = BlueprintToCloudInput.model_fields
    assert "visual_blueprint" in fields
    assert "llm_config_id" in fields
    assert "task_mode_override" in fields
    assert "language" in fields
    assert "enable_post_check" in fields


def test_output_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudOutput
    fields = BlueprintToCloudOutput.model_fields
    assert "prompt" in fields
    assert "safety_report" in fields


def test_plugin_metadata():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    meta = plugin.metadata
    assert meta.name == "blueprint_to_cloud"
    assert meta.version == "1.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    config = plugin.get_parameter_config()
    assert "visual_blueprint" in config
    assert config["visual_blueprint"].importance == 10
    assert config["visual_blueprint"].default_pinned is True
    assert "llm_config_id" in config
    assert "language" in config
    assert "task_mode_override" in config


def test_error_output_structure():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    result = plugin._error_output("test error")
    assert "prompt" in result
    assert result["prompt"] == ""
    assert "safety_report" in result
    assert result["safety_report"]["status"] == "fail"
    assert "test error" in result["safety_report"]["message"]


def test_build_user_prompt_intent_ir():
    """Intent Node IR (fact_card=None) 序列化正确。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    result = plugin._build_user_prompt(IR_MINIMAL, "zh")
    assert "全景叙事" in result
    assert "夕阳花海中的少女" in result
    assert "维度叙事" in result
    assert "实体数量" in result
    assert "角色" in result
    assert "事实卡: null" in result
    assert "元信息" in result


def test_build_user_prompt_vision_ir():
    """Vision Node IR (含 fact_card) 序列化包含人脸安全描述。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    ir = json.loads(json.dumps(IR_MINIMAL))
    ir["fact_card"] = {
        "subjects": [
            {
                "id": "s1",
                "role": "primary",
                "safe_face_description_zh": "浅粉白短发少女，蓝色眼眸，温柔微笑",
                "safe_face_description_sdxl": "pale pink short hair, blue eyes, gentle smile",
            }
        ],
        "scene": {"type": "flower field", "foreground_elements": "flowers", "midground_elements": "field", "background_elements": "horizon"},
        "lighting": {"source": "sunset", "direction": "backlight", "mood": "warm"},
        "style": {"medium": "anime", "rendering": "cel shading", "lineart": "clean", "quality_tier": "high"},
    }
    plugin = BlueprintToCloudPlugin()
    result = plugin._build_user_prompt(ir, "zh")
    assert "事实卡" in result
    assert "safe_face_description_zh" in result
    assert "浅粉白短发少女" in result
    assert "null" not in result.split("事实卡")[1][:50]


@pytest.mark.asyncio
async def test_execute_empty_blueprint():
    """空 visual_blueprint 返回错误，不调用 LLM。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    result = await plugin.execute({"visual_blueprint": {}}, {})
    assert "prompt" in result
    assert result["prompt"] == ""
    assert "safety_report" in result
    assert result["safety_report"]["status"] == "fail"


@pytest.mark.asyncio
async def test_execute_missing_blueprint():
    """缺少 visual_blueprint 键返回错误。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin
    plugin = BlueprintToCloudPlugin()
    result = await plugin.execute({}, {})
    assert "prompt" in result
    assert result["prompt"] == ""
    assert "safety_report" in result
    assert result["safety_report"]["status"] == "fail"
