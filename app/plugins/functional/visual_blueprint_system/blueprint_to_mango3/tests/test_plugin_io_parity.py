"""测试 Blueprint to Mango 3 Plugin 的单跑 IO ≡ 节点图 IO

只做结构测试 + 错误路径 + IR 序列化测试（不调真实 LLM）。
"""

import json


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
        "character": {"cn": "浅粉白短发少女，蓝色眼眸", "en": "girl with pale pink short hair, blue eyes"},
        "scene": {"cn": "黄昏花海场景", "en": "sunset flower field"},
        "lighting": {"cn": "夕阳逆光，金色暖调", "en": "sunset backlight, warm golden tone"},
        "composition": {"cn": "半身构图", "en": "waist-up portrait"},
        "style": {"cn": "日系二次元插画", "en": "anime-style illustration"},
        "director_notes": {"cn": "黄昏逆光下的少女", "en": "a girl in sunset backlight"},
    },
    "key_concepts": [],
    "provenance": {
        "user_stated_fields": [],
        "visual_observed_fields": [],
        "inferred_fields": [],
        "defaulted_fields": [],
        "low_confidence_fields": [],
    },
}


def test_plugin_loadable():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    assert plugin is not None
    assert plugin.metadata.name == "blueprint_to_mango3"


def test_input_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Input
    fields = BlueprintToMango3Input.model_fields
    assert "visual_blueprint" in fields
    assert "llm_config_id" in fields
    assert "task_mode_override" in fields
    assert "task_type" in fields
    assert "language" in fields
    assert "enable_post_check" in fields


def test_output_schema():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Output
    fields = BlueprintToMango3Output.model_fields
    assert "prompt" in fields
    assert "safety_report" in fields


def test_plugin_metadata():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    meta = plugin.metadata
    assert meta.name == "blueprint_to_mango3"
    assert meta.version == "1.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    config = plugin.get_parameter_config()
    assert "visual_blueprint" in config
    assert config["visual_blueprint"].importance == 10
    assert config["visual_blueprint"].default_pinned is True


def test_error_output_structure():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    result = plugin._error_output("test error")
    assert "prompt" in result
    assert result["prompt"] == ""
    assert "safety_report" in result
    assert result["safety_report"]["status"] == "fail"
    assert "test error" in result["safety_report"]["message"]


def test_build_user_prompt_generate():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    result = plugin._build_user_prompt(IR_MINIMAL, "zh")
    assert "创作概要" in result
    assert "维度叙事" in result
    assert "黄昏花海场景" in result
    assert "元信息" in result
    assert "txt2img" in result
    # Mango 专属两段提示：@handle 纪律 + 平台参数不进提示词
    assert "@handle" in result
    assert "平台参数" in result


def test_build_user_prompt_edit():
    from app.plugins.functional.visual_blueprint_system.blueprint_to_mango3.plugin import BlueprintToMango3Plugin
    plugin = BlueprintToMango3Plugin()
    result = plugin._build_user_prompt(IR_MINIMAL, "zh", task_type="img2img")
    assert "img2img" in result
    assert "Edit" in result


def test_skill_file_exists():
    from pathlib import Path
    skill = (
        Path(__file__).parent.parent / "skills" / "mango3_translator.zh.md"
    )
    assert skill.exists()
    text = skill.read_text(encoding="utf-8")
    assert "主体" in text and "取景" in text
