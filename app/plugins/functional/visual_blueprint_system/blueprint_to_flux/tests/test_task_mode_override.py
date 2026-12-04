"""task_mode_override 单元测试 — Blueprint to Flux

覆盖:
- 无 override → 使用 IR meta.task_mode
- 合法 override → 覆盖 IR task_mode
- 空 override "" → 等同于无 override
- 非法 override → ValueError
- IR 原始数据不被修改
- _build_user_prompt 输出包含 effective_task_mode
"""

import copy
import json

import pytest

from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.plugin import (
    BlueprintToFluxPlugin,
    _ALLOWED_TASK_MODES,
)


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
    "dimension_narratives": {},
    "fact_card": None,
}


class TestTaskModeOverrideBuildPrompt:
    """_build_user_prompt 层面的 task_mode 使用测试（纯函数，无需 LLM）。"""

    def test_no_override_uses_ir_task_mode(self):
        plugin = BlueprintToFluxPlugin()
        result = plugin._build_user_prompt(IR_MINIMAL, "zh")
        assert "task_mode=general" in result

    def test_valid_override_replaces_task_mode(self):
        plugin = BlueprintToFluxPlugin()
        result = plugin._build_user_prompt(
            IR_MINIMAL, "zh", effective_task_mode="character_design"
        )
        assert "task_mode=character_design" in result
        assert "task_mode=general" not in result

    def test_empty_effective_falls_back_to_ir_task_mode(self):
        """当 effective_task_mode=None 时，回退到 IR meta.task_mode。"""
        plugin = BlueprintToFluxPlugin()
        result = plugin._build_user_prompt(IR_MINIMAL, "zh", effective_task_mode=None)
        assert "task_mode=general" in result

    def test_prompt_contains_effective_task_mode_for_all_allowed_values(self):
        plugin = BlueprintToFluxPlugin()
        for mode in sorted(_ALLOWED_TASK_MODES):
            result = plugin._build_user_prompt(
                IR_MINIMAL, "zh", effective_task_mode=mode
            )
            assert f"task_mode={mode}" in result


class TestTaskModeOverrideExecute:
    """execute() 层面的 task_mode_override 集成测试（mock LLM 以测试前置逻辑）。"""

    @pytest.mark.asyncio
    async def test_invalid_override_raises_value_error(self):
        plugin = BlueprintToFluxPlugin()
        with pytest.raises(ValueError, match="非法 task_mode"):
            await plugin.execute({
                "visual_blueprint": IR_MINIMAL,
                "task_mode_override": "nonexistent_mode",
            }, {})

    @pytest.mark.asyncio
    async def test_ir_not_mutated_by_override(self):
        """task_mode_override 不修改原始 IR 的 meta.task_mode。"""
        from unittest.mock import AsyncMock, patch

        ir_copy = copy.deepcopy(IR_MINIMAL)
        original_task_mode = ir_copy["meta"]["task_mode"]

        with patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
            new_callable=AsyncMock,
        ) as mock_call, patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
            return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
        ):
            mock_call.return_value = "a girl in a flower field at sunset"

            plugin = BlueprintToFluxPlugin()
            await plugin.execute({
                "visual_blueprint": ir_copy,
                "task_mode_override": "character_design",
            }, {})

            # IR 未被修改
            assert ir_copy["meta"]["task_mode"] == original_task_mode

    @pytest.mark.asyncio
    async def test_debug_metadata_in_output(self):
        from unittest.mock import AsyncMock, patch

        with patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
            new_callable=AsyncMock,
        ) as mock_call, patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
            return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
        ):
            mock_call.return_value = "a girl in a flower field at sunset"

            plugin = BlueprintToFluxPlugin()
            result = await plugin.execute({
                "visual_blueprint": IR_MINIMAL,
                "task_mode_override": "composition_pose",
            }, {})

            assert result["ir_task_mode"] == "general"
            assert result["effective_task_mode"] == "composition_pose"
            assert result["task_mode_overridden"] is True

    @pytest.mark.asyncio
    async def test_no_override_metadata(self):
        from unittest.mock import AsyncMock, patch

        with patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
            new_callable=AsyncMock,
        ) as mock_call, patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
            return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
        ):
            mock_call.return_value = "a girl in a flower field at sunset"

            plugin = BlueprintToFluxPlugin()
            result = await plugin.execute({
                "visual_blueprint": IR_MINIMAL,
            }, {})

            assert result["ir_task_mode"] == "general"
            assert result["effective_task_mode"] == "general"
            assert result["task_mode_overridden"] is False

    @pytest.mark.asyncio
    async def test_empty_override_treated_as_no_override(self):
        from unittest.mock import AsyncMock, patch

        with patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
            new_callable=AsyncMock,
        ) as mock_call, patch(
            "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
            return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
        ):
            mock_call.return_value = "a girl in a flower field at sunset"

            plugin = BlueprintToFluxPlugin()
            result = await plugin.execute({
                "visual_blueprint": IR_MINIMAL,
                "task_mode_override": "",
            }, {})

            assert result["effective_task_mode"] == "general"
            assert result["task_mode_overridden"] is False


class TestAllowedTaskModes:
    def test_all_enum_options_are_allowed(self):
        """Input schema 中除 "" (继承) 外的所有 enum option 都在 _ALLOWED_TASK_MODES 中。"""
        from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.plugin import BlueprintToFluxInput
        field = BlueprintToFluxInput.model_fields["task_mode_override"]
        options = field.json_schema_extra["options"]
        for opt in options:
            value = opt["value"]
            if value == "":
                continue
            assert value in _ALLOWED_TASK_MODES, f"{value} 不在 _ALLOWED_TASK_MODES 中"
