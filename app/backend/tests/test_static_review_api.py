"""StaticReview API 集成测试

蓝图 Step 6 验收标准:
  - POST /api/reviews/static/ 成功
  - GET /api/reviews/static//<session_id> 200/404
  - POST decide yes/no/other 各路径
  - stale proposal 拒绝决策
"""

import json as _json
import pytest
from unittest.mock import MagicMock, patch

from src.schemas.static_review import StaticReviewSessionDTO


# ── Fixtures ─────────────────────────────────────────────────────────


def _make_mock_service() -> MagicMock:
    """构造 mock StaticReviewService。"""
    svc = MagicMock()

    # create_review 返回合法 DTO
    svc.create_review.return_value = StaticReviewSessionDTO(
        session_id="sr_api_001",
        run_id="run_api_001",
        pack_hash="sha256:api_test_hash",
        status="reviewed",
        findings=[
            {"finding_id": "F1", "severity": "P0", "dimension": "param_validity",
             "claim": "steps=150", "evidence_refs": ["ev_steps"]}
        ],
        proposals=[
            {"proposal_id": "P1", "finding_id": "F1",
             "ops": [{"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}],
             "rationale": "fix", "expected_effect": "valid", "evidence_refs": ["ev_steps"],
             "decision": "pending"}
        ],
        lint_failures=[],
    )

    # get_review
    svc.get_review.return_value = StaticReviewSessionDTO(
        session_id="sr_api_001",
        run_id="run_api_001",
        pack_hash="sha256:api_test_hash",
        status="reviewed",
        findings=[],
        proposals=[],
        lint_failures=[],
    )

    # decide_proposal
    svc.decide_proposal.return_value = StaticReviewSessionDTO(
        session_id="sr_api_001",
        run_id="run_api_001",
        pack_hash="sha256:api_test_hash",
        status="reviewed",
        findings=[],
        proposals=[],
        lint_failures=[],
    )

    return svc


def _make_mock_apply_service() -> MagicMock:
    """构造 mock StaticReviewApplicationService。"""
    svc = MagicMock()
    svc.apply_ops.return_value = MagicMock(success=True, applied_count=1, errors=[])
    return svc


# ── Tests ────────────────────────────────────────────────────────────


class TestCreateReviewAPI:
    """POST /api/reviews/static/"""

    @patch("src.api.core.static_review_routes._get_service")
    def test_post_creates_review_success(self, mock_get_svc: MagicMock, client):
        """正常请求 → 200 + DTO。"""
        mock_get_svc.return_value = _make_mock_service()

        resp = client.post(
            "/api/reviews/static/",
            data=_json.dumps({"run_id": "run_api_001", "pack_mode": "standard"}),
            content_type="application/json",
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["message"] == "success"
        assert data["data"]["session_id"] == "sr_api_001"
        assert data["data"]["status"] == "reviewed"

    def test_post_missing_run_id(self, client):
        """缺少 run_id → 400。"""
        resp = client.post(
            "/api/reviews/static/",
            data=_json.dumps({}),
            content_type="application/json",
        )
        assert resp.status_code == 400

    def test_post_invalid_json(self, client):
        """非法 JSON → 400。"""
        resp = client.post(
            "/api/reviews/static/",
            data="not json",
            content_type="application/json",
        )
        assert resp.status_code == 400

    @patch("src.api.core.static_review_routes._get_service")
    def test_post_run_not_found(self, mock_get_svc: MagicMock, client):
        """run 不存在 → 400。"""
        svc = _make_mock_service()
        svc.create_review.side_effect = ValueError("WorkflowRun not found: run_bad")
        mock_get_svc.return_value = svc

        resp = client.post(
            "/api/reviews/static/",
            data=_json.dumps({"run_id": "run_bad"}),
            content_type="application/json",
        )
        assert resp.status_code == 400

    @patch("src.api.core.static_review_routes._get_service")
    def test_post_lint_failed_status(self, mock_get_svc: MagicMock, client):
        """mock lint_failed → 200 + status=lint_failed。"""
        svc = _make_mock_service()
        svc.create_review.return_value = StaticReviewSessionDTO(
            session_id="sr_lint_fail",
            run_id="run_api_001",
            pack_hash="sha256:api_test_hash",
            status="lint_failed",
            findings=[],
            proposals=[],
            lint_failures=[
                {"code": "EVIDENCE_NOT_FOUND", "message": "evidence not found", "pointer": "findings/F1/evidence_refs"}
            ],
        )
        mock_get_svc.return_value = svc

        resp = client.post(
            "/api/reviews/static/",
            data=_json.dumps({"run_id": "run_api_001"}),
            content_type="application/json",
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["data"]["status"] == "lint_failed"
        assert len(data["data"]["lint_failures"]) == 1
        assert data["data"]["lint_failures"][0]["code"] == "EVIDENCE_NOT_FOUND"


class TestGetReviewAPI:
    """GET /api/reviews/static//<session_id>"""

    @patch("src.api.core.static_review_routes._get_service")
    def test_get_returns_session(self, mock_get_svc: MagicMock, client):
        """正常查询 → 200 + DTO。"""
        mock_get_svc.return_value = _make_mock_service()

        resp = client.get("/api/reviews/static/sr_api_001")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["data"]["session_id"] == "sr_api_001"

    @patch("src.api.core.static_review_routes._get_service")
    def test_get_not_found(self, mock_get_svc: MagicMock, client):
        """session 不存在 → 404。"""
        svc = MagicMock()
        svc.get_review.return_value = None
        mock_get_svc.return_value = svc

        resp = client.get("/api/reviews/static/sr_nonexistent")
        assert resp.status_code == 404


class TestDecideProposalAPI:
    """POST /api/reviews/static//<session_id>/proposals/<pid>/decide"""

    @patch("src.api.core.static_review_routes._get_service")
    @patch("src.api.core.static_review_routes._get_apply_service")
    def test_decide_yes(self, mock_get_apply: MagicMock, mock_get_svc: MagicMock, client):
        """decision=yes → 200。"""
        mock_get_svc.return_value = _make_mock_service()
        mock_get_apply.return_value = _make_mock_apply_service()

        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({"decision": "yes"}),
            content_type="application/json",
        )
        assert resp.status_code == 200

    @patch("src.api.core.static_review_routes._get_service")
    def test_decide_no(self, mock_get_svc: MagicMock, client):
        """decision=no → 200。"""
        mock_get_svc.return_value = _make_mock_service()

        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({"decision": "no"}),
            content_type="application/json",
        )
        assert resp.status_code == 200

    @patch("src.api.core.static_review_routes._get_service")
    @patch("src.api.core.static_review_routes._get_apply_service")
    def test_decide_other(self, mock_get_apply: MagicMock, mock_get_svc: MagicMock, client):
        """decision=other + edited_ops → 200。"""
        mock_get_svc.return_value = _make_mock_service()
        mock_get_apply.return_value = _make_mock_apply_service()

        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({
                "decision": "other",
                "edited_ops": [
                    {"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}
                ],
                "decided_by": "test_user",
            }),
            content_type="application/json",
        )
        assert resp.status_code == 200

    def test_decide_other_missing_ops(self, client):
        """decision=other 无 edited_ops → 400。"""
        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({"decision": "other"}),
            content_type="application/json",
        )
        assert resp.status_code == 400

    @patch("src.api.core.static_review_routes._get_service")
    def test_decide_stale_proposal(self, mock_get_svc: MagicMock, client):
        """对已决策 proposal 再次决策 → 400。"""
        svc = _make_mock_service()
        svc.decide_proposal.side_effect = ValueError("Proposal P1 already decided: approved")
        mock_get_svc.return_value = svc

        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({"decision": "no"}),
            content_type="application/json",
        )
        assert resp.status_code == 400

    def test_decide_invalid_decision(self, client):
        """非法 decision 值 → 400。"""
        resp = client.post(
            "/api/reviews/static/sr_api_001/proposals/P1/decide",
            data=_json.dumps({"decision": "invalid_value"}),
            content_type="application/json",
        )
        assert resp.status_code == 400
