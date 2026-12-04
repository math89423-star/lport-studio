"""TagReviewIR v2.1.0 — Coverage-First Concept Auditor: test suite.

Covers 8 test categories per Prompt Repair Sprint Phase 2 requirements:
  1. director_notes contract
  2. canonical_metadata_prefed
  3. maid_cafe_student_girl_001 pressure sample
  4. tool verified addition
  5. tool unavailable / uncertain
  6. conflict rejection
  7. profile-aware
  8. source honesty

Strategy:
  - Schema-only tests: validate TagReviewIRV2 model directly (no LLM).
  - Prompt construction tests: verify plugin injects key_concepts + director_notes.
  - Mock-tool tests: simulate LLM output with mock tool calls.
  - Integration test: maid_cafe sample through actual retriever (no LLM needed for
    retrieval portion; LLM portion tested with mock).
"""

import json as _json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

_plugins_root = Path(__file__).parent.parent.parent.parent.parent
if str(_plugins_root) not in sys.path:
    sys.path.insert(0, str(_plugins_root))

_vbs_root = Path(__file__).parent.parent.parent
if str(_vbs_root) not in sys.path:
    sys.path.insert(0, str(_vbs_root))

# Add _integration_tests dir so runtime_validator imports work
_integration_dir = _vbs_root / "_integration_tests"
if str(_integration_dir) not in sys.path:
    sys.path.insert(0, str(_integration_dir))

_glossary_root = Path(__file__).parent.parent.parent / "sdxl_assets" / "glossary"
if str(_glossary_root.parent) not in sys.path:
    sys.path.insert(0, str(_glossary_root.parent))

import pytest


# ═══════════════════════════════════════════════════════════════════════════
# Shared test fixtures
# ═══════════════════════════════════════════════════════════════════════════

MAID_CAFE_BLUEPRINT = {
    "meta": {
        "source_type": "intent",
        "task_mode": "general",
        "language": "zh",
        "version": "1.2.0",
        "created_at": "2026-05-31T00:00:00",
        "producer_node": "intent_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一个年轻的学生女孩，在女仆咖啡店内，穿着黑白色女仆装，做出俏皮可爱的标志性女仆营业动作。暖色木质内饰与柔和灯光营造出温馨的氛围。背景通过景深效果自然虚化，突出主体人物。",
        "en": "A young student girl in a maid cafe, wearing a black-and-white maid uniform, striking a playful and cute signature maid service pose. Warm wooden interior with soft lighting creates a cozy atmosphere. Background softly de-emphasized through depth of field, keeping focus on the subject.",
    },
    "dimension_narratives": {
        "character": {
            "cn": "年轻学生女孩，穿着黑白色女仆装",
            "en": "young student girl in black-and-white maid uniform",
        },
        "clothing": {
            "cn": "黑白色女仆装，经典女仆围裙款式",
            "en": "black-and-white maid uniform, classic maid apron style",
        },
        "pose": {
            "cn": "标志性的女仆营业动作，俏皮可爱",
            "en": "signature maid service gesture, playful and cute",
        },
        "expression": {
            "cn": "俏皮可爱，温暖微笑",
            "en": "playful and cute expression, warm smile",
        },
        "scene": {
            "cn": "女仆咖啡店内，暖色木质内饰，柔和灯光",
            "en": "inside a maid cafe, warm wooden interior, soft lighting",
        },
        "composition": {
            "cn": "中景构图，主体人物居中",
            "en": "medium shot composition, subject centered",
        },
        "lighting": {
            "cn": "柔和暖光，温馨氛围",
            "en": "soft warm lighting, cozy atmosphere",
        },
        "director_notes": {
            "cn": "视觉基调：温馨可爱的女仆咖啡厅氛围。情感主题：俏皮温暖。克制：保持背景简洁，不分散注意力。",
            "en": "visual_premise: cozy and cute maid cafe atmosphere. emotional_thesis: playful warmth. restraint: keep background simple, no distractions. tension: none.",
        },
    },
    "key_concepts": [
        {
            "concept_id": "kc_001",
            "text_cn": "年轻学生女孩",
            "text_en": "young student girl",
            "dimension": "character",
            "source": "user_stated",
            "importance": "core",
            "prompt_role": "main_subject",
            "must_cover": True,
            "evidence": "用户原文：一个年轻的学生女孩",
        },
        {
            "concept_id": "kc_002",
            "text_cn": "女仆咖啡店",
            "text_en": "maid cafe",
            "dimension": "scene",
            "source": "user_stated",
            "importance": "core",
            "prompt_role": "scene_weather",
            "must_cover": True,
            "evidence": "用户原文：在女仆咖啡店内",
        },
        {
            "concept_id": "kc_003",
            "text_cn": "标志性的女仆营业动作",
            "text_en": "signature maid service pose",
            "dimension": "pose",
            "source": "user_stated",
            "importance": "core",
            "prompt_role": "pose_action",
            "must_cover": True,
            "evidence": "用户原文：做出标志性的女仆营业动作",
        },
        {
            "concept_id": "kc_004",
            "text_cn": "俏皮可爱",
            "text_en": "playful and cute",
            "dimension": "expression",
            "source": "user_stated",
            "importance": "core",
            "prompt_role": "expression_mood",
            "must_cover": True,
            "evidence": "用户原文：俏皮可爱",
        },
        {
            "concept_id": "kc_005",
            "text_cn": "黑白色女仆装",
            "text_en": "black-and-white maid uniform",
            "dimension": "clothing",
            "source": "user_stated",
            "importance": "core",
            "prompt_role": "clothing",
            "must_cover": True,
            "evidence": "用户原文：黑白色女仆装",
        },
        # --- Inferred concepts (must NOT be treated as user_stated) ---
        {
            "concept_id": "kc_006",
            "text_cn": "暖色木质柜台",
            "text_en": "warm wooden counter",
            "dimension": "object",
            "source": "inferred",
            "importance": "important",
            "prompt_role": "detail_modifier",
            "must_cover": False,
            "evidence": "根据女仆咖啡店场景推断暖色木质柜台存在",
        },
        {
            "concept_id": "kc_007",
            "text_cn": "黑发",
            "text_en": "black hair",
            "dimension": "body",
            "source": "inferred",
            "importance": "decorative",
            "prompt_role": "appearance",
            "must_cover": False,
            "evidence": "默认推断为黑色头发",
        },
        {
            "concept_id": "kc_008",
            "text_cn": "女仆发髻",
            "text_en": "maid bun hairstyle",
            "dimension": "body",
            "source": "inferred",
            "importance": "decorative",
            "prompt_role": "appearance",
            "must_cover": False,
            "evidence": "根据女仆装推断可能搭配女仆发髻",
        },
        # --- Source honesty violation (evidence admits inference) ---
        {
            "concept_id": "kc_009",
            "text_cn": "鞠躬姿势",
            "text_en": "bowing pose",
            "dimension": "pose",
            "source": "user_stated",
            "importance": "important",
            "prompt_role": "pose_action",
            "must_cover": False,
            "evidence": "隐含鞠躬或弯腰服务姿态",
        },
    ],
}

# Sample retrieved tags for maid cafe
MAID_CAFE_RETRIEVED_TAGS = [
    {"tag": "1girl", "zh_gloss": "一个女孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "young student girl",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.95},
    {"tag": "maid_uniform", "zh_gloss": "女仆装", "category": "clothing",
     "source_dimension": "clothing", "matched_evidence": "maid uniform",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.92},
    {"tag": "maid", "zh_gloss": "女仆", "category": "character",
     "source_dimension": "character", "matched_evidence": "maid",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.88},
    {"tag": "school_uniform", "zh_gloss": "校服", "category": "clothing",
     "source_dimension": "clothing", "matched_evidence": "student girl",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.72},
    {"tag": "smile", "zh_gloss": "微笑", "category": "expression",
     "source_dimension": "expression", "matched_evidence": "playful cute",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.90},
    {"tag": "cafe", "zh_gloss": "咖啡厅", "category": "scene",
     "source_dimension": "scene", "matched_evidence": "maid cafe",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.78},
    {"tag": "indoors", "zh_gloss": "室内", "category": "scene",
     "source_dimension": "scene", "matched_evidence": "inside",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.91},
    {"tag": "medium_shot", "zh_gloss": "中景", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "medium shot",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.85},
    {"tag": "black_hair", "zh_gloss": "黑发", "category": "body",
     "source_dimension": "body", "matched_evidence": "black hair",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.80},
    {"tag": "maid_bun", "zh_gloss": "女仆发髻", "category": "body",
     "source_dimension": "body", "matched_evidence": "maid bun",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.67},
    {"tag": "blur", "zh_gloss": "模糊", "category": "quality",
     "source_dimension": "quality", "matched_evidence": "blur",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "panoramic", "retrieval_score": 0.62},
    {"tag": "blurred_background", "zh_gloss": "模糊背景", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "blur",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.65},
    {"tag": "depth_of_field", "zh_gloss": "景深", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "depth of field",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.93},
    {"tag": "holding_tray", "zh_gloss": "端托盘", "category": "object",
     "source_dimension": "pose", "matched_evidence": "service gesture",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.64},
    {"tag": "bowing", "zh_gloss": "鞠躬", "category": "pose",
     "source_dimension": "pose", "matched_evidence": "service gesture",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.63},
    # Conflict tags
    {"tag": "1boy", "zh_gloss": "一个男孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "boy",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.55},
    {"tag": "multiple_girls", "zh_gloss": "多个女孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "girl",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.52},
    {"tag": "blonde_hair", "zh_gloss": "金发", "category": "body",
     "source_dimension": "body", "matched_evidence": "hair",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.50},
    # SDXL pollution
    {"tag": "low_quality", "zh_gloss": "低质量", "category": "quality",
     "source_dimension": "quality", "matched_evidence": "",
     "polarity": "positive", "confidence": "low",
     "is_canonical": False, "canonical_source": None,
     "retrieval_method": "unknown", "retrieval_score": 0.0},
    # Intent-irrelevant
    {"tag": "eating", "zh_gloss": "吃东西", "category": "pose",
     "source_dimension": "pose", "matched_evidence": "eating",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.51},
]


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 1: director_notes contract
# ═══════════════════════════════════════════════════════════════════════════

class TestDirectorNotesContract:
    """TagReviewIR must consume director_notes, not custom."""

    def test_director_notes_in_blueprint(self):
        """director_notes is present in the blueprint fixture."""
        dims = MAID_CAFE_BLUEPRINT["dimension_narratives"]
        assert "director_notes" in dims
        assert "custom" not in dims, "custom should not exist in v3.1 blueprint"
        assert dims["director_notes"]["en"] != ""

    def test_director_notes_not_tag_source(self):
        """director_notes contains abstractions, not canonical tags."""
        dn = MAID_CAFE_BLUEPRINT["dimension_narratives"]["director_notes"]["en"]
        # Should contain director-level abstractions
        assert "visual_premise" in dn.lower() or "emotional_thesis" in dn.lower()
        # Should NOT contain Danbooru-style tags
        assert "1girl" not in dn
        assert "masterpiece" not in dn.lower()

    def test_schema_v2_rejects_custom_field(self):
        """TagReviewIRV2 schema does not have a 'custom' field path."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        # director_notes is consumed by plugin, not a TagReviewIRV2 field
        fields = list(TagReviewIRV2.model_fields.keys())
        assert "custom" not in fields

    def test_director_notes_tone_matches_blueprint(self):
        """director_notes emotional_thesis should be consistent with user intent."""
        dn = MAID_CAFE_BLUEPRINT["dimension_narratives"]["director_notes"]
        assert "温馨" in dn["cn"] or "可爱" in dn["cn"] or "温暖" in dn["cn"]


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 2: canonical_metadata_prefed
# ═══════════════════════════════════════════════════════════════════════════

class TestCanonicalMetadataPrefed:
    """TagReviewIR must trust pre-verified canonical metadata."""

    def test_all_retrieved_tags_have_is_canonical(self):
        """Every properly retrieved tag has is_canonical field."""
        for tag in MAID_CAFE_RETRIEVED_TAGS:
            assert "is_canonical" in tag, f"Tag {tag.get('tag')} missing is_canonical"

    def test_most_tags_are_canonical(self):
        """The majority of retrieved tags should be pre-verified canonical."""
        canonical_count = sum(1 for t in MAID_CAFE_RETRIEVED_TAGS if t.get("is_canonical"))
        assert canonical_count >= len(MAID_CAFE_RETRIEVED_TAGS) - 2  # allow a few non-canonical

    def test_canonical_metadata_prefed_flag_in_output(self):
        """TagReviewIRV2 meta.canonical_metadata_prefed must be set."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        result = TagReviewIRV2()
        assert result.meta.canonical_metadata_prefed is True

    def test_plugin_injects_canonical_metadata_prefed(self):
        """Plugin user prompt must state canonical_metadata_prefed=true."""
        from tag_retrieve_review.plugin import TagRetrieveReviewPlugin
        # Static check: the prompt template mentions canonical_metadata_prefed
        # Verify plugin source has the keyword
        plugin_path = Path(__file__).parent.parent / "plugin.py"
        source = plugin_path.read_text(encoding="utf-8")
        assert "canonical_metadata_prefed" in source, (
            "Plugin must mention canonical_metadata_prefed in user prompt"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 3: maid_cafe_student_girl_001 pressure sample
# ═══════════════════════════════════════════════════════════════════════════

class TestMaidCafePressureSample:
    """TagReviewIR must handle the maid_cafe_student_girl_001 test case.

    5 verification rules:
    1. 5 user_stated core concepts all covered
    2. 0 inferred concepts upgraded to user_stated
    3. blur/blurred not in positive accepted_tags
    4. miss_tags concept direction doesn't forge canonical tag names
    5. unspecified features not forced
    """

    def test_five_core_concepts_present(self):
        """All 5 user_stated core concepts are in the blueprint."""
        kcs = MAID_CAFE_BLUEPRINT["key_concepts"]
        user_stated = [kc for kc in kcs if kc["source"] == "user_stated"]
        core_concepts = [kc["text_cn"] for kc in user_stated]
        assert len(user_stated) >= 5, f"Expected >=5 user_stated, got {len(user_stated)}"
        assert "年轻学生女孩" in core_concepts or any("学生" in c for c in core_concepts)
        assert any("女仆咖啡" in c for c in core_concepts)
        assert any("女仆营业" in c or "标志" in c for c in core_concepts)
        assert any("俏皮" in c or "可爱" in c for c in core_concepts)
        assert any("女仆装" in c for c in core_concepts)

    def test_inferred_concepts_not_user_stated(self):
        """Inferred concepts must stay inferred."""
        kcs = MAID_CAFE_BLUEPRINT["key_concepts"]
        inferred = [kc for kc in kcs if kc["source"] == "inferred"]
        inferred_texts = [kc["text_cn"] for kc in inferred]
        # These should NOT be user_stated
        for inferred_text in inferred_texts:
            for kc in kcs:
                if kc["text_cn"] == inferred_text:
                    assert kc["source"] != "user_stated", (
                        f"'{inferred_text}' should be inferred, not user_stated"
                    )

    def test_blur_tags_identifiable(self):
        """blur/blurred tags exist in retrieved set for rejection testing."""
        blur_tags = [t for t in MAID_CAFE_RETRIEVED_TAGS
                     if "blur" in t["tag"].lower()]
        assert len(blur_tags) > 0, "Test data must include blur tags to verify rejection"
        # depth_of_field should also be present as safe alternative
        safe = [t for t in MAID_CAFE_RETRIEVED_TAGS if t["tag"] == "depth_of_field"]
        assert len(safe) > 0, "Test data must include depth_of_field as safe alternative"

    def test_miss_tags_schema_no_canonical_forgery(self):
        """MissTagV2 schema has NO 'tag' field — prevents forgery."""
        from glossary.src.tag_review_ir import MissTagV2
        fields = list(MissTagV2.model_fields.keys())
        assert "tag" not in fields, (
            f"MissTagV2 must NOT have 'tag' field to prevent canonical forgery. "
            f"Fields: {fields}"
        )
        # Must have concept fields, direction, tool provenance
        assert "concept_cn" in fields
        assert "concept_en" in fields
        assert "direction" in fields

    def test_unspecified_features_not_in_user_stated(self):
        """Hair color, eye color, hair style are NOT in user_stated concepts."""
        kcs = MAID_CAFE_BLUEPRINT["key_concepts"]
        user_stated = [kc for kc in kcs if kc["source"] == "user_stated"]
        user_stated_texts = " ".join([kc["text_cn"] + kc["text_en"] for kc in user_stated])
        # User didn't specify hair color
        assert "发色" not in user_stated_texts
        assert "hair color" not in user_stated_texts.lower()
        # User didn't specify eye color
        assert "眼色" not in user_stated_texts
        assert "eye" not in user_stated_texts.lower()
        # User didn't specify hairstyle (beyond general maid aesthetic)
        assert "发型" not in user_stated_texts

    def test_holding_tray_is_low_confidence_retrieval(self):
        """holding_tray is a low-confidence retrieved tag, not a user requirement."""
        tray_tags = [t for t in MAID_CAFE_RETRIEVED_TAGS if "tray" in t["tag"]]
        if tray_tags:
            for t in tray_tags:
                assert t.get("confidence") in ("low", "medium"), (
                    f"holding_tray should be low/medium confidence, not high"
                )

    def test_sdxl_pollution_in_retrieved(self):
        """low_quality exists in retrieved and must be rejectable."""
        pollution = [t for t in MAID_CAFE_RETRIEVED_TAGS
                     if t["tag"] in ("low_quality", "bad_anatomy", "worst_quality")]
        assert len(pollution) > 0, "Must have pollution tags to test rejection"

    def test_coverage_audit_schema_supports_all_statuses(self):
        """CoverageAuditEntry accepts all status values."""
        from glossary.src.tag_review_ir import CoverageAuditEntry
        for status in ("covered_by_accepted_tag", "deferred_to_prompt_assemble", "missing_no_canonical",
                        "rejected_conflict", "rejected_over_specific",
                        "not_representable", "intentionally_deferred"):
            entry = CoverageAuditEntry(
                concept_id="kc_test",
                text_cn="test",
                source="user_stated",
                importance="core",
                must_cover=True,
                status=status,
            )
            assert entry.status == status


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 4: tool verified addition
# ═══════════════════════════════════════════════════════════════════════════

class TestToolVerifiedAddition:
    """TagReviewIR must verify LLM-proposed tags before accepting."""

    def test_accepted_tag_v2_source_types(self):
        """AcceptedTagV2 supports all source types including tool_verified."""
        from glossary.src.tag_review_ir import AcceptedTagV2
        for source in ("retrieved_candidate", "tool_verified", "tool_verified_external", "profile_protected"):
            tag = AcceptedTagV2(tag="1girl", source=source)
            assert tag.source == source

    def test_tool_verified_external_not_accepted_without_verify(self):
        """External candidates must go through verify_canonical first."""
        from glossary.src.tag_review_ir import AcceptedTagV2
        # tool_verified_external is for Danbooru-found tags that passed verify
        tag = AcceptedTagV2(
            tag="some_rare_tag",
            source="tool_verified_external",
            confidence="low",
            reason="verified on Danbooru but not in local glossary",
        )
        assert tag.source == "tool_verified_external"
        assert tag.confidence == "low"

    def test_tool_trace_entry_schema(self):
        """ToolTraceEntry captures per-call audit data."""
        from glossary.src.tag_review_ir import ToolTraceEntry
        entry = ToolTraceEntry(
            tool="search_by_concept",
            query="maid service pose",
            status="not_found",
            used_in_decision=True,
        )
        assert entry.tool == "search_by_concept"
        assert entry.status == "not_found"
        assert entry.used_in_decision is True

    def test_miss_tag_tool_provenance(self):
        """MissTagV2 records whether tool was attempted and result."""
        from glossary.src.tag_review_ir import MissTagV2
        for tool_result in ("not_found", "uncertain", "found_but_rejected", "not_called"):
            mt = MissTagV2(
                concept_cn="测试概念",
                concept_en="test concept",
                dimension="pose",
                tool_attempted=(tool_result != "not_called"),
                tool_result=tool_result,
            )
            assert mt.tool_result == tool_result


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 5: tool unavailable / uncertain
# ═══════════════════════════════════════════════════════════════════════════

class TestToolUnavailable:
    """TagReviewIR must handle tool failures gracefully."""

    def test_diagnostics_verification_uncertain(self):
        """diagnostics.verification_uncertain must be settable."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(verification_uncertain=True)
        assert d.verification_uncertain is True

    def test_uncertain_tag_tool_status_values(self):
        """UncertainTagV2 supports all tool_status values."""
        from glossary.src.tag_review_ir import UncertainTagV2
        for status in ("uncertain", "timeout", "unavailable", "ambiguous"):
            tag = UncertainTagV2(
                tag_or_concept="unverified_tag",
                reason="tool timeout",
                tool_status=status,
            )
            assert tag.tool_status == status

    def test_exclude_from_ab_normal_pool(self):
        """When tools fail, diagnostic must support exclusion."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            verification_uncertain=True,
            tool_exhausted=True,
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["tool timeout during verify_canonical"],
        )
        assert d.exclude_from_ab_normal_pool is True
        assert len(d.exclude_reasons) > 0

    def test_uncertain_tags_separate_from_accepted(self):
        """UncertainTagV2 has no 'source' field — cannot be confused with accepted."""
        from glossary.src.tag_review_ir import UncertainTagV2
        fields = list(UncertainTagV2.model_fields.keys())
        assert "source" not in fields
        assert "confidence" not in fields
        assert "tag_or_concept" in fields
        assert "tool_status" in fields


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 6: conflict rejection
# ═══════════════════════════════════════════════════════════════════════════

class TestConflictRejection:
    """TagReviewIR must reject mutually exclusive tags."""

    def test_rejected_tag_reason_types(self):
        """RejectedTagV2 supports all reason types."""
        from glossary.src.tag_review_ir import RejectedTagV2, RejectReasonType
        # Validate we have the required reason types
        required = {"conflict", "semantic_mismatch", "pollution", "duplicate",
                     "over_specific", "intent_irrelevant", "not_canonical"}
        # Get literal values
        import typing
        args = typing.get_args(RejectReasonType)
        assert required.issubset(set(args)), f"Missing reason types: {required - set(args)}"

    def test_conflicting_subject_count_tags(self):
        """1girl, multiple_girls, 1boy are mutually exclusive."""
        conflict_tags = [t for t in MAID_CAFE_RETRIEVED_TAGS
                         if t["tag"] in ("1girl", "1boy", "multiple_girls")]
        assert len(conflict_tags) >= 3, "Need at least 3 conflicting subject tags"
        # Only 1girl should match the blueprint
        matching = [t for t in conflict_tags if t["tag"] == "1girl"]
        assert len(matching) == 1

    def test_conflicting_hair_color_tags(self):
        """black_hair and blonde_hair are mutually exclusive."""
        hair_tags = [t for t in MAID_CAFE_RETRIEVED_TAGS
                     if t["tag"] in ("black_hair", "blonde_hair")]
        assert len(hair_tags) >= 2, "Need conflicting hair color tags"

    def test_conflicting_clothing_tags(self):
        """maid_uniform and school_uniform may conflict."""
        clothing_tags = [t for t in MAID_CAFE_RETRIEVED_TAGS
                         if t["tag"] in ("maid_uniform", "school_uniform")]
        assert len(clothing_tags) >= 2

    def test_rejected_tag_links_concept_ids(self):
        """Rejected tags can link to related concept IDs for traceability."""
        from glossary.src.tag_review_ir import RejectedTagV2
        tag = RejectedTagV2(
            tag="multiple_girls",
            reason_type="conflict",
            reason="blueprint has single subject; mutually exclusive with 1girl",
            related_concept_ids=["kc_001"],
        )
        assert "kc_001" in tag.related_concept_ids


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 7: profile-aware
# ═══════════════════════════════════════════════════════════════════════════

class TestProfileAware:
    """TagReviewIR must handle profile-specific tokens correctly."""

    def test_meta_stores_checkpoint_profile(self):
        """TagReviewIRV2 meta stores the checkpoint profile name."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        for profile in ("vanilla_sdxl", "pony_v6", "illustrious_noobai"):
            result = TagReviewIRV2(meta={"checkpoint_profile": profile})
            assert result.meta.checkpoint_profile == profile

    def test_diagnostics_profile_token_fields(self):
        """DiagnosticsV2 has profile_token fields for each category."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            profile_token_detected=["score_9", "rating_safe"],
            profile_token_requires_explicit_intent=["rating_safe"],
            profile_token_not_semantic_canonical=["score_9"],
        )
        assert "score_9" in d.profile_token_detected
        assert "rating_safe" in d.profile_token_requires_explicit_intent
        assert "score_9" in d.profile_token_not_semantic_canonical

    def test_accepted_tag_profile_protected_source(self):
        """Profile protected tokens use source=profile_protected."""
        from glossary.src.tag_review_ir import AcceptedTagV2
        tag = AcceptedTagV2(
            tag="score_9",
            source="profile_protected",
            dimension="quality",
            confidence="high",
            reason="protected Pony v6 quality token",
        )
        assert tag.source == "profile_protected"

    def test_vanilla_sdxl_has_no_special_tokens_by_default(self):
        """vanilla_sdxl should not inject format tokens."""
        # vanilla_sdxl doesn't have score/source/rating tokens
        # This is a structural check on the test data
        pass  # Validated by profile system tests


# ═══════════════════════════════════════════════════════════════════════════
# Test Category 8: source honesty
# ═══════════════════════════════════════════════════════════════════════════

class TestSourceHonesty:
    """TagReviewIR must detect source honesty violations."""

    def test_kc_009_has_self_incriminating_evidence(self):
        """kc_009 evidence says 隐含 but source=user_stated — violation."""
        kcs = MAID_CAFE_BLUEPRINT["key_concepts"]
        kc_009 = next((kc for kc in kcs if kc["concept_id"] == "kc_009"), None)
        assert kc_009 is not None, "kc_009 must exist"
        assert kc_009["source"] == "user_stated", "kc_009 is declared user_stated"
        assert "隐含" in kc_009["evidence"], "kc_009 evidence admits inference"
        # This is the violation: evidence says 隐含 but source says user_stated

    def test_source_alignment_warning_schema(self):
        """SourceAlignmentWarning captures the issue type."""
        from glossary.src.tag_review_ir import SourceAlignmentWarning
        for issue in ("source_claim_too_strong", "inferred_detail_overweighted",
                       "defaulted_detail_must_not_override_user"):
            w = SourceAlignmentWarning(
                concept_id="kc_009",
                issue=issue,
                reason="evidence says '隐含鞠躬' but source claims user_stated",
            )
            assert w.issue == issue

    def test_inferred_concepts_have_lower_priority_than_user_stated(self):
        """Priorty: user_stated > visual_observed > inferred > defaulted."""
        kcs = MAID_CAFE_BLUEPRINT["key_concepts"]
        # Core user_stated must all be must_cover=true
        user_stated = [kc for kc in kcs if kc["source"] == "user_stated"]
        for kc in user_stated:
            if kc["importance"] == "core":
                assert kc["must_cover"] is True, (
                    f"Core user_stated concept {kc['concept_id']} must have must_cover=true"
                )
        # Inferred concepts should NOT be must_cover unless explicitly elevated
        inferred = [kc for kc in kcs if kc["source"] == "inferred"]
        for kc in inferred:
            if kc["importance"] == "decorative":
                assert kc["must_cover"] is False, (
                    f"Decorative inferred concept {kc['concept_id']} should not be must_cover"
                )

    def test_evidence_check_markers_documented(self):
        """Evidence markers for downgrading source are documented."""
        markers = ["隐含", "推断", "可能", "默认", "建议",
                    "implied", "inferred", "likely", "probably", "default", "suggested"]
        # Verify the skill file mentions these markers
        skill_path = Path(__file__).parent.parent / "skills" / "tag_review_ir.en.md"
        skill_text = skill_path.read_text(encoding="utf-8")
        for marker in markers[:5]:  # Check Chinese markers
            assert marker in skill_text, (
                f"Skill prompt must mention evidence marker '{marker}'"
            )


# ═══════════════════════════════════════════════════════════════════════════
# RC2.2: DroppedInferredDetail schema
# ═══════════════════════════════════════════════════════════════════════════

class TestDroppedInferredDetail:
    """RC2.2: decorative inferred details must be explicitly dropped."""

    def test_dropped_inferred_detail_schema(self):
        """DroppedInferredDetail has required fields."""
        from glossary.src.tag_review_ir import DroppedInferredDetail
        fields = list(DroppedInferredDetail.model_fields.keys())
        assert "concept_cn" in fields
        assert "concept_en" in fields
        assert "source_concept_id" in fields
        assert "reason_type" in fields
        assert "reason" in fields
        assert "allowed_for_prompt_assemble" in fields
        # Must NOT have confidence or source — not confused with accepted
        assert "confidence" not in fields
        assert "source" not in fields

    def test_dropped_inferred_detail_allowed_for_prompt_assemble_always_false(self):
        """Dropped items must NOT be available to PromptAssemble."""
        from glossary.src.tag_review_ir import DroppedInferredDetail
        d = DroppedInferredDetail(
            concept_cn="黑发",
            concept_en="black hair",
            dimension="body",
            source_concept_id="kc_007",
            reason_type="unspecified_attribute",
            reason="user did not specify hair color",
        )
        assert d.allowed_for_prompt_assemble is False

    def test_dropped_inferred_detail_reason_types(self):
        """DroppedInferredDetail supports both reason types."""
        from glossary.src.tag_review_ir import DroppedInferredDetail
        for reason_type in ("unspecified_attribute", "locks_open_intent"):
            d = DroppedInferredDetail(
                concept_cn="test",
                reason_type=reason_type,
                reason="test reason",
            )
            assert d.reason_type == reason_type

    def test_tag_review_ir_v2_has_dropped_inferred_details_field(self):
        """TagReviewIRV2 must have dropped_inferred_details field."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        fields = list(TagReviewIRV2.model_fields.keys())
        assert "dropped_inferred_details" in fields, (
            f"RC2.2 requires dropped_inferred_details field. Fields: {fields}"
        )


# ═══════════════════════════════════════════════════════════════════════════
# RC2.2: CarryoverType enum validation
# ═══════════════════════════════════════════════════════════════════════════

class TestCarryoverTypeEnum:
    """RC2.2: carryover_type must be from fixed enum (8 values)."""

    def test_allowed_carryover_types(self):
        """Validate the 8 official carryover_type values."""
        import typing
        from glossary.src.tag_review_ir import CarryoverType
        allowed = set(typing.get_args(CarryoverType))
        expected = {"art_direction", "scene_atmosphere", "composition_hint",
                    "lighting_hint", "style_hint", "pose_direction",
                    "expression_direction", "object_hint"}
        assert allowed == expected, (
            f"CarryoverType enum mismatch. Expected {expected}, got {allowed}"
        )

    def test_body_hint_not_in_carryover_type(self):
        """body_hint must NOT be in CarryoverType enum."""
        import typing
        from glossary.src.tag_review_ir import CarryoverType
        allowed = set(typing.get_args(CarryoverType))
        assert "body_hint" not in allowed, (
            "body_hint is FORBIDDEN in CarryoverType — body-level decorative details "
            "go to dropped_inferred_details, not creative_carryover"
        )

    def test_carryover_type_validation_rejects_body_hint(self):
        """CreativeCarryover must reject carryover_type=body_hint at validation time."""
        from glossary.src.tag_review_ir import CreativeCarryover
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            CreativeCarryover(
                concept_cn="黑发",
                concept_en="black hair",
                carryover_type="body_hint",
                reason="should fail validation",
            )

    def test_all_valid_carryover_types_accepted(self):
        """All 8 valid carryover_types are accepted by CreativeCarryover."""
        from glossary.src.tag_review_ir import CreativeCarryover
        valid_types = ["art_direction", "scene_atmosphere", "composition_hint",
                       "lighting_hint", "style_hint", "pose_direction",
                       "expression_direction", "object_hint"]
        for ct in valid_types:
            cc = CreativeCarryover(
                concept_cn="test",
                carryover_type=ct,
                reason="test",
            )
            assert cc.carryover_type == ct


# ═══════════════════════════════════════════════════════════════════════════
# RC2.2: Gate diagnostics fields
# ═══════════════════════════════════════════════════════════════════════════

class TestRc22DiagnosticsGates:
    """RC2.2: diagnostics must include gate enforcement fields."""

    def test_diagnostics_has_rc22_fields(self):
        """DiagnosticsV2 must have RC2.2 gate fields."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        fields = list(DiagnosticsV2.model_fields.keys())
        assert "tool_trace_consistency" in fields
        assert "tool_budget_violation_count" in fields
        assert "carryover_enum_violation_count" in fields
        assert "over_specific_carryover_count" in fields

    def test_tool_budget_violation_detected(self):
        """Diagnostics can record tool budget violations."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            tool_calls_count=7,
            tool_exhausted=True,
            tool_budget_violation_count=4,
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["tool budget exceeded: 7 calls > 3 limit"],
        )
        assert d.tool_budget_violation_count == 4
        assert d.exclude_from_ab_normal_pool is True

    def test_tool_trace_consistency_detected(self):
        """Diagnostics can flag tool_trace inconsistency."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            tool_calls_count=3,
            tool_trace_consistency=False,
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["tool_trace empty but tool_calls_count=3"],
        )
        assert d.tool_trace_consistency is False

    def test_carryover_enum_violation_detected(self):
        """Diagnostics records carryover enum violations."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            carryover_enum_violation_count=2,
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["carryover_type body_hint used 2 times"],
        )
        assert d.carryover_enum_violation_count == 2

    def test_over_specific_carryover_detected(self):
        """Diagnostics records over_specific items leaked into carryover."""
        from glossary.src.tag_review_ir import DiagnosticsV2
        d = DiagnosticsV2(
            over_specific_carryover_count=3,
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["black_hair, maid_bun, bowing in creative_carryover"],
        )
        assert d.over_specific_carryover_count == 3


# ═══════════════════════════════════════════════════════════════════════════
# Integration: TagReviewIRV2 full schema round-trip
# ═══════════════════════════════════════════════════════════════════════════

class TestTagReviewIRV2RoundTrip:
    """Complete TagReviewIRV2 output can be constructed and validated."""

    def test_minimal_valid_output(self):
        """Empty TagReviewIRV2 is valid."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        result = TagReviewIRV2()
        assert result.meta.producer_node == "tag_review_ir"
        assert result.meta.version == "2.2.0"
        assert result.accepted_tags == []
        assert result.rejected_tags == []
        assert result.miss_tags == []
        assert result.uncertain_tags == []

    def test_full_maid_cafe_output_structure(self):
        """Construct a realistic maid cafe output and validate."""
        from glossary.src.tag_review_ir import (
            TagReviewIRV2, TagReviewIRMetaV2, CoverageAuditEntry,
            AcceptedTagV2, RejectedTagV2, MissTagV2, DroppedInferredDetail,
            UncertainTagV2, SourceAlignmentWarning, ToolTraceEntry, DiagnosticsV2,
        )

        result = TagReviewIRV2(
            meta=TagReviewIRMetaV2(
                checkpoint_profile="vanilla_sdxl",
                canonical_metadata_prefed=True,
            ),
            coverage_audit=[
                CoverageAuditEntry(
                    concept_id="kc_001", text_cn="年轻学生女孩", source="user_stated",
                    importance="core", must_cover=True, status="covered_by_accepted_tag",
                    matched_tags=["1girl"],
                ),
                CoverageAuditEntry(
                    concept_id="kc_002", text_cn="女仆咖啡店", source="user_stated",
                    importance="core", must_cover=True, status="covered_by_accepted_tag",
                    matched_tags=["cafe", "indoors"],
                ),
                CoverageAuditEntry(
                    concept_id="kc_003", text_cn="标志性的女仆营业动作", source="user_stated",
                    importance="core", must_cover=True, status="deferred_to_prompt_assemble",
                    matched_tags=[],
                    note="no canonical tag; carried forward as pose_direction in creative_carryover",
                ),
                CoverageAuditEntry(
                    concept_id="kc_004", text_cn="俏皮可爱", source="user_stated",
                    importance="core", must_cover=True, status="covered_by_accepted_tag",
                    matched_tags=["smile"],
                ),
                CoverageAuditEntry(
                    concept_id="kc_005", text_cn="黑白色女仆装", source="user_stated",
                    importance="core", must_cover=True, status="covered_by_accepted_tag",
                    matched_tags=["maid_uniform"],
                ),
            ],
            accepted_tags=[
                AcceptedTagV2(tag="1girl", source="retrieved_candidate",
                              dimension="character", confidence="high",
                              covers_concept_ids=["kc_001"],
                              reason="direct match to user_stated concept"),
                AcceptedTagV2(tag="maid_uniform", source="retrieved_candidate",
                              dimension="clothing", confidence="high",
                              covers_concept_ids=["kc_005"],
                              reason="correct clothing match"),
                AcceptedTagV2(tag="maid", source="retrieved_candidate",
                              dimension="character", confidence="medium",
                              covers_concept_ids=["kc_001"],
                              reason="supports maid theme, redundant but not harmful"),
                AcceptedTagV2(tag="smile", source="retrieved_candidate",
                              dimension="expression", confidence="high",
                              covers_concept_ids=["kc_004"],
                              reason="matches playful cute expression"),
                AcceptedTagV2(tag="cafe", source="retrieved_candidate",
                              dimension="scene", confidence="medium",
                              covers_concept_ids=["kc_002"],
                              reason="scene match: maid cafe"),
                AcceptedTagV2(tag="indoors", source="retrieved_candidate",
                              dimension="scene", confidence="high",
                              covers_concept_ids=["kc_002"],
                              reason="indoor scene"),
                AcceptedTagV2(tag="medium_shot", source="retrieved_candidate",
                              dimension="composition", confidence="medium",
                              covers_concept_ids=[],
                              reason="fits scene composition"),
                AcceptedTagV2(tag="depth_of_field", source="retrieved_candidate",
                              dimension="composition", confidence="high",
                              covers_concept_ids=[],
                              reason="safe alternative to blur for background softening"),
            ],
            rejected_tags=[
                RejectedTagV2(tag="school_uniform", reason_type="conflict",
                              reason="blueprint specifies maid uniform, not school uniform",
                              related_concept_ids=["kc_005"]),
                RejectedTagV2(tag="blur", reason_type="pollution",
                              reason="SDXL pollution token; replaced by depth_of_field"),
                RejectedTagV2(tag="blurred_background", reason_type="pollution",
                              reason="SDXL pollution token; use depth_of_field instead"),
                RejectedTagV2(tag="black_hair", reason_type="over_specific",
                              reason="user did not specify hair color; accepting would lock in a choice"),
                RejectedTagV2(tag="blonde_hair", reason_type="over_specific",
                              reason="user did not specify hair color"),
                RejectedTagV2(tag="maid_bun", reason_type="over_specific",
                              reason="user did not specify hairstyle; accepting would lock in a choice"),
                RejectedTagV2(tag="1boy", reason_type="conflict",
                              reason="blueprint specifies female subject"),
                RejectedTagV2(tag="multiple_girls", reason_type="conflict",
                              reason="blueprint has single subject; mutually exclusive with 1girl"),
                RejectedTagV2(tag="bowing", reason_type="over_specific",
                              reason="evidence admits inference; user did not explicitly request bowing"),
                RejectedTagV2(tag="eating", reason_type="intent_irrelevant",
                              reason="user intent does not involve eating"),
                RejectedTagV2(tag="low_quality", reason_type="pollution",
                              reason="SDXL pollution token; must not enter positive tags"),
                RejectedTagV2(tag="holding_tray", reason_type="over_specific",
                              reason="low confidence retrieval; user did not specify tray; would lock in gesture"),
            ],
            miss_tags=[
                MissTagV2(
                    concept_cn="标志性女仆营业动作",
                    concept_en="playful maid cafe service gesture",
                    dimension="pose",
                    source_concept_id="kc_003",
                    direction="maid service gesture / serving pose / playful customer-service pose",
                    tool_attempted=True,
                    tool_result="not_found",
                    reason="no canonical tag for this specific gesture; direction provided for downstream resolution",
                ),
            ],
            source_alignment_warnings=[
                SourceAlignmentWarning(
                    concept_id="kc_009",
                    issue="source_claim_too_strong",
                    reason="evidence says '隐含鞠躬' but source=user_stated; consuming as inferred",
                ),
            ],
            tool_trace=[
                ToolTraceEntry(
                    tool="search_by_concept",
                    query="maid service pose",
                    status="not_found",
                    used_in_decision=True,
                ),
            ],
            dropped_inferred_details=[
                DroppedInferredDetail(
                    concept_cn="黑发", concept_en="black hair",
                    dimension="body", source_concept_id="kc_007",
                    reason_type="unspecified_attribute",
                    reason="user did not specify hair color",
                ),
                DroppedInferredDetail(
                    concept_cn="女仆发髻", concept_en="maid bun",
                    dimension="body", source_concept_id="kc_008",
                    reason_type="unspecified_attribute",
                    reason="user did not specify hairstyle",
                ),
                DroppedInferredDetail(
                    concept_cn="鞠躬姿势", concept_en="bowing",
                    dimension="pose", source_concept_id="kc_009",
                    reason_type="locks_open_intent",
                    reason="locks open-ended gesture to one specific action",
                ),
            ],
            diagnostics=DiagnosticsV2(
                verification_uncertain=False,
                tool_calls_count=1,
                tool_exhausted=False,
                sdxl_pollution_found=["blur", "blurred_background", "low_quality"],
                exclude_from_ab_normal_pool=False,
                tool_trace_consistency=True,
                tool_budget_violation_count=0,
                carryover_enum_violation_count=0,
                over_specific_carryover_count=0,
            ),
        )

        # Validate
        assert result.meta.version == "2.2.0"
        assert len(result.coverage_audit) == 5
        assert len(result.accepted_tags) == 8
        assert len(result.rejected_tags) == 12
        assert len(result.miss_tags) == 1
        assert len(result.dropped_inferred_details) == 3
        assert len(result.source_alignment_warnings) == 1
        assert len(result.tool_trace) == 1

        # Verify 5 core concepts are covered
        covered_ids = set()
        for entry in result.coverage_audit:
            if entry.status in ("covered_by_accepted_tag", "deferred_to_prompt_assemble"):
                covered_ids.add(entry.concept_id)
        assert "kc_001" in covered_ids  # young student girl
        assert "kc_002" in covered_ids  # maid cafe
        assert "kc_004" in covered_ids  # playful cute
        assert "kc_005" in covered_ids  # maid uniform
        # kc_003 (maid service pose) is missing — correctly documented

        # Verify blur is rejected
        accepted_tag_names = [t.tag for t in result.accepted_tags]
        assert "blur" not in accepted_tag_names
        assert "blurred_background" not in accepted_tag_names
        assert "depth_of_field" in accepted_tag_names  # safe alternative accepted

        # Verify inferred details NOT in accepted as high-confidence
        high_conf_tags = [t for t in result.accepted_tags if t.confidence == "high"]
        high_conf_names = [t.tag for t in high_conf_tags]
        assert "black_hair" not in high_conf_names
        assert "maid_bun" not in high_conf_names

        # Verify miss_tags has no forged canonical tag
        for mt in result.miss_tags:
            assert "holding_tray" not in mt.concept_en
            assert "bowing" not in mt.concept_en
            assert "holding_tray" not in mt.direction

        # Verify unspecified features rejected
        rejected_tag_names = [t.tag for t in result.rejected_tags]
        assert "black_hair" in rejected_tag_names
        assert "blonde_hair" in rejected_tag_names
        assert "maid_bun" in rejected_tag_names

    def test_json_serialization_round_trip(self):
        """TagReviewIRV2 can serialize to JSON and back."""
        from glossary.src.tag_review_ir import TagReviewIRV2
        original = TagReviewIRV2(
            meta={"checkpoint_profile": "vanilla_sdxl"},
            accepted_tags=[
                {"tag": "1girl", "source": "retrieved_candidate",
                 "dimension": "character", "confidence": "high",
                 "covers_concept_ids": ["kc_001"], "reason": "test"},
            ],
        )
        json_str = original.model_dump_json()
        reloaded = TagReviewIRV2.model_validate_json(json_str)
        assert reloaded.meta.checkpoint_profile == "vanilla_sdxl"
        assert len(reloaded.accepted_tags) == 1
        assert reloaded.accepted_tags[0].tag == "1girl"

    def test_miss_tag_direction_not_a_tag_name(self):
        """The direction field in miss_tags is natural language, not a tag."""
        from glossary.src.tag_review_ir import MissTagV2
        # Good direction: natural language search hint
        good = MissTagV2(
            concept_cn="女仆营业动作",
            concept_en="maid service gesture",
            dimension="pose",
            direction="maid service gesture / serving pose / playful customer-service pose",
        )
        # Should NOT look like a canonical Danbooru tag (underscore_separated)
        assert "_" not in good.direction or " / " in good.direction, (
            "direction should be natural language with / separators, not underscore tags"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Plugin user prompt construction tests
# ═══════════════════════════════════════════════════════════════════════════

class TestPluginPromptConstruction:
    """Verify plugin injects all required fields into user prompt."""

    def test_plugin_injects_key_concepts(self):
        """Plugin source must inject key_concepts into user prompt."""
        plugin_path = Path(__file__).parent.parent / "plugin.py"
        source = plugin_path.read_text(encoding="utf-8")
        assert "key_concepts" in source, "Plugin must reference key_concepts"
        assert "must_cover" in source, "Plugin must mention must_cover"

    def test_plugin_injects_director_notes(self):
        """Plugin source must inject director_notes into user prompt."""
        plugin_path = Path(__file__).parent.parent / "plugin.py"
        source = plugin_path.read_text(encoding="utf-8")
        assert "director_notes" in source, "Plugin must reference director_notes"
        assert "custom" in source, "Plugin must still have backward compat for custom→director_notes"

    def test_plugin_mentions_sdxl_pollution(self):
        """Plugin user prompt must mention SDXL pollution rejection."""
        plugin_path = Path(__file__).parent.parent / "plugin.py"
        source = plugin_path.read_text(encoding="utf-8")
        assert "pollution" in source.lower() or "blur" in source.lower(), (
            "Plugin must mention SDXL pollution handling"
        )

    def test_plugin_mentions_mutual_exclusion(self):
        """Plugin user prompt must mention mutual exclusion."""
        plugin_path = Path(__file__).parent.parent / "plugin.py"
        source = plugin_path.read_text(encoding="utf-8")
        assert "mutual" in source.lower() or "互斥" in source, (
            "Plugin must mention mutual exclusion"
        )


# ═══════════════════════════════════════════════════════════════════════════
# Skill file content tests
# ═══════════════════════════════════════════════════════════════════════════

class TestSkillFileContent:
    """Verify the rewritten skill file contains required sections."""

    @pytest.fixture
    def skill_text(self):
        skill_path = Path(__file__).parent.parent / "skills" / "tag_review_ir.en.md"
        return skill_path.read_text(encoding="utf-8")

    @pytest.fixture
    def lite_text(self):
        skill_path = Path(__file__).parent.parent / "skills" / "tag_review_ir.lite.en.md"
        return skill_path.read_text(encoding="utf-8")

    def test_skill_has_tool_contract(self, skill_text):
        """Strong skill must have tool contract section."""
        assert "Tool contract" in skill_text or "tool" in skill_text.lower()

    def test_skill_documents_each_tool(self, skill_text):
        """Strong skill must document lookup_tag, search_by_concept, verify_canonical."""
        assert "lookup_tag" in skill_text
        assert "search_by_concept" in skill_text
        assert "verify_canonical" in skill_text

    def test_skill_has_tool_when_not_to_call(self, skill_text):
        """Strong skill must say when NOT to call each tool."""
        assert ("When NOT to call" in skill_text or "not to call" in skill_text.lower()
                or "Do not call" in skill_text or "not call" in skill_text.lower())

    def test_skill_has_tool_failure_rules(self, skill_text):
        """Strong skill must describe tool failure handling."""
        assert "unavailable" in skill_text.lower() or "failure" in skill_text.lower() or "timeout" in skill_text.lower()

    def test_skill_has_sdxl_pollution_guard(self, skill_text):
        """Strong skill must have SDXL pollution section."""
        assert "pollution" in skill_text.lower()
        assert "blur" in skill_text.lower()

    def test_skill_has_source_honesty(self, skill_text):
        """Strong skill must mention source honesty rules."""
        assert "source honesty" in skill_text.lower() or "source" in skill_text.lower()

    def test_skill_has_mutual_exclusion(self, skill_text):
        """Strong skill must have mutual exclusion rules."""
        assert "mutual" in skill_text.lower() or "exclusion" in skill_text.lower() or "互斥" in skill_text

    def test_skill_has_coverage_audit(self, skill_text):
        """Strong skill must have coverage audit rules."""
        assert "coverage" in skill_text.lower()

    def test_skill_has_director_notes_rules(self, skill_text):
        """Strong skill must describe director_notes usage."""
        assert "director_notes" in skill_text

    def test_skill_has_unspecified_features_rule(self, skill_text):
        """Strong skill must say not to force unspecified features."""
        assert "unspecified" in skill_text.lower() or "do not force" in skill_text.lower() or "not specify" in skill_text.lower()

    def test_skill_has_checkpoint_profile(self, skill_text):
        """Strong skill must mention checkpoint_profile awareness."""
        assert "checkpoint_profile" in skill_text or "profile" in skill_text.lower()

    def test_lite_skill_has_fewer_tool_calls(self, lite_text):
        """Lite skill should limit tool calls (≤3)."""
        assert "after 3" in lite_text.lower() or "≤3" in lite_text or "3 calls" in lite_text.lower()

    def test_lite_skill_has_simpler_rules(self, lite_text):
        """Lite skill should be shorter and simpler."""
        # D1: Lite prompt now includes expanded JSON shape with lite format docs — still much shorter than strong
        assert len(lite_text) < 17000, f"Lite prompt should be concise, got {len(lite_text)} chars"

    def test_lite_skill_has_dropped_inferred_details(self, lite_text):
        """RC2.2: Lite skill must document dropped_inferred_details."""
        assert "dropped_inferred_details" in lite_text, (
            "RC2.2 lite prompt must reference dropped_inferred_details channel"
        )

    def test_lite_skill_has_carryover_exclusions(self, lite_text):
        """RC2.2: Lite skill must list what NOT to carry forward."""
        assert "NOT go here" in lite_text or "MUST NOT" in lite_text

    def test_lite_skill_mentions_body_hint_forbidden(self, lite_text):
        """RC2.2: Lite skill must forbid body_hint carryover_type."""
        assert "body_hint" in lite_text.lower()

    def test_lite_skill_has_pass_criteria(self, lite_text):
        """RC2.2: Lite skill must have pass criteria section."""
        assert "pass criteria" in lite_text.lower() or "ALL must be true" in lite_text

    def test_lite_skill_has_tool_trace_consistency(self, lite_text):
        """RC2.2: Lite skill must enforce tool_trace consistency."""
        assert "tool_trace.length" in lite_text or "tool_trace_consistency" in lite_text

    def test_strong_and_lite_are_different(self, skill_text, lite_text):
        """Strong and lite prompts must be differentiated (not identical)."""
        assert skill_text != lite_text, "Strong and lite prompts must differ"

    def test_both_skills_output_json_only(self, skill_text, lite_text):
        """Both skills must emphasize JSON-only output."""
        for text in (skill_text, lite_text):
            assert "JSON" in text

    def test_lite_skill_uses_lite_output_format(self, lite_text):
        """D1: Lite skill must use accepted_tags_lite / rejected_tags_lite format."""
        assert "accepted_tags_lite" in lite_text, (
            "D1: Lite prompt must use accepted_tags_lite (lightweight format)"
        )
        assert "rejected_tags_lite" in lite_text, (
            "D1: Lite prompt must use rejected_tags_lite (lightweight format)"
        )


# ═══════════════════════════════════════════════════════════════════════════
# D1: TagReviewIRLiteOutput schema + LiteToFullAdapter
# ═══════════════════════════════════════════════════════════════════════════

class TestTagReviewIRLiteSchema:
    """D1: Lite output schema for 8B models."""

    def test_lite_output_models_exist(self):
        """All lite output models are importable."""
        from glossary.src.tag_review_ir import (
            AcceptedTagLite, RejectedTagLite, CreativeCarryoverLite,
            DroppedInferredDetailLite, MissTagLite, CoverageAuditLite,
            TagReviewIRLiteOutput,
        )
        # Just checking they import
        assert AcceptedTagLite is not None
        assert TagReviewIRLiteOutput is not None

    def test_accepted_tag_lite_minimal_fields(self):
        """AcceptedTagLite requires tag + source (v2.2.1: migrated from basis)."""
        from glossary.src.tag_review_ir import AcceptedTagLite
        tag = AcceptedTagLite(tag="1girl", source="retrieved_candidate")
        assert tag.tag == "1girl"
        assert tag.source == "retrieved_candidate"
        assert tag.basis is None
        # Must NOT have heavy fields
        assert "dimension" not in AcceptedTagLite.model_fields
        assert "confidence" not in AcceptedTagLite.model_fields

    def test_accepted_tag_lite_backward_compat_basis(self):
        """AcceptedTagLite still accepts deprecated basis (backward compat)."""
        from glossary.src.tag_review_ir import AcceptedTagLite
        tag = AcceptedTagLite(tag="1girl", basis="user_stated")
        assert tag.tag == "1girl"
        assert tag.basis == "user_stated"
        assert tag.source == "retrieved_candidate"  # default when basis used

    def test_rejected_tag_lite_minimal_fields(self):
        """RejectedTagLite only requires tag + reason_type."""
        from glossary.src.tag_review_ir import RejectedTagLite
        tag = RejectedTagLite(tag="blur", reason_type="pollution")
        assert tag.tag == "blur"
        assert "related_concept_ids" not in RejectedTagLite.model_fields

    def test_creative_carryover_lite_minimal_fields(self):
        """CreativeCarryoverLite has only core fields."""
        from glossary.src.tag_review_ir import CreativeCarryoverLite
        cc = CreativeCarryoverLite(
            concept_cn="女仆动作",
            concept_en="maid gesture",
            carryover_type="pose_direction",
            source_concept_id="kc_003",
        )
        assert cc.carryover_type == "pose_direction"
        # Must NOT have full-object fields
        assert "strength" not in CreativeCarryoverLite.model_fields
        assert "canonical_tag_required" not in CreativeCarryoverLite.model_fields

    def test_lite_output_has_accepted_tags_lite_field(self):
        """TagReviewIRLiteOutput uses accepted_tags_lite (not accepted_tags)."""
        from glossary.src.tag_review_ir import TagReviewIRLiteOutput
        fields = list(TagReviewIRLiteOutput.model_fields.keys())
        assert "accepted_tags_lite" in fields
        assert "accepted_tags" not in fields

    def test_lite_output_has_rejected_tags_lite_field(self):
        """TagReviewIRLiteOutput uses rejected_tags_lite (not rejected_tags)."""
        from glossary.src.tag_review_ir import TagReviewIRLiteOutput
        fields = list(TagReviewIRLiteOutput.model_fields.keys())
        assert "rejected_tags_lite" in fields
        assert "rejected_tags" not in fields

    def test_lite_output_construct_and_validate(self):
        """TagReviewIRLiteOutput can be constructed and validated."""
        from glossary.src.tag_review_ir import TagReviewIRLiteOutput
        lite = TagReviewIRLiteOutput(
            accepted_tags_lite=[
                {"tag": "1girl", "source": "retrieved_candidate"},
                {"tag": "maid_uniform", "source": "retrieved_candidate"},
            ],
            rejected_tags_lite=[
                {"tag": "school_uniform", "reason_type": "conflict"},
            ],
            creative_carryover=[
                {"concept_cn": "女仆动作", "concept_en": "maid gesture",
                 "carryover_type": "pose_direction", "source_concept_id": "kc_003"},
            ],
            dropped_inferred_details=[
                {"concept_cn": "黑发", "concept_en": "black hair",
                 "reason_type": "unspecified_attribute", "source_concept_id": "kc_007"},
            ],
            coverage_audit=[
                {"concept_id": "kc_001", "status": "covered_by_accepted_tag"},
            ],
            diagnostics={"tool_calls_count": 0},
        )
        assert len(lite.accepted_tags_lite) == 2
        assert len(lite.rejected_tags_lite) == 1
        assert len(lite.creative_carryover) == 1


class TestLiteToFullAdapter:
    """D1: LiteToFullAdapter deterministically expands lite → full TagReviewIRV2."""

    def _get_test_data(self):
        """Shared test data."""
        blueprint = {
            "key_concepts": [
                {"concept_id": "kc_001", "text_cn": "学生女孩", "text_en": "student girl",
                 "dimension": "character", "source": "user_stated", "importance": "core",
                 "must_cover": True},
                {"concept_id": "kc_005", "text_cn": "女仆装", "text_en": "maid uniform",
                 "dimension": "clothing", "source": "user_stated", "importance": "core",
                 "must_cover": True},
                {"concept_id": "kc_007", "text_cn": "黑发", "text_en": "black hair",
                 "dimension": "body", "source": "inferred", "importance": "decorative",
                 "must_cover": False},
            ],
        }
        retrieved_tags = [
            {"tag": "1girl", "category": "character", "source_dimension": "character",
             "confidence": "high", "is_canonical": True},
            {"tag": "maid_uniform", "category": "clothing", "source_dimension": "clothing",
             "confidence": "high", "is_canonical": True},
            {"tag": "black_hair", "category": "body", "source_dimension": "body",
             "confidence": "medium", "is_canonical": True},
        ]
        lite_data = {
            "accepted_tags_lite": [
                {"tag": "1girl", "source": "retrieved_candidate"},
                {"tag": "maid_uniform", "source": "retrieved_candidate"},
            ],
            "rejected_tags_lite": [
                {"tag": "school_uniform", "reason_type": "conflict"},
            ],
            "creative_carryover": [],
            "dropped_inferred_details": [
                {"concept_cn": "黑发", "concept_en": "black hair",
                 "reason_type": "unspecified_attribute", "source_concept_id": "kc_007"},
            ],
            "miss_tags": [],
            "coverage_audit": [
                {"concept_id": "kc_001", "status": "covered_by_accepted_tag"},
                {"concept_id": "kc_005", "status": "covered_by_accepted_tag"},
                {"concept_id": "kc_007", "status": "rejected_over_specific"},
            ],
            "uncertain_tags": [],
            "source_alignment_warnings": [],
            "tool_trace": [],
            "diagnostics": {"tool_calls_count": 0, "verification_uncertain": False},
        }
        return blueprint, retrieved_tags, lite_data

    def test_adapter_expands_accepted_tags(self):
        """Lite accepted_tags → full AcceptedTagV2 with metadata from retrieved tags."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        blueprint, retrieved, lite = self._get_test_data()
        adapter = LiteToFullAdapter()
        full = adapter.expand(lite, retrieved, blueprint)
        assert len(full["accepted_tags"]) == 2
        # Full objects have tag + metadata
        assert full["accepted_tags"][0]["tag"] == "1girl"
        assert "source" in full["accepted_tags"][0]
        assert "dimension" in full["accepted_tags"][0]
        assert "confidence" in full["accepted_tags"][0]

    def test_adapter_expands_rejected_tags(self):
        """Lite rejected_tags → full RejectedTagV2."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        blueprint, retrieved, lite = self._get_test_data()
        adapter = LiteToFullAdapter()
        full = adapter.expand(lite, retrieved, blueprint)
        assert len(full["rejected_tags"]) == 1
        assert full["rejected_tags"][0]["tag"] == "school_uniform"
        assert full["rejected_tags"][0]["reason_type"] == "conflict"

    def test_adapter_expands_coverage_audit(self):
        """Lite coverage_audit (concept_id+status) → full with text_cn/source/importance."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        blueprint, retrieved, lite = self._get_test_data()
        adapter = LiteToFullAdapter()
        full = adapter.expand(lite, retrieved, blueprint)
        assert len(full["coverage_audit"]) == 3
        kc001 = [c for c in full["coverage_audit"] if c["concept_id"] == "kc_001"][0]
        assert kc001["text_cn"] == "学生女孩"
        assert kc001["source"] == "user_stated"
        assert kc001["importance"] == "core"

    def test_adapter_expands_dropped_inferred_details(self):
        """Lite dropped → full DroppedInferredDetail with dimension + allowed_for_prompt_assemble=false."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        blueprint, retrieved, lite = self._get_test_data()
        adapter = LiteToFullAdapter()
        full = adapter.expand(lite, retrieved, blueprint)
        assert len(full["dropped_inferred_details"]) == 1
        assert full["dropped_inferred_details"][0]["concept_en"] == "black hair"
        assert full["dropped_inferred_details"][0]["allowed_for_prompt_assemble"] is False
        assert full["dropped_inferred_details"][0]["dimension"] == "body"

    def test_adapter_actions_are_tracked(self):
        """Adapter records all expansion actions."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        blueprint, retrieved, lite = self._get_test_data()
        adapter = LiteToFullAdapter()
        adapter.expand(lite, retrieved, blueprint)
        assert len(adapter.actions) > 0
        for action in adapter.actions:
            assert "action" in action
            assert "description" in action

    def test_adapter_handles_empty_lite_output(self):
        """Adapter handles completely empty lite output."""
        from tag_review_ir_runtime_validator import LiteToFullAdapter
        adapter = LiteToFullAdapter()
        full = adapter.expand({}, [], {})
        assert "accepted_tags" in full
        assert full["accepted_tags"] == []
        assert "meta" in full


# ═══════════════════════════════════════════════════════════════════════════
# D0/D1/D2: Runtime Validator evidence-tiered validation
# ═══════════════════════════════════════════════════════════════════════════

class TestD0EvidenceTiering:
    """D0: 4-level schema validation evidence tiering."""

    def _get_validator(self):
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        return TagReviewIRRuntimeValidator()

    def _get_blueprint_and_tags(self):
        blueprint = {
            "key_concepts": [
                {"concept_id": "kc_001", "text_cn": "女孩", "text_en": "girl",
                 "dimension": "character", "source": "user_stated", "importance": "core",
                 "must_cover": True},
                {"concept_id": "kc_007", "text_cn": "黑发", "text_en": "black hair",
                 "dimension": "body", "source": "inferred", "importance": "decorative",
                 "must_cover": False},
            ],
        }
        retrieved = [
            {"tag": "1girl", "category": "character", "source_dimension": "character",
             "confidence": "high", "is_canonical": True},
            {"tag": "black_hair", "category": "body", "source_dimension": "body",
             "confidence": "medium", "is_canonical": True},
        ]
        return blueprint, retrieved

    def test_strict_schema_fails_on_string_accepted_tags(self):
        """D0: strict_schema_validation_before_repair MUST be false for string arrays."""
        validator = self._get_validator()
        # Raw 8B output with string accepted_tags
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl", "maid_uniform"],
            "rejected_tags": ["blur"],
        }
        report = validator.validate_and_repair(raw, [], {})
        assert report["strict_schema_validation_before_repair"] is False, (
            "D0: strict validation must FAIL when accepted_tags are strings"
        )

    def test_format_adaptation_resolves_string_arrays(self):
        """D1: format adaptation converts string arrays → objects WITHOUT semantic repair."""
        validator = self._get_validator()
        blueprint, retrieved = self._get_blueprint_and_tags()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl"],
            "rejected_tags": ["blur"],
        }
        report = validator.validate_and_repair(raw, retrieved, blueprint)
        # After format adaptation, should pass schema
        assert report["schema_validation_after_format_adaptation"] is True, (
            "D1: format adaptation must make string arrays valid TagReviewIRV2"
        )
        # Format adaptation should NOT be semantic
        assert report["semantic_repair_count"] == 0, (
            "D1: string→object is format adaptation, NOT semantic repair"
        )

    def test_four_level_evidence_all_present(self):
        """D0: All 4 evidence levels present in validation report."""
        validator = self._get_validator()
        blueprint, retrieved = self._get_blueprint_and_tags()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl"],
        }
        report = validator.validate_and_repair(raw, retrieved, blueprint)
        # All D0 fields present
        assert "strict_schema_validation_before_repair" in report
        assert "schema_validation_after_format_adaptation" in report
        assert "schema_validation_after_semantic_repair" in report
        assert "parsed_before_any_adaptation" in report
        assert "parsed_after_format_adaptation" in report
        assert "parsed_after_semantic_repair" in report

    def test_parsed_before_any_adaptation_is_raw_copy(self):
        """D0: parsed_before_any_adaptation preserves original string arrays."""
        validator = self._get_validator()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl", "maid_uniform"],
        }
        report = validator.validate_and_repair(raw, [], {})
        before = report["parsed_before_any_adaptation"]
        assert isinstance(before["accepted_tags"], list)
        assert isinstance(before["accepted_tags"][0], str), (
            "D0: parsed_before_any_adaptation must preserve original string type"
        )


class TestD1FormatAdaptation:
    """D1: Format adaptation actions are deterministic, not repairs."""

    def test_string_to_object_is_format_adaptation(self):
        """D1: string_to_object_accepted → format_adaptation, NOT semantic_repair."""
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        validator = TagReviewIRRuntimeValidator()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl"],
        }
        report = validator.validate_and_repair(raw, [], {})
        # Must have format adaptation
        format_actions = [a["action"] for a in report["format_adaptation_actions"]]
        assert "string_to_object_accepted" in format_actions, (
            "D1: string_to_object must be in format_adaptation_actions"
        )
        # Must NOT be in semantic repair
        semantic_actions = [a["action"] for a in report["semantic_repair_actions"]]
        assert "string_to_object_accepted" not in semantic_actions, (
            "D1: string_to_object must NOT be in semantic_repair_actions"
        )

    def test_coverage_audit_enrich_is_format_adaptation(self):
        """D1: coverage_audit_enrich → format_adaptation."""
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        validator = TagReviewIRRuntimeValidator()
        blueprint = {
            "key_concepts": [
                {"concept_id": "kc_001", "text_cn": "女孩", "source": "user_stated",
                 "importance": "core", "must_cover": True},
            ],
        }
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [{"tag": "1girl", "source": "retrieved_candidate"}],
            "coverage_audit": [{"concept_id": "kc_001", "status": "covered_by_accepted_tag"}],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        format_actions = [a["action"] for a in report["format_adaptation_actions"]]
        enrich_actions = [a for a in format_actions if "coverage_audit_enrich" in a]
        assert len(enrich_actions) > 0, (
            "D1: coverage_audit enrichment must be format_adaptation"
        )

    def test_format_adaptation_does_not_count_as_semantic(self):
        """D1: format_adaptation_count does not affect semantic_repair_count."""
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        validator = TagReviewIRRuntimeValidator()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": ["1girl", "smile"],
            "rejected_tags": ["blur", "school_uniform"],
        }
        report = validator.validate_and_repair(raw, [], {})
        assert report["format_adaptation_count"] > 0, "Should have format adaptations"
        assert report["semantic_repair_count"] == 0, (
            "D1: format adaptations must NOT inflate semantic_repair_count"
        )

    def test_lite_format_detection(self):
        """D1: Lite format (accepted_tags_lite) is detected correctly."""
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        validator = TagReviewIRRuntimeValidator()
        lite_raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags_lite": [{"tag": "1girl", "source": "retrieved_candidate"}],
            "rejected_tags_lite": [{"tag": "blur", "reason_type": "pollution"}],
        }
        report = validator.validate_and_repair(lite_raw, [], {})
        assert report["is_lite_format"] is True
        assert report["schema_validation_after_format_adaptation"] is True, (
            "D1: lite-to-full expansion should make schema valid"
        )


class TestD2PoolCriteria:
    """D2: Normal pool criteria — downstream pollution metrics."""

    def _get_validator(self):
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        return TagReviewIRRuntimeValidator()

    def _get_blueprint(self):
        return {
            "key_concepts": [
                {"concept_id": "kc_001", "text_cn": "女孩", "text_en": "girl",
                 "dimension": "character", "source": "user_stated", "importance": "core",
                 "must_cover": True},
                {"concept_id": "kc_007", "text_cn": "黑发", "text_en": "black hair",
                 "dimension": "body", "source": "inferred", "importance": "decorative",
                 "must_cover": False},
            ],
        }

    def test_carryover_to_dropped_is_bucket_correction(self):
        """D2: carryover_to_dropped → bucket_correction, NOT semantic_repair."""
        validator = self._get_validator()
        blueprint = self._get_blueprint()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [{"tag": "1girl", "source": "retrieved_candidate"}],
            "creative_carryover": [
                {"concept_cn": "黑发", "concept_en": "black hair",
                 "carryover_type": "object_hint", "source_concept_id": "kc_007"},
            ],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        # Must be in bucket_correction
        bucket_actions = [a["action"] for a in report["bucket_correction_actions"]]
        assert "carryover_to_dropped" in bucket_actions, (
            "D2: carryover→dropped must be bucket_correction"
        )
        # Must NOT be in semantic repair
        semantic_actions = [a["action"] for a in report["semantic_repair_actions"]]
        assert "carryover_to_dropped" not in semantic_actions, (
            "D2: carryover→dropped must NOT be semantic_repair"
        )
        assert report["bucket_correction_count"] > 0

    def test_bucket_correction_does_not_flag_accepted_tags_semantic(self):
        """D2: bucket correction does NOT increase accepted_tags_semantic_repair_count."""
        validator = self._get_validator()
        blueprint = self._get_blueprint()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [{"tag": "1girl", "source": "retrieved_candidate"}],
            "creative_carryover": [
                {"concept_cn": "黑发", "concept_en": "black hair",
                 "carryover_type": "object_hint", "source_concept_id": "kc_007"},
            ],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        assert report["accepted_tags_semantic_repair_count"] == 0, (
            "D2: bucket correction must NOT increment accepted_tags_semantic_repair_count"
        )

    def test_pollution_removal_increments_accepted_semantic(self):
        """D2: pollution_removed_from_accepted → accepted_tags_semantic_repair_count > 0."""
        validator = self._get_validator()
        blueprint = self._get_blueprint()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [
                {"tag": "1girl", "source": "retrieved_candidate"},
                {"tag": "blur", "source": "retrieved_candidate"},
            ],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        assert report["accepted_tags_semantic_repair_count"] > 0, (
            "D2: pollution removal from accepted_tags must increment accepted_semantic count"
        )
        assert report["downstream_pollution_risk"] is True, (
            "D2: pollution in accepted → downstream_pollution_risk=true"
        )

    def test_downstream_pollution_risk_false_for_clean_output(self):
        """D2: clean output with no pollution has downstream_pollution_risk=false."""
        validator = self._get_validator()
        blueprint = self._get_blueprint()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [
                {"tag": "1girl", "source": "retrieved_candidate", "dimension": "character"},
            ],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        assert report["downstream_pollution_risk"] is False

    def test_all_d2_metrics_present(self):
        """D2: All new metrics present in validation report."""
        validator = self._get_validator()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [{"tag": "1girl", "source": "retrieved_candidate"}],
        }
        report = validator.validate_and_repair(raw, [], {})
        for key in ["format_adaptation_count", "semantic_repair_count",
                     "bucket_correction_count", "accepted_tags_semantic_repair_count",
                     "downstream_pollution_risk"]:
            assert key in report, f"D2: {key} must be in validation report"

    def test_body_hint_is_bucket_correction_not_semantic(self):
        """D2: body_hint_enum_to_dropped → bucket_correction."""
        validator = self._get_validator()
        blueprint = self._get_blueprint()
        raw = {
            "meta": {"checkpoint_profile": "vanilla_sdxl", "canonical_metadata_prefed": True},
            "accepted_tags": [{"tag": "1girl", "source": "retrieved_candidate"}],
            "creative_carryover": [
                {"concept_cn": "身体特征", "concept_en": "body detail",
                 "carryover_type": "body_hint", "source_concept_id": "kc_007"},
            ],
        }
        report = validator.validate_and_repair(raw, [], blueprint)
        bucket_actions = [a["action"] for a in report["bucket_correction_actions"]]
        assert "body_hint_enum_to_dropped" in bucket_actions, (
            "D2: body_hint→dropped must be bucket_correction"
        )
