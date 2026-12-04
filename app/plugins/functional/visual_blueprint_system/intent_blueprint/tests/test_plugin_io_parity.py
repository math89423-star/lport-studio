"""测试 Intent Blueprint Plugin 的单跑 IO ≡ 节点图 IO

按 visual_blueprint_system_plan.md §14.6 要求。
Phase 4: 验证 plugin 可加载、execute() 错误路径输出结构完整。
完整 byte-equal 测试需要真实 LLM 后端，在集成测试阶段完成。
"""

import json
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest


def test_plugin_loadable():
    """验证插件可正常导入。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin
    plugin = IntentBlueprintPlugin()
    assert plugin is not None
    assert plugin.metadata.name == "intent_blueprint"


def test_input_schema():
    """验证输入 Schema 结构完整。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintInput
    fields = IntentBlueprintInput.model_fields
    assert "narrative_text" in fields
    assert "task_mode" in fields
    assert "language" in fields
    assert "strict_user_lock" in fields
    assert "reference_blueprint" in fields
    assert "llm_config_id" in fields


def test_output_schema():
    """验证输出 Schema 结构完整 (v2.0 slim)。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintOutput
    fields = IntentBlueprintOutput.model_fields
    assert "visual_blueprint" in fields
    # v2.0: safety_report 端口已移除


def test_error_output_structure():
    """验证错误路径输出保持 SlimBlueprintIR 结构完整。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    plugin = IntentBlueprintPlugin()
    result = plugin._error_output(["test error"])

    assert "visual_blueprint" in result
    # v2.0: safety_report 已移除
    assert "safety_report" not in result
    ir = result["visual_blueprint"]
    assert ir["meta"]["source_type"] == "intent"
    assert ir["meta"]["producer_node"] == "intent_blueprint_node"
    # SlimBlueprintIR 结构: 仅 meta + dimension_narratives(15维) + key_concepts
    assert "dimension_narratives" in ir
    assert "key_concepts" in ir
    # 验证新增维度存在
    for dim in ("artist", "franchise", "other"):
        assert dim in ir["dimension_narratives"], f"dimension '{dim}' should be present"
    assert "panoramic_narrative" not in ir
    assert "provenance" not in ir
    assert "safety" not in ir
    assert "fact_card" not in ir
    assert "model_targets" not in ir
    assert len(result["errors"]) == 1


@pytest.mark.asyncio
async def test_execute_empty_input():
    """空 narrative_text 时 execute() 返回错误但 SlimBlueprintIR 结构完整。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    plugin = IntentBlueprintPlugin()
    result = await plugin.execute({"narrative_text": ""}, {})

    assert "visual_blueprint" in result
    ir = result["visual_blueprint"]
    assert "dimension_narratives" in ir
    assert "key_concepts" in ir
    assert len(result["errors"]) > 0
    assert result["errors"][0] == "narrative_text 为空"


def test_plugin_metadata():
    """验证插件元信息符合 node_io_contract.md §2.1。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    plugin = IntentBlueprintPlugin()
    meta = plugin.metadata
    assert meta.name == "intent_blueprint"
    assert "意图蓝图" in meta.display_name
    assert meta.version == "3.0.0"
    assert meta.category == "plugin"


def test_parameter_config():
    """验证参数配置按 node_io_contract.md §2.5。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    plugin = IntentBlueprintPlugin()
    config = plugin.get_parameter_config()

    assert "narrative_text" in config
    assert config["narrative_text"].importance == 10
    assert config["narrative_text"].default_pinned is True

    assert "llm_config_id" in config
    assert config["llm_config_id"].importance == 9
    assert config["llm_config_id"].default_pinned is False

    assert "reference_blueprint" in config
    assert config["reference_blueprint"].importance == 6


def test_slim_ir_no_legacy_fields():
    """v2.0: SlimBlueprintIR 不含任何旧版冗余字段。"""
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    plugin = IntentBlueprintPlugin()
    result = plugin._error_output(["test"])
    ir = result["visual_blueprint"]
    # 应存在
    assert "meta" in ir
    assert "dimension_narratives" in ir
    assert "key_concepts" in ir
    # v2.0 新增维度
    for dim in ("artist", "franchise", "other"):
        assert dim in ir["dimension_narratives"], f"new dimension '{dim}' should be in SlimBlueprintIR"
    # 不应存在
    for legacy in ("panoramic_narrative", "provenance", "safety", "fact_card",
                   "model_targets", "character_anchors", "franchise_hints"):
        assert legacy not in ir, f"legacy field '{legacy}' should not be in SlimBlueprintIR"
