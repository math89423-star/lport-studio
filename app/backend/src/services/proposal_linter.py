# backend/app/services/proposal_linter.py
"""ProposalLinter — 0-LLM 硬校验门。reviewer LLM 输出必须通过全部 14 条规则。

任一失败 → hard-fail → 写 ReviewLintFailure → session.status = lint_failed。
禁止重试、禁止 fallback、禁止返回纯文本建议。

规则码:
  1. RAW_OUTPUT_NOT_JSON       — 顶层非 JSON object
  2a.SCHEMA_INVALID             — Pydantic 校验失败 (非 extra 原因)
  2b.EXTRA_FIELD_FORBIDDEN      — schema 外字段 (AR-45-1, extra='forbid')
  3. RUN_ID_MISMATCH            — run_id 不匹配
  4. PACK_HASH_MISMATCH         — pack_hash 不匹配
  5. DIMENSION_NOT_ALLOWED      — 维度不在白名单
  6. FINDING_EVIDENCE_EMPTY     — finding 无 evidence_refs
  7. EVIDENCE_NOT_FOUND         — evidence_ref 不在 pack.evidence_index
  8. PROPOSAL_WITHOUT_FINDING   — proposal 挂载不存在的 finding
  8b.PROPOSAL_ON_INSUFFICIENT_EVIDENCE — information_sufficiency 维度禁止 proposal (AR-45-2)
  9. PROPOSAL_EVIDENCE_EMPTY    — proposal 无 evidence_refs
  10.OP_NOT_ALLOWED             — op 非 replace
  11.TARGET_PREFIX_NOT_ALLOWED  — target 前缀非法
  12.TARGET_NOT_FOUND           — target 不在 pack.target_index
  13.OLD_VALUE_MISMATCH         — old_value 与当前值不一致
"""

from typing import Any, Optional

from pydantic import ValidationError

from src.schemas.static_review_ir import (
    InspectionContextPack,
    ReviewProposalIR,
    ReviewDimension,
)
from src.utils.deep_equal import deep_equal as _deep_equal

ALLOWED_DIMENSIONS: set[str] = set(ReviewDimension.__args__)  # type: ignore[attr-defined]
ALLOWED_TARGET_PREFIXES = ("param_sheet/", "checkpoint/")


class LintFailure:
    """单条 lint 失败记录。"""
    def __init__(self, code: str, message: str, pointer: Optional[str] = None):
        self.code = code
        self.message = message
        self.pointer = pointer

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.pointer:
            d["pointer"] = self.pointer
        return d


class LintResult:
    """Lint 结果。ok=False 时 proposal_ir 为 None。"""
    def __init__(
        self,
        ok: bool,
        proposal_ir: Optional[ReviewProposalIR] = None,
        failures: Optional[list[LintFailure]] = None,
    ):
        self.ok = ok
        self.proposal_ir = proposal_ir
        self.failures = failures or []


class ProposalLinter:
    """对 reviewer LLM 输出执行 13 条确定性规则硬校验。"""

    def lint(
        self,
        raw_llm_output: dict[str, Any],
        context_pack: InspectionContextPack,
    ) -> LintResult:
        """执行全部 lint 规则，返回 LintResult。"""
        failures: list[LintFailure] = []

        # Rule 1: raw_llm_output 必须是 JSON object
        if not isinstance(raw_llm_output, dict):
            failures.append(LintFailure(
                code="RAW_OUTPUT_NOT_JSON",
                message="raw_llm_output is not a JSON object",
            ))
            return LintResult(ok=False, failures=failures)

        # Rule 2: Pydantic schema 校验
        # 区分 extra='forbid' 违规 (AR-45-1) 与一般 schema 违规
        try:
            proposal_ir = ReviewProposalIR(**raw_llm_output)
        except ValidationError as e:
            extra_field_errors = [
                err for err in e.errors()
                if err.get('type') == 'extra_forbidden'
            ]
            if extra_field_errors:
                extra_fields = [
                    ' → '.join(str(loc) for loc in err.get('loc', ['?']))
                    for err in extra_field_errors
                ]
                failures.append(LintFailure(
                    code="EXTRA_FIELD_FORBIDDEN",
                    message=(
                        f"Forbidden extra fields not in ReviewProposalIR schema: "
                        f"{extra_fields}"
                    ),
                ))
            else:
                failures.append(LintFailure(
                    code="SCHEMA_INVALID",
                    message=f"ReviewProposalIR schema validation failed: {e}",
                ))
            return LintResult(ok=False, failures=failures)
        except Exception as e:
            failures.append(LintFailure(
                code="SCHEMA_INVALID",
                message=f"ReviewProposalIR schema validation failed: {e}",
            ))
            return LintResult(ok=False, failures=failures)

        # Rule 3: run_id 必须等于 pack.run_id
        if proposal_ir.run_id != context_pack.run_id:
            failures.append(LintFailure(
                code="RUN_ID_MISMATCH",
                message=f"run_id={proposal_ir.run_id} != pack.run_id={context_pack.run_id}",
            ))

        # Rule 4: pack_hash 必须等于 pack.pack_hash
        if proposal_ir.pack_hash != context_pack.pack_hash:
            failures.append(LintFailure(
                code="PACK_HASH_MISMATCH",
                message=f"pack_hash={proposal_ir.pack_hash} != pack.pack_hash={context_pack.pack_hash}",
            ))

        # 提前退出：core identity 失败不再继续
        if failures:
            return LintResult(ok=False, failures=failures)

        # Rule 5: 所有 finding.dimension 必须在白名单
        for f in proposal_ir.findings:
            if f.dimension not in ALLOWED_DIMENSIONS:
                failures.append(LintFailure(
                    code="DIMENSION_NOT_ALLOWED",
                    message=f"finding {f.finding_id}: dimension={f.dimension} not in {sorted(ALLOWED_DIMENSIONS)}",
                    pointer=f"findings/{f.finding_id}/dimension",
                ))

        # Rule 6: 所有 finding.evidence_refs 非空
        for f in proposal_ir.findings:
            if not f.evidence_refs:
                failures.append(LintFailure(
                    code="FINDING_EVIDENCE_EMPTY",
                    message=f"finding {f.finding_id}: evidence_refs is empty",
                    pointer=f"findings/{f.finding_id}/evidence_refs",
                ))

        # Rule 7: 所有 evidence_refs 必须存在于 pack.evidence_index
        evidence_index = context_pack.evidence_index or {}
        for f in proposal_ir.findings:
            for ref in f.evidence_refs:
                if ref not in evidence_index:
                    failures.append(LintFailure(
                        code="EVIDENCE_NOT_FOUND",
                        message=f"finding {f.finding_id}: evidence_ref {ref} not in pack.evidence_index",
                        pointer=f"findings/{f.finding_id}/evidence_refs",
                    ))

        # Rule 8: 所有 proposal.finding_id 必须存在于 findings
        finding_ids = {f.finding_id for f in proposal_ir.findings}
        for p in proposal_ir.proposals:
            if p.finding_id not in finding_ids:
                failures.append(LintFailure(
                    code="PROPOSAL_WITHOUT_FINDING",
                    message=f"proposal {p.proposal_id}: finding_id={p.finding_id} not found in findings",
                    pointer=f"proposals/{p.proposal_id}/finding_id",
                ))

        # Rule 8b: information_sufficiency 维度的 finding 禁止挂 proposal
        # (AR-45-2: 信息不足时不应开药方)
        insufficient_finding_ids = {
            f.finding_id for f in proposal_ir.findings
            if f.dimension == "information_sufficiency"
        }
        for p in proposal_ir.proposals:
            if p.finding_id in insufficient_finding_ids:
                failures.append(LintFailure(
                    code="PROPOSAL_ON_INSUFFICIENT_EVIDENCE",
                    message=(
                        f"proposal {p.proposal_id}: finding_id={p.finding_id} "
                        f"has dimension='information_sufficiency', "
                        f"which forbids proposals (insufficient evidence to prescribe changes)"
                    ),
                    pointer=f"proposals/{p.proposal_id}",
                ))

        # Rule 9: 所有 proposal.evidence_refs 非空
        for p in proposal_ir.proposals:
            if not p.evidence_refs:
                failures.append(LintFailure(
                    code="PROPOSAL_EVIDENCE_EMPTY",
                    message=f"proposal {p.proposal_id}: evidence_refs is empty",
                    pointer=f"proposals/{p.proposal_id}/evidence_refs",
                ))

        # Rule 10: 所有 ops.op 必须是 replace
        for p in proposal_ir.proposals:
            for i, op in enumerate(p.ops):
                if op.op != "replace":
                    failures.append(LintFailure(
                        code="OP_NOT_ALLOWED",
                        message=f"proposal {p.proposal_id}: ops[{i}].op={op.op}, only 'replace' allowed",
                        pointer=f"proposals/{p.proposal_id}/ops/{i}/op",
                    ))

        # Rule 11: 所有 ops.target 必须以 param_sheet/ 或 checkpoint/ 开头
        for p in proposal_ir.proposals:
            for i, op in enumerate(p.ops):
                if not op.target.startswith(ALLOWED_TARGET_PREFIXES):
                    failures.append(LintFailure(
                        code="TARGET_PREFIX_NOT_ALLOWED",
                        message=(
                            f"proposal {p.proposal_id}: ops[{i}].target={op.target} "
                            f"must start with 'param_sheet/' or 'checkpoint/'"
                        ),
                        pointer=f"proposals/{p.proposal_id}/ops/{i}/target",
                    ))

        # Rule 12: 所有 ops.target 必须存在于 pack.target_index
        target_index = context_pack.target_index or {}
        for p in proposal_ir.proposals:
            for i, op in enumerate(p.ops):
                if op.target not in target_index:
                    failures.append(LintFailure(
                        code="TARGET_NOT_FOUND",
                        message=f"proposal {p.proposal_id}: ops[{i}].target={op.target} not in pack.target_index",
                        pointer=f"proposals/{p.proposal_id}/ops/{i}/target",
                    ))

        # Rule 13: 所有 ops.old_value 必须与 pack.target_index[target] 当前值深度相等
        for p in proposal_ir.proposals:
            for i, op in enumerate(p.ops):
                if op.target in target_index:
                    current = target_index[op.target]
                    if not _deep_equal(op.old_value, current):
                        failures.append(LintFailure(
                            code="OLD_VALUE_MISMATCH",
                            message=(
                                f"proposal {p.proposal_id}: ops[{i}].old_value != "
                                f"pack.target_index[{op.target!r}]. "
                                f"expected={_truncate_repr(current)}, got={_truncate_repr(op.old_value)}"
                            ),
                            pointer=f"proposals/{p.proposal_id}/ops/{i}/old_value",
                        ))

        if failures:
            return LintResult(ok=False, failures=failures)

        return LintResult(ok=True, proposal_ir=proposal_ir)


# ── 辅助 ──────────────────────────────────────────────────────────

def _truncate_repr(val: Any, max_len: int = 80) -> str:
    s = repr(val)
    if len(s) > max_len:
        return s[:max_len] + "..."
    return s
