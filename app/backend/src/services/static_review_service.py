# backend/app/services/static_review_service.py
"""StaticReviewService — Phase A 静态审查核心编排。

create_review 流程:
  1. build InspectionContextPack
  2. persist StaticReviewSession (status=pack_built)
  3. call reviewer LLM (load prompt.md → LLM API → raw output)
  4. persist raw_llm_output
  5. run proposal_linter
  6a. lint ok → split proposals per record, status=reviewed
  6b. lint fail → persist ReviewLintFailure, status=lint_failed
  7. return DTO
"""

import json as _json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx

from src.core.extensions import db
from src.models.config_model import LLMConfig
from src.models.static_review import (
    StaticReviewSession,
    ReviewProposalRecord,
    ReviewLintFailure,
)
from src.schemas.static_review import (
    StaticReviewSessionDTO,
)
from src.schemas.static_review_ir import ReviewOp
from src.services.inspection_context_pack_builder import InspectionContextPackBuilder
from src.services.proposal_linter import ProposalLinter, LintFailure
from src.utils.deep_equal import deep_equal


# ── Prompt 路径 ────────────────────────────────────────────────────

_PROMPT_PATH = Path(__file__).parent.parent.parent.parent / "plugins" / "functional" / "pipeline_static_reviewer" / "prompt.md"


def _load_reviewer_prompt() -> str:
    if _PROMPT_PATH.exists():
        return _PROMPT_PATH.read_text(encoding="utf-8")
    return "You are an L-Port static review agent. Output ReviewProposalIR JSON."


# ── StaticReviewService ────────────────────────────────────────────

class StaticReviewService:
    """静态审查核心编排 — 不直接查DB，不直接改DB，全部走现有 Service/Repo。"""

    def __init__(
        self,
        pack_builder: InspectionContextPackBuilder,
    ):
        self._pack_builder = pack_builder
        self._linter = ProposalLinter()

    # ── create_review ───────────────────────────────────────────

    def create_review(
        self,
        run_id: str,
        reviewer_llm_config_id: Optional[str] = None,
        pack_mode: str = "standard",
    ) -> StaticReviewSessionDTO:
        """发起静态审查 — 全流程编排。"""

        # 1. build InspectionContextPack
        pack = self._pack_builder.build(run_id, pack_mode)

        # 2. persist StaticReviewSession (status=pack_built)
        session = StaticReviewSession(
            id=f"sr_{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            pack_hash=pack.pack_hash,
            pack_snapshot=pack.model_dump(),
            reviewer_llm_config_id=reviewer_llm_config_id,
            status="pack_built",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.session.add(session)
        db.session.flush()

        # 3. call reviewer LLM
        system_prompt = _load_reviewer_prompt()
        pack_for_llm = self._serialize_pack_for_llm(pack)
        user_prompt = (
            "请审查以下 InspectionContextPack：\n\n"
            f"{_json.dumps(pack_for_llm, ensure_ascii=False, indent=2)}\n\n"
            "请输出符合 ReviewProposalIR 格式的 JSON。只输出 JSON，不要 markdown 代码块。"
        )

        raw_llm_output = self._call_reviewer_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            llm_config_id=reviewer_llm_config_id,
        )

        # 4. persist raw_llm_output
        session.raw_llm_output = raw_llm_output if isinstance(raw_llm_output, dict) else {"raw_text": str(raw_llm_output)}
        session.updated_at = datetime.now(timezone.utc)

        # 5. lint
        raw_output_dict = raw_llm_output if isinstance(raw_llm_output, dict) else {}
        lint_result = self._linter.lint(raw_output_dict, pack)

        findings: list[dict] = []
        proposals: list[dict] = []
        lint_failures: list[dict] = []

        if lint_result.ok and lint_result.proposal_ir is not None:
            # 6a. lint ok → split proposals per record, status=reviewed
            session.status = "reviewed"
            findings = [f.model_dump() for f in lint_result.proposal_ir.findings]
            proposals_data = [p.model_dump() for p in lint_result.proposal_ir.proposals]

            for p_dict in proposals_data:
                # 找到对应的 finding
                finding_id = p_dict.get("finding_id", "")
                finding = next(
                    (f for f in findings if f.get("finding_id") == finding_id),
                    {},
                )
                record = ReviewProposalRecord(
                    id=f"rpr_{uuid.uuid4().hex[:12]}",
                    session_id=session.id,
                    finding=finding,
                    proposal=p_dict,
                    decision="pending",
                    created_at=datetime.now(timezone.utc),
                )
                db.session.add(record)

            proposals = proposals_data
        else:
            # 6b. lint fail → persist ReviewLintFailure, status=lint_failed
            session.status = "lint_failed"
            lint_failures = [f.to_dict() for f in lint_result.failures]

            failure_record = ReviewLintFailure(
                id=f"rlf_{uuid.uuid4().hex[:12]}",
                session_id=session.id,
                raw_llm_output=raw_output_dict,
                failed_rules=lint_failures,
                created_at=datetime.now(timezone.utc),
            )
            db.session.add(failure_record)

        session.updated_at = datetime.now(timezone.utc)
        db.session.commit()

        # 7. return DTO
        return StaticReviewSessionDTO(
            session_id=session.id,
            run_id=session.run_id,
            pack_hash=session.pack_hash,
            status=session.status,
            findings=findings,
            proposals=proposals,
            lint_failures=lint_failures,
        )

    # ── get_review ──────────────────────────────────────────────

    def get_review(self, session_id: str) -> Optional[StaticReviewSessionDTO]:
        """查询审查结果（含 findings, proposals, lint_failures）。"""
        session = db.session.get(StaticReviewSession, session_id)
        if not session:
            return None

        findings: list[dict] = []
        proposals: list[dict] = []
        lint_failures: list[dict] = []

        for record in session.proposals:
            findings.append(record.finding or {})
            proposals.append({
                **record.proposal,
                "decision": record.decision,
                "human_edited_ops": record.human_edited_ops,
                "decided_by": record.decided_by,
                "decided_at": record.decided_at.isoformat() if record.decided_at else None,
                "record_id": record.id,
            })

        for failure in session.lint_failures:
            lint_failures.append(failure.to_dict())

        return StaticReviewSessionDTO(
            session_id=session.id,
            run_id=session.run_id,
            pack_hash=session.pack_hash,
            status=session.status,
            findings=findings,
            proposals=proposals,
            lint_failures=lint_failures,
        )

    # ── decide_proposal ─────────────────────────────────────────

    def decide_proposal(
        self,
        session_id: str,
        proposal_id: str,
        decision: str,
        edited_ops: Optional[list[dict]] = None,
        decided_by: Optional[str] = None,
        apply_service: Any = None,  # StaticReviewApplicationService (注入避免循环依赖)
    ) -> StaticReviewSessionDTO:
        """对单条 proposal 做出决策。

        decision=no:  标记 rejected
        decision=yes: 走应用器应用 original proposal.ops
        decision=other: 要求 edited_ops，走应用器
        yes/other 后: 其余 pending proposal → stale
        """
        session = db.session.get(StaticReviewSession, session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")

        # 找到对应 proposal record
        record = None
        for r in session.proposals:
            record_proposal_id = r.proposal.get("proposal_id", "")
            if record_proposal_id == proposal_id or r.id == proposal_id:
                record = r
                break

        if not record:
            raise ValueError(f"Proposal not found: {proposal_id} in session {session_id}")

        if record.decision != "pending":
            raise ValueError(f"Proposal {proposal_id} already decided: {record.decision}")

        if decision == "no":
            # 仅标记 rejected
            record.decision = "rejected"
            record.decided_by = decided_by
            record.decided_at = datetime.now(timezone.utc)

        elif decision == "yes":
            # 走应用器
            if apply_service is None:
                raise RuntimeError("apply_service is required for yes/other decisions")

            # pack_hash 防漂移: 决策时重建 pack 验证 hash 一致性
            self._verify_pack_freshness(session.run_id, session.pack_hash)

            ops = record.proposal.get("ops", [])
            apply_service.apply_ops(
                run_id=session.run_id,
                ops=ops,
                pack_hash=session.pack_hash,
                prepare_rerun=False,
            )
            record.decision = "approved"
            record.decided_by = decided_by
            record.decided_at = datetime.now(timezone.utc)
            record.applied_run_id = session.run_id

            # 其余 pending proposal → stale
            self._stale_other_proposals(session, record.id)

        elif decision == "other":
            if not edited_ops:
                raise ValueError("decision=other requires edited_ops")
            if apply_service is None:
                raise RuntimeError("apply_service is required for yes/other decisions")

            # pack_hash 防漂移 + old_value 深度比较
            pack = self._verify_pack_freshness(session.run_id, session.pack_hash)
            for op_dict in edited_ops:
                op = ReviewOp(**op_dict)
                # 校验 target 前缀
                if not op.target.startswith(("param_sheet/", "checkpoint/")):
                    raise ValueError(f"Invalid target prefix: {op.target}")
                # 校验 target 存在 + old_value 匹配
                if op.target not in pack.target_index:
                    raise ValueError(
                        f"edited_ops target not found: {op.target!r} "
                        f"not in pack.target_index"
                    )
                current = pack.target_index[op.target]
                if not deep_equal(op.old_value, current):
                    raise ValueError(
                        f"edited_ops old_value mismatch: {op.target!r} "
                        f"expected={current}, got={op.old_value}"
                    )

            apply_service.apply_ops(
                run_id=session.run_id,
                ops=edited_ops,
                pack_hash=session.pack_hash,
                prepare_rerun=False,
            )
            record.decision = "edited"
            record.human_edited_ops = edited_ops
            record.decided_by = decided_by
            record.decided_at = datetime.now(timezone.utc)
            record.applied_run_id = session.run_id

            # 其余 pending proposal → stale
            self._stale_other_proposals(session, record.id)

        else:
            raise ValueError(f"Invalid decision: {decision}, must be yes/no/other")

        # 检查 session 是否所有 proposal 均已终态 → auto close
        self._maybe_close_session(session)

        db.session.commit()

        return self.get_review(session_id)

    # ── Helpers ──────────────────────────────────────────────────

    def _stale_other_proposals(self, session: StaticReviewSession, except_record_id: str) -> None:
        """除指定 record 外，其余 pending proposal → stale。"""
        for r in session.proposals:
            if r.id != except_record_id and r.decision == "pending":
                r.decision = "stale"

    def _verify_pack_freshness(self, run_id: str, expected_hash: str) -> Any:
        """重建 pack 并验证 hash 一致性 (pack_hash 防漂移)。

        返回新 pack 供后续校验 (如 other 的 old_value 深度比较)。
        """
        pack = self._pack_builder.build(run_id)
        if pack.pack_hash != expected_hash:
            raise ValueError(
                f"pack_hash mismatch: session stored {expected_hash!r}, "
                f"but rebuilt pack has {pack.pack_hash!r}. "
                f"Run may have changed since review — please re-run static review."
            )
        return pack

    def _maybe_close_session(self, session: StaticReviewSession) -> None:
        """若 session 所有 proposal 均已终态 (非 pending)，自动关闭。"""
        terminal_states = {"approved", "rejected", "edited", "stale"}
        all_terminal = all(
            r.decision in terminal_states
            for r in session.proposals
        )
        if all_terminal and session.proposals:
            session.status = "closed"
            session.updated_at = datetime.now(timezone.utc)

    def _serialize_pack_for_llm(self, pack: Any) -> dict[str, Any]:
        """将 InspectionContextPack 序列化为 LLM 友好的 JSON。"""
        pack_dict = pack.model_dump() if hasattr(pack, "model_dump") else pack
        result: dict[str, Any] = {}

        for key in ("run_id", "pack_hash", "pack_mode", "truncated", "token_budget"):
            if key in pack_dict:
                result[key] = pack_dict[key]

        for section in ("run_meta", "param_sheet", "node_chain", "physical_assets", "runtime_env"):
            section_data = pack_dict.get(section, [])
            result[section] = section_data if isinstance(section_data, list) else []

        result["target_index"] = pack_dict.get("target_index", {})

        evidence_index = pack_dict.get("evidence_index", {})
        result["evidence_ids"] = sorted(evidence_index.keys()) if isinstance(evidence_index, dict) else []

        return result

    def _call_reviewer_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        llm_config_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """调用 LLM API，返回解析后的 JSON dict。"""
        # 获取 LLM 配置
        config = None
        if llm_config_id:
            config = db.session.get(LLMConfig, llm_config_id)
        if not config:
            config = LLMConfig.query.filter_by(is_active=True).first()
        if not config:
            config = LLMConfig.query.first()
        if not config:
            raise RuntimeError("No LLM config available for reviewer")

        api_key = (config.api_key or "").strip()
        base_url = (config.base_url or "").strip().rstrip("/")
        model = (config.model_name or "").strip()
        provider = (getattr(config, "provider", "") or "").strip()

        if not base_url:
            raise RuntimeError("LLM config has no base_url")

        # 构建请求
        if provider in ("ollama",):
            api_url = f"{base_url}/api/chat"
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.2},
            }
            headers = {"Content-Type": "application/json"}
        else:
            if not base_url.endswith("/v1"):
                base_url = f"{base_url}/v1"
            api_url = f"{base_url}/chat/completions"
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
            }
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        # 发送请求
        timeout = httpx.Timeout(connect=15.0, read=120.0, write=60.0)
        with httpx.Client(timeout=timeout, verify=False) as client:
            resp = client.post(api_url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        # 提取 content
        if provider in ("ollama",):
            content = data.get("message", {}).get("content", "")
        else:
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

        # 尝试解析 JSON
        text = content.strip()
        try:
            return _json.loads(text)
        except _json.JSONDecodeError:
            pass

        # 尝试移除 markdown fence
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)
            try:
                return _json.loads(text)
            except _json.JSONDecodeError:
                pass

        return {"raw_text": content}

    # _deep_equal moved to src.utils.deep_equal; use deep_equal() directly above.
