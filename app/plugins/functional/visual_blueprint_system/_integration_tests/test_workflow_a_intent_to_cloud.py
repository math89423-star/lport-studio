"""工作流 A: Intent Blueprint → Cloud Translator

按 node_io_contract.md §6.1: 文字生图
[Text Input] → [Intent Blueprint] → [Blueprint to Cloud] → [Cloud Image Gen]

验证 Intent 输出的 IR 能直接被 Cloud Translator 消费并产出中文导演式 prompt。
"""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest

# =============================================================================
# Mock 数据
# =============================================================================

MOCK_INTENT_LLM_RESPONSE = json.dumps({
    "panoramic_narrative": {
        "cn": "清晨薄雾中的古镇水巷，一位穿汉服的少女站在石桥上，望着远处朦胧的屋檐，画面充满宁静的东方诗意。",
        "en": "A girl in hanfu stands on a stone bridge in an ancient river town, morning mist, distant rooftops, serene oriental poetry.",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1girl"},
        "character": {"cn": "黑色长发少女，佩戴银色发簪，温柔微笑", "en": "girl with long black hair, silver hairpin, gentle smile"},
        "composition": {"cn": "纵构图，少女居中立于石桥上", "en": "vertical composition, girl centered on stone bridge"},
        "pose": {"cn": "站立，双手轻扶桥栏", "en": "standing, hands resting on bridge railing"},
        "outfit": {"cn": "淡青色汉服配白色披帛", "en": "light cyan hanfu with white silk scarf"},
        "scene": {"cn": "清晨水乡古镇，石桥横跨窄河", "en": "ancient river town in morning, stone bridge over narrow canal"},
        "lighting": {"cn": "晨雾漫射光，柔金色调", "en": "morning mist diffused light, soft golden tone"},
        "style": {"cn": "中式水墨风格数字插画", "en": "Chinese ink-wash style digital illustration"},
        "director_notes": {"cn": "", "en": ""},
    },
    "user_stated": ["character.appearance.hair", "scene.type"],
    "inferred": ["lighting.mood", "style.medium"],
})

MOCK_CLOUD_LLM_RESPONSE = """一位身着淡青色汉服的少女静静地站在古镇的石桥上，晨雾轻笼着水巷两岸的黛瓦屋檐。她黑色长发间别着一枚银色发簪，洁白的披帛随微风轻轻飘动。

**画面构成**：竖构图将少女置于画面中央，脚下的石桥横跨窄河，远处的屋檐在薄雾中若隐若现。

**光影氛围**：清晨的柔金色漫射光透过薄雾洒在水面，形成淡淡的波光。

**风格质感**：中式水墨风格数字插画，线条流畅，色彩淡雅，营造出宁静致远的东方诗意。"""


# =============================================================================
# 测试
# =============================================================================

@pytest.mark.asyncio
async def test_workflow_a_intent_to_cloud():
    """完整工作流 A: 文字意图 → Intent IR → Cloud prompt。"""
    mock_call_api = AsyncMock()
    mock_call_api.side_effect = [MOCK_INTENT_LLM_RESPONSE, MOCK_CLOUD_LLM_RESPONSE]

    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        mock_call_api,
    ), patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):

        # Step 1: Intent Blueprint
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

        intent_plugin = IntentBlueprintPlugin()
        intent_result = await intent_plugin.execute({
            "user_intent_text": "一位穿汉服的少女站在古镇石桥上，清晨薄雾，水墨风格",
            "task_mode": "general",
            "language": "zh",
        }, {})

        # 验证 Intent 输出
        assert "visual_blueprint" in intent_result
        ir = intent_result["visual_blueprint"]
        assert ir["meta"]["source_type"] == "intent"
        assert ir["fact_card"] is None
        assert "汉服" in ir["panoramic_narrative"]["cn"]
        assert "safety_report" in intent_result

        # Step 2: Blueprint to Cloud
        from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin

        cloud_plugin = BlueprintToCloudPlugin()
        cloud_result = await cloud_plugin.execute({
            "visual_blueprint": ir,
            "language": "zh",
        }, {})

        # 验证 Cloud 输出
        assert "prompt" in cloud_result
        assert "safety_report" in cloud_result
        prompt = cloud_result["prompt"]
        assert len(prompt) > 0
        assert "汉服" in prompt
        # prompt 绝不包含风险提示文本
        assert "Post-scan" not in prompt
        assert "风险提示" not in prompt
        assert "翻译失败" not in prompt
        # safety_report 必须存在且结构化
        assert cloud_result["safety_report"]["source"] == "translator_post_scan"
        assert "status" in cloud_result["safety_report"]

        # 验证 LLM 被调用（Intent + Cloud 共 2 次）
        assert mock_call_api.call_count == 2


@pytest.mark.asyncio
async def test_workflow_a_cloud_receives_correct_ir_structure():
    """验证 Cloud Translator 正确消费 Intent 产出的 IR 结构。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_CLOUD_LLM_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin

        # 构造一个典型的 Intent 输出 IR
        intent_ir = {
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
                "entity_count": {"cn": "一位少女", "en": "1girl"},
                "character": {"cn": "浅粉白短发少女，蓝色眼眸", "en": "girl with pale pink short hair, blue eyes"},
                "composition": {"cn": "横构图", "en": "horizontal"},
                "pose": {"cn": "侧身站立", "en": "standing in side profile"},
                "outfit": {"cn": "米色短外套配白色长裙", "en": "beige jacket with white dress"},
                "scene": {"cn": "黄昏花海", "en": "sunset flower field"},
                "lighting": {"cn": "夕阳逆光", "en": "sunset backlight"},
                "style": {"cn": "日系二次元", "en": "anime-style illustration"},
                "director_notes": {"cn": "", "en": ""},
            },
            "fact_card": None,
            "provenance": {},
            "safety": {},
            "model_targets": {},
        }

        plugin = BlueprintToCloudPlugin()
        result = await plugin.execute({
            "visual_blueprint": intent_ir,
            "language": "zh",
        }, {})

        assert "prompt" in result
        assert "safety_report" in result
        assert "翻译失败" not in result["prompt"]
        assert "Post-scan" not in result["prompt"]

        # 验证传给 LLM 的 user_prompt 包含 IR 关键信息
        call_args = mock_call.call_args
        user_prompt = call_args.kwargs["user_prompt"]
        assert "Panoramic Narrative" in user_prompt or "全景叙事" in user_prompt
        assert "事实卡: null" in user_prompt or "全景叙事" in user_prompt
