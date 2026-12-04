"""测试 Blueprint Critic Plugin 的单跑 IO ≡ 节点图 IO

按 visual_blueprint_system_plan.md §14.6 要求。
验证 plugin 可加载、schema 结构完整、错误路径输出正确。
完整 byte-equal 测试需要真实 LLM 后端，在集成测试阶段完成。
"""

import json
import subprocess
from pathlib import Path

import pytest


def _sample_ir():
    """构建最小有效 IR 用于测试。"""
    return {
        "meta": {
            "source_type": "image",
            "task_mode": "general",
            "language": "zh",
            "version": "1.0.0",
            "created_at": "2026-05-18T00:00:00Z",
            "producer_node": "vision_blueprint_node",
        },
        "panoramic_narrative": {
            "cn": "一位银发少女站在赛博废墟中。",
            "en": "A silver-haired girl stands in cyber ruins.",
        },
        "dimension_narratives": {
            "entity_count": {"cn": "只有一位角色", "en": "single character"},
            "character": {"cn": "银发少女", "en": "silver-haired girl"},
            "composition": {"cn": "竖构图", "en": "vertical"},
            "pose": {"cn": "站立", "en": "standing"},
            "outfit": {"cn": "深蓝骑士装束", "en": "dark blue knight attire"},
            "scene": {"cn": "赛博废墟", "en": "cyber ruins"},
            "lighting": {"cn": "逆光", "en": "backlight"},
            "style": {"cn": "数字插画", "en": "digital illustration"},
            "director_notes": {"cn": "", "en": ""},
        },
        "fact_card": {
            "subjects": [{
                "id": "s1",
                "role": "primary",
                "position": "center",
                "subject_type": "person",
                "face_classification": "A",
                "face_classification_reason": "full face visible",
                "occluder_name": None,
                "back_view": False,
                "visible_features": ["hair", "face", "body"],
                "safe_face_description_zh": "银长发，紫色眼眸",
                "safe_face_description_sdxl": ["long silver hair", "purple eyes"],
                "appearance": {
                    "hair": "long silver hair",
                    "outfit": "dark blue knight attire",
                    "accessories": ["银色耳环"],
                },
                "pose": {"body_pose": "standing", "hand_strategy": "at sides"},
                "props": [],
            }],
            "scene": {"type": "", "foreground_elements": [], "midground_elements": [],
                      "background_elements": [], "focal_background": "", "depth_structure": ""},
            "lighting": {"source": "", "direction": "", "affected_objects": [],
                         "mood": "", "allowed_blur_targets": []},
            "style": {"medium": "", "rendering": "", "lineart": "", "color_palette": "", "quality_tier": ""},
        },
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
    """验证插件可正常导入。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin
    plugin = BlueprintCriticPlugin()
    assert plugin is not None
    assert plugin.metadata.name == "blueprint_critic"


def test_input_schema():
    """验证输入 Schema 结构完整（7 个端口）。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticInput
    fields = BlueprintCriticInput.model_fields
    assert "visual_blueprint" in fields
    assert "llm_config_id" in fields
    assert "language" in fields
    assert "enable_spatial_logic" in fields
    assert "enable_anatomy_check" in fields
    assert "enable_context_consistency" in fields
    assert "enable_vocab_elevation" in fields


def test_output_schema():
    """验证输出 Schema 结构完整（2 个端口）。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticOutput
    fields = BlueprintCriticOutput.model_fields
    assert "visual_blueprint" in fields
    assert "critic_report" in fields


def test_error_output_structure():
    """验证错误路径输出保持端口结构完整。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

    plugin = BlueprintCriticPlugin()
    ir = _sample_ir()
    result = plugin._error_output(ir, ["test error"])

    assert "visual_blueprint" in result
    assert "critic_report" in result
    assert result["visual_blueprint"] is ir  # 原始 IR 原样透传
    assert len(result["critic_report"]["errors"]) == 1
    assert result["critic_report"]["errors"][0] == "test error"
    assert result["critic_report"]["summary"]["has_errors"] is True


@pytest.mark.asyncio
async def test_execute_empty_input():
    """空 visual_blueprint 时 execute() 返回错误但结构完整。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

    plugin = BlueprintCriticPlugin()
    result = await plugin.execute({"visual_blueprint": None}, {})

    assert "visual_blueprint" in result
    assert "critic_report" in result
    assert len(result["critic_report"]["errors"]) == 1
    assert "为空" in result["critic_report"]["errors"][0]


def test_plugin_metadata():
    """验证插件元信息。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

    plugin = BlueprintCriticPlugin()
    meta = plugin.metadata
    assert meta.name == "blueprint_critic"
    assert "审查" in meta.display_name
    assert meta.version == "1.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    """验证参数配置优先级正确。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

    plugin = BlueprintCriticPlugin()
    config = plugin.get_parameter_config()

    assert "visual_blueprint" in config
    assert config["visual_blueprint"].importance == 10
    assert config["visual_blueprint"].default_pinned is True

    assert "llm_config_id" in config
    assert config["llm_config_id"].importance == 9
    assert config["llm_config_id"].default_pinned is False

    # 四维度开关默认不 pin
    assert config["enable_spatial_logic"].pinnable is False
    assert config["enable_vocab_elevation"].pinnable is False


def test_all_toggles_default_true():
    """验证四维度开关默认全部启用。"""
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticInput
    instance = BlueprintCriticInput(visual_blueprint=_sample_ir())
    assert instance.enable_spatial_logic is True
    assert instance.enable_anatomy_check is True
    assert instance.enable_context_consistency is True
    assert instance.enable_vocab_elevation is True
