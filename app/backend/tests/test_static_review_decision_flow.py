"""StaticReviewService — 决策流程单元测试

蓝图 15.4 验收标准:
  - yes 调用应用器
  - no 不调用应用器
  - other 调用应用器并保存 human_edited_ops
  - yes/other 后其余 pending proposal → stale
  - stale proposal 不允许再次决策
  - 应用器不裸改 DB
"""

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call

from src.models.static_review import (
    StaticReviewSession,
    ReviewProposalRecord,
)
from src.services.static_review_service import StaticReviewService


# ── Helpers ──────────────────────────────────────────────────────────

def _make_mock_session(
    session_id: str = "sr_test_d1",
    run_id: str = "run_dec_001",
    pack_hash: str = "sha256:dec_test_hash",
    proposals: list | None = None,
) -> MagicMock:
    """构造 mock StaticReviewSession (不含 spec 避免 Column descriptor 干扰)。"""
    s = MagicMock()
    s.id = session_id
    s.run_id = run_id
    s.pack_hash = pack_hash
    s.status = "reviewed"
    s.proposals = proposals or []
    s.lint_failures = []
    return s


def _make_mock_proposal(
    record_id: str = "rpr_001",
    proposal_id: str = "P1",
    finding_id: str = "F1",
    decision: str = "pending",
) -> MagicMock:
    """构造 mock ReviewProposalRecord (不含 spec 避免 Column descriptor 干扰)。"""
    r = MagicMock()
    r.id = record_id
    r.finding = {
        "finding_id": finding_id,
        "severity": "P0",
        "dimension": "param_validity",
        "claim": "test finding",
        "evidence_refs": ["ev_steps"],
    }
    r.proposal = {
        "proposal_id": proposal_id,
        "finding_id": finding_id,
        "ops": [
            {
                "op": "replace",
                "target": "param_sheet/anima_base/steps",
                "old_value": 150,
                "new_value": 36,
            }
        ],
        "rationale": "clamp steps",
        "expected_effect": "valid range",
        "evidence_refs": ["ev_steps"],
    }
    r.decision = decision
    r.human_edited_ops = None
    r.decided_by = None
    r.decided_at = None
    r.applied_run_id = None
    return r


def _make_mock_pack_builder() -> MagicMock:
    """构造 mock InspectionContextPackBuilder。"""
    from src.schemas.static_review_ir import InspectionContextPack
    pack = InspectionContextPack(
        run_id="run_dec_001",
        pack_hash="sha256:dec_test_hash",
        run_meta=[],
        param_sheet=[],
        node_chain=[],
        physical_assets=[],
        runtime_env=[],
        evidence_index={},
        target_index={"param_sheet/anima_base/steps": 150},
        token_budget={"max_chars": 32000},
    )
    builder = MagicMock()
    builder.build.return_value = pack
    return builder


# ── Test: decision=yes ───────────────────────────────────────────────

class TestDecideYes:
    """decision=yes 测试。"""

    @patch("src.services.static_review_service.db")
    def test_yes_calls_apply_service(self, mock_db: MagicMock):
        """yes → apply_service.apply_ops 被调用。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal(
            session_id="sr_test_d1",
            proposal_id="P1",
            decision="yes",
            apply_service=mock_apply,
        )

        mock_apply.apply_ops.assert_called_once()
        call_args = mock_apply.apply_ops.call_args
        assert call_args[1]["run_id"] == "run_dec_001"
        assert call_args[1]["prepare_rerun"] is False
        # G13: apply_ops 接收的必须是 proposal 的原始 ops, 不是裸改 DB
        assert call_args[1]["ops"] == proposal.proposal["ops"], (
            "G13 FAIL: apply_ops must receive proposal.proposal['ops'] exactly"
        )
        assert call_args[1]["pack_hash"] == "sha256:dec_test_hash"

    @patch("src.services.static_review_service.db")
    def test_yes_marks_approved(self, mock_db: MagicMock):
        """yes → proposal.decision=approved。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "yes", apply_service=mock_apply)

        assert proposal.decision == "approved"
        assert proposal.decided_at is not None

    @patch("src.services.static_review_service.db")
    def test_yes_stales_other_pending(self, mock_db: MagicMock):
        """yes → 其余 pending proposal → stale。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="pending")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "yes", apply_service=mock_apply)

        assert p1.decision == "approved"
        assert p2.decision == "stale", f"expected stale, got {p2.decision}"


# ── Test: decision=no ────────────────────────────────────────────────

class TestDecideNo:
    """decision=no 测试。"""

    @patch("src.services.static_review_service.db")
    def test_no_does_not_call_apply_service(self, mock_db: MagicMock):
        """no → apply_service 不调用。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal(
            session_id="sr_test_d1",
            proposal_id="P1",
            decision="no",
            decided_by="test_user",
            apply_service=None,
        )

        # G14: no 决策仅记录无副作用, apply_service 绝不调用
        mock_apply.apply_ops.assert_not_called()

    @patch("src.services.static_review_service.db")
    def test_no_marks_rejected(self, mock_db: MagicMock):
        """no → proposal.decision=rejected。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "no")

        assert proposal.decision == "rejected"
        assert proposal.decided_at is not None

    @patch("src.services.static_review_service.db")
    def test_no_does_not_stale_others(self, mock_db: MagicMock):
        """no 不影响其余 pending proposal。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="pending")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "no")

        assert p2.decision == "pending", f"no should not stale others, got {p2.decision}"


# ── Test: decision=other ─────────────────────────────────────────────

class TestDecideOther:
    """decision=other 测试。"""

    @patch("src.services.static_review_service.db")
    def test_other_requires_edited_ops(self, mock_db: MagicMock):
        """other 未传 edited_ops → ValueError。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        with pytest.raises(ValueError, match="edited_ops"):
            svc.decide_proposal("sr_test_d1", "P1", "other", edited_ops=None, apply_service=mock_apply)

    @patch("src.services.static_review_service.db")
    def test_other_saves_human_edited_ops(self, mock_db: MagicMock):
        """other → human_edited_ops 持久化。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}
        ]

        svc.decide_proposal("sr_test_d1", "P1", "other", edited_ops=edited, apply_service=mock_apply)

        assert proposal.decision == "edited"
        assert proposal.human_edited_ops == edited

    @patch("src.services.static_review_service.db")
    def test_other_calls_apply_service(self, mock_db: MagicMock):
        """other → apply_service.apply_ops 被调用。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}
        ]

        svc.decide_proposal("sr_test_d1", "P1", "other", edited_ops=edited, apply_service=mock_apply)

        mock_apply.apply_ops.assert_called_once()

    @patch("src.services.static_review_service.db")
    def test_other_invalid_target_prefix(self, mock_db: MagicMock):
        """other 的 edited_ops target 不在允许前缀 → ValueError。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        # 需要 pack 包含 target_index 所以不会先触发 target_not_found
        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "workflow_json/bad_target", "old_value": 1, "new_value": 2}
        ]

        with pytest.raises(ValueError, match="Invalid target prefix"):
            svc.decide_proposal("sr_test_d1", "P1", "other", edited_ops=edited, apply_service=mock_apply)

    @patch("src.services.static_review_service.db")
    def test_other_stales_remaining_pending(self, mock_db: MagicMock):
        """other 后其余 pending → stale。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="pending")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}
        ]

        svc.decide_proposal("sr_test_d1", "P1", "other", edited_ops=edited, apply_service=mock_apply)

        assert p1.decision == "edited"
        assert p2.decision == "stale"


# ── Test: stale 锁定 ─────────────────────────────────────────────────

class TestStaleLock:
    """stale proposal 锁定。"""

    @patch("src.services.static_review_service.db")
    def test_stale_proposal_cannot_decide(self, mock_db: MagicMock):
        """已 stale proposal → ValueError。"""
        proposal = _make_mock_proposal(decision="stale")
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        with pytest.raises(ValueError, match="already decided"):
            svc.decide_proposal("sr_test_d1", "P1", "yes")

    @patch("src.services.static_review_service.db")
    def test_approved_proposal_cannot_decide(self, mock_db: MagicMock):
        """已 approved proposal → ValueError。"""
        proposal = _make_mock_proposal(decision="approved")
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        with pytest.raises(ValueError, match="already decided"):
            svc.decide_proposal("sr_test_d1", "P1", "no")

    @patch("src.services.static_review_service.db")
    def test_no_persists_decided_by_and_at(self, mock_db: MagicMock):
        """G14: no → decided_by 持久化, decided_at 有效 UTC。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "no", decided_by="test_user")

        assert proposal.decided_by == "test_user", "G14 FAIL: decided_by should be persisted"
        assert proposal.decided_at is not None, "G14 FAIL: decided_at should be set"
        # 验证 decided_at 是 datetime 对象 (不是字符串)
        from datetime import datetime as dt
        assert isinstance(proposal.decided_at, dt), "G14 FAIL: decided_at should be datetime"


# ── Test: G15 apply_ops receives edited_ops ──────────────────────────

class TestG15EditedOpsApply:
    """G15: other 决策 → apply_service 收到的是 edited_ops 而非原始 ops。"""

    @patch("src.services.static_review_service.db")
    def test_apply_ops_receives_edited_ops_not_original(self, mock_db: MagicMock):
        """G15: apply_ops 的第一个位置参数必须是 edited_ops, 不是 proposal.ops。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps",
             "old_value": 150, "new_value": 42}
        ]

        svc.decide_proposal(
            session_id="sr_test_d1",
            proposal_id="P1",
            decision="other",
            edited_ops=edited,
            apply_service=mock_apply,
        )

        # 验证 apply_ops 被调用
        mock_apply.apply_ops.assert_called_once()
        call_args = mock_apply.apply_ops.call_args

        # G15: 传给 apply_ops 的 ops 必须是 edited_ops (human-edited)
        assert call_args[1]["ops"] == edited, (
            "G15 FAIL: apply_ops must receive edited_ops, not original proposal.ops"
        )
        # 确认不是原始 proposal.ops
        assert call_args[1]["ops"] != proposal.proposal["ops"], (
            "G15 FAIL: apply_ops should NOT receive original proposal.ops for other decision"
        )
        # 确认 human_edited_ops 持久化
        assert proposal.human_edited_ops == edited, "G15 FAIL: human_edited_ops must be persisted"


# ── Test: pack_hash 防漂移 ──────────────────────────────────────────

class TestPackHashAntiDrift:
    """pack_hash 防漂移: yes/other 决策时重建 pack 验证 hash 一致性。"""

    @patch("src.services.static_review_service.db")
    def test_yes_rejects_hash_mismatch(self, mock_db: MagicMock):
        """yes 决策: pack_hash 不一致 → ValueError。"""
        proposal = _make_mock_proposal()
        # session 存的是旧 hash
        session = _make_mock_session(pack_hash="sha256:old_hash", proposals=[proposal])
        mock_db.session.get.return_value = session

        # pack_builder 返回不同 hash 的 pack
        mock_builder = MagicMock()
        from src.schemas.static_review_ir import InspectionContextPack
        pack_new = InspectionContextPack(
            run_id="run_dec_001",
            pack_hash="sha256:new_hash",
            run_meta=[], param_sheet=[], node_chain=[],
            physical_assets=[], runtime_env=[],
            evidence_index={}, target_index={"param_sheet/anima_base/steps": 150},
            token_budget={"max_chars": 32000},
        )
        mock_builder.build.return_value = pack_new

        svc = StaticReviewService(pack_builder=mock_builder)

        with pytest.raises(ValueError, match="pack_hash mismatch"):
            svc.decide_proposal("sr_test_d1", "P1", "yes", apply_service=MagicMock())

    @patch("src.services.static_review_service.db")
    def test_other_rejects_hash_mismatch(self, mock_db: MagicMock):
        """other 决策: pack_hash 不一致 → ValueError。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(pack_hash="sha256:old_hash", proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = MagicMock()
        from src.schemas.static_review_ir import InspectionContextPack
        pack_new = InspectionContextPack(
            run_id="run_dec_001",
            pack_hash="sha256:new_hash",
            run_meta=[], param_sheet=[], node_chain=[],
            physical_assets=[], runtime_env=[],
            evidence_index={}, target_index={},
            token_budget={"max_chars": 32000},
        )
        mock_builder.build.return_value = pack_new

        svc = StaticReviewService(pack_builder=mock_builder)
        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps",
             "old_value": 150, "new_value": 42}
        ]

        with pytest.raises(ValueError, match="pack_hash mismatch"):
            svc.decide_proposal("sr_test_d1", "P1", "other",
                              edited_ops=edited, apply_service=MagicMock())

    @patch("src.services.static_review_service.db")
    def test_yes_proceeds_when_hash_matches(self, mock_db: MagicMock):
        """yes 决策: pack_hash 一致 → 正常执行。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        # 不应抛异常
        svc.decide_proposal("sr_test_d1", "P1", "yes", apply_service=mock_apply)
        mock_apply.apply_ops.assert_called_once()


# ── Test: Session 全部终态后自动 close ──────────────────────────────

class TestSessionAutoClose:
    """session 所有 proposal 终态 (非 pending) 后自动 close。"""

    @patch("src.services.static_review_service.db")
    def test_yes_stales_all_session_closes(self, mock_db: MagicMock):
        """yes 后其余 stale，全部终态 → session.status='closed'。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="pending")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        p2.finding = {**p2.finding, "finding_id": "F2"}
        p2.proposal = {**p2.proposal, "proposal_id": "P2", "finding_id": "F2"}
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "yes", apply_service=MagicMock())

        assert p1.decision == "approved"
        assert p2.decision == "stale"
        assert session.status == "closed", (
            f"session should close when all proposals terminal, got status={session.status}"
        )

    @patch("src.services.static_review_service.db")
    def test_no_last_pending_session_closes(self, mock_db: MagicMock):
        """no 拒绝最后一个 pending，全部终态 → session.status='closed'。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="rejected")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        p2.finding = {**p2.finding, "finding_id": "F2"}
        p2.proposal = {**p2.proposal, "proposal_id": "P2", "finding_id": "F2"}
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P2", "no")

        assert p2.decision == "rejected"
        assert session.status == "closed", (
            f"session should close after last pending rejected, got status={session.status}"
        )

    @patch("src.services.static_review_service.db")
    def test_session_stays_reviewed_when_pending_remain(self, mock_db: MagicMock):
        """仍有 pending proposal → session 不关闭。"""
        p1 = _make_mock_proposal(record_id="rpr_001", proposal_id="P1", decision="pending")
        p2 = _make_mock_proposal(record_id="rpr_002", proposal_id="P2", decision="pending")
        p2.finding = {**p2.finding, "finding_id": "F2"}
        p2.proposal = {**p2.proposal, "proposal_id": "P2", "finding_id": "F2"}
        session = _make_mock_session(proposals=[p1, p2])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        svc.decide_proposal("sr_test_d1", "P1", "no")

        assert p1.decision == "rejected"
        assert p2.decision == "pending"
        assert session.status == "reviewed", (
            f"session should stay reviewed when proposals pending, got {session.status}"
        )

    @patch("src.services.static_review_service.db")
    def test_empty_proposals_session_does_not_close(self, mock_db: MagicMock):
        """空 proposal 列表 session 不触发 close (边界)。"""
        session = _make_mock_session(proposals=[])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        # 对空 session 做决定会抛 ValueError (proposal not found)
        with pytest.raises(ValueError, match="Proposal not found"):
            svc.decide_proposal("sr_test_d1", "P1", "no")
        # session 状态不应被改动
        assert session.status == "reviewed"


# ── Test: other 编辑 old_value 深度比较 ──────────────────────────────

class TestOtherEditedOpsValidation:
    """other 决策: edited_ops 的 old_value 必须匹配当前 pack 的 target_index。"""

    @patch("src.services.static_review_service.db")
    def test_other_old_value_mismatch_raises(self, mock_db: MagicMock):
        """other 的 edited_ops old_value 与 pack.target_index 不一致 → ValueError。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()  # target_index = {"param_sheet/anima_base/steps": 150}
        svc = StaticReviewService(pack_builder=mock_builder)

        # edited_ops 的 old_value=999 与 target_index 中的 150 不匹配
        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps",
             "old_value": 999, "new_value": 36}
        ]

        with pytest.raises(ValueError, match="old_value mismatch"):
            svc.decide_proposal("sr_test_d1", "P1", "other",
                              edited_ops=edited, apply_service=MagicMock())

    @patch("src.services.static_review_service.db")
    def test_other_target_not_in_index_raises(self, mock_db: MagicMock):
        """other 的 edited_ops target 不在 pack.target_index → ValueError。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/unknown_schema/field_x",
             "old_value": 1, "new_value": 2}
        ]

        with pytest.raises(ValueError, match="target not found"):
            svc.decide_proposal("sr_test_d1", "P1", "other",
                              edited_ops=edited, apply_service=MagicMock())

    @patch("src.services.static_review_service.db")
    def test_other_passes_with_correct_old_value(self, mock_db: MagicMock):
        """other 的 edited_ops old_value 正确匹配 → 正常执行。"""
        proposal = _make_mock_proposal()
        session = _make_mock_session(proposals=[proposal])
        mock_db.session.get.return_value = session

        mock_builder = _make_mock_pack_builder()
        mock_apply = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        edited = [
            {"op": "replace", "target": "param_sheet/anima_base/steps",
             "old_value": 150, "new_value": 36}
        ]

        svc.decide_proposal("sr_test_d1", "P1", "other",
                          edited_ops=edited, apply_service=mock_apply)

        mock_apply.apply_ops.assert_called_once()
        assert proposal.decision == "edited"
        assert proposal.human_edited_ops == edited
