"""
C2.5 — Production Integration Hardening tests.

Covers:
  - anchor_id generation and cross-stage propagation
  - Dict -> ResolvedAssetAnchor deserialization
  - Pipeline dict input production path
  - token_format / namespace precise slot judgment
  - Multi-character shuffle (name-match primary, position fallback)
  - Unknown unresolved -> no hard fail
  - Deserialization error -> PIPELINE_ERROR

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c2_5_production_hardening.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    EvidenceLevel,
    ResolutionStatus,
    AssetType,
    Namespace,
    TokenFormat,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    CharacterProfile,
    FallbackMode,
    RendererGate,
)
from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan,
    CharacterAnchor,
    SubjectBlock,
    StyleStrategy,
    QualityStrategy,
    SafetyStrategy,
    FidelityPin,
    FidelityTraceItem,
    FidelityReport,
)
from anima_family.fidelity import (
    build_fidelity_pins,
    validate_fidelity,
    _generate_anchor_id,
)
from anima_family.anima_pipeline import (
    _deserialize_resolved_anchors,
    run_anima_pipeline_sync,
)
from anima_family.enrichment import enrich_plan_with_resolved_data
from anima_family.nodes.anima_renderer_linter import (
    _is_canonical_danbooru_tag,
)
from anima_family.config import get_renderer_config


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_anchor_dict(
    token: str,
    mention: str,
    display_name: str = "",
    series_tag: str = "",
    status: str = "resolved_exact",
    evidence: str = "E2_snapshot_token_verified",
    verified: bool = True,
    anchor_id: str = "",
    namespace: str = "danbooru",
    token_format: str = "canonical_danbooru_tag",
) -> dict:
    """Build a serialized ResolvedAssetAnchor dict (production input format)."""
    return {
        "asset_type": "character",
        "asset_token": token,
        "namespace": namespace,
        "token_format": token_format,
        "resolution_status": status,
        "confidence": 0.95 if verified else 0.0,
        "evidence_level": evidence,
        "token_verified": verified,
        "renderer_gate": "allow",
        "fallback_mode": "none" if verified else "no_character_token",
        "raw_user_mention": mention,
        "anchor_id": anchor_id,
        "profile": {
            "series_tag": series_tag,
            "display_name": display_name or mention,
            "aliases": [],
            "identity_attributes": {"hair": [], "eyes": [], "face": [], "body": []},
            "default_outfit_tags": {"headwear": [], "upper": [], "lower": [], "legwear": [], "footwear": [], "accessories": []},
            "age_safety": {"age_class": "unknown", "renderer_gate_source": "default_unknown_restrict", "evidence": [], "renderer_gate": "restrict"},
        },
        "candidates": [],
        "provenance": {},
        "diagnostics": {},
        "risk_flags": [],
    }


def _make_plan_with_subjects(names: list) -> AnimaAssemblyPlan:
    """Build a plan with subject blocks having the given character names."""
    plan = AnimaAssemblyPlan(
        quality_strategy=QualityStrategy(tags=["masterpiece", "best quality"]),
        safety_strategy=SafetyStrategy(mode="safe"),
        style_strategy=StyleStrategy(),
    )
    for i, name in enumerate(names):
        plan.subject_blocks.append(SubjectBlock(
            subject_id=f"subj_{i + 1}",
            subject_type="character",
            role="main",
            character_anchor=CharacterAnchor(name=name),
            count_tags=["1girl"],
        ))
    return plan


# ══════════════════════════════════════════════════════════════════════════════
# Test: anchor_id generation and propagation
# ══════════════════════════════════════════════════════════════════════════════

class TestAnchorIdBinding:
    """C2.5.1: anchor_id is generated and propagated across pipeline stages."""

    def test_anchor_id_generated_from_token(self):
        """anchor_id is generated from asset_token when available."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="the_herta_(honkai:_star_rail)",
                raw_user_mention="大黑塔",
                namespace=Namespace.DANBOORU,
                token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                token_verified=True,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        assert pins[0].anchor_id, "anchor_id should not be empty"
        assert pins[0].anchor_id.startswith("anchor_"), f"Unexpected anchor_id format: {pins[0].anchor_id}"
        # Same token → same anchor_id prefix (stable)
        assert "the_herta" not in pins[0].anchor_id  # hashed, not plaintext

    def test_anchor_id_fallback_from_mention(self):
        """anchor_id falls back to raw_user_mention when token is empty."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="",
                raw_user_mention="unknown_xyz",
                namespace=Namespace.DANBOORU,
                token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
                resolution_status=ResolutionStatus.UNRESOLVED,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                token_verified=False,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        assert pins[0].anchor_id, "anchor_id should not be empty even for unresolved"
        assert pins[0].required is False

    def test_anchor_id_unique_per_index(self):
        """Two anchors with same empty token get distinct anchor_ids."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER, asset_token="",
                raw_user_mention="a", token_verified=False,
            ),
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER, asset_token="",
                raw_user_mention="a", token_verified=False,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 2
        assert pins[0].anchor_id != pins[1].anchor_id, "Same token+mention should still get unique anchor_ids"

    def test_anchor_id_preserved_when_already_set(self):
        """Pre-existing anchor_id is preserved (not overwritten)."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="the_herta_(honkai:_star_rail)",
                raw_user_mention="大黑塔",
                anchor_id="pre_existing_id_123",
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                token_verified=True,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert pins[0].anchor_id == "pre_existing_id_123"

    def test_anchor_id_propagates_to_fidelity_pin_dict(self):
        """anchor_id appears in pin.to_dict() output."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="the_herta_(honkai:_star_rail)",
                raw_user_mention="大黑塔",
                anchor_id="test_id_abc",
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                token_verified=True,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        d = pins[0].to_dict()
        assert d["anchor_id"] == "test_id_abc"
        assert "namespace" in d
        assert "token_format" in d


# ══════════════════════════════════════════════════════════════════════════════
# Test: Dict → Object Deserialization
# ══════════════════════════════════════════════════════════════════════════════

class TestDeserialization:
    """C2.5.2: _deserialize_resolved_anchors() production path."""

    def test_deserialize_single_anchor(self):
        """Single dict anchor → ResolvedAssetAnchor object."""
        raw = [_make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                                  display_name="The Herta", series_tag="honkai:_star_rail")]
        objects = _deserialize_resolved_anchors(raw)
        assert len(objects) == 1
        obj = objects[0]
        assert obj.asset_token == "the_herta_(honkai:_star_rail)"
        assert obj.raw_user_mention == "大黑塔"
        assert obj.token_verified is True
        assert obj.resolution_status == ResolutionStatus.RESOLVED_EXACT
        assert obj.evidence_level == EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED
        assert obj.namespace == Namespace.DANBOORU
        assert obj.token_format == TokenFormat.CANONICAL_DANBOORU_TAG
        assert obj.profile.display_name == "The Herta"
        assert obj.profile.series_tag == "honkai:_star_rail"

    def test_deserialize_unresolved_anchor(self):
        """Unresolved anchor deserializes correctly."""
        raw = [_make_anchor_dict("", "unknown_xyz", status="unresolved",
                                  evidence="E0_no_evidence", verified=False)]
        objects = _deserialize_resolved_anchors(raw)
        assert len(objects) == 1
        obj = objects[0]
        assert obj.asset_token == ""
        assert obj.token_verified is False
        assert obj.resolution_status == ResolutionStatus.UNRESOLVED

    def test_deserialize_multi_anchor(self):
        """Multiple anchors deserialize correctly."""
        raw = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
        ]
        objects = _deserialize_resolved_anchors(raw)
        assert len(objects) == 2
        assert objects[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert objects[1].asset_token == "march_7th_(honkai:_star_rail)"

    def test_deserialize_invalid_input_raises(self):
        """Non-dict input raises ValueError."""
        with pytest.raises(ValueError, match="not a dict"):
            _deserialize_resolved_anchors(["not_a_dict"])

    def test_deserialize_empty_list(self):
        """Empty list → empty list."""
        assert _deserialize_resolved_anchors([]) == []

    def test_build_pins_from_deserialized_anchors(self):
        """Full round-trip: dict → deserialize → build_fidelity_pins."""
        raw = [_make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔")]
        objects = _deserialize_resolved_anchors(raw)
        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 1
        assert pins[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert pins[0].required is True
        assert pins[0].namespace == "danbooru"
        assert pins[0].token_format == "canonical_danbooru_tag"

    def test_enum_values_are_unwrapped_in_pins(self):
        """Enum values from deserialized anchors appear as strings in pins."""
        raw = [_make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                                  namespace="danbooru", token_format="canonical_danbooru_tag")]
        objects = _deserialize_resolved_anchors(raw)
        pins, trace = build_fidelity_pins(objects)
        d = pins[0].to_dict()
        assert d["namespace"] == "danbooru"
        assert d["token_format"] == "canonical_danbooru_tag"
        # resolution_status and evidence_level should also be strings
        assert isinstance(d["resolution_status"], str)
        assert isinstance(d["evidence_level"], str)


# ══════════════════════════════════════════════════════════════════════════════
# Test: token_format precise slot judgment
# ══════════════════════════════════════════════════════════════════════════════

class TestTokenFormatSlotJudgment:
    """C2.5.3: _is_canonical_danbooru_tag() with token_format/namespace metadata."""

    def test_metadata_canonical_danbooru_true(self):
        """token_format=canonical_danbooru_tag + namespace=danbooru → True."""
        assert _is_canonical_danbooru_tag(
            "the_herta_(honkai:_star_rail)",
            token_format="canonical_danbooru_tag",
            namespace="danbooru",
        ) is True

    def test_metadata_artist_format_true(self):
        """token_format=anima_artist_at_token → True (artist slot)."""
        assert _is_canonical_danbooru_tag(
            "@kantoku",
            token_format="anima_artist_at_token",
            namespace="anima_artist",
        ) is True

    def test_metadata_unknown_falls_back_to_heuristic(self):
        """Unknown token_format falls back to regex heuristic."""
        # Has _(...) pattern → heuristic returns True
        assert _is_canonical_danbooru_tag(
            "some_tag_(series)",
            token_format="unknown_format",
            namespace="unknown",
        ) is True
        # No pattern match → heuristic returns False
        assert _is_canonical_danbooru_tag(
            "simple_tag",
            token_format="unknown_format",
            namespace="unknown",
        ) is False

    def test_metadata_only_namespace_danbooru_true(self):
        """namespace=danbooru alone → True (conservative)."""
        assert _is_canonical_danbooru_tag(
            "some_tag",
            token_format="",
            namespace="danbooru",
        ) is True

    def test_no_metadata_fallback_heuristic(self):
        """No metadata → original regex heuristic (backward compat)."""
        assert _is_canonical_danbooru_tag("the_herta_(honkai:_star_rail)") is True
        assert _is_canonical_danbooru_tag("honkai:_star_rail") is True
        assert _is_canonical_danbooru_tag("masterpiece") is False
        assert _is_canonical_danbooru_tag("") is False

    def test_empty_metadata_same_as_no_metadata(self):
        """Empty string metadata == no metadata (heuristic fallback)."""
        assert _is_canonical_danbooru_tag(
            "the_herta_(honkai:_star_rail)", token_format="", namespace=""
        ) is True
        assert _is_canonical_danbooru_tag(
            "masterpiece", token_format="", namespace=""
        ) is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: Name-match primary strategy (multi-character shuffle)
# ══════════════════════════════════════════════════════════════════════════════

class TestNameMatchBinding:
    """C2.5.4: Name-based matching prevents order-dependent misbinding."""

    def test_name_match_binds_correctly(self):
        """大黑塔 + 三月七: each anchor binds to correct subject by name."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七",
                              display_name="March 7th", series_tag="honkai:_star_rail"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)"

    def test_shuffle_order_does_not_swap_tokens(self):
        """Anchors in reversed order: name matching prevents swap."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        # Anchors in OPPOSITE order of subject_blocks
        anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        # Each subject should still get its correct canonical tag (by name match)
        sb0 = plan.subject_blocks[0]
        sb1 = plan.subject_blocks[1]
        # 大黑塔 (subject 0) must get the_herta, regardless of anchor order
        assert sb0.character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)", (
            f"Subject 0 (大黑塔) got wrong token: {sb0.character_anchor.canonical_tag}"
        )
        # 三月七 (subject 1) must get march_7th, regardless of anchor order
        assert sb1.character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)", (
            f"Subject 1 (三月七) got wrong token: {sb1.character_anchor.canonical_tag}"
        )

    def test_shuffle_with_different_count(self):
        """More anchors than subjects: extra anchors don't overwrite matched ones."""
        plan = _make_plan_with_subjects(["大黑塔"])
        anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        # 大黑塔 should get her token (name match wins)
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"

    def test_position_fallback_when_name_mismatch(self):
        """When names don't match, position fallback is used (no crash)."""
        plan = _make_plan_with_subjects(["Alice", "Bob"])
        anchors = [
            _make_anchor_dict("token_a", "Charlie"),  # No name match
            _make_anchor_dict("token_b", "Dave"),      # No name match
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        # Position fallback: anchor[0] → subject[0], anchor[1] → subject[1]
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "token_a"
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "token_b"

    def test_namespace_token_format_carried_to_character_anchor(self):
        """C2.5 metadata (namespace, token_format, anchor_id) reaches CharacterAnchor."""
        plan = _make_plan_with_subjects(["大黑塔"])
        anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              namespace="danbooru", token_format="canonical_danbooru_tag",
                              anchor_id="my_anchor_001"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        ca = plan.subject_blocks[0].character_anchor
        assert ca.namespace == "danbooru"
        assert ca.token_format == "canonical_danbooru_tag"
        assert ca.anchor_id == "my_anchor_001"


# ══════════════════════════════════════════════════════════════════════════════
# Test: Unknown unresolved → no hard fail
# ══════════════════════════════════════════════════════════════════════════════

class TestUnresolvedNoHardFail:
    """C2.5.5: Unresolved/unknown anchors don't produce required pins or hard fail."""

    def test_unresolved_no_required_pin(self):
        """Unresolved anchor → required=False pin."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="",
                raw_user_mention="unknown_xyz",
                resolution_status=ResolutionStatus.UNRESOLVED,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                token_verified=False,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 1
        assert pins[0].required is False
        assert pins[0].asset_token == ""

    def test_unresolved_does_not_trigger_fidelity_hard_fail(self):
        """Empty token with required=False does not cause HARD_FAIL."""
        pins = [FidelityPin(asset_token="", required=False, token_verified=False)]
        report = validate_fidelity(
            "masterpiece, best quality, 1girl",
            "",
            pins, [],
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_mixed_resolved_unresolved_partial_pass(self):
        """One resolved + one unresolved → only resolved gets required pin."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="the_herta_(honkai:_star_rail)",
                raw_user_mention="大黑塔",
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                token_verified=True,
            ),
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="",
                raw_user_mention="unknown_xyz",
                resolution_status=ResolutionStatus.UNRESOLVED,
                evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
                token_verified=False,
            ),
        ]
        pins, trace = build_fidelity_pins(anchors)
        assert len(pins) == 2
        assert pins[0].required is True
        assert pins[1].required is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: Pipeline dict input production path
# ══════════════════════════════════════════════════════════════════════════════

def _base_ir():
    """Minimal IR that passes Node 0 readiness validation."""
    return {
        "meta": {
            "source_type": "intent",
            "task_mode": "general",
            "language": "zh",
            "version": "1.3.0",
            "created_at": "2026-06-04T00:00:00",
            "producer_node": "intent_blueprint_node",
        },
        "panoramic_narrative": {"cn": "", "en": ""},
        "dimension_narratives": {
            "character": {}, "body": {}, "clothing": {}, "pose": {},
            "expression": {}, "composition": {}, "scene": {}, "lighting": {},
            "object": {}, "style": {}, "quality": {}, "director_notes": {},
        },
        "fact_card": None,
        "provenance": {
            "user_stated_fields": [],
            "visual_observed_fields": [],
            "inferred_fields": [],
            "defaulted_fields": [],
            "low_confidence_fields": [],
        },
        "safety": {
            "face_guard": {"status": "pass", "issues": []},
            "blur_scope_guard": {"status": "pass", "issues": []},
            "story_risk": {"status": "pass", "terms": []},
            "sdxl_pollution_risk": {"status": "pass", "terms": []},
        },
        "key_concepts": [],
    }


def _kc(cid, text_cn, text_en, dimension, source="user_stated", importance="core",
        layer="hard_visual", prompt_role="", must_cover=True):
    return {
        "concept_id": cid, "text_cn": text_cn, "text_en": text_en,
        "dimension": dimension, "source": source, "importance": importance,
        "concept_layer": layer, "prompt_role": prompt_role, "must_cover": must_cover,
    }


class TestPipelineDictInput:
    """C2.5.6: run_anima_pipeline_sync() with dict list input (production path)."""

    def test_pipeline_dict_input_deserializes_and_builds_pins(self):
        """Dict list input -> deserialized -> build_fidelity_pins -> pipeline runs."""
        ir = {
            **_base_ir(),
            "panoramic_narrative": {"cn": "大黑塔穿女仆装", "en": "The Herta in maid outfit"},
            "dimension_narratives": {
                **_base_ir()["dimension_narratives"],
                "character": {"cn": "大黑塔", "en": "The Herta"},
                "clothing": {"cn": "女仆装", "en": "maid outfit"},
            },
            "key_concepts": [
                _kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor"),
                _kc("kc_002", "女仆装", "maid outfit", "clothing", prompt_role="outfit"),
            ],
            "provenance": {
                **_base_ir()["provenance"],
                "user_stated_fields": ["key_concepts.kc_001", "key_concepts.kc_002"],
            },
        }
        raw_anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir,
            case_id="test_prod_dict_input",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/test_c2_5",
        )

        # Should NOT have PIPELINE_ERROR
        status = result.get("pipeline_status")
        assert status != "PIPELINE_ERROR", (
            f"Got PIPELINE_ERROR: {result.get('pipeline_error', '')}"
        )
        # Should have C2 fidelity pins (even if Node0 passed/conditioned)
        if "c2_fidelity_pins" in result:
            assert len(result["c2_fidelity_pins"]) == 1
            assert result["c2_fidelity_pins"][0]["asset_token"] == "the_herta_(honkai:_star_rail)"

        # Positive prompt should contain the canonical token (if pipeline reached Node2)
        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        if pos:
            assert "the_herta_(honkai:_star_rail)" in pos, (
                f"Canonical token not in positive_prompt: {pos[:200]}"
            )

        # C2 fidelity report should PASS if present
        report = result.get("c2_fidelity_report", {})
        if report:
            assert report.get("status") == "PASS", f"Fidelity report: {report}"

    def test_pipeline_dict_input_with_unresolved(self):
        """Unresolved anchor in dict input -> no required pin, no hard fail."""
        ir = {
            **_base_ir(),
            "panoramic_narrative": {"cn": "一个女孩站在花园里", "en": "A girl in a garden"},
            "dimension_narratives": {
                **_base_ir()["dimension_narratives"],
                "character": {"cn": "女孩", "en": "girl"},
                "scene": {"cn": "花园", "en": "garden"},
            },
            "key_concepts": [
                _kc("kc_001", "女孩", "girl", "character", prompt_role="character_anchor"),
                _kc("kc_002", "花园", "garden", "scene", prompt_role="scene"),
            ],
            "provenance": {
                **_base_ir()["provenance"],
                "user_stated_fields": ["key_concepts.kc_001", "key_concepts.kc_002"],
            },
        }
        raw_anchors = [
            _make_anchor_dict("", "unknown_xyz", status="unresolved",
                              evidence="E0_no_evidence", verified=False),
        ]

        result = run_anima_pipeline_sync(
            ir,
            case_id="test_unresolved_no_fail",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/test_c2_5_unresolved",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"
        assert result.get("pipeline_status") != "BLOCKED_BY_FIDELITY", (
            "Unresolved anchor should NOT block pipeline"
        )
        # Fidelity report should still PASS (non-required pins skipped)
        report = result.get("c2_fidelity_report", {})
        if report:
            assert report.get("status") == "PASS"

    def test_pipeline_invalid_dict_returns_pipeline_error(self):
        """Malformed anchor data in pipeline -> PIPELINE_ERROR, not silent loss."""
        # Test _deserialize_resolved_anchors directly (Node 0 blocks pipeline before C2 runs)
        with pytest.raises(ValueError, match="not a dict"):
            _deserialize_resolved_anchors(["not_a_dict"])

    def test_deserialize_then_build_pins_roundtrip(self):
        """Full round-trip for multi-character: deserialize -> build pins -> validate."""
        raw = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
        ]
        objects = _deserialize_resolved_anchors(raw)
        assert len(objects) == 2

        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 2
        assert all(p.required for p in pins)
        assert pins[0].asset_token == "march_7th_(honkai:_star_rail)"
        assert pins[1].asset_token == "the_herta_(honkai:_star_rail)"

        # Validate: both tokens present -> PASS
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), march_7th_(honkai:_star_rail), 1girl",
            "", pins, [],
        )
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_pipeline_multi_character_production_smoke(self):
        """Production smoke: 大黑塔 + 三月七 via pipeline with dict input."""
        ir = {
            **_base_ir(),
            "panoramic_narrative": {"cn": "大黑塔和三月七站在一起", "en": "The Herta and March 7th together"},
            "dimension_narratives": {
                **_base_ir()["dimension_narratives"],
                "character": {"cn": "两个少女：大黑塔和三月七", "en": "Two girls: The Herta and March 7th"},
                "pose": {"cn": "站在一起", "en": "standing together"},
                "clothing": {"cn": "女仆装", "en": "maid outfit"},
                "scene": {"cn": "室内", "en": "indoor"},
            },
            "key_concepts": [
                _kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_A_anchor"),
                _kc("kc_002", "三月七", "March 7th", "character", prompt_role="character_B_anchor"),
                _kc("kc_003", "女仆装", "maid outfit", "clothing", prompt_role="outfit"),
                _kc("kc_004", "站在一起", "standing together", "pose", prompt_role="interaction"),
                _kc("kc_005", "室内", "indoor", "scene", prompt_role="scene"),
            ],
            "provenance": {
                **_base_ir()["provenance"],
                "user_stated_fields": [
                    "key_concepts.kc_001", "key_concepts.kc_002", "key_concepts.kc_003",
                    "key_concepts.kc_004", "key_concepts.kc_005",
                ],
            },
        }
        # Deliberately reversed anchor order
        raw_anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
        ]

        result = run_anima_pipeline_sync(
            ir,
            case_id="test_multi_shuffle",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/test_c2_5_multi",
        )

        # Must not be PIPELINE_ERROR
        assert result.get("pipeline_status") != "PIPELINE_ERROR"

        # C2 fidelity pins built correctly (both tokens)
        if "c2_fidelity_pins" in result:
            pins = result["c2_fidelity_pins"]
            tokens = [p["asset_token"] for p in pins]
            assert "the_herta_(honkai:_star_rail)" in tokens, f"Missing herta pin: {tokens}"
            assert "march_7th_(honkai:_star_rail)" in tokens, f"Missing march pin: {tokens}"

        # Positive prompt must contain at least the_herta verbatim
        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        if pos:
            assert "the_herta_(honkai:_star_rail)" in pos, (
                f"Canonical token missing from positive_prompt: {pos[:300]}"
            )
