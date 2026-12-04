"""工作流 D: Vision Blueprint(style_reference) → SDXL Translator

按 node_io_contract.md §6.4: SDXL 直出
[Image Input] → [Vision Blueprint(task_mode=style_reference)] → [Blueprint to SDXL] → [SDXL Gen]

验证：
1. Vision style_reference 模式产出的 IR 正确传递给 SDXL Translator
2. SDXL Translator 英文标签生成 + 风险词扫描
3. 干净的 prompt 通过 risk scan，污染的 prompt 触发重试
"""

import json
from unittest.mock import AsyncMock, patch

import pytest

# =============================================================================
# Mock 数据
# =============================================================================

# Vision Node style_reference 模式输出（侧重画风维度）
VISION_STYLE_REF_IR = {
    "meta": {
        "source_type": "image",
        "task_mode": "style_reference",
        "language": "zh",
        "version": "1.0.0",
        "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "vision_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一幅手绘水彩风格的风景画，秋日森林小径，金黄色与深红色树叶层叠，柔光透过树冠洒落，印象派笔触。",
        "en": "A hand-painted watercolor landscape, autumn forest path, golden and deep red layered foliage, soft light through canopy, impressionist brushwork.",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "无人物", "en": "no person"},
        "character": {"cn": "无", "en": "none"},
        "composition": {"cn": "纵构图，小径由近及远延伸", "en": "vertical, path receding from near to far"},
        "pose": {"cn": "无", "en": "none"},
        "outfit": {"cn": "无", "en": "none"},
        "scene": {"cn": "秋日森林小径", "en": "autumn forest path"},
        "lighting": {"cn": "柔光透过树冠，丁达尔效应", "en": "soft light through canopy, crepuscular rays"},
        "style": {"cn": "手绘水彩，印象派，柔和笔触，暖色调", "en": "hand-painted watercolor, impressionist, soft brushwork, warm color palette"},
        "director_notes": {"cn": "", "en": ""},
    },
    "fact_card": {
        "subjects": [],
        "scene": {
            "type": "autumn forest path",
            "foreground_elements": ["fallen leaves", "tree roots"],
            "midground_elements": ["winding path", "tree trunks"],
            "background_elements": ["dense forest", "light rays"],
            "focal_background": "vanishing point of path",
            "depth_structure": "deep, path leading to vanishing point",
        },
        "lighting": {
            "source": "sunlight through canopy",
            "direction": "top-down with rays",
            "affected_objects": ["path", "leaves", "forest floor"],
            "mood": "warm, serene, nostalgic",
            "allowed_blur_targets": ["distant trees", "background foliage"],
        },
        "style": {
            "medium": "watercolor",
            "rendering": "impressionist, soft brushwork",
            "lineart": "none, painterly edges",
            "color_palette": "golden yellow, deep red, burnt orange, warm brown",
            "quality_tier": "high",
        },
    },
    "provenance": {},
    "safety": {},
    "model_targets": {},
}

# SDXL 干净输出（无风险词，英文标签格式）
MOCK_SDXL_CLEAN_RESPONSE = "watercolor painting, autumn forest path, no person, golden autumn leaves, deep red foliage, layered trees, soft sunlight through canopy, crepuscular rays, impressionist style, soft brushwork, warm color palette, golden yellow, burnt orange, warm brown, painterly edges, masterpiece, high quality"

# SDXL 污染输出（含 banned 词汇）
MOCK_SDXL_POLLUTED_RESPONSE = "watercolor painting, autumn forest, blurred background, obscured details, unclear edges, impressionist style, warm colors"

# SDXL 重试后干净输出
MOCK_SDXL_RETRY_RESPONSE = "watercolor painting, autumn forest path, detailed foliage, soft focus background, impressionist style, gentle brushwork, warm color palette, masterpiece, high quality"


# =============================================================================
# 测试
# =============================================================================

@pytest.mark.asyncio
async def test_workflow_d_vision_to_sdxl_clean():
    """工作流 D: Vision style_ref IR → SDXL 标签 prompt（干净输出，无重试）。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_SDXL_CLEAN_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin

        plugin = BlueprintToSDXLPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_STYLE_REF_IR,
            "language": "zh",
            "enable_post_check": True,
        }, {})

        assert "prompt" in result
        prompt = result["prompt"]
        assert len(prompt) > 0
        assert "[Translation failed]" not in prompt

        # 只调用了一次（干净输出不需要重试）
        assert mock_call.call_count == 1

        # 验证干净输出通过 risk scan
        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
        scan_result = scan_prompt(prompt)
        assert scan_result["clean"] is True


@pytest.mark.asyncio
async def test_workflow_d_sdxl_risk_scan_retry():
    """验证 SDXL 风险词扫描：污染输出触发重试直到干净。"""
    call_count = 0
    responses = [MOCK_SDXL_POLLUTED_RESPONSE, MOCK_SDXL_RETRY_RESPONSE]

    async def mock_call_side_effect(*args, **kwargs):
        nonlocal call_count
        resp = responses[min(call_count, len(responses) - 1)]
        call_count += 1
        return resp

    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.side_effect = mock_call_side_effect

        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin

        plugin = BlueprintToSDXLPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_STYLE_REF_IR,
            "enable_post_check": True,
        }, {})

        assert "prompt" in result
        # 污染输出被重试，最终干净
        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.core.risk_scanner import scan_prompt
        scan_result = scan_prompt(result["prompt"])
        assert scan_result["clean"] is True
        assert mock_call.call_count >= 2  # 至少调用了两次（初始 + 重试）


@pytest.mark.asyncio
async def test_workflow_d_sdxl_disable_post_check():
    """验证 disable enable_post_check 时跳过风险扫描。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_SDXL_POLLUTED_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin

        plugin = BlueprintToSDXLPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_STYLE_REF_IR,
            "enable_post_check": False,
        }, {})

        # 即使输出含有污染词，因为 post_check 关闭，直接返回
        assert "prompt" in result
        assert "blurred" in result["prompt"]
        assert mock_call.call_count == 1  # 没有重试


@pytest.mark.asyncio
async def test_workflow_d_sdxl_style_reference_focus():
    """验证 SDXL Translator 在 style_reference 模式下关注画风维度。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_SDXL_CLEAN_RESPONSE

        from app.plugins.functional.visual_blueprint_system.blueprint_to_sdxl.plugin import BlueprintToSDXLPlugin

        plugin = BlueprintToSDXLPlugin()
        result = await plugin.execute({
            "visual_blueprint": VISION_STYLE_REF_IR,
            "task_mode_override": "style_reference",
        }, {})

        assert "prompt" in result
        prompt = result["prompt"]
        # style_reference IR 的画风信息应该出现在 prompt 中
        assert any(word in prompt.lower() for word in ["watercolor", "impressionist", "brushwork"])

        # 验证 user_prompt 包含 style 事实卡信息
        call_args = mock_call.call_args
        user_prompt = call_args.kwargs["user_prompt"]
        assert "watercolor" in user_prompt.lower() or "impressionist" in user_prompt.lower()
