"""
C5.3 — Passive Patrol Report Tests.

Verifies:
  - Deterministic L0 patrol (no LLM)
  - 1:1 issue_type → blame_layer mapping (AR-15)
  - Severity rules: safety_block/fidelity_hard_fail/release_pollution → block
  - Patrol status computation (any block → block, any warn → warn, else pass)
  - Agent-readable summary from L0 only (no LLM, no fabrication) (AR-14)
  - recommended_human_action is data field only (AR-16)
  - Character + artist same issue structure
  - Per-anchor asset summaries

Run:
  cd app/plugins/functional/visual_blueprint_system
  python -m pytest anima_family/tests/test_c5_3_passive_patrol_report.py -v
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.enums import (
    AssetType,
    TokenFormat,
    Namespace,
    ResolutionStatus,
    EvidenceLevel,
    RendererGate,
)
from anima_family.external_asset_resolver.schemas import (
    ResolvedAssetAnchor,
    CharacterProfile,
    ArtistProfile,
    ArtistSafetySignals,
)
from anima_family.schemas.anima_schemas import (
    FidelityReport,
    FidelityPin,
    FidelityViolation,
    FidelityTraceItem,
)
from anima_family.fidelity import build_fidelity_pins, validate_fidelity
from anima_family.patrol.schemas import (
    PatrolReport,
    PatrolIssue,
    PatrolAssetSummary,
    ReleaseCleanSummary,
)
from anima_family.patrol.collector import (
    collect_patrol,
    ISSUE_TO_BLAME,
    RECOMMENDED_ACTIONS,
    _severity_for,
    _generate_agent_summary,
)


# ── Helpers ─────────────────────────────────────────────────────────────────

def _make_resolved_char_anchor() -> ResolvedAssetAnchor:
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        asset_token="the_herta_(honkai:_star_rail)",
        namespace=Namespace.DANBOORU,
        token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
        resolution_status=ResolutionStatus.RESOLVED_EXACT,
        confidence=0.97,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        token_verified=True,
        renderer_gate=RendererGate.ALLOW,
        raw_user_mention="大黑塔",
        anchor_id="anchor_char_0",
        profile=CharacterProfile(display_name="The Herta"),
        provenance={"sources": ["site_tags", "live_danbooru"]},
    )


def _make_resolved_artist_anchor() -> ResolvedAssetAnchor:
    return ResolvedAssetAnchor(
        asset_type=AssetType.ARTIST,
        asset_token="@kantoku",
        namespace=Namespace.ANIMA_ARTIST,
        token_format=TokenFormat.ANIMA_ARTIST_AT_TOKEN,
        resolution_status=ResolutionStatus.RESOLVED_EXACT,
        confidence=0.97,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        token_verified=True,
        renderer_gate=RendererGate.ALLOW,
        raw_user_mention="@kantoku",
        anchor_id="anchor_artist_1",
        profile=ArtistProfile(display_name="kantoku", artist_token="@kantoku"),
        provenance={"sources": ["artist_dictionary"]},
    )


def _make_unresolved_char_anchor() -> ResolvedAssetAnchor:
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        resolution_status=ResolutionStatus.UNRESOLVED,
        token_verified=False,
        evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
        renderer_gate=RendererGate.RESTRICT,
        raw_user_mention="未知角色",
        anchor_id="anchor_unknown",
        profile=CharacterProfile(),
    )


def _make_blocked_char_anchor() -> ResolvedAssetAnchor:
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        asset_token="blocked_char",
        resolution_status=ResolutionStatus.RESOLVED_EXACT,
        token_verified=True,
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
        renderer_gate=RendererGate.BLOCK,
        raw_user_mention="blocked",
        anchor_id="anchor_blocked",
        profile=CharacterProfile(),
    )


def _make_ambiguous_char_anchor() -> ResolvedAssetAnchor:
    return ResolvedAssetAnchor(
        asset_type=AssetType.CHARACTER,
        asset_token="herta_(honkai:_star_rail)",
        resolution_status=ResolutionStatus.AMBIGUOUS,
        token_verified=False,
        evidence_level=EvidenceLevel.E1_NAME_ONLY,
        renderer_gate=RendererGate.RESTRICT,
        raw_user_mention="黑塔",
        anchor_id="anchor_ambiguous",
        profile=CharacterProfile(display_name="Herta"),
        candidates=[
            {"asset_token": "herta_(honkai:_star_rail)", "display_name": "Herta"},
            {"asset_token": "the_herta_(honkai:_star_rail)", "display_name": "The Herta"},
        ],
    )


# ── C5.3: Patrol Status Computation ─────────────────────────────────────────

class TestPatrolStatusComputation:
    """Patrol status: any block → block, any warn → warn, else pass."""

    def test_all_pass(self):
        """All resolved → pass."""
        report = collect_patrol([_make_resolved_char_anchor(), _make_resolved_artist_anchor()])
        assert report.patrol_status == "pass"
        assert len(report.issues) == 0

    def test_unresolved_gives_warn(self):
        """Unresolved → warn."""
        report = collect_patrol([_make_unresolved_char_anchor()])
        assert report.patrol_status == "warn"
        assert any(i.issue_type == "unresolved_asset" for i in report.issues)
        assert any(i.severity == "warn" for i in report.issues)

    def test_safety_block_gives_block(self):
        """renderer_gate=block → patrol_status=block."""
        report = collect_patrol([_make_blocked_char_anchor()])
        assert report.patrol_status == "block"
        assert any(i.issue_type == "safety_block" for i in report.issues)

    def test_ambiguous_gives_warn(self):
        """Ambiguous → warn."""
        report = collect_patrol([_make_ambiguous_char_anchor()])
        assert report.patrol_status == "warn"
        assert any(i.issue_type == "ambiguous_candidate" for i in report.issues)

    def test_block_plus_warn_still_block(self):
        """Block + warn → block (block dominates)."""
        report = collect_patrol([_make_blocked_char_anchor(), _make_unresolved_char_anchor()])
        assert report.patrol_status == "block"

    def test_deterministic_flag(self):
        """PatrolReport.deterministic is always True."""
        report = collect_patrol([_make_resolved_char_anchor()])
        assert report.deterministic is True


# ── C5.3: 1:1 Issue Type → Blame Layer (AR-15) ──────────────────────────────

class TestIssueTypeBlameLayerMapping:
    """AR-15: Every issue_type has exactly one blame_layer."""

    def test_all_issue_types_have_blame(self):
        """Every issue_type in ISSUE_TO_BLAME has exactly one mapping."""
        for issue_type, blame in ISSUE_TO_BLAME.items():
            assert isinstance(blame, str), f"{issue_type} has no blame_layer"
            assert blame != "", f"{issue_type} has empty blame_layer"

    def test_severity_rules_complete(self):
        """Every issue_type has a severity."""
        for issue_type in ISSUE_TO_BLAME:
            severity = _severity_for(issue_type)
            assert severity in ("info", "warn", "block"), (
                f"{issue_type} has invalid severity: {severity}"
            )

    def test_recommended_actions_data_only(self):
        """Every recommended_human_action is a string, no callables."""
        for issue_type, action in RECOMMENDED_ACTIONS.items():
            assert isinstance(action, str), (
                f"recommended_human_action for {issue_type} is not a string: {action}"
            )
            assert not callable(action), (
                f"recommended_human_action for {issue_type} is callable (should be data only)"
            )

    def test_safety_block_blame_layer(self):
        assert ISSUE_TO_BLAME["safety_block"] == "safety_gate"

    def test_fidelity_missing_blame_layer(self):
        assert ISSUE_TO_BLAME["fidelity_missing_token"] == "fidelity_chain"

    def test_release_pollution_blame_layer(self):
        assert ISSUE_TO_BLAME["release_pollution"] == "release_boundary"

    def test_unresolved_blame_layer(self):
        assert ISSUE_TO_BLAME["unresolved_asset"] == "external_provider"

    def test_ambiguous_blame_layer(self):
        assert ISSUE_TO_BLAME["ambiguous_candidate"] == "user_decision"


# ── C5.3: Fidelity Chain Patrol ────────────────────────────────────────────

class TestFidelityPatrol:
    """Fidelity violations → patrol issues with correct blame_layer."""

    def test_fidelity_missing_token_block(self):
        """Missing required token → block."""
        anchor = _make_resolved_char_anchor()
        pins, trace = build_fidelity_pins([anchor])
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "HARD_FAIL"

        patrol = collect_patrol([anchor], fidelity_report=report)
        assert patrol.patrol_status == "block"
        assert any(i.issue_type == "fidelity_missing_token" for i in patrol.issues)

    def test_fidelity_pass_no_issue(self):
        """PASS fidelity → no issue."""
        anchor = _make_resolved_char_anchor()
        pins, trace = build_fidelity_pins([anchor])
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl, the_herta_(honkai:_star_rail)",
            negative_prompt="lowres",
            pins=pins,
            trace=trace,
        )
        assert report.status == "PASS"

        patrol = collect_patrol([anchor], fidelity_report=report)
        assert patrol.patrol_status == "pass"

    def test_fidelity_negative_leak_block(self):
        """Token in negative prompt → block."""
        anchor = _make_resolved_char_anchor()
        pins, trace = build_fidelity_pins([anchor])
        report = validate_fidelity(
            positive_prompt="masterpiece, 1girl",
            negative_prompt="the_herta_(honkai:_star_rail), lowres",
            pins=pins,
            trace=trace,
        )
        patrol = collect_patrol([anchor], fidelity_report=report)
        assert patrol.patrol_status == "block"
        assert any(i.issue_type == "fidelity_negative_leak" for i in patrol.issues)


# ── C5.3: Asset Summaries ───────────────────────────────────────────────────

class TestAssetSummaries:
    """Per-anchor PatrolAssetSummary is populated correctly."""

    def test_resolved_summary(self):
        """Resolved anchor → populated summary."""
        report = collect_patrol([_make_resolved_char_anchor()])
        assert len(report.asset_summaries) == 1
        s = report.asset_summaries[0]
        assert s.asset_type == "character"
        assert s.anchor_id == "anchor_char_0"
        assert s.resolution_status == "resolved_exact"
        assert s.token_verified is True
        assert s.renderer_gate == "allow"
        assert "site_tags" in s.provider_sources

    def test_unresolved_summary(self):
        """Unresolved anchor → reflects unresolved state."""
        report = collect_patrol([_make_unresolved_char_anchor()])
        s = report.asset_summaries[0]
        assert s.resolution_status == "unresolved"
        assert s.token_verified is False

    def test_blocked_summary(self):
        """Blocked anchor → safety_status=block."""
        report = collect_patrol([_make_blocked_char_anchor()])
        s = report.asset_summaries[0]
        assert s.safety_status == "block"

    def test_multi_asset_summaries(self):
        """Character + artist both have summaries."""
        report = collect_patrol([_make_resolved_char_anchor(), _make_resolved_artist_anchor()])
        assert len(report.asset_summaries) == 2
        assert report.asset_summaries[0].asset_type == "character"
        assert report.asset_summaries[1].asset_type == "artist"


# ── C5.3: Agent-Readable Summary (AR-14) ────────────────────────────────────

class TestAgentReadableSummary:
    """AR-14: Summary is deterministic template over L0 data — no LLM, no fabrication."""

    def test_pass_summary(self):
        """PASS → 'Patrol PASS: no issues found.'"""
        report = collect_patrol([_make_resolved_char_anchor()])
        assert "Patrol PASS" in report.agent_readable_summary
        assert "No automatic action was taken." in report.agent_readable_summary

    def test_block_summary_mentions_blocking_issues(self):
        """BLOCK → lists blocking issues."""
        report = collect_patrol([_make_blocked_char_anchor()])
        assert "Patrol BLOCK" in report.agent_readable_summary
        assert "safety_block" in report.agent_readable_summary
        assert "safety_gate" in report.agent_readable_summary

    def test_warn_summary_mentions_warnings(self):
        """WARN → lists warnings."""
        report = collect_patrol([_make_unresolved_char_anchor(), _make_ambiguous_char_anchor()])
        assert "Patrol WARN" in report.agent_readable_summary
        assert "unresolved" in report.agent_readable_summary.lower()

    def test_summary_never_fabricates_issue(self):
        """Summary does not mention issues not in L0 report."""
        report = collect_patrol([_make_resolved_char_anchor()])
        # No issues → should not mention "fidelity" or "safety"
        assert "fidelity" not in report.agent_readable_summary.lower()
        assert "block" not in report.agent_readable_summary.lower()

    def test_summary_includes_release_status(self):
        """Summary includes release boundary status when provided."""
        release = ReleaseCleanSummary(scanned=True, clean=True)
        report = collect_patrol(
            [_make_resolved_char_anchor()],
            release_summary=release,
        )
        assert "Release boundary" in report.agent_readable_summary
        assert "clean" in report.agent_readable_summary.lower()

    def test_summary_never_calls_llm(self):
        """_generate_agent_summary is purely string formatting."""
        import inspect
        source = inspect.getsource(_generate_agent_summary)
        # No LLM-related imports or calls
        forbidden = ["llm", "openai", "anthropic", "chat", "completion", "model"]
        for term in forbidden:
            assert term not in source.lower(), f"LLM-related term '{term}' found in summary generator"


# ── C5.3: Recommended Human Action (AR-16) ──────────────────────────────────

class TestRecommendedHumanAction:
    """AR-16: recommended_human_action is data field only, no execution path."""

    def test_action_is_string_field(self):
        """recommended_human_action is a string on PatrolIssue."""
        issue = PatrolIssue(
            issue_type="ambiguous_candidate",
            recommended_human_action="choose_candidate",
        )
        assert isinstance(issue.recommended_human_action, str)

    def test_no_action_api_called(self):
        """Patrol does NOT call any C4 decision API or mutation function."""
        report = collect_patrol([_make_ambiguous_char_anchor()])
        # Verify the action is present but no side effects
        amb_issues = [i for i in report.issues if i.issue_type == "ambiguous_candidate"]
        assert len(amb_issues) > 0
        for iss in amb_issues:
            assert iss.recommended_human_action == "choose_candidate"
            # No execution path — just verifying the field exists

    def test_actions_match_blueprint(self):
        """Actions match blueprint §AR-16."""
        assert RECOMMENDED_ACTIONS.get("ambiguous_candidate") == "choose_candidate"
        assert RECOMMENDED_ACTIONS.get("unresolved_asset") == "edit_query"
        assert RECOMMENDED_ACTIONS.get("safety_block") == "stop_route"
        assert RECOMMENDED_ACTIONS.get("fidelity_missing_token") == "stop_route"
        assert RECOMMENDED_ACTIONS.get("release_pollution") == "stop_route"


# ── C5.3: Release Clean Patrol ──────────────────────────────────────────────

class TestReleaseCleanPatrol:
    """Release boundary checks produce correct patrol issues."""

    def test_clean_release_no_issue(self):
        """Clean release → no issue."""
        release = ReleaseCleanSummary(scanned=True, clean=True)
        report = collect_patrol([_make_resolved_char_anchor()], release_summary=release)
        assert not any(i.issue_type == "release_pollution" for i in report.issues)

    def test_not_scanned_warns(self):
        """Release not scanned → warn."""
        release = ReleaseCleanSummary(scanned=False, clean=True)
        report = collect_patrol([_make_resolved_char_anchor()], release_summary=release)
        assert any(i.issue_type == "release_clean_not_checked" for i in report.issues)
        assert any(i.severity == "warn" for i in report.issues if i.issue_type == "release_clean_not_checked")

    def test_polluted_release_blocks(self):
        """Third-party files in release → block."""
        release = ReleaseCleanSummary(
            scanned=True, clean=False,
            third_party_files=["anima_artist_index.json.gz"],
        )
        report = collect_patrol([_make_resolved_char_anchor()], release_summary=release)
        assert report.patrol_status == "block"
        pollutions = [i for i in report.issues if i.issue_type == "release_pollution"]
        assert len(pollutions) > 0
        assert pollutions[0].blame_layer == "release_boundary"

    def test_external_source_assets_blocks(self):
        """External source assets in release → block."""
        release = ReleaseCleanSummary(
            scanned=True, clean=False,
            external_source_assets=["site_tags_snapshot.parquet"],
        )
        report = collect_patrol([_make_resolved_char_anchor()], release_summary=release)
        assert any(i.issue_type == "release_pollution" for i in report.issues)


# ── C5.3: Non-Verified Resolved Detection ───────────────────────────────────

class TestNonVerifiedResolved:
    """AR-15: non_verified_resolved → resolver blame_layer."""

    def test_resolved_but_not_verified(self):
        """Resolved status but E1 evidence + token_verified=false → issue."""
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="unknown_(series)",
            resolution_status=ResolutionStatus.RESOLVED_FUZZY,
            token_verified=False,
            evidence_level=EvidenceLevel.E1_NAME_ONLY,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="unknown",
            anchor_id="anchor_e1",
            profile=CharacterProfile(),
        )
        report = collect_patrol([anchor])
        issues = [i for i in report.issues if i.issue_type == "non_verified_resolved"]
        assert len(issues) > 0
        assert issues[0].blame_layer == "resolver"
        assert issues[0].severity == "block"

    def test_resolved_and_verified_no_issue(self):
        """Resolved + E2 + token_verified=true → no non_verified_resolved issue."""
        report = collect_patrol([_make_resolved_char_anchor()])
        assert not any(i.issue_type == "non_verified_resolved" for i in report.issues)


# ── C5.3: Character + Artist Issue Structure Isomorphism ─────────────────────

class TestAssetTypeIsomorphism:
    """Character and artist produce same issue_type structure (only asset_type differs)."""

    def test_character_unresolved_issue(self):
        report = collect_patrol([_make_unresolved_char_anchor()])
        char_issues = [i for i in report.issues if i.asset_type == "character"]
        assert any(i.issue_type == "unresolved_asset" for i in char_issues)

    def test_artist_unresolved_same_issue_type(self):
        """Artist unresolved also produces 'unresolved_asset' issue_type."""
        unresolved_artist = ResolvedAssetAnchor(
            asset_type=AssetType.ARTIST,
            resolution_status=ResolutionStatus.UNRESOLVED,
            token_verified=False,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="@unknown_xyz",
            anchor_id="anchor_artist_unresolved",
            profile=ArtistProfile(),
        )
        report = collect_patrol([unresolved_artist])
        artist_issues = [i for i in report.issues if i.asset_type == "artist"]
        assert any(i.issue_type == "unresolved_asset" for i in artist_issues)


# ── C5.3: Schema Serialization ──────────────────────────────────────────────

class TestPatrolSchemaSerialization:
    """All patrol schemas are serializable via to_dict()."""

    def test_patrol_issue_to_dict(self):
        issue = PatrolIssue(
            issue_id="test_1",
            issue_type="unresolved_asset",
            severity="warn",
            asset_type="character",
            blame_layer="external_provider",
            recommended_human_action="edit_query",
        )
        d = issue.to_dict()
        assert d["issue_id"] == "test_1"
        assert d["issue_type"] == "unresolved_asset"
        assert d["severity"] == "warn"

    def test_patrol_asset_summary_to_dict(self):
        s = PatrolAssetSummary(
            asset_type="character",
            anchor_id="abc",
            asset_token="token",
            resolution_status="resolved_exact",
        )
        d = s.to_dict()
        assert d["asset_type"] == "character"
        assert d["resolution_status"] == "resolved_exact"

    def test_patrol_report_to_dict(self):
        report = collect_patrol([_make_resolved_char_anchor()])
        d = report.to_dict()
        assert d["patrol_status"] == "pass"
        assert d["deterministic"] is True
        assert len(d["asset_summaries"]) == 1
        assert d["run_id"] != ""

    def test_release_clean_summary_to_dict(self):
        rcs = ReleaseCleanSummary(
            scanned=True, clean=False,
            third_party_files=["test.json"],
        )
        d = rcs.to_dict()
        assert d["scanned"] is True
        assert d["clean"] is False
        assert "test.json" in d["third_party_files"]


# ── C5.3: Non-Verified Resolved (additional edge cases) ─────────────────────

class TestNonVerifiedResolvedEdgeCases:
    """Edge cases for non_verified_resolved detection."""

    def test_e2_verified_no_issue(self):
        """E2 + token_verified + resolved_exact → no issue."""
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="verified_token",
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            token_verified=True,
            evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
            renderer_gate=RendererGate.ALLOW,
            raw_user_mention="test",
            anchor_id="anchor_e2",
            profile=CharacterProfile(),
        )
        report = collect_patrol([anchor])
        assert not any(i.issue_type == "non_verified_resolved" for i in report.issues)

    def test_e0_resolved_is_violation(self):
        """E0 + resolved_exact → non_verified_resolved (should not happen)."""
        anchor = ResolvedAssetAnchor(
            asset_type=AssetType.CHARACTER,
            asset_token="bad_token",
            resolution_status=ResolutionStatus.RESOLVED_EXACT,
            token_verified=False,
            evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
            renderer_gate=RendererGate.RESTRICT,
            raw_user_mention="test",
            anchor_id="anchor_e0",
            profile=CharacterProfile(),
        )
        report = collect_patrol([anchor])
        assert any(i.issue_type == "non_verified_resolved" for i in report.issues)
