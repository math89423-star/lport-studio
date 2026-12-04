"""工作流 C: Vision + Intent(reference_blueprint) → Cloud Translator

按 node_io_contract.md §6.3: 图文协作
[Image Input] → [Vision Blueprint] → visual_blueprint → [Intent Blueprint(reference_blueprint)] → [Cloud Translator]

验证：
1. Vision 输出的 IR 可以通过 reference_blueprint 端口传入 Intent Node
2. Intent Node 在收到 upstream 蓝图约束后产出融合 IR
3. Cloud Translator 消费融合 IR 产出导演式 prompt
"""

import json
from unittest.mock import AsyncMock, patch

import pytest

# =============================================================================
# Mock 数据
# =============================================================================

# 上游 Vision Node 输出的 IR（图像抽取的角色信息）
UPSTREAM_VISION_IR = {
    "meta": {
        "source_type": "image",
        "task_mode": "character_design",
        "language": "zh",
        "version": "1.0.0",
        "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "vision_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一位粉白短发少女站在樱花树下，蓝色眼眸清澈明亮，身穿水手服，画面温馨治愈。",
        "en": "A girl with pale pink short hair stands under cherry blossom tree, blue eyes clear and bright, wearing sailor uniform, warm and healing.",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1girl"},
        "character": {"cn": "粉白短发少女，蓝色眼眸，面容清秀", "en": "girl with pale pink short hair, blue eyes, delicate features"},
        "composition": {"cn": "竖构图，少女居中", "en": "vertical, girl centered"},
        "pose": {"cn": "站立抬头望花", "en": "standing, looking up at blossoms"},
        "outfit": {"cn": "深蓝水手服配红色领巾", "en": "navy sailor uniform with red scarf"},
        "scene": {"cn": "樱花树林", "en": "cherry blossom grove"},
        "lighting": {"cn": "春日柔光", "en": "soft spring sunlight"},
        "style": {"cn": "日系动漫风格", "en": "anime style"},
        "director_notes": {"cn": "", "en": ""},
    },
    "fact_card": {
        "subjects": [{
            "id": "s1",
            "role": "primary",
            "position": "center",
            "subject_type": "person",
            "face_classification": "A",
            "face_classification_reason": "face fully visible and clear",
            "occluder_name": None,
            "back_view": False,
            "visible_features": ["face", "hair", "eyes", "smile", "outfit"],
            "safe_face_description_zh": "粉白短发，蓝色眼眸，温柔微笑",
            "safe_face_description_sdxl": "pale pink short hair, blue eyes, gentle smile",
            "appearance": {"hair": "pale pink short hair", "outfit": "navy sailor uniform", "accessories": ["red scarf"]},
            "pose": {"body_pose": "standing looking up", "hand_strategy": "hands clasped behind back"},
            "props": [],
        }],
        "scene": {
            "type": "cherry blossom grove",
            "foreground_elements": ["falling petals", "grass"],
            "midground_elements": ["girl", "cherry tree trunk"],
            "background_elements": ["cherry trees", "blue sky"],
            "focal_background": "cherry blossom canopy",
            "depth_structure": "layered, shallow depth",
        },
        "lighting": {
            "source": "sunlight",
            "direction": "top-down diffused",
            "affected_objects": ["girl", "petals"],
            "mood": "warm, healing",
            "allowed_blur_targets": ["background trees"],
        },
        "style": {
            "medium": "anime",
            "rendering": "cel shading",
            "lineart": "clean thin lines",
            "color_palette": "pastel pink, navy blue, soft green",
            "quality_tier": "high",
        },
    },
    "provenance": {
        "user_stated_fields": [],
        "visual_observed_fields": ["fact_card.subjects[0].appearance.hair", "fact_card.subjects[0].appearance.outfit"],
        "inferred_fields": [],
        "defaulted_fields": [],
        "low_confidence_fields": [],
    },
    "safety": {},
    "model_targets": {},
}

# Intent Node 收到 reference 后的融合输出
MOCK_INTENT_MERGED_RESPONSE = json.dumps({
    "panoramic_narrative": {
        "cn": "春天校园樱花树下，粉白短发的少女抬头望着飘落的花瓣，身穿深蓝色水手服，红色领巾随风轻扬，画面温暖治愈充满青春气息。",
        "en": "Under cherry blossom trees on campus in spring, a girl with pale pink short hair looks up at falling petals, wearing navy sailor uniform with red scarf fluttering, youthful and warm.",
    },
    "dimension_narratives": {
        "entity_count": {"cn": "一位少女", "en": "1girl"},
        "character": {"cn": "粉白短发少女，蓝色眼眸，温柔微笑，青春气质", "en": "girl with pale pink short hair, blue eyes, gentle smile, youthful"},
        "composition": {"cn": "竖构图，少女居中偏下", "en": "vertical, girl centered slightly lower"},
        "pose": {"cn": "站立仰头望花，双手背后", "en": "standing looking up, hands behind back"},
        "outfit": {"cn": "深蓝色水手服，红色领巾", "en": "navy sailor uniform, red scarf"},
        "scene": {"cn": "校园樱花树林", "en": "campus cherry blossom grove"},
        "lighting": {"cn": "春日上午柔和光，花瓣间漏光", "en": "soft spring morning light, dappled through blossoms"},
        "style": {"cn": "新海诚风格细腻背景，日系动漫角色", "en": "Makoto Shinkai-style detailed background, anime character"},
        "director_notes": {"cn": "", "en": ""},
    },
    "user_stated": ["scene.context", "style.rendering_quality"],
    "inferred": ["lighting.time_of_day"],
})

MOCK_CLOUD_FINAL_RESPONSE = """在春日校园的樱花树林中，一位粉白短发的少女静静站立，她抬起头仰望着从枝头缓缓飘落的淡粉花瓣。

**角色刻画**：蓝色眼眸清澈明亮，温柔微笑中透着青春的气息。深蓝色水手服的领口系着一条鲜艳的红色领巾，微风拂过时轻轻扬起。

**空间构成**：竖构图将少女置于画面中央偏下位置，让漫天樱花占据上方空间，营造出身处花雨之中的沉浸感。

**光影设计**：春日上午的柔和阳光从樱花枝叶间洒落，形成斑驳的光斑点缀在少女身上和地面上。

**风格定位**：新海诚式的细腻背景处理配合日系动漫角色风格，色彩以淡粉、深蓝、嫩绿为主调，营造出温暖治愈的青春画面。"""


# =============================================================================
# 测试
# =============================================================================

@pytest.mark.asyncio
async def test_workflow_c_vision_intent_to_cloud():
    """工作流 C: Vision IR → Intent(reference_blueprint) → Cloud prompt。"""
    mock_call_api = AsyncMock()
    mock_call_api.side_effect = [MOCK_INTENT_MERGED_RESPONSE, MOCK_CLOUD_FINAL_RESPONSE]

    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        mock_call_api,
    ), patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):

        # Step 1: Intent Blueprint（消费上游 Vision IR 作为 reference）
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

        intent_plugin = IntentBlueprintPlugin()
        intent_result = await intent_plugin.execute({
            "user_intent_text": "让这个角色站在樱花树下，新海诚风格，春天的校园",
            "task_mode": "general",
            "language": "zh",
            "reference_blueprint": UPSTREAM_VISION_IR,
        }, {})

        assert "visual_blueprint" in intent_result
        ir = intent_result["visual_blueprint"]
        assert ir["meta"]["source_type"] == "intent"
        assert ir["fact_card"] is None  # Intent 输出 fact_card 必须为 null

        # 验证 reference_blueprint 的影响：Intent 融合了上游角色信息
        narrative_cn = ir["panoramic_narrative"]["cn"]
        assert "水手服" in narrative_cn or "sailor" in narrative_cn.lower()

        # Step 2: Cloud Translator 消费融合后的 IR
        from app.plugins.functional.visual_blueprint_system.blueprint_to_cloud.plugin import BlueprintToCloudPlugin

        cloud_plugin = BlueprintToCloudPlugin()
        cloud_result = await cloud_plugin.execute({
            "visual_blueprint": ir,
            "language": "zh",
        }, {})

        assert "prompt" in cloud_result
        prompt = cloud_result["prompt"]
        assert len(prompt) > 0
        assert "[翻译失败]" not in prompt

        # 验证 LLM 被调用（Intent + Cloud 共 2 次）
        assert mock_call_api.call_count == 2


@pytest.mark.asyncio
async def test_workflow_c_reference_blueprint_constrains_intent():
    """验证 reference_blueprint 的约束作用：Intent 收到 upstream 后追加约束指令。"""
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_INTENT_MERGED_RESPONSE

        from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

        plugin = IntentBlueprintPlugin()
        await plugin.execute({
            "user_intent_text": "让角色站在樱花树下",
            "reference_blueprint": UPSTREAM_VISION_IR,
        }, {})

        # 验证 system_prompt 中包含上游蓝图约束
        call_args = mock_call.call_args
        system_prompt = call_args.kwargs["system_prompt"]
        assert "上游蓝图约束" in system_prompt
        assert "视觉一致性" in system_prompt


@pytest.mark.asyncio
async def test_workflow_c_provenance_merge():
    """验证 reference_blueprint 存在时，_merge_reference_blueprint 被调用。

    _merge_reference_blueprint 合并上游的 user_stated_fields（以 reference. 前缀）。
    Vision Node 的 user_stated_fields 通常为空（Vision 使用 visual_observed_fields），
    所以此处验证 merge 逻辑不会因 vision_observed_fields 而误触发。
    """
    with patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.call_api",
        new_callable=AsyncMock,
    ) as mock_call, patch(
        "app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
        return_value={"api_key": "test", "base_url": "http://test", "model": "test"},
    ):
        mock_call.return_value = MOCK_INTENT_MERGED_RESPONSE

        from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

        plugin = IntentBlueprintPlugin()
        result = await plugin.execute({
            "user_intent_text": "让角色站在樱花树下",
            "reference_blueprint": UPSTREAM_VISION_IR,
        }, {})

        ir = result["visual_blueprint"]
        provenance = ir.get("provenance", {})
        user_stated = provenance.get("user_stated_fields", [])

        # LLM 报告的 user_stated 应包含场景和渲染质量
        assert "scene.context" in user_stated
        assert "style.rendering_quality" in user_stated

        # Vision Node 的 visual_observed_fields != user_stated_fields，
        # 不应被错误合并为 reference.* 字段
        ref_fields = [f for f in user_stated if f.startswith("reference.")]
        assert len(ref_fields) == 0, (
            f"Vision observed fields should NOT be merged as reference.* (only user_stated_fields are), got: {ref_fields}"
        )
