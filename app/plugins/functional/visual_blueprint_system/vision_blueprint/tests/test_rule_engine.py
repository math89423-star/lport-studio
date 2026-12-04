"""测试 Rule Engine - 3 类 Safety Guard（质量审查）"""

import pytest
from datetime import datetime, timezone

from app.plugins.functional.visual_blueprint_system.vision_blueprint.core.rule_engine import (
    run_face_guard,
    run_blur_scope_guard,
    run_story_risk_guard,
    run_sdxl_pollution_guard,
    run_all_guards,
)
from app.plugins.functional.visual_blueprint_system.vision_blueprint.schemas import (
    VisualBlueprintIR,
    Meta,
    PanoramicNarrative,
    DimensionNarratives,
    DimensionNarrative,
    FactCard,
    Subject,
    SubjectAppearance,
    SubjectPose,
    SceneFact,
    LightingFact,
    StyleFact,
    Provenance,
    Safety,
)


def _make_meta(source_type="image"):
    return Meta(
        source_type=source_type,
        task_mode="general",
        language="zh",
        version="1.0.0",
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        producer_node="vision_blueprint_node",
    )


def _make_empty_dimensions():
    dims = {}
    for name in ["entity_count", "character", "composition", "pose", "outfit", "scene", "lighting", "style", "director_notes"]:
        dims[name] = DimensionNarrative(cn="", en="")
    return DimensionNarratives(**dims)


def _make_minimal_fact_card():
    """构造一个最小合法 FactCard，满足 _check_fact_card_presence 校验。"""
    return FactCard(
        subjects=[
            Subject(
                id="s1",
                role="primary",
                position="center",
                subject_type="person",
                face_classification="A",
                face_classification_reason="正面可见",
                occluder_name=None,
                visible_features=["eye", "nose", "mouth"],
                safe_face_description_zh="正面清晰可见",
                safe_face_description_sdxl=["clear front face"],
            )
        ]
    )


def _make_base_ir(**overrides):
    kwargs = dict(
        meta=_make_meta(),
        panoramic_narrative=PanoramicNarrative(cn="测试全景叙事", en="test panoramic narrative"),
        dimension_narratives=_make_empty_dimensions(),
        fact_card=_make_minimal_fact_card(),
        provenance=Provenance(),
        safety=Safety(),
    )
    kwargs.update(overrides)
    return VisualBlueprintIR(**kwargs)


class TestFaceGuard:
    def test_clean_ir_passes(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="正面清晰可见",
                        occluder_name=None,
                        visible_features=["eye", "nose", "mouth"],
                        safe_face_description_zh="正面清晰可见",
                        safe_face_description_sdxl=["clear front face"],
                    )
                ]
            )
        )
        result = run_face_guard(ir)
        assert result.status == "pass"

    def test_face_pollution_in_narrative_fails(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="画面中人物脸部模糊不清",
                en="The face is blurred and unclear",
            )
        )
        result = run_face_guard(ir)
        assert result.status == "fail"
        assert any("脸部模糊" in i or "blurred" in i for i in result.issues)

    def test_face_pollution_in_safe_description_fails(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="visible",
                        occluder_name=None,
                        visible_features=["eye"],
                        safe_face_description_zh="面部区域模糊处理过的脸部",
                        safe_face_description_sdxl=["face obscured by blur"],
                    )
                ]
            )
        )
        result = run_face_guard(ir)
        assert result.status == "fail"

    def test_b_class_without_occluder_warns(self):
        """B 类无 occluder_name 被 rule_engine 检测（绕过 Pydantic validator 测试双重防护）。"""
        ir = _make_base_ir()
        # 使用 model_construct 绕过 Pydantic validator，模拟脏数据
        bad_subject = Subject.model_construct(
            id="s1",
            role="primary",
            position="center",
            subject_type="person",
            face_classification="B",
            face_classification_reason="口罩遮挡",
            occluder_name=None,
            visible_features=[],
            safe_face_description_zh="",
            safe_face_description_sdxl=[],
            appearance=SubjectAppearance(),
            pose=SubjectPose(),
            props=[],
            back_view=False,
        )
        bad_fc = FactCard.model_construct(
            subjects=[bad_subject],
            scene=SceneFact(),
            lighting=LightingFact(),
            style=StyleFact(),
        )
        ir = VisualBlueprintIR.model_construct(
            meta=ir.meta,
            panoramic_narrative=ir.panoramic_narrative,
            dimension_narratives=ir.dimension_narratives,
            fact_card=bad_fc,
            provenance=ir.provenance,
            safety=ir.safety,
        )
        result = run_face_guard(ir)
        assert result.status == "fail"

    def test_rectangular_blur_detected(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="人物脸部有 rectangular blur 处理",
                en="Face has rectangular blur applied",
            )
        )
        result = run_face_guard(ir)
        assert result.status == "fail"


class TestBlurScopeGuard:
    def test_allowed_blur_targets_pass(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                lighting=LightingFact(
                    allowed_blur_targets=["前景花卉虚化", "空气透视", "背景景深"],
                )
            )
        )
        result = run_blur_scope_guard(ir)
        assert result.status == "pass"

    def test_face_in_allowed_blur_fails(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                lighting=LightingFact(
                    allowed_blur_targets=["脸部模糊", "前景花卉虚化"],
                )
            )
        )
        result = run_blur_scope_guard(ir)
        assert result.status == "fail"
        assert any("脸部" in i for i in result.issues)

    def test_eye_in_blur_targets_fails(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                lighting=LightingFact(
                    allowed_blur_targets=["眼睛虚化"],
                )
            )
        )
        result = run_blur_scope_guard(ir)
        assert result.status == "fail"


class TestStoryRiskGuard:
    def test_always_pass(self):
        """L-Port 不做内容审查，story_risk 始终 pass。"""
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="夕阳下的美丽花海",
                en="Beautiful flower field at sunset",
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
    def test_clean_sdxl_tags_pass(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="visible",
                        occluder_name=None,
                        visible_features=["eye", "nose", "mouth"],
                        safe_face_description_zh="正面清晰",
                        safe_face_description_sdxl=[
                            "clear side profile",
                            "visible blue eye",
                            "delicate nose line",
                        ],
                    )
                ]
            ),
            panoramic_narrative=PanoramicNarrative(
                cn="测试", en="A beautiful anime illustration with clear face details"
            ),
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "pass"

    def test_sdxl_polluted_tag_detected(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="visible",
                        occluder_name=None,
                        visible_features=["eye"],
                        safe_face_description_zh="正面",
                        safe_face_description_sdxl=["blurred face", "obscured details"],
                    )
                ]
            )
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "fail"

    def test_sdxl_pollution_in_narrative_detected(self):
        ir = _make_base_ir(
            panoramic_narrative=PanoramicNarrative(
                cn="test", en="The face is blurred and obscured by hidden details"
            )
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "fail"

    def test_not_blurred_negation_detected(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="visible",
                        occluder_name=None,
                        visible_features=["eye"],
                        safe_face_description_zh="正面",
                        safe_face_description_sdxl=["not blurred", "not covered face"],
                    )
                ]
            )
        )
        result = run_sdxl_pollution_guard(ir)
        assert result.status == "fail"


class TestRunAllGuards:
    def test_all_guards_return_safety(self):
        ir = _make_base_ir(
            fact_card=FactCard(
                subjects=[
                    Subject(
                        id="s1",
                        role="primary",
                        position="center",
                        subject_type="person",
                        face_classification="A",
                        face_classification_reason="正面可见",
                        occluder_name=None,
                        visible_features=["eye", "nose", "mouth"],
                        safe_face_description_zh="正面清晰可见",
                        safe_face_description_sdxl=["clear front face"],
                    )
                ],
                lighting=LightingFact(allowed_blur_targets=["前景花卉虚化"]),
            ),
            panoramic_narrative=PanoramicNarrative(
                cn="夕阳花海中的少女", en="Girl in sunset flower field"
            ),
        )
        safety = run_all_guards(ir)
        assert safety.face_guard.status == "pass"
        assert safety.blur_scope_guard.status == "pass"
        assert safety.story_risk.status == "pass"
        assert safety.sdxl_pollution_risk.status == "pass"
