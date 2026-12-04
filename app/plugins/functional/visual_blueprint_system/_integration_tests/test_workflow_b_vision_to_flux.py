"""工作流 B: Vision Blueprint → Flux Translator

按 node_io_contract.md §6.2: 参考图复用
[Image Input] → [Vision Blueprint(task_mode=composition_pose)] → [Blueprint to Flux] → [Flux Gen]

验证 Vision 输出的 IR（含 fact_card）能直接被 Flux Translator 消费并产出紧凑自然语言 prompt。
本测试使用预构建的 Vision IR fixture 模拟 Vision 节点输出，然后测试 Flux Translator 链路。
"""

import json
from unittest.mock import AsyncMock, patch

import pytest

# =============================================================================
# Mock 数据
# =============================================================================

# 模拟 Vision Blueprint 输出（composition_pose task_mode）
VISION_IR_FIXTURE = {
    "meta": {
        "source_type": "image",
        "task_mode": "composition_pose",
        "language": "zh",
        "version": "1.0.0",
        "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "vision_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "斜阳下一座哥特式大教堂前的广场上，一位银发少女逆光而立，白色披风随风飘动，画面充满史诗感。",
        "en": "A silver-haired girl stands backlit in a square before a gothic cathedral, white cape billowing in wind, epic atmosphere.",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1girl"},
        "character": {"cn": "银长发少女，紫色眼眸，表情坚毅", "en": "girl with long silver hair, purple eyes, determined expression"},
        "composition": {"cn": "竖构图，少女位于画面右侧前景，大教堂位于左侧背景", "en": "vertical, girl at right foreground, cathedral at left background"},
        "pose": {"cn": "侧身站立，逆光剪影效果", "en": "standing in side profile, backlit silhouette"},
        "outfit": {"cn": "深蓝色骑士装束，白色披风", "en": "dark blue knight attire, white cape"},
        "scene": {"cn": "哥特式大教堂前广场", "en": "gothic cathedral square"},
        "lighting": {"cn": "黄昏斜阳逆光，金色与深蓝对比", "en": "sunset backlight, golden and deep blue contrast"},
        "style": {"cn": "史诗奇幻风格数字插画", "en": "epic fantasy digital illustration"},
        "director_notes": {"cn": "", "en": ""},
    },
    "fact_card": {
        "subjects": [{
            "id": "s1",
            "role": "primary",
            "position": "right foreground",
            "subject_type": "person",
            "face_classification": "B",
            "face_classification_reason": "side profile face not fully visible but identifiable",
            "occluder_name": None,
            "back_view": False,
            "visible_features": ["hair", "profile", "cape", "armor"],
            "safe_face_description_zh": "银色长发，侧面轮廓清晰，紫色眼眸可见",
            "safe_face_description_sdxl": "long silver hair, side profile, purple eyes",
            "appearance": {"hair": "long silver hair", "outfit": "dark blue knight attire", "accessories": []},
            "pose": {"body_pose": "standing in side profile", "hand_strategy": "hands at sides"},
            "props": [],
        }],
        "scene": {
            "type": "gothic cathedral square",
            "foreground_elements": ["stone floor", "steps"],
            "midground_elements": ["girl", "pillars"],
            "background_elements": ["gothic cathedral facade", "sky"],
            "focal_background": "cathedral rose window",
            "depth_structure": "deep, three-layer with atmospheric perspective",
        },
        "lighting": {
            "source": "sunset sun",
            "direction": "backlight from left",
            "affected_objects": ["girl silhouette", "cathedral facade"],
            "mood": "epic, dramatic",
            "allowed_blur_targets": [],
        },
        "style": {
            "medium": "digital painting",
            "rendering": "realistic with painterly touches",
            "lineart": "none",
            "color_palette": "golden and deep blue",
            "quality_tier": "high",
        },
    },
    "provenance": {},
    "safety": {},
    "model_targets": {},
}

MOCK_FLUX_LLM_RESPONSE = """A silver-haired girl with long flowing hair stands in side profile at the right foreground of a gothic cathedral square during sunset. She wears dark blue knight attire with a white cape billowing dramatically in the wind. Her purple eyes are visible in profile, expression determined. The gothic cathedral with its rose window dominates the left background. Golden sunset backlight creates a dramatic silhouette effect, with deep blue shadows contrasting against warm golden highlights. Epic fantasy digital illustration, realistic rendering, painterly atmosphere. Vertical composition emphasizing the grandeur of the architecture against the lone figure."""


# =============================================================================
# 测试
# =============================================================================

@pytest.mark.asyncio
async def test_workflow_b_vision_to_flux():
    """工作流 B: Vision IR → Flux Translator 消费验证。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_FLUX_LLM_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.plugin import BlueprintToFluxPlugin

        plugin = BlueprintToFluxPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_IR_FIXTURE,
            "language": "zh",
        }, {})

        assert "prompt" in result
        prompt = result["prompt"]
        assert len(prompt) > 0
        assert "[翻译失败]" not in prompt
        assert "silver-haired" in prompt.lower() or "silver hair" in prompt.lower()

        mock_call.assert_called_once()


@pytest.mark.asyncio
async def test_workflow_b_flux_receives_fact_card():
    """验证 Flux Translator 消费 fact_card 中的安全面部描述。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_FLUX_LLM_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.plugin import BlueprintToFluxPlugin

        plugin = BlueprintToFluxPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_IR_FIXTURE,
        }, {})

        # Flux 的 _build_user_prompt 应该包含 fact_card 信息（中文标签: "事实卡"）
        call_args = mock_call.call_args
        user_prompt = call_args.kwargs["user_prompt"]
        assert "事实卡" in user_prompt or "全景叙事" in user_prompt
        assert "safe_face_description" in user_prompt or "silver hair" in user_prompt.lower()


@pytest.mark.asyncio
async def test_workflow_b_composition_pose_task_mode():
    """验证 task_mode=composition_pose 不影响 Translator 行为。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_FLUX_LLM_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_flux.plugin import BlueprintToFluxPlugin

        plugin = BlueprintToFluxPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_IR_FIXTURE,
            "task_mode_override": "composition_pose",
        }, {})

        assert "prompt" in result
        assert "[翻译失败]" not in result["prompt"]
