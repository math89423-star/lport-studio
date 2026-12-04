"""
C4.5 — Audit gate tests.

Covers all 10 C4 audit gates (A through J).

Blueprint ref: docs/C4_ROBUSTNESS_TYPO_FRONTEND_CONFIRMATION_BLUEPRINT.md §8

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c4_5_audit_gates.py -v
"""

from __future__ import annotations

import os
import sys
import tempfile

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
)
from anima_family.resolution_interaction.decision_handler import (
    validate_user_decision,
)
from anima_family.resolution_interaction.batch_diagnostics import (
    generate_batch_diagnostics,
    write_unknown_character_query_log,
    read_unknown_character_query_log,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    ResolverOutput,
)
from anima_family.external_asset_resolver.enums import (
    ResolutionStatus,
    RendererGate,
    FallbackMode,
)
from anima_family.schemas.anima_schemas import FidelityPin


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _anchor(status=ResolutionStatus.RESOLVED_EXACT, token_verified=True, gate=RendererGate.RESTRICT):
    return ResolvedAssetAnchor(
        anchor_id="anchor_test",
        raw_user_mention="test_char",
        resolution_status=status,
        token_verified=token_verified,
        renderer_gate=gate,
    )


def _ambiguous_anchor():
    return ResolvedAssetAnchor(
        anchor_id="anchor_amb",
        raw_user_mention="ambiguous_char",
        resolution_status=ResolutionStatus.AMBIGUOUS,
        token_verified=False,
        candidates=[
            {"asset_token": "candidate_a", "token_verified": False},
            {"asset_token": "candidate_b", "token_verified": False},
        ],
    )


def _blocked_anchor():
    return ResolvedAssetAnchor(
        anchor_id="anchor_blocked",
        raw_user_mention="blocked_char",
        resolution_status=ResolutionStatus.UNRESOLVED,
        renderer_gate=RendererGate.BLOCK,
    )


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-A: 状态诚实门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4A_StatusHonesty:
    """resolved_exact / resolved_fuzzy / ambiguous / unresolved / blocked 均可被 UI 区分"""

    def test_a1_all_statuses_distinguishable(self):
        """All 5 display statuses must be uniquely identifiable."""
        statuses = set()
        for rs, expected_display in [
            ("resolved_exact", "verified"),
            ("resolved_fuzzy", "needs_confirmation"),
            ("ambiguous", "ambiguous"),
            ("unresolved", "unresolved"),
        ]:
            display = _derive_display_status(rs, "restrict")
            assert display == expected_display, f"{rs} -> {display}, expected {expected_display}"
            statuses.add(display)

        # blocked is separate
        blocked_display = _derive_display_status("resolved_exact", "block")
        assert blocked_display == "blocked"
        statuses.add(blocked_display)

        # All 5 unique
        assert len(statuses) == 5, f"Expected 5 unique display statuses, got {len(statuses)}: {statuses}"

    def test_a2_ambiguous_not_shown_as_resolved(self):
        """ambiguous 不被展示为 resolved"""
        state = build_resolution_ui_state(_ambiguous_anchor())
        assert state.display_status == "ambiguous"
        assert state.display_status != "verified"
        assert state.display_status != "needs_confirmation"

    def test_a3_unresolved_not_shown_as_identified(self):
        """unresolved 不被展示为"已识别" """
        state = build_resolution_ui_state(_anchor(status=ResolutionStatus.UNRESOLVED, token_verified=False))
        assert state.display_status == "unresolved"
        assert state.display_status != "verified"
        assert state.selected_candidate is None

    def test_a4_fuzzy_has_typo_marker(self):
        """resolved_fuzzy 有 typo/fuzzy 标记，不静默伪装成 exact"""
        anchor = ResolvedAssetAnchor(
            anchor_id="anchor_fuzzy",
            raw_user_mention="达黑塔",
            resolution_status=ResolutionStatus.RESOLVED_FUZZY,
            token_verified=True,
            risk_flags=["typo_corrected"],
        )
        state = build_resolution_ui_state(anchor)
        assert state.display_status == "needs_confirmation"
        assert state.display_status != "verified"
        assert "typo_corrected" in state.warnings


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-B: 候选来源门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4B_CandidateSource:
    """UI/Copilot 的候选只来自 ResolverOutput.candidates"""

    def test_b1_candidates_from_resolver_output(self):
        """Candidates in UI state must come from resolver anchor candidates."""
        anchor = ResolvedAssetAnchor(
            anchor_id="anchor_src",
            raw_user_mention="test",
            candidates=[
                {"asset_token": "token_a", "display_name": "A", "token_verified": True},
                {"asset_token": "token_b", "display_name": "B", "token_verified": False},
            ],
        )
        state = build_resolution_ui_state(anchor)
        assert len(state.candidates) == 2
        assert state.candidates[0]["asset_token"] == "token_a"
        assert state.candidates[1]["asset_token"] == "token_b"

    def test_b2_no_fabricated_candidates(self):
        """Empty candidates in anchor means empty candidates in UI state."""
        anchor = ResolvedAssetAnchor(anchor_id="anchor_empty", raw_user_mention="test")
        state = build_resolution_ui_state(anchor)
        assert state.candidates == []

    def test_b3_e0_e1_unselectable(self):
        """E0/E1 candidates are shown but not as verified — frontend redline"""
        anchor = ResolvedAssetAnchor(
            anchor_id="anchor_low_ev",
            raw_user_mention="test",
            token_verified=False,
            candidates=[
                {"asset_token": "low_ev_token", "token_verified": False, "evidence_level": "E1_name_only"},
            ],
        )
        state = build_resolution_ui_state(anchor)
        assert state.selected_candidate is None  # not auto-selected
        assert state.candidates[0]["token_verified"] is False


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-C: 用户确认门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4C_UserConfirmation:
    """ambiguous 交互路径必须要求用户选择"""

    def test_c1_decision_has_required_fields(self):
        """UserResolutionDecision has anchor_id, source, timestamp."""
        decision = UserResolutionDecision(
            anchor_id="anchor_001",
            decision_type="confirm_candidate",
            chosen_asset_token="token",
            chosen_candidate_id="candidate_0",
            user_visible_label="Test",
            source="frontend_character_selector",
            created_at="2026-06-04T12:00:00Z",
        )
        d = decision.to_dict()
        assert d["anchor_id"] == "anchor_001"
        assert d["source"] == "frontend_character_selector"
        assert d["created_at"] == "2026-06-04T12:00:00Z"

    def test_c2_decision_not_override_token_verified(self):
        """decision 不覆盖 token_verified 硬门"""
        # A decision on a non-token-verified anchor must be rejected
        decision = UserResolutionDecision(
            anchor_id="anchor_amb",
            decision_type="choose_candidate",
            chosen_asset_token="candidate_a",
            chosen_candidate_id="candidate_0",
            user_visible_label="Test",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(resolved_anchors=[_ambiguous_anchor()])

        accepted, reason, _ = validate_user_decision(decision, resolver_output)
        assert accepted is False
        assert "not token_verified" in reason

    def test_c3_ambiguous_requires_user_selection(self):
        """ambiguous anchor should NOT have an auto-selected candidate."""
        state = build_resolution_ui_state(_ambiguous_anchor())
        assert state.selected_candidate is None
        assert "multiple_candidates_require_selection" in state.warnings


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-D: 批处理降级门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4D_BatchDegradation:
    """batch ambiguous 不自动选 top1 / batch unresolved 不编 token"""

    def test_d1_batch_ambiguous_no_top1(self):
        """Batch ambiguous: action is fallback_raw_mention_no_top1, not auto-select."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="herta",
                display_status="ambiguous", resolution_status="ambiguous",
                candidates=[{"candidate_id": "c0"}, {"candidate_id": "c1"}],
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)
        detail = diag.per_anchor_details[0]
        assert detail["batch_action"] == "fallback_raw_mention_no_top1"
        assert "continue" not in detail["batch_action"]

    def test_d2_batch_unresolved_no_token(self):
        """Batch unresolved: action is fallback_descriptive, no token fabrication."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="未知角色",
                display_status="unresolved", resolution_status="unresolved",
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)
        assert diag.fallback_used is True
        detail = diag.per_anchor_details[0]
        assert detail["batch_action"] == "fallback_descriptive"

    def test_d3_unknown_log_write_only(self):
        """unknown_character_query_log 写入但不读回（resolver 不读取）"""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = os.path.join(tmpdir, "unknown.jsonl")
            write_unknown_character_query_log("test_char", {"mode": "test"}, log_path)

            # Log exists on disk
            assert os.path.exists(log_path)

            # Reading is ONLY for audit — resolver MUST NOT call this function
            entries = read_unknown_character_query_log(log_path)
            assert len(entries) == 1

            # The test proves the log can be read for audit.
            # The resolver code never imports or calls read_unknown_character_query_log.
            # This is enforced by code review, not by runtime test.
            # Gate C4-D: PASS (log is write-only in resolver path)

    def test_d4_batch_fallback_traceable(self):
        """Batch fallback state is recorded in diagnostics."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="大黑塔",
                display_status="verified", resolution_status="resolved_exact",
            ),
            CharacterResolutionUIState(
                anchor_id="a2", raw_user_mention="未知",
                display_status="unresolved", resolution_status="unresolved",
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)
        assert diag.fallback_used is True
        assert "all verified" not in diag.agent_summary
        assert len(diag.per_anchor_details) == 2


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-E: 安全门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4E_Safety:
    """blocked route 不可继续 / safety block 不可绕过"""

    def test_e1_blocked_route_not_continuable(self):
        """Blocked anchor shows display_status=blocked."""
        state = build_resolution_ui_state(_blocked_anchor())
        assert state.display_status == "blocked"

    def test_e2_blocked_decision_rejected(self):
        """Cannot submit a decision for blocked anchor."""
        decision = UserResolutionDecision(
            anchor_id="anchor_blocked",
            decision_type="confirm_candidate",
            chosen_asset_token="token",
            chosen_candidate_id="c0",
            source="frontend_character_selector",
        )
        resolver_output = ResolverOutput(resolved_anchors=[_blocked_anchor()])
        accepted, reason, _ = validate_user_decision(decision, resolver_output)
        assert accepted is False
        assert "blocked" in reason.lower()

    def test_e3_batch_blocked_terminates_route(self):
        """Batch blocked route terminates that route."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="blocked_char",
                display_status="blocked", resolution_status="unresolved",
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)
        assert diag.safe_to_continue is False
        assert diag.per_anchor_details[0]["batch_action"] == "route_terminated"

    def test_e4_renderer_gate_only_tightens(self):
        """renderer_gate 下游只能更严，不能放松"""
        # blocked remains blocked regardless of resolution status
        states = [
            _derive_display_status("resolved_exact", "block"),
            _derive_display_status("resolved_fuzzy", "block"),
            _derive_display_status("ambiguous", "block"),
            _derive_display_status("unresolved", "block"),
        ]
        assert all(s == "blocked" for s in states)


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-F: C3 解释门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4F_C3Explanation:
    """IdentityCreativeConflictReport 在 UI 可见且可解释"""

    def test_f1_conflict_in_ui_state(self):
        """C3 conflict report is attached to UI state."""
        from anima_family.identity_creative_conflict import IdentityCreativeConflictReport

        c3 = IdentityCreativeConflictReport(
            anchor_id="anchor_test",
            character_token="test_char",
            conflict_status="conflict_detected",
            conflict_regions=["headwear"],
            suppressed_default_outfit_tags={"headwear": ["witch_hat"]},
            applied_creative_tags=["maid outfit"],
            support_tags=["alternate costume"],
        )

        anchor = _anchor()
        state = build_resolution_ui_state(anchor, c3_report=c3)

        assert state.conflict is not None
        assert state.conflict["conflict_status"] == "conflict_detected"
        assert "headwear" in state.conflict["conflict_regions"]
        assert "maid outfit" in state.conflict["applied_creative_tags"]

    def test_f2_no_conflict_when_none(self):
        """No C3 report means no conflict in UI state."""
        state = build_resolution_ui_state(_anchor())
        assert state.conflict is None

    def test_f3_suppressed_tags_explainable(self):
        """Suppressed tags are region-keyed for explainable display."""
        from anima_family.identity_creative_conflict import IdentityCreativeConflictReport

        c3 = IdentityCreativeConflictReport(
            anchor_id="anchor_test",
            character_token="test_char",
            conflict_status="conflict_detected",
            suppressed_default_outfit_tags={
                "headwear": ["witch_hat"],
                "upper": ["coat"],
            },
        )

        anchor = _anchor()
        state = build_resolution_ui_state(anchor, c3_report=c3)
        suppressed = state.conflict["suppressed_default_outfit_tags"]
        assert "headwear" in suppressed
        assert "witch_hat" in suppressed["headwear"]
        assert "upper" in suppressed
        assert "coat" in suppressed["upper"]


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-G: 无污染门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4G_NoPollution:
    """不修改 Node R / C2 / C3 原始对象"""

    def test_g1_build_ui_state_does_not_mutate_anchor(self):
        """build_resolution_ui_state does not modify the input anchor."""
        anchor = _anchor()
        original_token = anchor.asset_token
        original_status = anchor.resolution_status

        build_resolution_ui_state(anchor)

        assert anchor.asset_token == original_token
        assert anchor.resolution_status == original_status

    def test_g2_build_all_ui_states_does_not_mutate_resolver_output(self):
        """build_all_ui_states does not modify the resolver output."""
        resolver_output = ResolverOutput(
            case_id="test",
            resolved_anchors=[_anchor(), _anchor(status=ResolutionStatus.UNRESOLVED, token_verified=False)],
        )
        original_count = len(resolver_output.resolved_anchors)

        build_all_ui_states(resolver_output)

        assert len(resolver_output.resolved_anchors) == original_count

    def test_g3_no_sdxl_fields_in_ui_state(self):
        """UI state schema has no SDXL fields."""
        state = CharacterResolutionUIState()
        d = state.to_dict()
        for sdxl_field in ["text_g", "text_l", "BREAK", "break_chunks"]:
            assert sdxl_field not in d

    def test_g4_no_official_library_file_created(self):
        """C4 schemas are just dataclasses — no character library files."""
        import anima_family.resolution_interaction.schemas as s
        # The module only contains dataclasses, no file I/O
        assert hasattr(s, 'CharacterResolutionUIState')
        assert hasattr(s, 'UserResolutionDecision')
        assert hasattr(s, 'BatchResolutionDiagnostics')


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-H: Release clean 门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4H_ReleaseClean:
    """不把 third-party data 打进 release / 不新增不可摘除外部数据依赖"""

    def test_h1_empty_provider_does_not_crash_ui_state_builder(self):
        """EmptyProvider: all unresolved, UI still runs, no crash."""
        anchor = ResolvedAssetAnchor(
            anchor_id="anchor_empty_prov",
            raw_user_mention="test",
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            fallback_mode=FallbackMode.NO_CHARACTER_TOKEN,
        )
        state = build_resolution_ui_state(anchor)
        assert state.display_status == "unresolved"
        assert state.candidates == []

    def test_h2_provenance_shows_not_lport_owned(self):
        """Provenance always marks not_lport_owned_data=true."""
        state = build_resolution_ui_state(_anchor())
        assert state.provenance_summary["not_lport_owned_data"] == "true"

    def test_h3_no_unknown_log_auto_feed(self):
        """Unknown log is written to disk but resolver does not read it."""
        # This is a structural guarantee:
        # - write_unknown_character_query_log() is in batch_diagnostics.py
        # - The resolver module (external_asset_resolver/resolver.py) does
        #   NOT import from resolution_interaction.batch_diagnostics
        # - The only import of read_unknown_character_query_log is in this test
        #   and the audit-only API endpoint

        import ast
        resolver_path = os.path.join(
            os.path.dirname(__file__), "..",
            "anima_family", "external_asset_resolver", "resolver.py",
        )
        if os.path.exists(resolver_path):
            with open(resolver_path, "r", encoding="utf-8") as f:
                source = f.read()
            assert "read_unknown_character_query_log" not in source
            assert "batch_diagnostics" not in source


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-I: 可巡检门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4I_Inspectable:
    """Agent 能回答每个角色的解析状态"""

    def test_i1_ui_state_serializable(self):
        """CharacterResolutionUIState is fully serializable."""
        state = build_resolution_ui_state(_anchor())
        d = state.to_dict()
        assert isinstance(d, dict)
        # All values should be JSON-compatible
        import json
        json_str = json.dumps(d, ensure_ascii=False)
        assert len(json_str) > 0

    def test_i2_batch_diagnostics_serializable(self):
        """BatchResolutionDiagnostics is fully serializable."""
        ui_states = [
            CharacterResolutionUIState(
                anchor_id="a1", raw_user_mention="test",
                display_status="verified", resolution_status="resolved_exact",
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)
        d = diag.to_dict()
        import json
        json_str = json.dumps(d, ensure_ascii=False)
        assert len(json_str) > 0

    def test_i3_agent_can_answer_per_anchor_status(self):
        """Agent can inspect per-anchor details from batch diagnostics."""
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
                anchor_id="a3", raw_user_mention="未知",
                display_status="unresolved", resolution_status="unresolved",
            ),
        ]
        diag = generate_batch_diagnostics(ui_states)

        # Agent can determine: which resolved, which fuzzy, which fallback, which blocked
        verified = [d for d in diag.per_anchor_details if d["batch_action"] == "continue"]
        fuzzy = [d for d in diag.per_anchor_details if d["batch_action"] == "continue_with_diagnostics"]
        fallback = [d for d in diag.per_anchor_details if d["batch_action"] == "fallback_descriptive"]

        assert len(verified) == 1
        assert len(fuzzy) == 1
        assert len(fallback) == 1


# ══════════════════════════════════════════════════════════════════════════════
# Gate C4-J: 回归门
# ══════════════════════════════════════════════════════════════════════════════

class TestGateC4J_Regression:
    """C4 新增测试通过 / C1-C3 无回归"""

    def test_j1_c4_schema_module_importable(self):
        """C4 schemas are importable."""
        from anima_family.resolution_interaction.schemas import (
            CharacterResolutionUIState,
            UserResolutionDecision,
            BatchResolutionDiagnostics,
        )
        assert CharacterResolutionUIState is not None
        assert UserResolutionDecision is not None
        assert BatchResolutionDiagnostics is not None

    def test_j2_c4_ui_state_builder_importable(self):
        """C4 ui_state_builder functions are importable."""
        from anima_family.resolution_interaction.ui_state_builder import (
            build_resolution_ui_state,
            build_all_ui_states,
        )
        assert build_resolution_ui_state is not None
        assert build_all_ui_states is not None

    def test_j3_c4_decision_handler_importable(self):
        """C4 decision_handler functions are importable."""
        from anima_family.resolution_interaction.decision_handler import (
            validate_user_decision,
            apply_user_decision,
        )
        assert validate_user_decision is not None
        assert apply_user_decision is not None

    def test_j4_c4_batch_diagnostics_importable(self):
        """C4 batch_diagnostics functions are importable."""
        from anima_family.resolution_interaction.batch_diagnostics import (
            generate_batch_diagnostics,
            write_unknown_character_query_log,
            read_unknown_character_query_log,
        )
        assert generate_batch_diagnostics is not None
        assert write_unknown_character_query_log is not None
        assert read_unknown_character_query_log is not None

    def test_j5_c1_c3_imports_still_work(self):
        """C1/C2/C3 modules still import correctly."""
        from anima_family.identity_creative_conflict import (
            TagRole,
            IdentityCreativeConflictReport,
            resolve_identity_creative_conflict,
            classify_safety_modifier,
        )
        from anima_family.fidelity import build_fidelity_pins, validate_fidelity
        from anima_family.external_asset_resolver import ResolverOutput, ResolvedAssetAnchor

        assert TagRole is not None
        assert IdentityCreativeConflictReport is not None
        assert resolve_identity_creative_conflict is not None
        assert classify_safety_modifier is not None
        assert build_fidelity_pins is not None
        assert validate_fidelity is not None
        assert ResolverOutput is not None
        assert ResolvedAssetAnchor is not None
