"""StaticReviewService 单元测试

蓝图 15.3 验收标准:
  - create_review 成功路径
  - create_review lint_failed 路径
  - raw_llm_output 持久化
  - pack_snapshot 持久化
  - proposal 一条一行持久化
  - ReviewLintFailure 持久化
  - linter fail 不重试
  - linter fail 不 fallback
"""

import json as _json
import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch, PropertyMock

from src.schemas.static_review_ir import (
    InspectionContextPack,
    EvidenceFact,
    ReviewProposalIR,
    ReviewFinding,
    ReviewOp,
    ReviewProposal,
)
from src.models.static_review import (
    StaticReviewSession,
    ReviewProposalRecord,
    ReviewLintFailure,
)
from src.services.static_review_service import StaticReviewService
from src.services.proposal_linter import ProposalLinter, LintResult, LintFailure


# ── Helpers ──────────────────────────────────────────────────────────

def _make_pack(run_id: str = "run_svc_001") -> InspectionContextPack:
    """构造最小合法 InspectionContextPack。"""
    evidence: dict[str, EvidenceFact] = {
        "ev_steps": EvidenceFact(
            evidence_id="ev_steps",
            section="param_sheet",
            target_path="param_sheet/anima_base/steps",
            fact={"schema_id": "anima_base", "field": "steps", "value": 150},
        ),
    }
    return InspectionContextPack(
        run_id=run_id,
        pack_hash="sha256:svc_test_hash",
        run_meta=[],
        param_sheet=[evidence["ev_steps"]],
        node_chain=[],
        physical_assets=[],
        runtime_env=[],
        evidence_index={k: v for k, v in evidence.items()},
        target_index={"param_sheet/anima_base/steps": 150},
        token_budget={"max_chars": 32000},
    )


def _make_valid_llm_output(run_id: str = "run_svc_001") -> dict:
    """构造合法 LLM 输出。"""
    return {
        "run_id": run_id,
        "pack_hash": "sha256:svc_test_hash",
        "findings": [
            {
                "finding_id": "F1",
                "severity": "P0",
                "dimension": "param_validity",
                "claim": "steps=150 exceeds max=80",
                "evidence_refs": ["ev_steps"],
            }
        ],
        "proposals": [
            {
                "proposal_id": "P1",
                "finding_id": "F1",
                "ops": [
                    {
                        "op": "replace",
                        "target": "param_sheet/anima_base/steps",
                        "old_value": 150,
                        "new_value": 36,
                    }
                ],
                "rationale": "Clamp steps",
                "expected_effect": "steps in valid range",
                "evidence_refs": ["ev_steps"],
            }
        ],
    }


def _make_invalid_llm_output(run_id: str = "run_svc_001") -> dict:
    """构造非法 LLM 输出 (evidence_refs 指向不存在 ID)。"""
    return {
        "run_id": run_id,
        "pack_hash": "sha256:svc_test_hash",
        "findings": [
            {
                "finding_id": "F1",
                "severity": "P0",
                "dimension": "param_validity",
                "claim": "bad",
            }
        ],
        "proposals": [],
    }


# ── Tests ────────────────────────────────────────────────────────────

class TestCreateReviewSuccess:
    """create_review 成功路径。"""

    @patch("src.services.static_review_service.db")
    def test_create_review_reviewed_status(self, mock_db: MagicMock):
        """mock LLM 返回合法 JSON → status=reviewed, findings/proposals 非空。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        # mock LLM call
        with patch.object(svc, "_call_reviewer_llm", return_value=_make_valid_llm_output()):
            # mock db session
            mock_session = MagicMock()
            mock_db.session = mock_session

            dto = svc.create_review("run_svc_001", pack_mode="standard")

            assert dto.status == "reviewed"
            assert len(dto.findings) == 1
            assert len(dto.proposals) == 1
            assert dto.findings[0]["finding_id"] == "F1"
            assert dto.proposals[0]["proposal_id"] == "P1"

    @patch("src.services.static_review_service.db")
    def test_create_review_persists_session(self, mock_db: MagicMock):
        """验证 StaticReviewSession 被持久化 (session.add 被调用)。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=_make_valid_llm_output()):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            # 验证 add 至少被调用 (session + proposals)
            add_calls = mock_session.add.call_args_list
            assert len(add_calls) >= 2, f"expected >=2 add calls, got {len(add_calls)}"

    @patch("src.services.static_review_service.db")
    def test_create_review_pack_snapshot_persisted(self, mock_db: MagicMock):
        """验证 pack_snapshot 被完整持久化到 session。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=_make_valid_llm_output()):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            # 检查 add 的第一个参数 (session) 的 pack_snapshot
            session_arg = mock_session.add.call_args_list[0][0][0]
            snapshot = session_arg.pack_snapshot
            assert isinstance(snapshot, dict)
            assert snapshot["run_id"] == "run_svc_001"

    @patch("src.services.static_review_service.db")
    def test_create_review_raw_llm_output_persisted(self, mock_db: MagicMock):
        """验证 raw_llm_output 被写入 session。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)
        valid_output = _make_valid_llm_output()

        with patch.object(svc, "_call_reviewer_llm", return_value=valid_output):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            # 检查 raw_llm_output 被设置
            session_arg = mock_session.add.call_args_list[0][0][0]
            assert session_arg.raw_llm_output == valid_output

    @patch("src.services.static_review_service.db")
    def test_create_review_proposals_per_record(self, mock_db: MagicMock):
        """验证多条 proposal 各自一行 ReviewProposalRecord。"""
        pack = _make_pack()
        # 添加第二个 evidence + target
        pack.evidence_index["ev_cfg"] = EvidenceFact(
            evidence_id="ev_cfg",
            section="param_sheet",
            target_path="param_sheet/anima_base/cfg",
            fact={"schema_id": "anima_base", "field": "cfg", "value": 30},
        )
        pack.target_index["param_sheet/anima_base/cfg"] = 30

        output = {
            "run_id": "run_svc_001",
            "pack_hash": "sha256:svc_test_hash",
            "findings": [
                {
                    "finding_id": "F1",
                    "severity": "P0",
                    "dimension": "param_validity",
                    "claim": "steps=150",
                    "evidence_refs": ["ev_steps"],
                },
                {
                    "finding_id": "F2",
                    "severity": "P1",
                    "dimension": "param_coherence",
                    "claim": "cfg=30",
                    "evidence_refs": ["ev_cfg"],
                },
            ],
            "proposals": [
                {
                    "proposal_id": "P1",
                    "finding_id": "F1",
                    "ops": [{"op": "replace", "target": "param_sheet/anima_base/steps", "old_value": 150, "new_value": 36}],
                    "rationale": "fix steps",
                    "expected_effect": "valid",
                    "evidence_refs": ["ev_steps"],
                },
                {
                    "proposal_id": "P2",
                    "finding_id": "F2",
                    "ops": [{"op": "replace", "target": "param_sheet/anima_base/cfg", "old_value": 30, "new_value": 7}],
                    "rationale": "fix cfg",
                    "expected_effect": "valid",
                    "evidence_refs": ["ev_cfg"],
                },
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=output):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            # 验证 proposal records 被添加 (session + 2 proposals)
            add_calls = mock_session.add.call_args_list
            proposal_adds = [
                c for c in add_calls
                if isinstance(c[0][0], ReviewProposalRecord)
            ]
            assert len(proposal_adds) == 2, f"expected 2 proposal records, got {len(proposal_adds)}"


class TestCreateReviewLintFailed:
    """create_review lint_failed 路径。"""

    @patch("src.services.static_review_service.db")
    def test_create_review_lint_failed_status(self, mock_db: MagicMock):
        """mock LLM 返回非法 JSON → status=lint_failed。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=_make_invalid_llm_output()):
            mock_session = MagicMock()
            mock_db.session = mock_session

            dto = svc.create_review("run_svc_001")

            assert dto.status == "lint_failed"
            assert dto.findings == []
            assert dto.proposals == []

    @patch("src.services.static_review_service.db")
    def test_create_review_lint_failure_persisted(self, mock_db: MagicMock):
        """lint_failed 时 ReviewLintFailure 写入。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=_make_invalid_llm_output()):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            # 检查 ReviewLintFailure 被添加
            add_calls = mock_session.add.call_args_list
            failure_adds = [
                c for c in add_calls
                if isinstance(c[0][0], ReviewLintFailure)
            ]
            assert len(failure_adds) == 1, f"expected 1 ReviewLintFailure, got {len(failure_adds)}"
            failure = failure_adds[0][0][0]
            assert isinstance(failure.failed_rules, list)

    @patch("src.services.static_review_service.db")
    def test_create_review_lint_failed_no_retry(self, mock_db: MagicMock):
        """linter fail 不重试 — LLM 只调用一次。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        call_count = [0]

        def _fake_call(*args, **kwargs):
            call_count[0] += 1
            return _make_invalid_llm_output()

        with patch.object(svc, "_call_reviewer_llm", side_effect=_fake_call):
            mock_session = MagicMock()
            mock_db.session = mock_session

            svc.create_review("run_svc_001")

            assert call_count[0] == 1, f"LLM called {call_count[0]} times, expected 1 (no retry)"

    @patch("src.services.static_review_service.db")
    def test_create_review_lint_failed_no_fallback(self, mock_db: MagicMock):
        """linter fail 后不返回伪 proposal — findings/proposals 必须为空。"""
        pack = _make_pack()
        mock_builder = MagicMock()
        mock_builder.build.return_value = pack

        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=_make_invalid_llm_output()):
            mock_session = MagicMock()
            mock_db.session = mock_session

            dto = svc.create_review("run_svc_001")

            assert dto.findings == [], "lint_failed must not return findings"
            assert dto.proposals == [], "lint_failed must not return proposals (no fallback)"


# ── Golden Tests (蓝图 §14) ────────────────────────────────────────────


class TestG4IntentFidelity:
    """G4: intent_fidelity — 意图是"海边"但 prompt 无场景/光照词。"""

    @patch("src.services.static_review_service.db")
    def test_intent_fidelity_missing_scene_keywords(self, mock_db: MagicMock):
        """prompt 无场景词 → LLM 标记 intent_fidelity。"""
        # 构造 pack: prompt 不含场景词，但 run_meta 暗示 intent 是海边
        ev_intent = EvidenceFact(
            evidence_id="ev_g4_intent",
            section="param_sheet",
            target_path="param_sheet/anima_base/prompt",
            fact={"schema_id": "anima_base", "field": "prompt",
                  "value": "1girl, portrait, simple background",
                  "type": "text"},
        )
        evidence: dict[str, EvidenceFact] = {"ev_g4_intent": ev_intent}
        pack = InspectionContextPack(
            run_id="run_g4_001",
            pack_hash="sha256:g4_test_hash",
            run_meta=[
                EvidenceFact(
                    evidence_id="ev_g4_meta",
                    section="run_meta",
                    target_path=None,
                    fact={"field": "user_intent", "value": "雷电将军站在海边，夕阳，海浪"},
                ),
            ],
            param_sheet=[ev_intent],
            node_chain=[],
            physical_assets=[],
            runtime_env=[],
            evidence_index={"ev_g4_intent": ev_intent},
            target_index={"param_sheet/anima_base/prompt": "1girl, portrait, simple background"},
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g4_001",
            "pack_hash": "sha256:g4_test_hash",
            "findings": [
                {
                    "finding_id": "F_g4",
                    "severity": "P1",
                    "dimension": "intent_fidelity",
                    "claim": "Prompt lacks beach scene keywords (海边/sunset/waves) despite intent mentioning beach scene",
                    "evidence_refs": ["ev_g4_intent"],
                }
            ],
            "proposals": [
                {
                    "proposal_id": "P_g4",
                    "finding_id": "F_g4",
                    "ops": [
                        {
                            "op": "replace",
                            "target": "param_sheet/anima_base/prompt",
                            "old_value": "1girl, portrait, simple background",
                            "new_value": "1girl, portrait, beach, sunset, ocean waves, golden hour lighting",
                        }
                    ],
                    "rationale": "Add beach scene keywords to align prompt with user intent",
                    "expected_effect": "Generated image will have beach scene elements",
                    "evidence_refs": ["ev_g4_intent"],
                }
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g4_001")

            assert dto.status == "reviewed"
            assert len(dto.findings) == 1
            assert dto.findings[0]["dimension"] == "intent_fidelity"
            assert dto.findings[0]["severity"] == "P1"
            assert len(dto.proposals) == 1


class TestG6WidthHeightMultipleOfEight:
    """G6: width/height 非 8 倍数 → param_validity。"""

    @patch("src.services.static_review_service.db")
    def test_width_height_not_multiple_of_eight(self, mock_db: MagicMock):
        """width=1025, height=1025 不可被 8 整除 → param_validity finding。"""
        ev_w = EvidenceFact(
            evidence_id="ev_g6_w",
            section="param_sheet",
            target_path="param_sheet/anima_base/width",
            fact={"schema_id": "anima_base", "field": "width", "value": 1025,
                  "type": "int", "min": 64, "max": 2048},
        )
        ev_h = EvidenceFact(
            evidence_id="ev_g6_h",
            section="param_sheet",
            target_path="param_sheet/anima_base/height",
            fact={"schema_id": "anima_base", "field": "height", "value": 1025,
                  "type": "int", "min": 64, "max": 2048},
        )
        evidence = {"ev_g6_w": ev_w, "ev_g6_h": ev_h}
        pack = InspectionContextPack(
            run_id="run_g6_001",
            pack_hash="sha256:g6_test_hash",
            run_meta=[],
            param_sheet=[ev_w, ev_h],
            node_chain=[],
            physical_assets=[],
            runtime_env=[],
            evidence_index=evidence,
            target_index={
                "param_sheet/anima_base/width": 1025,
                "param_sheet/anima_base/height": 1025,
            },
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g6_001",
            "pack_hash": "sha256:g6_test_hash",
            "findings": [
                {
                    "finding_id": "F_g6",
                    "severity": "P0",
                    "dimension": "param_validity",
                    "claim": "width=1025 and height=1025 are not multiples of 8, which may cause artifacts",
                    "evidence_refs": ["ev_g6_w", "ev_g6_h"],
                }
            ],
            "proposals": [
                {
                    "proposal_id": "P_g6_w",
                    "finding_id": "F_g6",
                    "ops": [
                        {"op": "replace", "target": "param_sheet/anima_base/width",
                         "old_value": 1025, "new_value": 1024},
                    ],
                    "rationale": "Clamp width to nearest multiple of 8",
                    "expected_effect": "width=1024 avoids dimension artifacts",
                    "evidence_refs": ["ev_g6_w"],
                },
                {
                    "proposal_id": "P_g6_h",
                    "finding_id": "F_g6",
                    "ops": [
                        {"op": "replace", "target": "param_sheet/anima_base/height",
                         "old_value": 1025, "new_value": 1024},
                    ],
                    "rationale": "Clamp height to nearest multiple of 8",
                    "expected_effect": "height=1024 avoids dimension artifacts",
                    "evidence_refs": ["ev_g6_h"],
                },
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g6_001")

            assert dto.status == "reviewed"
            assert dto.findings[0]["dimension"] == "param_validity"
            assert len(dto.proposals) == 2
            targets = [p["ops"][0]["target"] for p in dto.proposals]
            assert "param_sheet/anima_base/width" in targets
            assert "param_sheet/anima_base/height" in targets


class TestG7HighResLowSteps:
    """G7: 高分辨率 + 极低 steps → param_coherence。"""

    @patch("src.services.static_review_service.db")
    def test_high_res_low_steps_coherence(self, mock_db: MagicMock):
        """width=2048, height=2048, steps=2 → param_coherence finding。"""
        ev_w = EvidenceFact(
            evidence_id="ev_g7_w",
            section="param_sheet",
            target_path="param_sheet/anima_base/width",
            fact={"schema_id": "anima_base", "field": "width", "value": 2048},
        )
        ev_h = EvidenceFact(
            evidence_id="ev_g7_h",
            section="param_sheet",
            target_path="param_sheet/anima_base/height",
            fact={"schema_id": "anima_base", "field": "height", "value": 2048},
        )
        ev_steps = EvidenceFact(
            evidence_id="ev_g7_steps",
            section="param_sheet",
            target_path="param_sheet/anima_base/steps",
            fact={"schema_id": "anima_base", "field": "steps", "value": 2},
        )
        evidence = {"ev_g7_w": ev_w, "ev_g7_h": ev_h, "ev_g7_steps": ev_steps}
        pack = InspectionContextPack(
            run_id="run_g7_001",
            pack_hash="sha256:g7_test_hash",
            run_meta=[],
            param_sheet=[ev_w, ev_h, ev_steps],
            node_chain=[],
            physical_assets=[],
            runtime_env=[],
            evidence_index=evidence,
            target_index={
                "param_sheet/anima_base/width": 2048,
                "param_sheet/anima_base/height": 2048,
                "param_sheet/anima_base/steps": 2,
            },
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g7_001",
            "pack_hash": "sha256:g7_test_hash",
            "findings": [
                {
                    "finding_id": "F_g7",
                    "severity": "P1",
                    "dimension": "param_coherence",
                    "claim": "Resolution 2048x2048 with steps=2 is incoherent — high resolution needs more sampling steps for adequate quality",
                    "evidence_refs": ["ev_g7_w", "ev_g7_h", "ev_g7_steps"],
                }
            ],
            "proposals": [
                {
                    "proposal_id": "P_g7",
                    "finding_id": "F_g7",
                    "ops": [
                        {"op": "replace", "target": "param_sheet/anima_base/steps",
                         "old_value": 2, "new_value": 28},
                    ],
                    "rationale": "Increase steps to match high resolution",
                    "expected_effect": "Adequate sampling for 2048x2048 output",
                    "evidence_refs": ["ev_g7_steps"],
                }
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g7_001")

            assert dto.status == "reviewed"
            assert dto.findings[0]["dimension"] == "param_coherence"
            assert len(dto.proposals) == 1


class TestG8ResourceFeasibility:
    """G8: batch_size 过高且 VRAM 低 → resource_feasibility。"""

    @patch("src.services.static_review_service.db")
    def test_batch_size_too_high_for_vram(self, mock_db: MagicMock):
        """batch=8 + SDXL fp16 6.5GB + 6GB VRAM → resource_feasibility finding。"""
        ev_bs = EvidenceFact(
            evidence_id="ev_g8_bs",
            section="param_sheet",
            target_path="param_sheet/anima_base/batch_size",
            fact={"schema_id": "anima_base", "field": "batch_size", "value": 8},
        )
        ev_gpu = EvidenceFact(
            evidence_id="ev_g8_gpu",
            section="runtime_env",
            target_path=None,
            fact={"gpu_name": "RTX 3070", "vram_total_gb": 6},
        )
        ev_model = EvidenceFact(
            evidence_id="ev_g8_model",
            section="physical_assets",
            target_path=None,
            fact={"model_name": "SDXL Base fp16", "estimated_vram_gb": 6.5},
        )
        evidence = {"ev_g8_bs": ev_bs, "ev_g8_gpu": ev_gpu, "ev_g8_model": ev_model}
        pack = InspectionContextPack(
            run_id="run_g8_001",
            pack_hash="sha256:g8_test_hash",
            run_meta=[],
            param_sheet=[ev_bs],
            node_chain=[],
            physical_assets=[ev_model],
            runtime_env=[ev_gpu],
            evidence_index=evidence,
            target_index={"param_sheet/anima_base/batch_size": 8},
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g8_001",
            "pack_hash": "sha256:g8_test_hash",
            "findings": [
                {
                    "finding_id": "F_g8",
                    "severity": "P0",
                    "dimension": "resource_feasibility",
                    "claim": "batch_size=8 with SDXL fp16 (6.5GB) on RTX 3070 (6GB VRAM) will likely OOM",
                    "evidence_refs": ["ev_g8_bs", "ev_g8_gpu", "ev_g8_model"],
                }
            ],
            "proposals": [
                {
                    "proposal_id": "P_g8",
                    "finding_id": "F_g8",
                    "ops": [
                        {"op": "replace", "target": "param_sheet/anima_base/batch_size",
                         "old_value": 8, "new_value": 1},
                    ],
                    "rationale": "Reduce batch_size to fit within 6GB VRAM",
                    "expected_effect": "No OOM, successful generation",
                    "evidence_refs": ["ev_g8_bs"],
                }
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g8_001")

            assert dto.status == "reviewed"
            assert dto.findings[0]["dimension"] == "resource_feasibility"
            assert len(dto.proposals) == 1


class TestG9NegativePromptConflict:
    """G9: negative_prompt 与正向意图冲突。"""

    @patch("src.services.static_review_service.db")
    def test_negative_prompt_conflicts_with_positive(self, mock_db: MagicMock):
        """negative_prompt 包含 positive 中的关键词 → finding 标记冲突。"""
        ev_pos = EvidenceFact(
            evidence_id="ev_g9_pos",
            section="param_sheet",
            target_path="param_sheet/anima_base/prompt",
            fact={"schema_id": "anima_base", "field": "prompt",
                  "value": "1girl, smiling, happy, bright colors"},
        )
        ev_neg = EvidenceFact(
            evidence_id="ev_g9_neg",
            section="param_sheet",
            target_path="param_sheet/anima_base/negative_prompt",
            fact={"schema_id": "anima_base", "field": "negative_prompt",
                  "value": "smiling, happy, bright colors"},
        )
        evidence = {"ev_g9_pos": ev_pos, "ev_g9_neg": ev_neg}
        pack = InspectionContextPack(
            run_id="run_g9_001",
            pack_hash="sha256:g9_test_hash",
            run_meta=[],
            param_sheet=[ev_pos, ev_neg],
            node_chain=[],
            physical_assets=[],
            runtime_env=[],
            evidence_index=evidence,
            target_index={
                "param_sheet/anima_base/prompt": "1girl, smiling, happy, bright colors",
                "param_sheet/anima_base/negative_prompt": "smiling, happy, bright colors",
            },
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g9_001",
            "pack_hash": "sha256:g9_test_hash",
            "findings": [
                {
                    "finding_id": "F_g9",
                    "severity": "P1",
                    "dimension": "param_coherence",
                    "claim": "Negative prompt keywords 'smiling, happy, bright colors' overlap with positive prompt — may suppress desired features",
                    "evidence_refs": ["ev_g9_pos", "ev_g9_neg"],
                }
            ],
            "proposals": [
                {
                    "proposal_id": "P_g9",
                    "finding_id": "F_g9",
                    "ops": [
                        {"op": "replace", "target": "param_sheet/anima_base/negative_prompt",
                         "old_value": "smiling, happy, bright colors",
                         "new_value": "lowres, bad anatomy, bad hands"},
                    ],
                    "rationale": "Remove conflicting keywords from negative prompt",
                    "expected_effect": "Positive prompt features no longer suppressed",
                    "evidence_refs": ["ev_g9_neg"],
                }
            ],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g9_001")

            assert dto.status == "reviewed"
            assert len(dto.findings) >= 1
            assert len(dto.proposals) >= 1


class TestG10SacredTokenPreserved:
    """G10: prompt 保留 sacred token → 不触发 chain_consistency。"""

    @patch("src.services.static_review_service.db")
    def test_sacred_token_preserved_no_chain_consistency(self, mock_db: MagicMock):
        """sacred token 从 resolver 完整传递到 assembler → LLM 不标记 chain_consistency。"""
        ev_cp1 = EvidenceFact(
            evidence_id="ev_g10_resolver",
            section="node_chain",
            target_path="checkpoint/resolver_node/output",
            fact={
                "node_type": "resolver",
                "node_id": "resolver_node",
                "output_summary": {
                    "resolved_assets": ["herta_character_model"],
                    "sacred_tokens": ["herta_(honkai:_star_rail)"],
                },
            },
        )
        ev_cp2 = EvidenceFact(
            evidence_id="ev_g10_assembler",
            section="node_chain",
            target_path="checkpoint/assembler_node/output",
            fact={
                "node_type": "assembler",
                "node_id": "assembler_node",
                "output_summary": {
                    "final_positive_prompt": "masterpiece, 1girl, herta_(honkai:_star_rail), ...",
                    "sacred_tokens_present": ["herta_(honkai:_star_rail)"],
                },
            },
        )
        evidence = {"ev_g10_resolver": ev_cp1, "ev_g10_assembler": ev_cp2}
        pack = InspectionContextPack(
            run_id="run_g10_001",
            pack_hash="sha256:g10_test_hash",
            run_meta=[],
            param_sheet=[],
            node_chain=[ev_cp1, ev_cp2],
            physical_assets=[],
            runtime_env=[],
            evidence_index=evidence,
            target_index={
                "checkpoint/resolver_node/output": {
                    "sacred_tokens": ["herta_(honkai:_star_rail)"],
                },
                "checkpoint/assembler_node/output": {
                    "sacred_tokens_present": ["herta_(honkai:_star_rail)"],
                },
            },
            token_budget={"max_chars": 32000},
        )

        # LLM 输出包含 finding，但无 chain_consistency 维度
        llm_output = {
            "run_id": "run_g10_001",
            "pack_hash": "sha256:g10_test_hash",
            "findings": [
                {
                    "finding_id": "F_g10",
                    "severity": "P2",
                    "dimension": "param_validity",
                    "claim": "Minor: sampler could be upgraded from euler to dpmpp_2m for better quality",
                    "evidence_refs": ["ev_g10_resolver"],
                }
            ],
            "proposals": [],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g10_001")

            assert dto.status == "reviewed"
            chain_consistency_findings = [
                f for f in dto.findings if f["dimension"] == "chain_consistency"
            ]
            assert len(chain_consistency_findings) == 0, (
                "G10 FAIL: sacred token preserved should NOT trigger chain_consistency"
            )


class TestG11TruncatedPack:
    """G11: pack 有 truncated=true → finding 低置信仍过 linter。"""

    @patch("src.services.static_review_service.db")
    def test_truncated_evidence_passes_linter(self, mock_db: MagicMock):
        """node_chain evidence truncated → LLM 仍可产生 finding, linter 不应拒绝。"""
        ev_trunc = EvidenceFact(
            evidence_id="ev_g11_unknown",
            section="node_chain",
            target_path="checkpoint/unknown_plugin/output",
            fact={
                "node_type": "custom_detector",
                "node_id": "unknown_detector",
                "output_summary": {"output_keys": ["detection_map"], "truncated": True},
            },
            truncated=True,
            original_length=5000,
        )
        evidence = {"ev_g11_unknown": ev_trunc}
        pack = InspectionContextPack(
            run_id="run_g11_001",
            pack_hash="sha256:g11_test_hash",
            run_meta=[],
            param_sheet=[],
            node_chain=[ev_trunc],
            physical_assets=[],
            runtime_env=[],
            evidence_index=evidence,
            target_index={
                "checkpoint/unknown_plugin/output": {"output_keys": ["detection_map"]},
            },
            token_budget={"max_chars": 32000},
        )

        llm_output = {
            "run_id": "run_g11_001",
            "pack_hash": "sha256:g11_test_hash",
            "findings": [
                {
                    "finding_id": "F_g11",
                    "severity": "P2",
                    "dimension": "param_validity",
                    "claim": "Unknown plugin 'custom_detector' output was truncated (5000 chars). Low confidence finding.",
                    "evidence_refs": ["ev_g11_unknown"],
                }
            ],
            "proposals": [],
        }

        mock_builder = MagicMock()
        mock_builder.build.return_value = pack
        svc = StaticReviewService(pack_builder=mock_builder)

        with patch.object(svc, "_call_reviewer_llm", return_value=llm_output):
            mock_session = MagicMock()
            mock_db.session = mock_session
            dto = svc.create_review("run_g11_001")

            # linter 不应因 truncated 而拒绝
            assert dto.status == "reviewed", (
                f"G11 FAIL: truncated pack should pass linter, got status={dto.status}"
            )
            assert len(dto.findings) >= 1
            # finding 应引用 truncated evidence
            assert "ev_g11_unknown" in dto.findings[0]["evidence_refs"]


class TestGetReview:
    """get_review 查询路径。"""

    @patch("src.services.static_review_service.db")
    def test_get_review_returns_dto(self, mock_db: MagicMock):
        """正常 session → 返回 DTO 含 findings/proposals/lint_failures。"""
        session = MagicMock()
        session.id = "sr_test_001"
        session.run_id = "run_svc_001"
        session.pack_hash = "sha256:svc_test_hash"
        session.status = "reviewed"
        session.proposals = []
        session.lint_failures = []

        mock_db.session.get.return_value = session

        mock_builder = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        dto = svc.get_review("sr_test_001")
        assert dto is not None
        assert dto.session_id == "sr_test_001"
        assert dto.status == "reviewed"

    @patch("src.services.static_review_service.db")
    def test_get_review_not_found(self, mock_db: MagicMock):
        """session 不存在 → None。"""
        mock_db.session.get.return_value = None

        mock_builder = MagicMock()
        svc = StaticReviewService(pack_builder=mock_builder)

        dto = svc.get_review("sr_nonexistent")
        assert dto is None
