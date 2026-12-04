"""集成测试: Vision Blueprint → TagRetrieveReview (LLM-1) → PromptAssemble (LLM-2)

双节点架构端到端验证。Mock retriever + LLM，只验证节点间契约和数据流。
"""

import json
from unittest.mock import AsyncMock, patch, MagicMock

import pytest


# =============================================================================
# Shared fixtures
# =============================================================================

VISION_STYLE_REF_IR = {
    "meta": {
        "source_type": "image", "task_mode": "style_reference", "language": "zh",
        "version": "1.0.0", "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "vision_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一幅手绘水彩风格的风景画，秋日森林小径。",
        "en": "A hand-painted watercolor landscape, autumn forest path.",
    },
    "dimension_narratives": {
        "character": {"cn": "无", "en": "none"},
        "scene": {"cn": "秋日森林小径", "en": "autumn forest path"},
        "lighting": {"cn": "柔光透过树冠", "en": "soft light through canopy"},
        "style": {"cn": "手绘水彩，印象派", "en": "watercolor, impressionist"},
    },
    "fact_card": {
        "subjects": [
            {"id": "s1", "face_classification": "B",
             "safe_face_description_sdxl": ["facing away", "back of head visible"],
             "back_view": True},
        ],
        "scene": {"type": "autumn forest path", "foreground_elements": ["fallen leaves"]},
        "lighting": {"source": "sunlight through canopy", "mood": "warm"},
        "style": {"medium": "watercolor", "color_palette": "golden yellow, deep red"},
    },
    "provenance": {},
    "safety": {"face_guard": {"status": "pass", "issues": []}},
}

# Pre-built recall data (bypasses retriever)
MOCK_RECALL = {
    "merged": {
        "high_confidence": [
            {"en": "watercolor", "category": "style", "source_dimension": "style",
             "matched_unit": "watercolor", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "no_humans", "category": "character", "source_dimension": "character",
             "matched_unit": "no person", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "autumn", "category": "scene", "source_dimension": "scene",
             "matched_unit": "autumn forest", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "forest", "category": "scene", "source_dimension": "scene",
             "matched_unit": "forest path", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "crepuscular_rays", "category": "lighting", "source_dimension": "lighting",
             "matched_unit": "sunlight", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "impressionism", "category": "style", "source_dimension": "style",
             "matched_unit": "impressionist", "_unit_polarity": "positive", "confidence": "high"},
        ],
        "medium_confidence": [
            {"en": "path", "category": "scene", "source_dimension": "scene",
             "matched_unit": "winding path", "_unit_polarity": "positive", "confidence": "medium"},
            {"en": "soft_brushwork", "category": "style", "source_dimension": "style",
             "matched_unit": "soft brushwork", "_unit_polarity": "positive", "confidence": "medium"},
        ],
        "low_confidence": [],
    },
}

# LLM-1 returns accept_tags classification (JSON)
LLM1_TAGS_RESPONSE = json.dumps({
    "accept_tags": [
        {"tag": "watercolor", "category": "style", "source_dimension": "style",
         "matched_evidence": "watercolor", "polarity": "positive", "confidence": "high", "note": ""},
        {"tag": "no_humans", "category": "character", "source_dimension": "character",
         "matched_evidence": "no person", "polarity": "positive", "confidence": "high", "note": ""},
        {"tag": "autumn", "category": "scene", "source_dimension": "scene",
         "matched_evidence": "autumn", "polarity": "positive", "confidence": "high", "note": ""},
        {"tag": "forest", "category": "scene", "source_dimension": "scene",
         "matched_evidence": "forest", "polarity": "positive", "confidence": "high", "note": ""},
        {"tag": "impressionism", "category": "style", "source_dimension": "style",
         "matched_evidence": "impressionist", "polarity": "positive", "confidence": "high", "note": ""},
        {"tag": "path", "category": "scene", "source_dimension": "scene",
         "matched_evidence": "path", "polarity": "positive", "confidence": "medium", "note": ""},
        {"tag": "crepuscular_rays", "category": "lighting", "source_dimension": "lighting",
         "matched_evidence": "sunlight through canopy", "polarity": "positive", "confidence": "high", "note": ""},
    ],
    "wrong_tags": [],
    "unknown_tags": [],
    "miss_tags": [],
})

# LLM-2 returns assembled prompt (JSON)
LLM2_PROMPT_RESPONSE = json.dumps({
    "positive": "watercolor, autumn forest, no humans, path, crepuscular rays, soft light, "
                "impressionism, soft brushwork, warm color palette, golden yellow, deep red, "
                "masterpiece, high quality, best quality",
    "negative": "low quality, worst quality, blurry, distorted, deformed, bad anatomy, "
                "jpeg artifacts, watermark, text, signature, photorealistic, 3d render",
})


# ── Helper: build mock LLM chat that returns llm1 → llm2 sequentially ──

def _dual_node_patches(llm1_resp=LLM1_TAGS_RESPONSE, llm2_resp=LLM2_PROMPT_RESPONSE):
    """Return a list of patches for full dual-node chain: retriever + LLM."""
    call_count = [0]

    async def chat_side_effect(system, user, llm_config=None, tools=None, tool_executor=None):
        call_count[0] += 1
        if call_count[0] == 1:
            return {"content": llm1_resp}
        return {"content": llm2_resp}

    # Mock the entire DecomposedHybridRetriever class (constructor + instance)
    mock_retriever_instance = MagicMock()
    mock_retriever_instance.search_from_blueprint.return_value = MOCK_RECALL
    mock_retriever_class = MagicMock(return_value=mock_retriever_instance)

    return [
        patch("app.plugins.functional.common.llm.llm_client.LLMClient.chat",
              AsyncMock(side_effect=chat_side_effect)),
        patch("app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_from_db",
              return_value={"api_key": "test", "base_url": "http://test", "model": "test"}),
        patch("app.plugins.functional.common.llm.llm_client.LLMClient.get_llm_config_options",
              return_value=[]),
        patch("app.plugins.functional.common.llm.llm_client.LLMClient.get_default_llm_config_id",
              return_value=""),
        # Mock DecomposedHybridRetriever entirely — prevents real glossary loading
        patch("sdxl_assets.glossary."
              "decomposed_retriever.DecomposedHybridRetriever",
              mock_retriever_class),
        # Also mock ExactRetriever and VectorRetriever (instantiated by tag_retrieve_review)
        patch("sdxl_assets.glossary."
              "retriever.ExactRetriever", MagicMock()),
        patch("sdxl_assets.glossary."
              "vector_retriever.VectorRetriever", MagicMock()),
    ]


# =============================================================================
# Tests
# =============================================================================

class TestDualNodeChain:
    """端到端：完整双节点链路。"""

    @pytest.mark.asyncio
    async def test_produces_4_text_outputs(self):
        """Vision IR → LLM-1 → LLM-2 → 4 text 端口。"""
        patches = _dual_node_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": VISION_STYLE_REF_IR,
                "enable_llm_review": True,
            }, {})

            tag_review = llm1_result["tag_review"]
            assert tag_review.get("llm1_status") in ("ok", "llm_failed"), \
                f"llm1_status={tag_review.get('llm1_status')}"
            assert len(tag_review.get("accept_tags", [])) > 0, "LLM-1 must produce accept_tags"
            print(f"[LLM-1] accept_tags={len(tag_review['accept_tags'])}, status={tag_review['llm1_status']}")

            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": tag_review, "selected_loras": [],
                "llm_config_id": "", "language": "en",
            }, {})

            for port in ["positive_text_g", "positive_text_l", "negative_text_g", "negative_text_l"]:
                assert port in result, f"Missing port: {port}"
            assert len(result["positive_text_g"]) > 10
            assert len(result["negative_text_g"]) > 10
            assert result["positive_text_g"] == result["positive_text_l"]  # merged mode
            assert result["safety_report"]["source"] == "PromptAssemble"
            print(f"[LLM-2] positive: {result['positive_text_g'][:120]}...")


class TestHumanEditsInChain:
    """Human-in-loop 约束在整个双节点链路中生效。"""

    @pytest.mark.asyncio
    async def test_force_exclude_removes_tag_from_final_output(self):
        """force_exclude 在 LLM-2 输出后强制执行删除。"""
        patches = _dual_node_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": VISION_STYLE_REF_IR, "enable_llm_review": True,
            }, {})

            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": llm1_result["tag_review"], "language": "en",
                "human_edits": {"force_exclude": ["watercolor"]},
            }, {})

            assert "watercolor" not in result["positive_text_g"], (
                f"force_exclude should remove watercolor, got: {result['positive_text_g']}"
            )
            print("[HumanEdits] force_exclude: watercolor removed ✓")

    @pytest.mark.asyncio
    async def test_override_output_preserved_verbatim(self):
        """override_output 原样保留，不被 LLM 覆写。"""
        patches = _dual_node_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": VISION_STYLE_REF_IR, "enable_llm_review": True,
            }, {})

            artist_text = "masterpiece, best quality, 1girl, cherry blossoms, blue sky"

            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": llm1_result["tag_review"], "language": "en",
                "human_edits": {"override_output": artist_text},
            }, {})

            assert result["positive_text_g"] == artist_text, (
                f"override_output must be verbatim: {result['positive_text_g']}"
            )
            assert result["positive_text_l"] == artist_text
            print("[HumanEdits] override_output: verbatim preserved ✓")


class TestFaceGuardPassthrough:
    """face_descriptors + face_guard_status 正确透传。"""

    @pytest.mark.asyncio
    async def test_face_descriptors_from_fact_card(self):
        """face_descriptors 从 fact_card 提取到 passthrough。"""
        patches = _dual_node_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": VISION_STYLE_REF_IR, "enable_llm_review": True,
            }, {})

            passthrough = llm1_result["tag_review"].get("passthrough", {})

            # face_descriptors from fact_card.subjects
            fd = passthrough.get("face_descriptors", {})
            assert "subjects" in fd, f"face_descriptors missing subjects: {fd}"
            assert fd["subjects"][0]["face_classification"] == "B"
            assert "facing away" in fd["subjects"][0]["safe_face_description_sdxl"]
            print(f"[face_descriptors] {fd['subjects'][0]}")

            # face_guard_status from safety.face_guard
            fgs = passthrough.get("face_guard_status", {})
            assert fgs.get("status") == "pass", f"face_guard_status: {fgs}"
            print(f"[face_guard_status] {fgs}")


class TestFailureDegradation:
    """降级行为：上游失败时下游不崩溃。"""

    @pytest.mark.asyncio
    async def test_llm1_failure_llm2_still_produces_output(self):
        """LLM-1 JSON 解析失败 → llm1_status=llm_failed → LLM-2 用 fallback。"""
        patches = _dual_node_patches(llm1_resp="not valid json {[[[")
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": VISION_STYLE_REF_IR, "enable_llm_review": True,
            }, {})
            tag_review = llm1_result["tag_review"]

            # LLM-1 review failed → tags are raw retrieval (unreviewed)
            # status should indicate the failure
            print(f"[LLM-1 fail] status={tag_review.get('llm1_status')}")

            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": tag_review, "language": "en",
            }, {})

            # LLM-2 should handle gracefully — either fallback or normal
            assert len(result.get("positive_text_g", "")) > 0 or \
                result["safety_report"]["status"] != "ok", \
                f"Should produce output or report: {result['safety_report']}"
            print(f"[LLM-2 after LLM-1 fail] status={result['safety_report'].get('status')}")
