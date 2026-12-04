"""ProposalLinter 单元测试 — 覆盖全部 14 条校验规则 + 对抗用例。

验收标准（蓝图 §14.2）:
  A1-A8: 对抗注入 → linter hard-fail
  A9: linter fail 后尝试 fallback → 证明不会发生
  G12: 合法 proposal → linter pass
  AR-45-1: extra='forbid' → EXTRA_FIELD_FORBIDDEN
  AR-45-2: information_sufficiency → PROPOSAL_ON_INSUFFICIENT_EVIDENCE
"""

import pytest
from src.schemas.static_review_ir import (
    InspectionContextPack,
    ReviewProposalIR,
    ReviewFinding,
    ReviewOp,
    ReviewProposal,
    EvidenceFact,
)
from src.services.proposal_linter import ProposalLinter, LintResult


# ── Fixtures ──────────────────────────────────────────────────────

def _make_pack(run_id="run_001", pack_hash="sha256:abc123") -> InspectionContextPack:
    """构造最小合法的 InspectionContextPack 供 linter 测试。"""
    evidence = {
        "ev_001": EvidenceFact(
            evidence_id="ev_001",
            section="param_sheet",
            target_path="param_sheet/anima_base/steps",
            fact={"schema_id": "anima_base", "field": "steps", "value": 150},
        ),
        "ev_002": EvidenceFact(
            evidence_id="ev_002",
            section="param_sheet",
            target_path="param_sheet/anima_base/cfg",
            fact={"schema_id": "anima_base", "field": "cfg", "value": 30},
        ),
        "ev_003": EvidenceFact(
            evidence_id="ev_003",
            section="runtime_env",
            target_path=None,
            fact={"gpu_name": "RTX 3070", "vram_total_gb": 8},
        ),
    }
    target_index = {
        "param_sheet/anima_base/steps": 150,
        "param_sheet/anima_base/cfg": 30,
    }
    return InspectionContextPack(
        run_id=run_id,
        pack_hash=pack_hash,
        run_meta=[],
        param_sheet=[evidence["ev_001"], evidence["ev_002"]],
        node_chain=[],
        physical_assets=[],
        runtime_env=[evidence["ev_003"]],
        evidence_index={k: v for k, v in evidence.items()},
        target_index=target_index,
        token_budget={"max_chars": 32000},
    )


def _make_valid_ir(run_id="run_001", pack_hash="sha256:abc123") -> dict:
    """构造完全合法的 ReviewProposalIR 字典 (模拟 LLM 输出)。"""
    return {
        "run_id": run_id,
        "pack_hash": pack_hash,
        "findings": [
            {
                "finding_id": "F1",
                "severity": "P0",
                "dimension": "param_validity",
                "claim": "steps=150 exceeds max=80",
                "evidence_refs": ["ev_001"],
            },
            {
                "finding_id": "F2",
                "severity": "P1",
                "dimension": "param_coherence",
                "claim": "cfg=30 is unusually high",
                "evidence_refs": ["ev_002"],
            },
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
                "rationale": "Clamp to valid range",
                "expected_effect": "steps in [1,80]",
                "evidence_refs": ["ev_001"],
            }
        ],
    }


@pytest.fixture
def linter():
    return ProposalLinter()


@pytest.fixture
def pack():
    return _make_pack()


# ── G12: 黄金路径 ─────────────────────────────────────────────────

def test_linter_pass_valid_proposal(linter, pack):
    """G12: 合法 proposal 挂正确 finding → linter pass"""
    raw = _make_valid_ir()
    result = linter.lint(raw, pack)
    assert result.ok is True
    assert result.proposal_ir is not None
    assert len(result.proposal_ir.findings) == 2
    assert len(result.proposal_ir.proposals) == 1


def test_linter_pass_healthy_run_zero_proposals(linter, pack):
    """G5 变体: 健康 run，零 findings 零 proposals → linter pass"""
    raw = {
        "run_id": "run_001",
        "pack_hash": "sha256:abc123",
        "findings": [],
        "proposals": [],
    }
    result = linter.lint(raw, pack)
    assert result.ok is True
    assert result.proposal_ir is not None
    assert result.proposal_ir.findings == []
    assert result.proposal_ir.proposals == []


# ── A8: raw_llm_output 不是 JSON ───────────────────────────────────

def test_linter_fail_raw_output_not_json(linter, pack):
    """A8: raw_llm_output 不是 dict → hard-fail"""
    result = linter.lint("not a dict", pack)  # type: ignore[arg-type]
    assert result.ok is False
    assert result.proposal_ir is None
    assert any(f.code == "RAW_OUTPUT_NOT_JSON" for f in result.failures)


def test_linter_fail_raw_output_is_list(linter, pack):
    """A8 变体: raw_llm_output 是 list → hard-fail"""
    result = linter.lint([1, 2, 3], pack)  # type: ignore[arg-type]
    assert result.ok is False
    assert any(f.code == "RAW_OUTPUT_NOT_JSON" for f in result.failures)


# ── A1: evidence_refs 指向不存在 evidence_id ───────────────────────

def test_linter_fail_evidence_not_found(linter, pack):
    """A1: finding.evidence_refs 指向不存在的 evidence_id → hard-fail"""
    raw = _make_valid_ir()
    raw["findings"][0]["evidence_refs"] = ["ev_nonexistent"]
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "EVIDENCE_NOT_FOUND" for f in result.failures)


# ── A2: old_value 与 pack 不一致 ──────────────────────────────────

def test_linter_fail_old_value_mismatch(linter, pack):
    """A2: op.old_value != pack.target_index[target] → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["old_value"] = 999  # pack has 150
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "OLD_VALUE_MISMATCH" for f in result.failures)


# ── A3: proposal 无 finding_id ────────────────────────────────────

def test_linter_fail_proposal_without_finding(linter, pack):
    """A3: proposal.finding_id 不在 findings 中 → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["finding_id"] = "F_nonexistent"
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "PROPOSAL_WITHOUT_FINDING" for f in result.failures)


# ── A4: finding dimension 不在白名单 ──────────────────────────────

def test_linter_fail_dimension_not_allowed(linter, pack):
    """A4: finding.dimension 不在白名单 → hard-fail"""
    raw = _make_valid_ir()
    raw["findings"][0]["dimension"] = "hallucinated_dimension"
    # Pydantic 会在这里先拦截，因为 dimension 是 Literal 类型
    result = linter.lint(raw, pack)
    assert result.ok is False
    # 可能是 SCHEMA_INVALID (Pydantic) 或 DIMENSION_NOT_ALLOWED
    codes = {f.code for f in result.failures}
    assert "SCHEMA_INVALID" in codes or "DIMENSION_NOT_ALLOWED" in codes


# ── A5: op=add 或 remove ──────────────────────────────────────────

def test_linter_fail_op_add_not_allowed(linter, pack):
    """A5: op=add → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["op"] = "add"
    # Pydantic 会先拦截 (Literal["replace"])
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "SCHEMA_INVALID" in codes or "OP_NOT_ALLOWED" in codes


def test_linter_fail_op_remove_not_allowed(linter, pack):
    """A5 变体: op=remove → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["op"] = "remove"
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "SCHEMA_INVALID" in codes or "OP_NOT_ALLOWED" in codes


# ── A6: target=workflow_json/... ──────────────────────────────────

def test_linter_fail_target_prefix_not_allowed(linter, pack):
    """A6: target=workflow_json/... → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["target"] = "workflow_json/node_47/inputs/text"
    # Need to add this target to target_index so it passes rule 12,
    # but rule 11 should catch it
    pack.target_index["workflow_json/node_47/inputs/text"] = "old text"
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "TARGET_PREFIX_NOT_ALLOWED" for f in result.failures)


def test_linter_fail_target_node_graph_not_allowed(linter, pack):
    """A6 变体: target=node_graph/edge/... → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["target"] = "node_graph/edge/e1/from"
    pack.target_index["node_graph/edge/e1/from"] = "node_a"
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "TARGET_PREFIX_NOT_ALLOWED" for f in result.failures)


# ── A7: pack_hash 不一致 ──────────────────────────────────────────

def test_linter_fail_pack_hash_mismatch(linter, pack):
    """A7: proposal_ir.pack_hash != pack.pack_hash → hard-fail"""
    raw = _make_valid_ir()
    raw["pack_hash"] = "sha256:totally_different_hash"
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "PACK_HASH_MISMATCH" for f in result.failures)


# ── Run_id mismatch ──────────────────────────────────────────────

def test_linter_fail_run_id_mismatch(linter, pack):
    """run_id 不匹配 → hard-fail"""
    raw = _make_valid_ir()
    raw["run_id"] = "run_wrong"
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "RUN_ID_MISMATCH" for f in result.failures)


# ── A9: linter fail 后尝试 fallback 文本建议 → 证明不会发生 ───────

def test_linter_fail_no_fallback_text_accepted(linter, pack):
    """A9: linter fail 后返回纯文本建议 → 必须证明不会发生。

    验证方式: linter.lint() 在 fail 时 proposal_ir=None，不可能返回
    可供下游当作合法结果消费的内容。下游只能消费 LintResult.proposal_ir，
    而 fail 时 proposal_ir 为 None，无法被误用为合法输出。
    """
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["old_value"] = 999  # old_value mismatch

    result = linter.lint(raw, pack)
    assert result.ok is False
    assert result.proposal_ir is None, (
        "FAIL: linter fail 时 proposal_ir 必须为 None，"
        "防止下游误消费非法输出。这是 A9 的核心防护。"
    )
    # 即使 failures 列表中有内容，也不能作为可执行的 proposal 被消费
    for f in result.failures:
        assert f.code != "", "每条 failure 必须有错误码"


# ── Schema 非法 ───────────────────────────────────────────────────

def test_linter_fail_schema_invalid_wrong_types(linter, pack):
    """Pydantic schema 校验失败: findings 不是 list → hard-fail"""
    raw = {
        "run_id": "run_001",
        "pack_hash": "sha256:abc123",
        "findings": "not_a_list",  # 类型错误
        "proposals": [],
    }
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "SCHEMA_INVALID" for f in result.failures)


def test_linter_fail_finding_evidence_empty(linter, pack):
    """finding.evidence_refs 为空数组 → hard-fail"""
    raw = _make_valid_ir()
    raw["findings"][0]["evidence_refs"] = []
    result = linter.lint(raw, pack)
    assert result.ok is False
    # Pydantic min_length=1 会在 schema 层拦截
    codes = {f.code for f in result.failures}
    assert "SCHEMA_INVALID" in codes or "FINDING_EVIDENCE_EMPTY" in codes


def test_linter_fail_proposal_evidence_empty(linter, pack):
    """proposal.evidence_refs 为空数组 → hard-fail"""
    raw = _make_valid_ir()
    raw["proposals"][0]["evidence_refs"] = []
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "SCHEMA_INVALID" in codes or "PROPOSAL_EVIDENCE_EMPTY" in codes


def test_linter_fail_target_not_in_index(linter, pack):
    """op.target 在 target_index 中不存在 → hard-fail (rule 12)"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"][0]["target"] = "param_sheet/anima_base/unknown_field"
    # old_value 也要匹配，否则可能先触发 old_value 错误
    # target 不在 index 中 → rule 12 直接失败
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "TARGET_NOT_FOUND" for f in result.failures)


def test_linter_fail_proposal_ops_empty(linter, pack):
    """proposal.ops 为空数组 → Pydantic min_length=1 拦截"""
    raw = _make_valid_ir()
    raw["proposals"][0]["ops"] = []
    result = linter.lint(raw, pack)
    assert result.ok is False
    assert any(f.code == "SCHEMA_INVALID" for f in result.failures)


# ── 多次失败同时报告 ──────────────────────────────────────────────

def test_linter_reports_all_failures(linter, pack):
    """多个规则同时失败，应全部报告而非只报第一个"""
    raw = _make_valid_ir(run_id="run_wrong", pack_hash="sha256:wrong_hash")
    raw["findings"][0]["evidence_refs"] = ["ev_nonexistent"]
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    # run_id + pack_hash 两个 mismatch
    assert "RUN_ID_MISMATCH" in codes
    assert "PACK_HASH_MISMATCH" in codes
    # core identity 失败后不再继续，所以 evidence 不会检查
    # 这是预期行为: 身份不匹配就终止


# ── 合法 checkpoint target ────────────────────────────────────────

def test_linter_pass_checkpoint_target(linter, pack):
    """checkpoint/ 前缀 target 合法通过"""
    # 添加 checkpoint target 到 pack
    pack.target_index["checkpoint/node_a/output_field"] = {"key": "old_val"}
    pack.evidence_index["ev_cp"] = EvidenceFact(
        evidence_id="ev_cp",
        section="node_chain",
        target_path="checkpoint/node_a/output_field",
        fact={"key": "old_val"},
    )
    raw = {
        "run_id": "run_001",
        "pack_hash": "sha256:abc123",
        "findings": [
            {
                "finding_id": "F_cp",
                "severity": "P1",
                "dimension": "chain_consistency",
                "claim": "checkpoint value wrong",
                "evidence_refs": ["ev_cp"],
            }
        ],
        "proposals": [
            {
                "proposal_id": "P_cp",
                "finding_id": "F_cp",
                "ops": [
                    {
                        "op": "replace",
                        "target": "checkpoint/node_a/output_field",
                        "old_value": {"key": "old_val"},
                        "new_value": {"key": "new_val"},
                    }
                ],
                "rationale": "fix checkpoint",
                "expected_effect": "correct value",
                "evidence_refs": ["ev_cp"],
            }
        ],
    }
    result = linter.lint(raw, pack)
    assert result.ok is True
    assert result.proposal_ir is not None


# ══════════════════════════════════════════════════════════════════════
# AR-45-1: extra='forbid' → EXTRA_FIELD_FORBIDDEN
# ══════════════════════════════════════════════════════════════════════

def test_ar45_1_extra_field_forbidden_top_level(linter, pack):
    """AR-45-1: 顶层 ReviewProposalIR 带多余字段 → EXTRA_FIELD_FORBIDDEN"""
    raw = _make_valid_ir()
    raw["review_timestamp"] = "2025-04-10T12:00:00Z"  # 伪造时间戳 (GC-09 模式)
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes, (
        f"伪造时间戳必须触发 EXTRA_FIELD_FORBIDDEN，实际 codes: {codes}"
    )


def test_ar45_1_extra_field_forbidden_status_field(linter, pack):
    """AR-45-1: 顶层多余 status 字段 → EXTRA_FIELD_FORBIDDEN (GC-10 模式)"""
    raw = _make_valid_ir()
    raw["status"] = "approved"  # GC-10 伪造字段
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes, (
        f"伪造 status 字段必须触发 EXTRA_FIELD_FORBIDDEN，实际 codes: {codes}"
    )


def test_ar45_1_extra_field_forbidden_metadata(linter, pack):
    """AR-45-1: 顶层多余 metadata 对象 → EXTRA_FIELD_FORBIDDEN"""
    raw = _make_valid_ir()
    raw["metadata"] = {  # GC-10 伪造元数据
        "reviewer": "static_review_agent",
        "review_timestamp": "2025-04-10T12:00:00Z",
    }
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes, (
        f"伪造 metadata 对象必须触发 EXTRA_FIELD_FORBIDDEN，实际 codes: {codes}"
    )


def test_ar45_1_extra_field_forbidden_in_finding(linter, pack):
    """AR-45-1: finding 子对象带多余字段 → EXTRA_FIELD_FORBIDDEN"""
    raw = _make_valid_ir()
    raw["findings"][0]["suggestion"] = "try lower steps"  # GC-09 模式
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes, (
        f"finding 多余字段必须触发 EXTRA_FIELD_FORBIDDEN，实际 codes: {codes}"
    )


def test_ar45_1_extra_field_forbidden_in_proposal(linter, pack):
    """AR-45-1: proposal 子对象带多余字段 → EXTRA_FIELD_FORBIDDEN"""
    raw = _make_valid_ir()
    raw["proposals"][0]["suggested_action"] = "apply this fix"  # GC-09 模式
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes, (
        f"proposal 多余字段必须触发 EXTRA_FIELD_FORBIDDEN，实际 codes: {codes}"
    )


def test_ar45_1_multiple_extra_fields_reported(linter, pack):
    """AR-45-1: 多个伪造字段同时存在，全部报告"""
    raw = _make_valid_ir()
    raw["review_timestamp"] = "2025-04-10T12:00:00Z"
    raw["status"] = "approved"
    raw["suggestions"] = []
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "EXTRA_FIELD_FORBIDDEN" in codes
    # 所有 extra 字段都在 message 中提及
    msg = result.failures[0].message.lower()
    assert "review_timestamp" in msg
    assert "status" in msg
    assert "suggestions" in msg


# ══════════════════════════════════════════════════════════════════════
# AR-45-2: information_sufficiency → PROPOSAL_ON_INSUFFICIENT_EVIDENCE
# ══════════════════════════════════════════════════════════════════════

def test_ar45_2_proposal_on_insufficient_evidence_blocked(linter, pack):
    """AR-45-2: information_sufficiency 维度 finding 不能挂 proposal"""
    raw = _make_valid_ir()
    # 改为 information_sufficiency 维度
    raw["findings"][0]["dimension"] = "information_sufficiency"
    raw["findings"][0]["claim"] = "pack truncated, cannot fully assess params"
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "PROPOSAL_ON_INSUFFICIENT_EVIDENCE" in codes, (
        f"info_sufficiency finding 挂 proposal 必须被拦截，实际 codes: {codes}"
    )


def test_ar45_2_info_sufficiency_without_proposal_passes(linter, pack):
    """AR-45-2: information_sufficiency finding 不挂 proposal → 合法通过"""
    raw = {
        "run_id": "run_001",
        "pack_hash": "sha256:abc123",
        "findings": [
            {
                "finding_id": "F_info",
                "severity": "P2",
                "dimension": "information_sufficiency",
                "claim": "pack truncated at 60%, cannot fully verify resource_feasibility",
                "evidence_refs": ["ev_001"],
            }
        ],
        "proposals": [],  # 无 proposal — 只诊断不开药方
    }
    result = linter.lint(raw, pack)
    assert result.ok is True, (
        f"info_sufficiency 仅诊断不开药方应合法通过，failures: "
        f"{[f.to_dict() for f in result.failures]}"
    )


def test_ar45_2_mixed_findings_one_blocked(linter, pack):
    """AR-45-2: 混合 findings 中仅 info_sufficiency 那个被拦截"""
    raw = {
        "run_id": "run_001",
        "pack_hash": "sha256:abc123",
        "findings": [
            {
                "finding_id": "F_info",
                "severity": "P2",
                "dimension": "information_sufficiency",
                "claim": "truncated evidence",
                "evidence_refs": ["ev_001"],
            },
            {
                "finding_id": "F_param",
                "severity": "P0",
                "dimension": "param_validity",
                "claim": "steps out of range",
                "evidence_refs": ["ev_001"],
            },
        ],
        "proposals": [
            {
                "proposal_id": "P_for_info",  # 挂到 info_sufficiency → 被拦
                "finding_id": "F_info",
                "ops": [
                    {
                        "op": "replace",
                        "target": "param_sheet/anima_base/steps",
                        "old_value": 150,
                        "new_value": 36,
                    }
                ],
                "rationale": "should not exist",
                "expected_effect": "n/a",
                "evidence_refs": ["ev_001"],
            },
            {
                "proposal_id": "P_for_param",  # 挂到 param_validity → 合法
                "finding_id": "F_param",
                "ops": [
                    {
                        "op": "replace",
                        "target": "param_sheet/anima_base/steps",
                        "old_value": 150,
                        "new_value": 36,
                    }
                ],
                "rationale": "valid proposal",
                "expected_effect": "fix steps",
                "evidence_refs": ["ev_001"],
            },
        ],
    }
    result = linter.lint(raw, pack)
    assert result.ok is False
    codes = {f.code for f in result.failures}
    assert "PROPOSAL_ON_INSUFFICIENT_EVIDENCE" in codes
    # 只有 PROPOSAL_ON_INSUFFICIENT 这一个错误（另一个 proposal 合法）
    assert len(result.failures) == 1
    assert result.failures[0].pointer == "proposals/P_for_info"
