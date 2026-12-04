"""
C4.0 — UI state builder tests.

Covers:
  - CharacterResolutionUIState serialization
  - UserResolutionDecision validation
  - BatchResolutionDiagnostics serialization
  - build_resolution_ui_state() for all 5 display statuses
  - build_all_ui_states() multi-anchor
  - validate_user_decision() all decision types
  - generate_batch_diagnostics() batch mode
  - write_unknown_character_query_log() write-only
  - Display status derivation edge cases

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c4_0_ui_state_builder.py -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.resolution_interaction.schemas import (
    CharacterResolutionUIState,
    UserResolutionDecision,
    BatchResolutionDiagnostics,
)
from anima_family.resolution_interaction.ui_state_builder import (
    build_resolution_ui_state,
    build_all_ui_states,
    _derive_display_status,
    _derive_warnings,
    _build_provenance_summary,
    _extract_candidates,
)
from anima_family.resolution_interaction.decision_handler import (
    validate_user_decision,
    apply_user_decision,
    _validate_decision_schema,
)
from anima_family.resolution_interaction.batch_diagnostics import (
    generate_batch_diagnostics,
    write_unknown_character_query_log,
    read_unknown_character_query_log,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    ResolverOutput,
    CharacterProfile,
)
from anima_family.external_asset_resolver.enums import (
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
    FallbackMode,
    AssetType,
    Namespace,
    TokenFormat,
)
from anima_family.identity_creative_conflict import (
    IdentityCreativeConflictReport,
    TagRole,
)
from anima_family.schemas.anima_schemas import FidelityPin


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _make_herta_anchor_dict(resolution_status="resolved_exact", token_verified=True):
    """Create a resolved anchor dict for 大黑塔 / The Herta."""
    return {
        "anchor_id": "anchor_herta_001",
        "asset_token": "the_herta_(honkai:_star_rail)",
        "asset_type": "character",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": resolution_status,
        "confidence": 0.97,
        "evidence_level": "E4_multi_source_verified",
        "token_verified": token_verified,
        "renderer_gate": "restrict",
        "fallback_mode": "none",
        "raw_user_mention": "大黑塔",
        "profile": {
            "display_name": "The Herta",
            "series_tag": "honkai:_star_rail",
        },
        "candidates": [
            {
                "asset_token": "the_herta_(honkai:_star_rail)",
                "canonical_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": True,
                "confidence": 0.97,
                "evidence_level": "E4_multi_source_verified",
                "match_type": "exact",
                "provider_id": "site_tags_snapshot",
                "name_score": 1.0,
            }
        ],
        "provenance": {
            "token_resolved_by": "site_tags_snapshot",
            "name_resolved_by": "gchar_or_fuzzy",
            "appearance_from": "character_index",
            "not_lport_owned_data": True,
        },
        "diagnostics": {},
        "risk_flags": [],
    }


def _make_herta_anchor_obj(resolution_status=ResolutionStatus.RESOLVED_EXACT, token_verified=True):
    """Create a ResolvedAssetAnchor object for 大黑塔."""
    return ResolvedAssetAnchor(
        anchor_id="anchor_herta_001",
        asset_token="the_herta_(honkai:_star_rail)",
        asset_type=AssetType.CHARACTER,
        namespace=Namespace.DANBOORU,
        token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
        resolution_status=resolution_status,
        confidence=0.97,
        evidence_level=EvidenceLevel.E4_MULTI_SOURCE_VERIFIED if token_verified else EvidenceLevel.E1_NAME_ONLY,
        token_verified=token_verified,
        renderer_gate=RendererGate.RESTRICT,
        fallback_mode=FallbackMode.NONE,
        raw_user_mention="大黑塔",
        profile=CharacterProfile(
            display_name="The Herta",
            series_tag="honkai:_star_rail",
        ),
        candidates=[
            {
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": True,
                "confidence": 0.97,
                "evidence_level": "E4_multi_source_verified",
                "match_type": "exact",
                "provider_id": "site_tags_snapshot",
            }
        ],
        provenance={
            "token_resolved_by": "site_tags_snapshot",
            "name_resolved_by": "gchar_or_fuzzy",
            "appearance_from": "character_index",
        },
    )


def _make_unresolved_anchor_dict():
    """Create an unresolved anchor dict."""
    return {
        "anchor_id": "anchor_unknown_002",
        "asset_token": None,
        "asset_type": "character",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "unresolved",
        "confidence": 0.0,
        "evidence_level": "E0_no_evidence",
        "token_verified": False,
        "renderer_gate": "restrict",
        "fallback_mode": "no_character_token",
        "raw_user_mention": "未知角色",
        "profile": {},
        "candidates": [],
        "provenance": {},
        "diagnostics": {},
        "risk_flags": [],
    }


def _make_ambiguous_anchor_dict():
    """Create an ambiguous anchor dict for 'herta' (could be Herta or The Herta)."""
    return {
        "anchor_id": "anchor_herta_amb_003",
        "asset_token": None,
        "asset_type": "character",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "ambiguous",
        "confidence": 0.50,
        "evidence_level": "E1_name_only",
        "token_verified": False,
        "renderer_gate": "restrict",
        "fallback_mode": "none",
        "raw_user_mention": "herta",
        "profile": {},
        "candidates": [
            {
                "asset_token": "herta_(honkai:_star_rail)",
                "display_name": "Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": False,
                "confidence": 0.85,
                "evidence_level": "E1_name_only",
                "match_type": "exact",
                "provider_id": "gchar",
            },
            {
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": False,
                "confidence": 0.80,
                "evidence_level": "E1_name_only",
                "match_type": "fuzzy",
                "provider_id": "gchar",
            },
        ],
        "provenance": {"name_resolved_by": "gchar"},
        "diagnostics": {},
        "risk_flags": ["ambiguous_mention"],
    }


def _make_fuzzy_anchor_dict():
    """Create a resolved_fuzzy anchor dict for '达黑塔' (typo → 大黑塔)."""
    return {
        "anchor_id": "anchor_daheta_004",
        "asset_token": "the_herta_(honkai:_star_rail)",
        "asset_type": "character",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "resolved_fuzzy",
        "confidence": 0.91,
        "evidence_level": "E2_snapshot_token_verified",
        "token_verified": True,
        "renderer_gate": "restrict",
        "fallback_mode": "none",
        "raw_user_mention": "达黑塔",
        "profile": {
            "display_name": "The Herta",
            "series_tag": "honkai:_star_rail",
        },
        "candidates": [
            {
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": True,
                "confidence": 0.91,
                "evidence_level": "E2_snapshot_token_verified",
                "match_type": "fuzzy_typo_correction",
                "provider_id": "site_tags_snapshot",
            }
        ],
        "provenance": {
            "token_resolved_by": "site_tags_snapshot",
            "name_resolved_by": "gchar_or_fuzzy",
        },
        "diagnostics": {},
        "risk_flags": ["typo_corrected"],
    }


def _make_blocked_anchor_dict():
    """Create a blocked anchor dict."""
    return {
        "anchor_id": "anchor_blocked_005",
        "asset_token": "some_character",
        "asset_type": "character",
        "namespace": "danbooru",
        "token_format": "canonical_danbooru_tag",
        "resolution_status": "unresolved",
        "confidence": 0.0,
        "evidence_level": "E0_no_evidence",
        "token_verified": False,
        "renderer_gate": "block",
        "fallback_mode": "no_character_token",
        "raw_user_mention": "blocked_char",
        "profile": {},
        "candidates": [],
        "provenance": {},
        "diagnostics": {},
        "risk_flags": ["safety_block"],
    }


def _make_c3_conflict_report():
    """Create a C3 IdentityCreativeConflictReport for 大黑塔穿女仆装."""
    return IdentityCreativeConflictReport(
        anchor_id="anchor_herta_001",
        character_token="the_herta_(honkai:_star_rail)",
        conflict_status="conflict_detected",
        conflict_regions=["headwear", "upper", "lower"],
        kept_identity_tags=["the_herta_(honkai:_star_rail)"],
        suppressed_default_outfit_tags={
            "headwear": ["witch_hat"],
            "upper": ["coat"],
            "lower": ["skirt"],
        },
        applied_creative_tags=["maid outfit"],
        support_tags=["alternate costume"],
        safety_gate="restrict",
        safety_flags=["unknown_age_safe_costume"],
        diagnostics={"regions_conflicted": 3},
        provenance={"resolved_by": "c3_conflict_resolver"},
    )


def _make_fidelity_pin():
    """Create a FidelityPin."""
    return FidelityPin(
        asset_token="the_herta_(honkai:_star_rail)",
        raw_user_mention="大黑塔",
        display_name="The Herta",
        series_tag="honkai:_star_rail",
        resolution_status="resolved_exact",
        evidence_level="E4_multi_source_verified",
        token_verified=True,
        required=True,
        typo_corrected=False,
        anchor_id="anchor_herta_001",
        namespace="danbooru",
        token_format="canonical_danbooru_tag",
    )


# ══════════════════════════════════════════════════════════════════════════════
# Test: CharacterResolutionUIState
# ══════════════════════════════════════════════════════════════════════════════

class TestCharacterResolutionUIState:
    def test_default_values(self):
        state = CharacterResolutionUIState()
        assert state.anchor_id == ""
        assert state.display_status == "unresolved"
        assert state.resolution_status == "unresolved"
        assert state.selected_candidate is None
        assert state.candidates == []
        assert state.warnings == []
        assert state.safety == {}
        assert state.fidelity is None
        assert state.conflict is None

    def test_verified_state_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_001",
            raw_user_mention="大黑塔",
            display_status="verified",
            resolution_status="resolved_exact",
            selected_candidate={
                "candidate_id": "candidate_0",
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": True,
                "confidence": 0.97,
                "evidence_level": "E4_multi_source_verified",
                "match_type": "exact",
                "provider_id": "site_tags_snapshot",
            },
            candidates=[],
            warnings=[],
            provenance_summary={
                "evidence": "multi_source_verified",
                "token_resolved_by": "site_tags_snapshot",
            },
            safety={"renderer_gate": "restrict", "safety_flags": []},
        )
        d = state.to_dict()
        assert d["anchor_id"] == "anchor_001"
        assert d["display_status"] == "verified"
        assert d["resolution_status"] == "resolved_exact"
        assert d["selected_candidate"]["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert d["provenance_summary"]["evidence"] == "multi_source_verified"
        assert d["safety"]["renderer_gate"] == "restrict"
        assert d["fidelity"] is None
        assert d["conflict"] is None

    def test_needs_confirmation_state_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_004",
            raw_user_mention="达黑塔",
            display_status="needs_confirmation",
            resolution_status="resolved_fuzzy",
            selected_candidate={
                "candidate_id": "candidate_0",
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "token_verified": True,
                "confidence": 0.91,
                "evidence_level": "E2_snapshot_token_verified",
                "match_type": "fuzzy_typo_correction",
                "provider_id": "site_tags_snapshot",
            },
            warnings=["typo_corrected"],
            provenance_summary={"evidence": "snapshot_token_verified"},
            safety={"renderer_gate": "restrict", "safety_flags": []},
        )
        d = state.to_dict()
        assert d["display_status"] == "needs_confirmation"
        assert "typo_corrected" in d["warnings"]
        assert d["selected_candidate"]["match_type"] == "fuzzy_typo_correction"

    def test_ambiguous_state_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_003",
            raw_user_mention="herta",
            display_status="ambiguous",
            resolution_status="ambiguous",
            candidates=[
                {"candidate_id": "candidate_0", "asset_token": "herta_(honkai:_star_rail)", "token_verified": False},
                {"candidate_id": "candidate_1", "asset_token": "the_herta_(honkai:_star_rail)", "token_verified": False},
            ],
            warnings=["multiple_candidates_require_selection"],
        )
        d = state.to_dict()
        assert d["display_status"] == "ambiguous"
        assert len(d["candidates"]) == 2
        assert d["selected_candidate"] is None  # ambiguous: no auto-selection

    def test_unresolved_state_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_002",
            raw_user_mention="未知角色",
            display_status="unresolved",
            resolution_status="unresolved",
            warnings=["character_not_found", "descriptive_fallback_active"],
        )
        d = state.to_dict()
        assert d["display_status"] == "unresolved"
        assert "character_not_found" in d["warnings"]

    def test_blocked_state_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_005",
            raw_user_mention="blocked_char",
            display_status="blocked",
            resolution_status="unresolved",
            warnings=["character_not_found"],
            safety={"renderer_gate": "block", "safety_flags": ["minor_sexualized_block"]},
        )
        d = state.to_dict()
        assert d["display_status"] == "blocked"
        assert d["safety"]["renderer_gate"] == "block"

    def test_with_conflict_and_fidelity(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_001",
            raw_user_mention="大黑塔",
            display_status="verified",
            resolution_status="resolved_exact",
            fidelity={
                "asset_token": "the_herta_(honkai:_star_rail)",
                "token_verified": True,
                "required": True,
                "evidence_level": "E4_multi_source_verified",
            },
            conflict={
                "conflict_status": "conflict_detected",
                "conflict_regions": ["headwear", "upper"],
                "suppressed_default_outfit_tags": {"headwear": ["witch_hat"]},
                "applied_creative_tags": ["maid outfit"],
                "support_tags": ["alternate costume"],
                "character_token": "the_herta_(honkai:_star_rail)",
            },
        )
        d = state.to_dict()
        assert d["fidelity"]["required"] is True
        assert d["conflict"]["conflict_status"] == "conflict_detected"
        assert "maid outfit" in d["conflict"]["applied_creative_tags"]


# ══════════════════════════════════════════════════════════════════════════════
# Test: UserResolutionDecision
# ══════════════════════════════════════════════════════════════════════════════

class TestUserResolutionDecision:
    def test_confirm_candidate(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="confirm_candidate",
            chosen_asset_token="the_herta_(honkai:_star_rail)",
            chosen_candidate_id="candidate_0",
            user_visible_label="大黑塔 / The Herta",
            requires_reverify=False,
            created_at="2026-06-04T12:00:00Z",
            source="frontend_character_selector",
        )
        d = decision.to_dict()
        assert d["decision_type"] == "confirm_candidate"
        assert d["chosen_asset_token"] == "the_herta_(honkai:_star_rail)"
        assert d["chosen_candidate_id"] == "candidate_0"
        assert d["requires_reverify"] is False

    def test_choose_candidate(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_003",
            decision_type="choose_candidate",
            chosen_asset_token="the_herta_(honkai:_star_rail)",
            chosen_candidate_id="candidate_1",
            user_visible_label="The Herta (selected)",
            requires_reverify=False,
            source="copilot_clarification",
        )
        d = decision.to_dict()
        assert d["decision_type"] == "choose_candidate"
        assert d["source"] == "copilot_clarification"

    def test_reject_all(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_003",
            decision_type="reject_all",
            user_visible_label="None of the above",
            fallback_description="a character in a witch hat",
            source="frontend_character_selector",
        )
        d = decision.to_dict()
        assert d["decision_type"] == "reject_all"
        assert d["chosen_asset_token"] is None
        assert d["fallback_description"] == "a character in a witch hat"

    def test_render_as_text(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_002",
            decision_type="render_as_text",
            user_visible_label="按描述渲染",
            fallback_description="未知角色",
            source="frontend_character_selector",
        )
        d = decision.to_dict()
        assert d["decision_type"] == "render_as_text"
        assert d["chosen_asset_token"] is None

    def test_edit_query_requires_reverify(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_004",
            decision_type="edit_query",
            new_query_text="崩坏星穹铁道 大黑塔",
            user_visible_label="Edit query",
            source="copilot_clarification",
        )
        # edit_query should set requires_reverify=True
        decision.requires_reverify = True
        d = decision.to_dict()
        assert d["decision_type"] == "edit_query"
        assert d["requires_reverify"] is True
        assert d["new_query_text"] == "崩坏星穹铁道 大黑塔"

    def test_default_values(self):
        decision = UserResolutionDecision()
        assert decision.anchor_id == ""
        assert decision.decision_type == ""
        assert decision.chosen_asset_token is None
        assert decision.requires_reverify is False


# ══════════════════════════════════════════════════════════════════════════════
# Test: BatchResolutionDiagnostics
# ══════════════════════════════════════════════════════════════════════════════

class TestBatchResolutionDiagnostics:
    def test_default_values(self):
        diag = BatchResolutionDiagnostics()
        assert diag.mode == "batch"
        assert diag.unresolved_mentions == []
        assert diag.fallback_used is False
        assert diag.safe_to_continue is True
        assert diag.agent_summary == ""

    def test_full_diagnostics_to_dict(self):
        diag = BatchResolutionDiagnostics(
            mode="batch",
            unresolved_mentions=["未知角色"],
            ambiguous_mentions=["herta"],
            fuzzy_mentions=["达黑塔"],
            fallback_used=True,
            unknown_character_query_log_written=True,
            safe_to_continue=True,
            agent_summary="1 fuzzy resolved, 1 ambiguous, 1 unresolved fallback",
            per_anchor_details=[
                {"anchor_id": "a1", "batch_action": "continue_with_diagnostics"},
                {"anchor_id": "a2", "batch_action": "fallback_descriptive"},
                {"anchor_id": "a3", "batch_action": "fallback_raw_mention_no_top1"},
            ],
            generated_at="2026-06-04T12:00:00Z",
            run_id="run_001",
        )
        d = diag.to_dict()
        assert d["mode"] == "batch"
        assert "未知角色" in d["unresolved_mentions"]
        assert "herta" in d["ambiguous_mentions"]
        assert "达黑塔" in d["fuzzy_mentions"]
        assert d["fallback_used"] is True
        assert d["unknown_character_query_log_written"] is True
        assert d["safe_to_continue"] is True
        assert len(d["per_anchor_details"]) == 3
        assert "1 fuzzy resolved" in d["agent_summary"]

    def test_all_verified_diagnostics(self):
        diag = BatchResolutionDiagnostics(
            mode="batch",
            fallback_used=False,
            safe_to_continue=True,
            agent_summary="all verified",
        )
        d = diag.to_dict()
        assert d["fallback_used"] is False
        assert d["unresolved_mentions"] == []
        assert d["ambiguous_mentions"] == []


# ══════════════════════════════════════════════════════════════════════════════
# Test: _derive_display_status
# ══════════════════════════════════════════════════════════════════════════════

class TestDeriveDisplayStatus:
    def test_resolved_exact_verified(self):
        assert _derive_display_status("resolved_exact", "restrict") == "verified"

    def test_resolved_exact_with_pass_gate(self):
        assert _derive_display_status("resolved_exact", "pass") == "verified"

    def test_resolved_fuzzy_needs_confirmation(self):
        assert _derive_display_status("resolved_fuzzy", "restrict") == "needs_confirmation"

    def test_ambiguous_stays_ambiguous(self):
        assert _derive_display_status("ambiguous", "restrict") == "ambiguous"

    def test_unresolved_stays_unresolved(self):
        assert _derive_display_status("unresolved", "restrict") == "unresolved"

    def test_blocked_gate_overrides(self):
        # blocked gate always shows blocked regardless of resolution
        assert _derive_display_status("resolved_exact", "block") == "blocked"
        assert _derive_display_status("resolved_fuzzy", "block") == "blocked"
        assert _derive_display_status("ambiguous", "block") == "blocked"
        assert _derive_display_status("unresolved", "block") == "blocked"

    def test_safety_blocked_flag_overrides(self):
        assert _derive_display_status("resolved_exact", "restrict", safety_blocked=True) == "blocked"

    def test_unknown_status_defaults(self):
        assert _derive_display_status("unknown_xyz", "restrict") == "unresolved"


# ══════════════════════════════════════════════════════════════════════════════
# Test: _derive_warnings
# ══════════════════════════════════════════════════════════════════════════════

class TestDeriveWarnings:
    def test_fuzzy_with_typo(self):
        warnings = _derive_warnings("resolved_fuzzy", ["typo_corrected"], "E2", "none")
        assert "typo_corrected" in warnings

    def test_fuzzy_without_typo(self):
        warnings = _derive_warnings("resolved_fuzzy", [], "E2", "none")
        assert "fuzzy_match" in warnings

    def test_ambiguous_warning(self):
        warnings = _derive_warnings("ambiguous", [], "E1", "none")
        assert "multiple_candidates_require_selection" in warnings

    def test_unresolved_warnings(self):
        warnings = _derive_warnings("unresolved", [], "E0", "no_character_token")
        assert "character_not_found" in warnings
        assert "descriptive_fallback_active" in warnings

    def test_token_unverified_warning(self):
        warnings = _derive_warnings("unresolved", [], "E1_name_only", "no_character_token")
        assert "token_unverified" in warnings

    def test_no_warnings_for_exact(self):
        warnings = _derive_warnings("resolved_exact", [], "E4", "none")
        assert warnings == []


# ══════════════════════════════════════════════════════════════════════════════
# Test: build_resolution_ui_state
# ══════════════════════════════════════════════════════════════════════════════

class TestBuildResolutionUIState:
    def test_resolved_exact_verified(self):
        anchor = _make_herta_anchor_dict()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "verified"
        assert state.resolution_status == "resolved_exact"
        assert state.raw_user_mention == "大黑塔"
        assert state.selected_candidate is not None
        assert state.selected_candidate["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert state.selected_candidate["token_verified"] is True
        assert state.warnings == []
        assert state.provenance_summary["evidence"] == "multi_source_verified"
        assert state.safety["renderer_gate"] == "restrict"

    def test_resolved_exact_from_object(self):
        anchor = _make_herta_anchor_obj()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "verified"
        assert state.resolution_status == "resolved_exact"
        assert state.raw_user_mention == "大黑塔"

    def test_resolved_fuzzy_needs_confirmation(self):
        anchor = _make_fuzzy_anchor_dict()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "needs_confirmation"
        assert state.resolution_status == "resolved_fuzzy"
        assert "typo_corrected" in state.warnings
        assert state.selected_candidate is not None
        assert state.selected_candidate["match_type"] == "fuzzy_typo_correction"

    def test_ambiguous_no_auto_select(self):
        anchor = _make_ambiguous_anchor_dict()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "ambiguous"
        assert state.resolution_status == "ambiguous"
        # CRITICAL: ambiguous must NOT auto-select top1
        assert state.selected_candidate is None
        assert len(state.candidates) == 2
        assert "multiple_candidates_require_selection" in state.warnings

    def test_unresolved(self):
        anchor = _make_unresolved_anchor_dict()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "unresolved"
        assert state.resolution_status == "unresolved"
        assert state.selected_candidate is None
        assert state.candidates == []
        assert "character_not_found" in state.warnings
        assert "descriptive_fallback_active" in state.warnings

    def test_blocked_by_renderer_gate(self):
        anchor = _make_blocked_anchor_dict()
        state = build_resolution_ui_state(anchor)

        assert state.display_status == "blocked"
        assert state.safety["renderer_gate"] == "block"

    def test_with_c3_conflict_report(self):
        anchor = _make_herta_anchor_dict()
        c3 = _make_c3_conflict_report()
        state = build_resolution_ui_state(anchor, c3_report=c3)

        assert state.conflict is not None
        assert state.conflict["conflict_status"] == "conflict_detected"
        assert "maid outfit" in state.conflict["applied_creative_tags"]
        assert "headwear" in state.conflict["conflict_regions"]

    def test_with_c3_conflict_report_dict(self):
        anchor = _make_herta_anchor_dict()
        c3_dict = _make_c3_conflict_report().to_dict()
        state = build_resolution_ui_state(anchor, c3_report=c3_dict)

        assert state.conflict is not None
        assert state.conflict["conflict_status"] == "conflict_detected"

    def test_with_fidelity_pin(self):
        anchor = _make_herta_anchor_dict()
        pin = _make_fidelity_pin()
        state = build_resolution_ui_state(anchor, fidelity_pin=pin)

        assert state.fidelity is not None
        assert state.fidelity["asset_token"] == "the_herta_(honkai:_star_rail)"
        assert state.fidelity["required"] is True
        assert state.fidelity["token_verified"] is True

    def test_with_fidelity_pin_dict(self):
        anchor = _make_herta_anchor_dict()
        pin_dict = _make_fidelity_pin().to_dict()
        state = build_resolution_ui_state(anchor, fidelity_pin=pin_dict)

        assert state.fidelity is not None
        assert state.fidelity["required"] is True

    def test_c3_safety_block_overrides(self):
        """C3 blocked_by_safety should override display_status to blocked."""
        anchor = _make_fuzzy_anchor_dict()  # would normally be needs_confirmation
        c3 = IdentityCreativeConflictReport(
            anchor_id="anchor_daheta_004",
            character_token="the_herta_(honkai:_star_rail)",
            conflict_status="blocked_by_safety",
            safety_gate="block",
            safety_flags=["minor_sexualized_block"],
        )
        state = build_resolution_ui_state(anchor, c3_report=c3)

        assert state.display_status == "blocked"

    def test_missing_fields_default_handling(self):
        """Anchor with minimal fields should not crash."""
        anchor = {"anchor_id": "minimal_001", "raw_user_mention": "test"}
        state = build_resolution_ui_state(anchor)

        assert state.anchor_id == "minimal_001"
        assert state.display_status == "unresolved"  # default
        assert state.candidates == []
        assert state.conflict is None
        assert state.fidelity is None

    def test_empty_candidates_list(self):
        anchor = _make_herta_anchor_dict()
        anchor["candidates"] = []
        state = build_resolution_ui_state(anchor)

        assert state.candidates == []
        assert state.selected_candidate is None

    def test_candidates_without_token_verified(self):
        """Candidate extraction should work even without explicit token_verified field."""
        anchor = {
            "anchor_id": "test_001",
            "raw_user_mention": "test",
            "resolution_status": "resolved_exact",
            "token_verified": True,
            "renderer_gate": "restrict",
            "candidates": [
                {"asset_token": "test_char", "display_name": "Test", "name_score": 0.9}
            ],
            "provenance": {},
        }
        state = build_resolution_ui_state(anchor)
        assert len(state.candidates) == 1
        assert state.candidates[0]["candidate_id"] == "candidate_0"


# ══════════════════════════════════════════════════════════════════════════════
# Test: _build_provenance_summary
# ══════════════════════════════════════════════════════════════════════════════

class TestBuildProvenanceSummary:
    def test_full_provenance(self):
        anchor = _make_herta_anchor_dict()
        summary = _build_provenance_summary(anchor)
        assert summary["evidence"] == "multi_source_verified"
        assert summary["token_resolved_by"] == "site_tags_snapshot"
        assert summary["name_resolved_by"] == "gchar_or_fuzzy"
        assert summary["appearance_from"] == "character_index"
        assert summary["not_lport_owned_data"] == "true"

    def test_minimal_provenance(self):
        anchor = {"provenance": {}}
        summary = _build_provenance_summary(anchor)
        assert summary["evidence"] == "unverified"
        assert summary["not_lport_owned_data"] == "true"

    def test_provenance_from_object(self):
        anchor = _make_herta_anchor_obj()
        summary = _build_provenance_summary(anchor)
        assert summary["evidence"] == "multi_source_verified"


# ══════════════════════════════════════════════════════════════════════════════
# Test: build_all_ui_states
# ══════════════════════════════════════════════════════════════════════════════

class TestBuildAllUIStates:
    def test_multiple_anchors(self):
        resolver_output = ResolverOutput(
            case_id="test_001",
            source_ir_id="ir_001",
            resolved_anchors=[
                _make_herta_anchor_obj(),
                ResolvedAssetAnchor(
                    anchor_id="anchor_002",
                    raw_user_mention="未知角色",
                    resolution_status=ResolutionStatus.UNRESOLVED,
                    fallback_mode=FallbackMode.NO_CHARACTER_TOKEN,
                ),
            ],
        )
        c3_reports = [
            _make_c3_conflict_report(),
        ]
        fidelity_report = type("FidelityReport", (), {
            "pins": [_make_fidelity_pin()],
        })()

        states = build_all_ui_states(resolver_output, c3_reports, fidelity_report)

        assert len(states) == 2

        # First: verified + conflict + fidelity
        assert states[0].display_status == "verified"
        assert states[0].conflict is not None
        assert states[0].fidelity is not None

        # Second: unresolved
        assert states[1].display_status == "unresolved"
        assert states[1].conflict is None
        assert states[1].fidelity is None

    def test_from_dict_resolver_output(self):
        resolver_dict = {
            "resolved_anchors": [
                _make_herta_anchor_dict(),
                _make_unresolved_anchor_dict(),
            ]
        }
        states = build_all_ui_states(resolver_dict)
        assert len(states) == 2
        assert states[0].display_status == "verified"
        assert states[1].display_status == "unresolved"

    def test_empty_anchors(self):
        resolver_output = ResolverOutput(case_id="test", resolved_anchors=[])
        states = build_all_ui_states(resolver_output)
        assert states == []

    def test_multi_character_no_cross_binding(self):
        """Per-anchor states must not cross-bind."""
        resolver_output = ResolverOutput(
            case_id="test_multi",
            resolved_anchors=[
                _make_herta_anchor_obj(),  # anchor_herta_001
                _make_herta_anchor_obj(),  # duplicate but different anchor_id
            ],
        )
        # Give them different anchor_ids
        resolver_output.resolved_anchors[1].anchor_id = "anchor_march7th_002"
        resolver_output.resolved_anchors[1].raw_user_mention = "三月七"

        c3_reports = [
            _make_c3_conflict_report(),  # only for anchor_herta_001
        ]

        states = build_all_ui_states(resolver_output, c3_reports)

        assert len(states) == 2
        # First anchor gets the C3 report
        assert states[0].conflict is not None
        # Second anchor should NOT get the C3 report
        assert states[1].conflict is None
        assert states[1].raw_user_mention == "三月七"


# ══════════════════════════════════════════════════════════════════════════════
# Test: validate_user_decision
# ══════════════════════════════════════════════════════════════════════════════

class TestValidateUserDecision:
    def test_confirm_candidate_valid(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_herta_001",
            decision_type="confirm_candidate",
            chosen_asset_token="the_herta_(honkai:_star_rail)",
            chosen_candidate_id="candidate_0",
            user_visible_label="大黑塔 / The Herta",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[_make_herta_anchor_obj()],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is True
        assert reason == "accepted"
        assert updated is not None
        assert updated["user_decision"] is not None

    def test_confirm_candidate_not_token_verified(self):
        """Reject if chosen candidate is NOT token_verified."""
        decision = UserResolutionDecision(
            anchor_id="anchor_herta_amb_003",
            decision_type="choose_candidate",
            chosen_asset_token="herta_(honkai:_star_rail)",
            chosen_candidate_id="candidate_0",
            user_visible_label="Herta",
            source="copilot_clarification",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[
                ResolvedAssetAnchor(
                    anchor_id="anchor_herta_amb_003",
                    raw_user_mention="herta",
                    resolution_status=ResolutionStatus.AMBIGUOUS,
                    token_verified=False,
                    candidates=[
                        {"asset_token": "herta_(honkai:_star_rail)", "token_verified": False},
                        {"asset_token": "the_herta_(honkai:_star_rail)", "token_verified": False},
                    ],
                )
            ],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is False
        assert "not token_verified" in reason

    def test_reject_all_valid(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_herta_amb_003",
            decision_type="reject_all",
            user_visible_label="None of the above",
            fallback_description="a witch character",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[
                ResolvedAssetAnchor(
                    anchor_id="anchor_herta_amb_003",
                    raw_user_mention="herta",
                    resolution_status=ResolutionStatus.AMBIGUOUS,
                    token_verified=False,
                    candidates=[
                        {"asset_token": "herta_(honkai:_star_rail)", "token_verified": False},
                    ],
                )
            ],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is True
        assert reason == "accepted_fallback"
        assert updated["fallback_mode"] == "no_character_token"

    def test_render_as_text_valid(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_unknown_002",
            decision_type="render_as_text",
            user_visible_label="按描述渲染",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[
                ResolvedAssetAnchor(
                    anchor_id="anchor_unknown_002",
                    raw_user_mention="未知角色",
                    resolution_status=ResolutionStatus.UNRESOLVED,
                    token_verified=False,
                )
            ],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is True
        assert reason == "accepted_fallback"

    def test_edit_query_requires_reverify(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_daheta_004",
            decision_type="edit_query",
            new_query_text="崩坏星穹铁道 大黑塔",
            user_visible_label="Edit query",
            source="copilot_clarification",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[
                ResolvedAssetAnchor(
                    anchor_id="anchor_daheta_004",
                    raw_user_mention="达黑塔",
                    resolution_status=ResolutionStatus.RESOLVED_FUZZY,
                    token_verified=True,
                )
            ],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is True
        assert reason == "requires_reverify"
        assert updated["requires_reverify"] is True
        assert updated["action"] == "re_resolve"

    def test_anchor_not_found(self):
        decision = UserResolutionDecision(
            anchor_id="nonexistent",
            decision_type="confirm_candidate",
            chosen_asset_token="test",
            chosen_candidate_id="candidate_0",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(resolved_anchors=[])

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is False
        assert "not found" in reason

    def test_blocked_anchor_rejected(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_blocked_005",
            decision_type="confirm_candidate",
            chosen_asset_token="some_character",
            chosen_candidate_id="candidate_0",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(
            resolved_anchors=[
                ResolvedAssetAnchor(
                    anchor_id="anchor_blocked_005",
                    raw_user_mention="blocked_char",
                    renderer_gate=RendererGate.BLOCK,
                )
            ],
        )

        accepted, reason, updated = validate_user_decision(decision, resolver_output)
        assert accepted is False
        assert "blocked" in reason.lower()

    def test_invalid_decision_type(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="invalid_type",
            source="frontend_character_selector",
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "Invalid decision_type" in reason

    def test_invalid_source(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="confirm_candidate",
            chosen_asset_token="test",
            chosen_candidate_id="candidate_0",
            source="random_source",
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "Invalid source" in reason

    def test_confirm_without_asset_token(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="confirm_candidate",
            chosen_candidate_id="candidate_0",
            source="frontend_character_selector",
            # missing chosen_asset_token
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "chosen_asset_token" in reason

    def test_confirm_without_candidate_id(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="choose_candidate",
            chosen_asset_token="test",
            source="frontend_character_selector",
            # missing chosen_candidate_id
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "chosen_candidate_id" in reason

    def test_edit_query_without_new_text(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="edit_query",
            source="copilot_clarification",
            # missing new_query_text
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "new_query_text" in reason

    def test_missing_anchor_id(self):
        decision = UserResolutionDecision(
            anchor_id="",
            decision_type="confirm_candidate",
            chosen_asset_token="test",
            chosen_candidate_id="candidate_0",
            source="frontend_character_selector",
        )
        accepted, reason, _ = validate_user_decision(decision, ResolverOutput())
        assert accepted is False
        assert "anchor_id" in reason


# ══════════════════════════════════════════════════════════════════════════════
# Test: generate_batch_diagnostics
# ══════════════════════════════════════════════════════════════════════════════

class TestGenerateBatchDiagnostics:
    def test_all_verified(self):
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1",
                raw_user_mention="大黑塔",
                display_status="verified",
                resolution_status="resolved_exact",
            ),
            CharacterResolutionUIState(
                anchor_id="a2",
                raw_user_mention="三月七",
                display_status="verified",
                resolution_status="resolved_exact",
            ),
        ]

        diag = generate_batch_diagnostics(ui_states)
        assert diag.mode == "batch"
        assert diag.safe_to_continue is True
        assert diag.fallback_used is False
        assert diag.unresolved_mentions == []
        assert diag.ambiguous_mentions == []
        assert "all verified" in diag.agent_summary

    def test_mixed_states(self):
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="大黑塔",
                display_status="verified", resolution_status="resolved_exact",
            ),
            CharacterResolutionUIState(
                anchor_id="a2", raw_user_mention="达黑塔",
                display_status="needs_confirmation", resolution_status="resolved_fuzzy",
                warnings=["typo_corrected"],
            ),
            CharacterResolutionUIState(
                anchor_id="a3", raw_user_mention="herta",
                display_status="ambiguous", resolution_status="ambiguous",
                candidates=[{"candidate_id": "c0"}, {"candidate_id": "c1"}],
            ),
            CharacterResolutionUIState(
                anchor_id="a4", raw_user_mention="未知角色",
                display_status="unresolved", resolution_status="unresolved",
            ),
        ]

        diag = generate_batch_diagnostics(ui_states)
        assert diag.fallback_used is True
        assert "达黑塔" in diag.fuzzy_mentions
        assert "herta" in diag.ambiguous_mentions
        assert "未知角色" in diag.unresolved_mentions
        assert len(diag.per_anchor_details) == 4

        # Check per-anchor batch actions
        actions = [d["batch_action"] for d in diag.per_anchor_details]
        assert "continue" in actions
        assert "continue_with_diagnostics" in actions
        assert "fallback_raw_mention_no_top1" in actions
        assert "fallback_descriptive" in actions

    def test_ambiguous_no_top1_selection(self):
        """CRITICAL: Batch ambiguous MUST NOT auto-select top1 candidate."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="herta",
                display_status="ambiguous", resolution_status="ambiguous",
                candidates=[
                    {"candidate_id": "c0", "asset_token": "herta_(honkai:_star_rail)"},
                    {"candidate_id": "c1", "asset_token": "the_herta_(honkai:_star_rail)"},
                ],
            ),
        ]

        diag = generate_batch_diagnostics(ui_states)
        assert diag.ambiguous_mentions == ["herta"]
        # The detail must show that top1 is NOT auto-selected
        detail = diag.per_anchor_details[0]
        assert detail["batch_action"] == "fallback_raw_mention_no_top1"
        assert detail["candidates_available"] == 2

    def test_blocked_route_terminated(self):
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="blocked_char",
                display_status="blocked", resolution_status="unresolved",
            ),
        ]

        diag = generate_batch_diagnostics(ui_states)
        assert diag.safe_to_continue is False
        detail = diag.per_anchor_details[0]
        assert detail["batch_action"] == "route_terminated"

    def test_with_unknown_query_log(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "unknown_character_queries.jsonl")
            ui_states = [
                CharacterResolutionUIState(
                    anchor_id="a1", raw_user_mention="未知角色",
                    display_status="unresolved", resolution_status="unresolved",
                ),
            ]

            diag = generate_batch_diagnostics(
                ui_states,
                unknown_query_log_path=log_path,
                run_id="run_test_001",
            )

            assert diag.unknown_character_query_log_written is True
            assert os.path.exists(log_path)


# ══════════════════════════════════════════════════════════════════════════════
# Test: write_unknown_character_query_log (write-only)
# ══════════════════════════════════════════════════════════════════════════════

class TestUnknownCharacterQueryLog:
    def test_write_and_read_for_audit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "unknown_queries.jsonl")

            write_unknown_character_query_log(
                mention="未知角色A",
                diagnostics={"batch_run_id": "run_001"},
                log_path=log_path,
            )
            write_unknown_character_query_log(
                mention="未知角色B",
                diagnostics={"batch_run_id": "run_001"},
                log_path=log_path,
            )

            assert os.path.exists(log_path)

            # Read for audit (this is the ONLY read path — never by resolver)
            entries = read_unknown_character_query_log(log_path)
            assert len(entries) == 2
            assert entries[0]["mention"] == "未知角色A"
            assert entries[1]["mention"] == "未知角色B"
            assert "timestamp" in entries[0]
            assert entries[0]["diagnostics"]["batch_run_id"] == "run_001"

    def test_read_nonexistent_log(self):
        entries = read_unknown_character_query_log("/nonexistent/path/log.jsonl")
        assert entries == []

    def test_read_malformed_lines(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "malformed.jsonl")
            # Write a mix of valid and invalid lines
            with open(log_path, "w", encoding="utf-8") as f:
                f.write('{"timestamp": "2026-01-01T00:00:00Z", "mention": "valid"}\n')
                f.write('not valid json\n')
                f.write('{"timestamp": "2026-01-02T00:00:00Z", "mention": "also valid"}\n')

            entries = read_unknown_character_query_log(log_path)
            assert len(entries) == 2
            assert entries[0]["mention"] == "valid"
            assert entries[1]["mention"] == "also valid"

    def test_log_is_jsonl_format(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "format_test.jsonl")
            write_unknown_character_query_log("test_char", {"key": "value"}, log_path)

            with open(log_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            assert len(lines) == 1
            entry = json.loads(lines[0])
            assert entry["mention"] == "test_char"
            assert entry["diagnostics"]["key"] == "value"
            assert "timestamp" in entry


# ══════════════════════════════════════════════════════════════════════════════
# Test: Schema integration — CharacterResolutionUIState + conflict + fidelity
# ══════════════════════════════════════════════════════════════════════════════

class TestSchemaIntegration:
    """C4 schemas should compose cleanly with C1/C2/C3 schemas."""

    def test_ui_state_roundtrip_to_dict(self):
        state = CharacterResolutionUIState(
            anchor_id="anchor_001",
            raw_user_mention="大黑塔",
            display_status="verified",
            resolution_status="resolved_exact",
            selected_candidate={
                "candidate_id": "c0",
                "asset_token": "the_herta_(honkai:_star_rail)",
                "display_name": "The Herta",
                "series_tag": "honkai:_star_rail",
                "token_verified": True,
                "confidence": 0.97,
                "evidence_level": "E4_multi_source_verified",
                "match_type": "exact",
                "provider_id": "site_tags_snapshot",
            },
            candidates=[],
            warnings=[],
            provenance_summary={"evidence": "multi_source_verified"},
            safety={"renderer_gate": "restrict", "safety_flags": []},
            fidelity={"asset_token": "the_herta_(honkai:_star_rail)", "token_verified": True, "required": True},
            conflict={
                "conflict_status": "conflict_detected",
                "suppressed_default_outfit_tags": {"headwear": ["witch_hat"]},
                "applied_creative_tags": ["maid outfit"],
            },
            diagnostics={"test": True},
        )

        d = state.to_dict()

        # All keys should be present
        for key in ["anchor_id", "display_status", "resolution_status", "selected_candidate",
                     "candidates", "warnings", "provenance_summary", "safety", "fidelity",
                     "conflict", "diagnostics"]:
            assert key in d, f"Missing key: {key}"

    def test_decision_schema_roundtrip(self):
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="confirm_candidate",
            chosen_asset_token="the_herta_(honkai:_star_rail)",
            chosen_candidate_id="candidate_0",
            user_visible_label="大黑塔 / The Herta",
            requires_reverify=False,
            created_at="2026-06-04T12:00:00Z",
            source="frontend_character_selector",
            provenance={"session_id": "sess_001"},
        )
        d = decision.to_dict()
        for key in ["anchor_id", "decision_type", "chosen_asset_token", "chosen_candidate_id",
                     "user_visible_label", "requires_reverify", "created_at", "source"]:
            assert key in d, f"Missing key: {key}"

    def test_batch_diagnostics_roundtrip(self):
        diag = BatchResolutionDiagnostics(
            mode="batch",
            unresolved_mentions=["未知角色"],
            ambiguous_mentions=["herta"],
            fuzzy_mentions=["达黑塔"],
            fallback_used=True,
            unknown_character_query_log_written=True,
            safe_to_continue=True,
            agent_summary="1 fuzzy, 1 ambiguous, 1 unresolved",
            per_anchor_details=[
                {"anchor_id": "a1", "batch_action": "continue"},
                {"anchor_id": "a2", "batch_action": "fallback_descriptive"},
            ],
            generated_at="2026-06-04T12:00:00Z",
            run_id="run_001",
        )
        d = diag.to_dict()
        for key in ["mode", "unresolved_mentions", "ambiguous_mentions", "fuzzy_mentions",
                     "fallback_used", "unknown_character_query_log_written", "safe_to_continue",
                     "agent_summary", "per_anchor_details", "generated_at", "run_id"]:
            assert key in d, f"Missing key: {key}"
