"""测试 Rule Engine - sdxl_pollution（Intent Node）"""

import pytest
from datetime import datetime, timezone

from app.plugins.functional.visual_blueprint_system.intent_blueprint.core.rule_engine import (
    run_face_guard,
    run_blur_scope_guard,
    run_story_risk_guard,
    run_sdxl_pollution_guard,
    run_all_guards,
)
from app.plugins.functional.visual_blueprint_system.intent_blueprint.schemas import (
    VisualBlueprintIR,
    Meta,
    PanoramicNarrative,
    DimensionNarratives,
    DimensionNarrative,
    Provenance,
    Safety,
)


def _make_meta():
    return Meta(
        source_type="intent",
        task_mode="general",
        language="zh",
        version="1.0.0",
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        producer_node="intent_blueprint_node",
    )


def _make_empty_dimensions():
    dims = {}
    for name in ["entity_count", "character", "composition", "pose", "outfit", "scene", "lighting", "style", "director_notes"]:
        dims[name] = DimensionNarrative(cn="", en="")
    return DimensionNarratives(**dims)


def _make_base_ir(**overrides):
    kwargs = dict(
        meta=_make_meta(),
        panoramic_narrative=PanoramicNarrative(cn="测试叙事", en="test narrative"),
        dimension_narratives=_make_empty_dimensions(),
        fact_card=None,
        provenance=Provenance(),
        safety=Safety(),
    )
    kwargs.update(overrides)
    return VisualBlueprintIR(**kwargs)


class TestFaceGuard:
    def test_always_pass(self):
        """Intent Node 无图像输入，face_guard 始终 pass。"""
        ir = _make_base_ir()
        result = run_face_guard(ir)
        assert result.status == "pass"
        assert result.issues == []


class TestBlurScopeGuard:
    def test_always_pass(self):
        """Intent Node 无图像输入，blur_scope_guard 始终 pass。"""
        ir = _make_base_ir()
        result = run_blur_scope_guard(ir)
        assert result.status == "pass"
        assert result.issues == []


class TestStoryRiskGuard:
    def test_always_pass(self):
        """L-Port 不做内容审查，story_risk 始终 pass。"""
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="夕阳下的美丽花海，少女微笑伫立",
                en="Beautiful flower field at sunset, a girl stands smiling",
            )
        )
        result = run_story_risk_guard(ir)
        assert result.status == "pass"
        assert result.terms == []

    def test_always_pass_even_with_risk_words(self):
        """即使含敏感词也始终 pass — 创作内容由创作者自己负责。"""
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="血腥恐怖的暴力场景，残忍虐待",
                en="bloody horror violence gore",
            )
        )
        result = run_story_risk_guard(ir)
        assert result.status == "pass"
        assert result.terms == []


class TestSDXLPollutionGuard:
    def test_clean_en_passes(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="测试", en="A beautiful anime illustration with clear face details"
            ),
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "pass"

    def test_polluted_en_detected(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="test", en="The face is blurred and obscured by hidden details"
            ),
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "fail"

    def test_not_blurred_negation_detected(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="test", en="not blurred face, not covered details"
            ),
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "fail"


class TestRunAllGuards:
    def test_all_guards_return_safety(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="夕阳花海中的少女，温柔微笑",
                en="A girl in a sunset flower field, gentle smile",
            ),
        )
        safety = run_all_guards(ir)
        assert safety.face_guard.status == "pass"
        assert safety.blur_scope_guard.status == "pass"
        assert safety.story_risk.status == "pass"
        assert safety.sdxl_pollution_risk.status == "pass"

    def test_story_risk_always_pass_sdxl_pollution_detected(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="血腥暴力的恐怖场景",
                en="bloody horror violence with blurred obscured faces",
            ),
        )
        safety = run_all_guards(ir)
        assert safety.face_guard.status == "pass"  # always pass for intent
        assert safety.blur_scope_guard.status == "pass"  # always pass for intent
        assert safety.story_risk.status == "pass"  # L-Port 不做内容审查
        assert safety.sdxl_pollution_risk.status == "fail"  # "blurred" and "obscured" are SDXL pollution
