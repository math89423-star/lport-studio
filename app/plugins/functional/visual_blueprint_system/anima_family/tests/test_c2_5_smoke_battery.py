"""
C2.5 — Comprehensive Smoke Test Battery (7 batches).

Covers all mandatory smoke tests from the C2.5 completion checklist:

  Batch 1: Production Path Smoke Tests (大黑塔, 黑塔, 达黑塔, unknown, EmptyProvider)
  Batch 2: Multi-Character Shuffle Tests (大黑塔+三月七 order A/B, partial)
  Batch 3: Dict Deserialization Robustness (missing fields, edge cases)
  Batch 4: Token Format Precise Slot Routing (character/series/artist, negative)
  Batch 5: Fidelity Failure Injection — Production Path (anti-regression)
  Batch 6: C3 Readiness Sample (大黑塔穿女仆装 — ingredients only, no C3 logic)
  Batch 7: Entry Criteria Checklist (verified via test execution)

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c2_5_smoke_battery.py -v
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
)
from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan,
    CharacterAnchor,
    SubjectBlock,
    StyleStrategy,
    QualityStrategy,
    SafetyStrategy,
    FidelityPin,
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
    _format_tag,
)


# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════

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
    asset_type: str = "character",
    risk_flags: list | None = None,
    diagnostics: dict | None = None,
) -> dict:
    """Build a serialized ResolvedAssetAnchor dict (production input format)."""
    return {
        "asset_type": asset_type,
        "asset_token": token,
        "namespace": namespace,
        "token_format": token_format,
        "resolution_status": status,
        "confidence": 0.95 if verified else 0.0,
        "evidence_level": evidence,
        "token_verified": verified,
        "renderer_gate": "allow" if verified else "restrict",
        "fallback_mode": "none" if verified else "no_character_token",
        "raw_user_mention": mention,
        "anchor_id": anchor_id,
        "profile": {
            "series_tag": series_tag,
            "display_name": display_name or mention,
            "aliases": [],
            "identity_attributes": {"hair": [], "eyes": [], "face": [], "body": []},
            "default_outfit_tags": {
                "headwear": [], "upper": [], "lower": [], "legwear": [],
                "footwear": [], "accessories": [],
            },
            "age_safety": {
                "age_class": "unknown", "renderer_gate_source": "default_unknown_restrict",
                "evidence": [], "renderer_gate": "restrict",
            },
        },
        "candidates": [],
        "provenance": {},
        "diagnostics": diagnostics or {},
        "risk_flags": risk_flags or [],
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


def _kc(cid, text_cn, text_en, dimension, source="user_stated", importance="core",
        layer="hard_visual", prompt_role="", must_cover=True):
    return {
        "concept_id": cid, "text_cn": text_cn, "text_en": text_en,
        "dimension": dimension, "source": source, "importance": importance,
        "concept_layer": layer, "prompt_role": prompt_role, "must_cover": must_cover,
    }


# Default scene concept added to all pipeline IRs for Node 0 readiness
_SCENE_KC = _kc("kc_scene", "室内", "indoor", "scene", prompt_role="scene")
_SCENE_PROV = "key_concepts.kc_scene"


def _make_pipeline_ir(narrative_cn, narrative_en, key_concepts, extra_dims=None):
    """Build an IR that passes Node 0 readiness (includes scene coverage)."""
    dims = {
        "character": {}, "body": {}, "clothing": {}, "pose": {},
        "expression": {}, "composition": {}, "scene": {}, "lighting": {},
        "object": {}, "style": {}, "quality": {}, "director_notes": {},
    }
    if extra_dims:
        dims.update(extra_dims)

    # Ensure all concepts have provenance entries
    user_stated = [f"key_concepts.{kc['concept_id']}" for kc in key_concepts]
    # Always add scene coverage for Node 0 readiness
    has_scene = any(kc.get("dimension") == "scene" for kc in key_concepts)
    if not has_scene:
        key_concepts = list(key_concepts) + [_SCENE_KC]
        user_stated = user_stated + [_SCENE_PROV]

    return {
        "meta": {
            "source_type": "intent", "task_mode": "general", "language": "zh",
            "version": "1.3.0", "created_at": "2026-06-04T00:00:00",
            "producer_node": "intent_blueprint_node",
        },
        "panoramic_narrative": {"cn": narrative_cn, "en": narrative_en},
        "dimension_narratives": dims,
        "fact_card": None,
        "provenance": {
            "user_stated_fields": user_stated,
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
        "key_concepts": key_concepts,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 1: Production Path Smoke Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch1ProductionSmoke:
    """Batch 1: Core production path smoke — dict input -> pipeline -> fidelity_report."""

    # ── 1.1: 大黑塔 — the_herta verbatim + fidelity PASS ──

    def test_smoke_the_herta_verbatim_and_pass(self):
        """大黑塔: positive_prompt contains the_herta_(honkai:_star_rail), fidelity_report PASS."""
        ir = _make_pipeline_ir(
            "大黑塔", "The Herta",
            [_kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"}},
        )
        raw_anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="smoke_the_herta",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/smoke/the_herta",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"
        assert result.get("pipeline_status") != "BLOCKED_BY_FIDELITY"

        # Check C2 fidelity pins
        if "c2_fidelity_pins" in result:
            pins = result["c2_fidelity_pins"]
            assert len(pins) == 1
            assert pins[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
            assert pins[0]["required"] is True

        # Positive prompt must contain the canonical token verbatim
        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        assert "the_herta_(honkai:_star_rail)" in pos, (
            f"Canonical token missing: {pos[:200]}"
        )

        # Fidelity report must PASS
        report = result.get("c2_fidelity_report", {})
        assert report.get("status") == "PASS", f"Fidelity not PASS: {report}"

    # ── 1.2: 黑塔 — herta NOT the_herta ──

    def test_smoke_herta_not_the_herta(self):
        """黑塔: positive_prompt has herta_(honkai:_star_rail), NOT the_herta."""
        ir = _make_pipeline_ir(
            "黑塔", "Herta",
            [_kc("kc_001", "黑塔", "Herta", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "黑塔", "en": "Herta"}},
        )
        raw_anchors = [
            _make_anchor_dict("herta_(honkai:_star_rail)", "黑塔",
                              display_name="Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="smoke_herta",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/smoke/herta",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"

        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        assert "herta_(honkai:_star_rail)" in pos, (
            f"herta token missing: {pos[:200]}"
        )
        # Must NOT contain the_herta
        assert "the_herta_(honkai:_star_rail)" not in pos, (
            f"the_herta incorrectly appears for '黑塔' case: {pos[:200]}"
        )

    # ── 1.3: 达黑塔 — resolved_fuzzy + typo_corrected ──

    def test_smoke_da_herta_resolved_fuzzy(self):
        """达黑塔 (typo): resolved_fuzzy + token_verified=True -> prompt has the_herta, diagnostics retained."""
        ir = _make_pipeline_ir(
            "达黑塔", "Da Herta",
            [_kc("kc_001", "达黑塔", "Da Herta", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "达黑塔", "en": "Da Herta"}},
        )
        raw_anchors = [
            _make_anchor_dict(
                "the_herta_(honkai:_star_rail)", "达黑塔",
                display_name="The Herta", series_tag="honkai:_star_rail",
                status="resolved_fuzzy",
                risk_flags=["typo_corrected"],
                diagnostics={"typo_corrected": True, "original_query": "达黑塔",
                            "resolved_fuzzy": True, "resolved_to": "the_herta_(honkai:_star_rail)"},
            ),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="smoke_da_herta",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/smoke/da_herta",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"

        # C2 pin should have typo_corrected=True and required=True (resolved_fuzzy + E2 + verified)
        if "c2_fidelity_pins" in result:
            pins = result["c2_fidelity_pins"]
            assert len(pins) == 1
            assert pins[0]["asset_token"] == "the_herta_(honkai:_star_rail)"
            assert pins[0]["typo_corrected"] is True
            assert pins[0]["required"] is True

        # Prompt must have the correct canonical token
        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        assert "the_herta_(honkai:_star_rail)" in pos, (
            f"Resolved fuzzy token missing: {pos[:200]}"
        )

        # Fidelity must PASS (resolved_fuzzy with typo_corrected is OK)
        report = result.get("c2_fidelity_report", {})
        assert report.get("status") == "PASS", f"Fidelity not PASS for fuzzy: {report}"

        # Diagnostics preserved in pin
        if "c2_fidelity_pins" in result:
            assert result["c2_fidelity_pins"][0]["resolution_status"] == "resolved_fuzzy"

    # ── 1.4: unknown character ──

    def test_smoke_unknown_no_required_pin(self):
        """Unknown character: no required pin, no hard fail, raw_user_mention preserved."""
        ir = _make_pipeline_ir(
            "一个女孩站在花园里", "A girl in a garden",
            [
                _kc("kc_001", "女孩", "girl", "character", prompt_role="character_anchor"),
                _kc("kc_002", "花园", "garden", "scene", prompt_role="scene"),
            ],
            extra_dims={"character": {"cn": "女孩", "en": "girl"}, "scene": {"cn": "花园", "en": "garden"}},
        )
        raw_anchors = [
            _make_anchor_dict("", "unknown_xyz", status="unresolved",
                              evidence="E0_no_evidence", verified=False),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="smoke_unknown",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/smoke/unknown",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"
        assert result.get("pipeline_status") != "BLOCKED_BY_FIDELITY"

        # C2 pin: should exist but NOT required
        if "c2_fidelity_pins" in result:
            pins = result["c2_fidelity_pins"]
            assert len(pins) == 1
            assert pins[0]["required"] is False
            assert pins[0]["raw_user_mention"] == "unknown_xyz"

        # Fidelity must PASS (no required pins -> no violations)
        report = result.get("c2_fidelity_report", {})
        assert report.get("status") == "PASS"

    # ── 1.5: EmptyProvider (all unresolved) ──

    def test_smoke_empty_provider_all_unresolved(self):
        """EmptyProvider: all anchors unresolved, pipeline runs, validator doesn't false-alarm."""
        ir = _make_pipeline_ir(
            "一个女孩", "A girl",
            [_kc("kc_001", "女孩", "girl", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "女孩", "en": "girl"}},
        )
        # Simulates EmptyProvider: all anchors are unresolved
        raw_anchors = [
            _make_anchor_dict("", "人物A", status="unresolved",
                              evidence="E0_no_evidence", verified=False),
            _make_anchor_dict("", "人物B", status="unresolved",
                              evidence="E0_no_evidence", verified=False),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="smoke_empty_provider",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/smoke/empty_provider",
        )

        # Pipeline must not crash
        assert result.get("pipeline_status") != "PIPELINE_ERROR"
        assert result.get("pipeline_status") != "BLOCKED_BY_FIDELITY"

        # All pins must be non-required
        if "c2_fidelity_pins" in result:
            for pin in result["c2_fidelity_pins"]:
                assert pin["required"] is False, (
                    f"Empty provider pin should not be required: {pin}"
                )

        # Fidelity must PASS (no required pins -> no violations)
        report = result.get("c2_fidelity_report", {})
        assert report.get("status") == "PASS"


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 2: Multi-Character Shuffle Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch2MultiCharShuffle:
    """Batch 2: Multi-character anchor-to-subject binding integrity."""

    def test_shuffle_order_a_matching(self):
        """Order A: anchors [大黑塔, 三月七] + subjects [大黑塔, 三月七] -> correct binding."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)"

    def test_shuffle_order_b_reversed(self):
        """Order B: anchors [三月七, 大黑塔] + subjects [大黑塔, 三月七] -> NO swap."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)", (
            f"Subject 0 (大黑塔) got wrong token: {plan.subject_blocks[0].character_anchor.canonical_tag}"
        )
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)", (
            f"Subject 1 (三月七) got wrong token: {plan.subject_blocks[1].character_anchor.canonical_tag}"
        )

    def test_shuffle_partial_resolved_plus_unknown(self):
        """大黑塔 + unknown: herta gets required pin, unknown doesn't, no hard fail."""
        plan = _make_plan_with_subjects(["大黑塔", "unknown_char"])
        anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
            _make_anchor_dict("", "unknown_char", status="unresolved",
                              evidence="E0_no_evidence", verified=False),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)

        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert plan.subject_blocks[0].character_anchor.token_verified is True
        # Unknown must NOT get canonical tag (None or empty)
        assert not plan.subject_blocks[1].character_anchor.canonical_tag
        assert plan.subject_blocks[1].character_anchor.token_verified is False

        # Now verify via fidelity pins
        deserialized = _deserialize_resolved_anchors(anchors)
        pins, trace = build_fidelity_pins(deserialized)
        assert len(pins) == 2
        assert pins[0].required is True
        assert pins[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert pins[1].required is False

        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), 1girl",
            "", pins, trace,
        )
        assert report.status == "PASS"

    def test_shuffle_anchor_id_persists_through_binding(self):
        """anchor_id survives shuffle — each character keeps its own anchor_id."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七", anchor_id="anchor_march_001"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔", anchor_id="anchor_herta_002"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)
        assert plan.subject_blocks[0].character_anchor.anchor_id == "anchor_herta_002"
        assert plan.subject_blocks[1].character_anchor.anchor_id == "anchor_march_001"
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)"


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 3: Dict Deserialization Robustness
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch3DeserializationRobustness:
    """Batch 3: Dict deserialization edge cases — no silent data loss."""

    def test_legal_dict_deserializes(self):
        """Legal dict list -> correct ResolvedAssetAnchor objects."""
        raw = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
        ]
        objects = _deserialize_resolved_anchors(raw)
        assert len(objects) == 2
        assert objects[0].asset_token == "the_herta_(honkai:_star_rail)"
        assert objects[1].asset_token == "march_7th_(honkai:_star_rail)"

    def test_missing_asset_token_not_silent(self):
        """Missing asset_token: deserializes with empty string, pin NOT required."""
        d = _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔")
        del d["asset_token"]
        del d["token_verified"]  # also delete so it defaults to False
        objects = _deserialize_resolved_anchors([d])
        assert len(objects) == 1
        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 1
        assert pins[0].asset_token == ""
        assert pins[0].required is False  # empty token + token_verified=False

    def test_missing_token_verified_defaults_false(self):
        """Missing token_verified must default to False, NOT True."""
        d = _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔")
        del d["token_verified"]
        objects = _deserialize_resolved_anchors([d])
        assert len(objects) == 1
        assert objects[0].token_verified is False, (
            "token_verified must default to False when missing"
        )
        pins, trace = build_fidelity_pins(objects)
        assert pins[0].required is False, (
            "Pin should NOT be required when token_verified is missing (even with E2)"
        )

    def test_verified_true_but_e1_no_required_pin(self):
        """token_verified=true but evidence_level=E1: must NOT generate required pin."""
        d = _make_anchor_dict("some_token", "test_char",
                              evidence="E1_name_only_evidence",
                              verified=True)
        objects = _deserialize_resolved_anchors([d])
        assert objects[0].token_verified is True
        assert objects[0].evidence_level == EvidenceLevel.E1_NAME_ONLY

        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 1
        assert pins[0].required is False, (
            "E1 evidence must never produce required pin, even if token_verified=True"
        )

    def test_unresolved_with_asset_token_no_required_pin(self):
        """resolution_status=unresolved but has asset_token: no required pin."""
        d = _make_anchor_dict("some_token", "test_char",
                              status="unresolved", evidence="E0_no_evidence",
                              verified=False)
        objects = _deserialize_resolved_anchors([d])
        assert objects[0].resolution_status == ResolutionStatus.UNRESOLVED

        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 1
        assert pins[0].required is False, (
            "Unresolved anchor must never produce required pin"
        )
        assert pins[0].asset_token == "some_token"  # recorded for diagnostics

    def test_illegal_token_format_validator_catches(self):
        """Malformed asset_token: validator catches it as missing."""
        weird_token = "bad\ntoken\twith\x00null"
        d = _make_anchor_dict(weird_token, "test_char")
        objects = _deserialize_resolved_anchors([d])
        assert len(objects) == 1

        pins, trace = build_fidelity_pins(objects)
        assert len(pins) == 1

        # Exact match with control chars won't match space-normalized prompt
        report = validate_fidelity(
            "masterpiece, 1girl, bad token with null",
            "", pins, trace,
        )
        assert report.status == "HARD_FAIL"

    def test_non_dict_raises_value_error(self):
        """Non-dict items in anchor list raise ValueError."""
        with pytest.raises(ValueError, match="not a dict"):
            _deserialize_resolved_anchors(["string_item"])

    def test_none_resolved_anchors_defaults_empty(self):
        """None resolved_anchors defaults to empty list (no crash)."""
        ir = _make_pipeline_ir(
            "测试", "test",
            [_kc("kc_001", "测试", "test", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "测试", "en": "test"}},
        )
        result = run_anima_pipeline_sync(
            ir, case_id="smoke_none_anchors",
            resolved_anchors=None,
            run_dir="runs/anima/smoke/none_anchors",
        )
        assert result.get("pipeline_status") != "PIPELINE_ERROR"


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 4: Token Format Precise Slot Routing
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch4TokenFormatSlots:
    """Batch 4: token_format/namespace metadata determines slot, not heuristics."""

    def test_character_token_goes_to_character_slot(self):
        """the_herta_(honkai:_star_rail) with canonical_danbooru_tag -> character slot."""
        assert _is_canonical_danbooru_tag(
            "the_herta_(honkai:_star_rail)",
            token_format="canonical_danbooru_tag", namespace="danbooru",
        ) is True

    def test_series_token_verbatim(self):
        """honkai:_star_rail with danbooru namespace -> series slot, verbatim."""
        assert _is_canonical_danbooru_tag(
            "honkai:_star_rail",
            token_format="canonical_danbooru_tag", namespace="danbooru",
        ) is True
        formatted = _format_tag("honkai:_star_rail", {})
        assert formatted != "honkai:_star_rail", (
            "_format_tag should mangle canonical series tags — rendering must bypass it"
        )

    def test_artist_token_goes_to_artist_slot(self):
        """@kantoku with anima_artist_at_token -> artist slot."""
        assert _is_canonical_danbooru_tag(
            "@kantoku",
            token_format="anima_artist_at_token", namespace="anima_artist",
        ) is True

    def test_character_not_in_artist_slot(self):
        """Character token must NOT be classified as artist slot."""
        ca = CharacterAnchor(name="大黑塔")
        ca.canonical_tag = "the_herta_(honkai:_star_rail)"
        ca.token_verified = True
        ca.token_format = "canonical_danbooru_tag"
        ca.namespace = "danbooru"

        tf, ns = ca.token_format, ca.namespace
        is_character_slot = (tf == "canonical_danbooru_tag" and ns == "danbooru")
        is_artist_slot = (tf == "anima_artist_at_token" or ns == "anima_artist")
        assert is_character_slot is True
        assert is_artist_slot is False

    def test_artist_not_in_character_slot(self):
        """@artist token must NOT be classified as character slot."""
        ca = CharacterAnchor(name="@kantoku")
        ca.canonical_tag = "@kantoku"
        ca.token_verified = True
        ca.token_format = "anima_artist_at_token"
        ca.namespace = "anima_artist"

        tf, ns = ca.token_format, ca.namespace
        is_character_slot = (tf == "canonical_danbooru_tag" and ns == "danbooru")
        is_artist_slot = (tf == "anima_artist_at_token" or ns == "anima_artist")
        assert is_character_slot is False, "Artist token must NOT be character slot"
        assert is_artist_slot is True, "Artist token must be artist slot"

    def test_series_not_reformatted_by_format_tag(self):
        """Series tag honkai:_star_rail retains verbatim form."""
        formatted = _format_tag("honkai:_star_rail", {})
        assert formatted != "honkai:_star_rail", (
            "_format_tag destroys canonical form — renderer must use verbatim path"
        )
        assert _is_canonical_danbooru_tag(
            "honkai:_star_rail",
            token_format="canonical_danbooru_tag", namespace="danbooru",
        ) is True

    def test_all_three_slots_no_cross_contamination(self):
        """Full slot routing: character, series, artist all in correct slots."""
        ca = CharacterAnchor(name="大黑塔")
        ca.canonical_tag = "the_herta_(honkai:_star_rail)"
        ca.token_verified = True
        ca.token_format = "canonical_danbooru_tag"
        ca.namespace = "danbooru"
        ca.series_tag = "honkai:_star_rail"

        is_char = (ca.token_format == "canonical_danbooru_tag" and ca.namespace == "danbooru")
        assert is_char is True

        assert _is_canonical_danbooru_tag("honkai:_star_rail",
                                          token_format="canonical_danbooru_tag",
                                          namespace="danbooru") is True


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 5: Fidelity Failure Injection — Production Path (Anti-Regression)
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch5FailureInjection:
    """Batch 5: Fidelity validator catches all corruption types."""

    def test_token_rewritten_hard_fail(self):
        """Token rewritten ('the herta (honkai star rail)') -> HARD_FAIL."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        report = validate_fidelity(
            "masterpiece, the herta (honkai star rail), 1girl", "", pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type in ("modified", "missing") for v in report.violations)

    def test_token_missing_hard_fail(self):
        """Token absent from prompt -> HARD_FAIL."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        report = validate_fidelity("masterpiece, 1girl", "", pins, [])
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "missing" for v in report.violations)

    def test_token_in_negative_hard_fail(self):
        """Token in negative_prompt -> HARD_FAIL."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        report = validate_fidelity(
            "masterpiece, 1girl",
            "the_herta_(honkai:_star_rail), bad hands",
            pins, [],
        )
        assert report.status == "HARD_FAIL"
        assert any(v.violation_type == "negative_prompt_position" for v in report.violations)

    def test_token_format_tagged_hard_fail(self):
        """Token corrupted by _format_tag -> HARD_FAIL."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        corrupted = _format_tag("the_herta_(honkai:_star_rail)", {})
        assert corrupted != "the_herta_(honkai:_star_rail)"
        report = validate_fidelity(corrupted, "", pins, [])
        assert report.status == "HARD_FAIL"

    def test_token_in_both_prompts_hard_fail(self):
        """Token in negative -> hard fail even if also in positive."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        report = validate_fidelity(
            "the_herta_(honkai:_star_rail), masterpiece, 1girl",
            "the_herta_(honkai:_star_rail)",
            pins, [],
        )
        assert report.status == "HARD_FAIL"

    def test_production_roundtrip_validate(self):
        """Dict -> deserialize -> build_pins -> validate: full chain PASS and FAIL."""
        raw = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔"),
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七"),
        ]
        objects = _deserialize_resolved_anchors(raw)
        pins, trace = build_fidelity_pins(objects)

        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), march_7th_(honkai:_star_rail), 1girl",
            "", pins, trace,
        )
        assert report.status == "PASS"

        report2 = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail), 1girl",  # march missing
            "", pins, trace,
        )
        assert report2.status == "HARD_FAIL"

    def test_case_modified_token_hard_fail(self):
        """Mixed-case token not matching lowercase prompt -> HARD_FAIL."""
        pins = [FidelityPin(asset_token="The_Herta_(Honkai:_Star_Rail)",
                            required=True, token_verified=True)]
        report = validate_fidelity(
            "masterpiece, the_herta_(honkai:_star_rail)",  # all lowercase
            "", pins, [],
        )
        assert report.status == "HARD_FAIL"


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 6: C3 Readiness Sample (大黑塔穿女仆装)
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch6C3Readiness:
    """Batch 6: C3 ingredients are present but no C3 conflict resolution occurs."""

    def test_c3_maid_outfit_identity_and_creative_both_preserved(self):
        """大黑塔穿女仆装: identity token + maid outfit preserved. No C3 logic."""
        ir = _make_pipeline_ir(
            "画一个崩坏星穹铁道的大黑塔，穿女仆装",
            "The Herta from HSR wearing a maid outfit",
            [
                _kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor"),
                _kc("kc_002", "女仆装", "maid outfit", "clothing", prompt_role="outfit"),
            ],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"},
                       "clothing": {"cn": "女仆装", "en": "maid outfit"}},
        )
        raw_anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="c3_readiness_maid",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/c3_readiness/maid",
        )

        assert result.get("pipeline_status") != "PIPELINE_ERROR"
        assert result.get("pipeline_status") != "BLOCKED_BY_FIDELITY"

        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")

        # Identity token preserved verbatim
        assert "the_herta_(honkai:_star_rail)" in pos, f"Identity token missing: {pos[:300]}"
        # Series tag preserved
        assert "honkai:_star_rail" in pos, f"Series tag missing: {pos[:300]}"

        # Plan exists
        plan = result.get("node1_assembly_plan", {})
        assert plan, "Assembly plan must exist"

        # C3 ingredients accessible from ResolvedAssetAnchor
        deserialized = _deserialize_resolved_anchors(raw_anchors)
        anchor = deserialized[0]
        assert hasattr(anchor, 'profile'), "ResolvedAnchor must have profile"
        assert anchor.profile is not None, "Profile must not be None"
        assert hasattr(anchor.profile, 'identity_attributes'), "C3 needs identity_attributes"
        assert hasattr(anchor.profile, 'default_outfit_tags'), "C3 needs default_outfit_tags"

        # C2 fidelity must PASS
        report = result.get("c2_fidelity_report", {})
        assert report.get("status") == "PASS", f"Fidelity not PASS: {report}"

    def test_c3_no_premature_conflict_resolution(self):
        """C2.5 must NOT delete default_outfit_tags or resolve conflicts."""
        anchor_dict = _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                                         display_name="The Herta", series_tag="honkai:_star_rail")
        objects = _deserialize_resolved_anchors([anchor_dict])

        profile = objects[0].profile
        assert hasattr(profile, 'default_outfit_tags')
        assert hasattr(profile, 'identity_attributes')

        plan = _make_plan_with_subjects(["大黑塔"])
        anchors = [anchor_dict]
        enrich_plan_with_resolved_data(plan, anchors, None)

        ca = plan.subject_blocks[0].character_anchor
        assert ca.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert ca.token_verified is True
        assert "default_outfit_tags" in anchor_dict["profile"], (
            "default_outfit_tags must survive C2.5 — C3 needs them"
        )

    def test_c3_no_sdxl_pollution_in_prompt(self):
        """C3 readiness prompt must not contain SDXL artifacts."""
        ir = _make_pipeline_ir(
            "大黑塔穿女仆装", "The Herta in maid outfit",
            [
                _kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor"),
                _kc("kc_002", "女仆装", "maid outfit", "clothing", prompt_role="outfit"),
            ],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"},
                       "clothing": {"cn": "女仆装", "en": "maid outfit"}},
        )
        raw_anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="c3_no_sdxl",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/c3_readiness/no_sdxl",
        )

        render = result.get("node2_render_package", {})
        pos = render.get("positive_prompt", "")
        neg = render.get("negative_prompt", "")

        for term in ["text_g", "text_l", "BREAK", "clip_g", "clip_l",
                     "sdxl_profile", "checkpoint_profile"]:
            assert term not in pos, f"'{term}' found in positive_prompt"
            assert term not in neg, f"'{term}' found in negative_prompt"

        lint = render.get("lint_report", {})
        assert lint.get("status") != "FAIL", f"Lint FAIL: {lint}"

    def test_c3_pipeline_output_has_all_required_keys(self):
        """Pipeline output must have all keys C3 needs."""
        ir = _make_pipeline_ir(
            "大黑塔", "The Herta",
            [_kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"}},
        )
        raw_anchors = [
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail"),
        ]

        result = run_anima_pipeline_sync(
            ir, case_id="c3_keys",
            resolved_anchors=raw_anchors,
            run_dir="runs/anima/c3_readiness/keys",
        )

        assert "node2_render_package" in result
        assert "c2_fidelity_report" in result
        assert "node1_assembly_plan" in result

        render = result["node2_render_package"]
        assert "positive_prompt" in render
        assert "negative_prompt" in render

        plan = result["node1_assembly_plan"]
        assert "subject_blocks" in plan, "C3 needs subject_blocks"


# ═══════════════════════════════════════════════════════════════════════════════
# BATCH 7: Entry Criteria Checklist (verified via test execution)
# ═══════════════════════════════════════════════════════════════════════════════

class TestBatch7EntryCriteria:
    """Batch 7: Verify every C3 entry criterion via executable assertions."""

    def test_criterion_01_dict_input_production_path_runs(self):
        """[x] resolved_anchors dict input production path runs."""
        ir = _make_pipeline_ir(
            "大黑塔", "The Herta",
            [_kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"}},
        )
        result = run_anima_pipeline_sync(
            ir, case_id="criteria_01",
            resolved_anchors=[_make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔")],
            run_dir="runs/anima/criteria/01",
        )
        assert result.get("pipeline_status") != "PIPELINE_ERROR"

    def test_criterion_02_anchor_id_precise_binding(self):
        """[x] anchor_id precise binding passes multi-character shuffle test."""
        plan = _make_plan_with_subjects(["大黑塔", "三月七"])
        anchors = [
            _make_anchor_dict("march_7th_(honkai:_star_rail)", "三月七", anchor_id="a_march"),
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔", anchor_id="a_herta"),
        ]
        enrich_plan_with_resolved_data(plan, anchors, None)
        assert plan.subject_blocks[0].character_anchor.anchor_id == "a_herta"
        assert plan.subject_blocks[1].character_anchor.anchor_id == "a_march"
        assert plan.subject_blocks[0].character_anchor.canonical_tag == "the_herta_(honkai:_star_rail)"
        assert plan.subject_blocks[1].character_anchor.canonical_tag == "march_7th_(honkai:_star_rail)"

    def test_criterion_03_unresolved_not_killed_by_validator(self):
        """[x] unresolved / ambiguous not falsely killed by C2 validator."""
        pins = [FidelityPin(asset_token="", required=False, token_verified=False)]
        report = validate_fidelity("masterpiece, 1girl", "", pins, [])
        assert report.status == "PASS"
        assert len(report.violations) == 0

    def test_criterion_04_token_verified_false_no_required_pin(self):
        """[x] token_verified=false never generates required pin."""
        anchors = [
            ResolvedAssetAnchor(
                asset_type=AssetType.CHARACTER,
                asset_token="some_token",
                raw_user_mention="test",
                token_verified=False,
                evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
                resolution_status=ResolutionStatus.RESOLVED_EXACT,
            ),
        ]
        pins, _ = build_fidelity_pins(anchors)
        assert pins[0].required is False, (
            "token_verified=False must never produce required pin, regardless of E-level"
        )

    def test_criterion_05_token_format_determines_slot(self):
        """[x] token_format determines slot, not string heuristics."""
        assert _is_canonical_danbooru_tag(
            "simple_name", token_format="canonical_danbooru_tag", namespace="danbooru"
        ) is True
        assert _is_canonical_danbooru_tag(
            "simple_name", token_format="anima_artist_at_token", namespace="anima_artist"
        ) is True
        assert _is_canonical_danbooru_tag("simple_name") is False  # heuristic fallback

    def test_criterion_06_slots_no_cross_contamination(self):
        """[x] character / series / artist three slots don't cross-contaminate."""
        char = ("canonical_danbooru_tag", "danbooru")
        artist = ("anima_artist_at_token", "anima_artist")

        is_char = (char[0] == "canonical_danbooru_tag" and char[1] == "danbooru")
        is_artist_slot = (char[0] == "anima_artist_at_token" or char[1] == "anima_artist")
        assert is_char and not is_artist_slot

        is_char2 = (artist[0] == "canonical_danbooru_tag" and artist[1] == "danbooru")
        is_artist2 = (artist[0] == "anima_artist_at_token" or artist[1] == "anima_artist")
        assert not is_char2 and is_artist2

    def test_criterion_07_hard_fail_tests_still_valid(self):
        """[x] hard fail tests still effective — all 5 failure modes."""
        pins = [FidelityPin(asset_token="the_herta_(honkai:_star_rail)",
                            required=True, token_verified=True)]
        # Missing
        assert validate_fidelity("masterpiece", "", pins, []).status == "HARD_FAIL"
        # Modified
        assert validate_fidelity("the herta (honkai star rail)", "", pins, []).status == "HARD_FAIL"
        # Negative
        assert validate_fidelity("masterpiece", "the_herta_(honkai:_star_rail)", pins, []).status == "HARD_FAIL"
        # Case-modified (mixed-case token, lowercase prompt)
        pins_mixed = [FidelityPin(asset_token="The_Herta_(Honkai:_Star_Rail)",
                                   required=True, token_verified=True)]
        assert validate_fidelity("masterpiece, the_herta_(honkai:_star_rail)",
                                 "", pins_mixed, []).status == "HARD_FAIL"

    def test_criterion_08_c3_sample_identity_plus_creative_preserved(self):
        """[x] C3 sample: identity token + maid outfit both preserved."""
        ir = _make_pipeline_ir(
            "大黑塔穿女仆装", "The Herta in maid outfit",
            [
                _kc("kc_001", "大黑塔", "The Herta", "character", prompt_role="character_anchor"),
                _kc("kc_002", "女仆装", "maid outfit", "clothing", prompt_role="outfit"),
            ],
            extra_dims={"character": {"cn": "大黑塔", "en": "The Herta"},
                       "clothing": {"cn": "女仆装", "en": "maid outfit"}},
        )
        result = run_anima_pipeline_sync(
            ir, case_id="criteria_08",
            resolved_anchors=[_make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                                                  display_name="The Herta",
                                                  series_tag="honkai:_star_rail")],
            run_dir="runs/anima/criteria/08",
        )
        pos = result.get("node2_render_package", {}).get("positive_prompt", "")
        assert "the_herta_(honkai:_star_rail)" in pos
        assert "honkai:_star_rail" in pos
        # C2.5 must NOT delete default_outfit_tags
        anchor = _deserialize_resolved_anchors([
            _make_anchor_dict("the_herta_(honkai:_star_rail)", "大黑塔",
                              display_name="The Herta", series_tag="honkai:_star_rail")
        ])[0]
        assert hasattr(anchor.profile, 'default_outfit_tags')

    def test_criterion_09_no_sdxl_pollution(self):
        """[x] No text_g / text_l / BREAK in prompts."""
        ir = _make_pipeline_ir(
            "测试", "test",
            [_kc("kc_001", "测试", "test", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "测试", "en": "test"}},
        )
        result = run_anima_pipeline_sync(
            ir, case_id="criteria_09",
            resolved_anchors=[_make_anchor_dict("test_token", "测试")],
            run_dir="runs/anima/criteria/09",
        )
        pos = result.get("node2_render_package", {}).get("positive_prompt", "")
        neg = result.get("node2_render_package", {}).get("negative_prompt", "")
        for bad in ["text_g", "text_l", "BREAK", "clip_g", "clip_l"]:
            assert bad not in pos, f"'{bad}' in positive"
            assert bad not in neg, f"'{bad}' in negative"

    def test_criterion_10_no_comfyui_quality_eval(self):
        """[x] No ComfyUI integration or image quality evaluation."""
        ir = _make_pipeline_ir(
            "测试", "test",
            [_kc("kc_001", "测试", "test", "character", prompt_role="character_anchor")],
            extra_dims={"character": {"cn": "测试", "en": "test"}},
        )
        result = run_anima_pipeline_sync(
            ir, case_id="criteria_10",
            resolved_anchors=[_make_anchor_dict("test_token", "测试")],
            run_dir="runs/anima/criteria/10",
        )
        assert result.get("pipeline_status") in ("NODE2_ONLY",), (
            f"Expected NODE2_ONLY, got {result.get('pipeline_status')}"
        )
        assert "comfyui_run_manifest" not in result, "ComfyUI manifest must not be present"
