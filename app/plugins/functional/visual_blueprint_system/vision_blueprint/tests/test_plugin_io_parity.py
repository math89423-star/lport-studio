"""测试 Vision Blueprint Plugin 的单跑 IO ≡ 节点图 IO

按 visual_blueprint_system_plan.md §14.6 要求。
Phase 3: 验证 plugin 可加载、execute() 错误路径输出结构完整。
完整 byte-equal 测试需要真实 LLM 后端，在集成测试阶段完成。
"""

import json
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest


def test_plugin_loadable():
    """验证插件可正常导入。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin
    plugin = VisionBlueprintPlugin()
    assert plugin is not None
    assert plugin.metadata.name == "vision_blueprint"


def test_input_schema():
    """验证输入 Schema 结构完整。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintInput
    fields = VisionBlueprintInput.model_fields
    assert "image_path" in fields
    assert "task_mode" in fields
    assert "language" in fields
    assert "strict_face_guard" in fields
    assert "allow_style_abstraction" in fields
    assert "enable_image_resize" in fields
    assert "enable_post_check" in fields
    assert "llm_config_id" in fields


def test_output_schema():
    """验证输出 Schema 结构完整。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintOutput
    fields = VisionBlueprintOutput.model_fields
    assert "visual_blueprint" in fields
    assert "vision_observation_report" in fields
    assert "safety_report" in fields


def test_error_output_structure():
    """验证错误路径输出保持端口结构完整。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin

    plugin = VisionBlueprintPlugin()
    result = plugin._error_output({"errors": ["test error"]})

    assert "visual_blueprint" in result
    assert "vision_observation_report" in result
    assert "safety_report" in result
    # 错误时 fact_card 为 None（source_type="image" 的 IR 正常需要 fact_card，
    # 但 _error_output 不经过 Pydantic 校验，直接返回 dict）
    assert result["visual_blueprint"]["fact_card"] is None
    assert len(result["vision_observation_report"]["errors"]) == 1


@pytest.mark.asyncio
async def test_execute_error_path():
    """无效 image_path 时 execute() 返回错误但结构完整。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin

    plugin = VisionBlueprintPlugin()
    result = await plugin.execute({"image_path": ""}, {})

    assert "visual_blueprint" in result
    assert "vision_observation_report" in result
    assert "safety_report" in result
    assert len(result["vision_observation_report"]["errors"]) > 0
    assert result["vision_observation_report"]["errors"][0].startswith("图片编码失败")


def test_plugin_metadata():
    """验证插件元信息符合 node_io_contract.md §3.1。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin

    plugin = VisionBlueprintPlugin()
    meta = plugin.metadata
    assert meta.name == "vision_blueprint"
    assert "视觉蓝图" in meta.display_name
    assert meta.version == "1.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    """验证参数配置按 node_io_contract.md §3.5。"""
    from app.plugins.functional.visual_blueprint_system.vision_blueprint.plugin import VisionBlueprintPlugin

    plugin = VisionBlueprintPlugin()
    config = plugin.get_parameter_config()

    assert "image_path" in config
    assert config["image_path"].importance == 10
    assert config["image_path"].default_pinned is True

    assert "llm_config_id" in config
    assert config["llm_config_id"].importance == 9
    assert config["llm_config_id"].default_pinned is False
