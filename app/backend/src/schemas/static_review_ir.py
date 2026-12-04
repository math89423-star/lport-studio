# backend/app/schemas/static_review_ir.py
"""Phase A 静态审查 IR — Evidence, ContextPack, ReviewProposalIR

模型族无关。reviewer LLM 输出必须符合此 schema，proposal_linter 据此硬校验。
"""

from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

SectionName = Literal[
    "run_meta",
    "param_sheet",
    "node_chain",
    "physical_assets",
    "runtime_env",
]


class EvidenceFact(BaseModel):
    """ContextPack 中的单条证据事实。"""
    evidence_id: str
    section: SectionName
    target_path: Optional[str] = None
    fact: dict[str, Any]
    source_ref: Optional[dict[str, Any]] = None
    truncated: bool = False
    original_length: Optional[int] = None


class InspectionContextPack(BaseModel):
    """巡检上下文包 — 0 LLM 确定性组装，reviewer 的唯一信息源。"""
    run_id: str
    pack_hash: str
    pack_mode: Literal["standard", "large"] = "standard"
    run_meta: list[EvidenceFact] = Field(default_factory=list)
    param_sheet: list[EvidenceFact] = Field(default_factory=list)
    node_chain: list[EvidenceFact] = Field(default_factory=list)
    physical_assets: list[EvidenceFact] = Field(default_factory=list)
    runtime_env: list[EvidenceFact] = Field(default_factory=list)
    target_index: dict[str, Any] = Field(default_factory=dict)
    evidence_index: dict[str, EvidenceFact] = Field(default_factory=dict)
    token_budget: dict[str, Any] = Field(default_factory=dict)
    truncated: bool = False


# ── ReviewProposalIR ──────────────────────────────────────────────

Severity = Literal["P0", "P1", "P2"]
ReviewDimension = Literal[
    "param_validity",
    "param_coherence",
    "resource_feasibility",
    "chain_consistency",
    "intent_fidelity",
    "information_sufficiency",
]


class ReviewFinding(BaseModel):
    """审查发现 — 一条诊断，必须引用 evidence。"""
    model_config = ConfigDict(extra='forbid')
    finding_id: str
    severity: Severity
    dimension: ReviewDimension
    claim: str
    evidence_refs: list[str] = Field(min_length=1)


class ReviewOp(BaseModel):
    """单条修改操作 — Phase A 只允许 replace。"""
    model_config = ConfigDict(extra='forbid')
    op: Literal["replace"]
    target: str
    old_value: Any
    new_value: Any


class ReviewProposal(BaseModel):
    """修改提案 — 必须挂载 finding, 至少 1 个 op。"""
    model_config = ConfigDict(extra='forbid')
    proposal_id: str
    finding_id: str
    ops: list[ReviewOp] = Field(min_length=1)
    rationale: str
    expected_effect: str
    evidence_refs: list[str] = Field(min_length=1)


class ReviewProposalIR(BaseModel):
    """reviewer LLM 输出的顶层 IR。"""
    model_config = ConfigDict(extra='forbid')
    run_id: str
    pack_hash: str
    findings: list[ReviewFinding] = Field(default_factory=list)
    proposals: list[ReviewProposal] = Field(default_factory=list)
