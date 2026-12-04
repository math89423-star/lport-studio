"""pipeline_static_reviewer — 静态审查插件 schema 模块。

契约: 与 src/schemas/static_review_ir.py 保持严格对齐。
任何 src schema 变更必须同步此处。
"""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

# ══════════════════════════════════════════════════════════════════
# 共享类型 (与 src/schemas/static_review_ir.py 一致)
# ══════════════════════════════════════════════════════════════════

Severity = Literal["P0", "P1", "P2"]
ReviewDimension = Literal[
    "param_validity",
    "param_coherence",
    "resource_feasibility",
    "chain_consistency",
    "intent_fidelity",
    "information_sufficiency",       # AR-45-2
]


class EvidenceFactSchema(BaseModel):
    evidence_id: str
    section: str
    target_path: Optional[str] = None
    fact: Dict[str, Any]
    source_ref: Optional[Dict[str, Any]] = None
    truncated: bool = False
    original_length: Optional[int] = None


class InspectionContextPackInput(BaseModel):
    """插件输入 — ContextPack 完整结构"""
    run_id: str
    pack_hash: str
    pack_mode: str = "standard"
    run_meta: List[EvidenceFactSchema] = Field(default_factory=list)
    param_sheet: List[EvidenceFactSchema] = Field(default_factory=list)
    node_chain: List[EvidenceFactSchema] = Field(default_factory=list)
    physical_assets: List[EvidenceFactSchema] = Field(default_factory=list)
    runtime_env: List[EvidenceFactSchema] = Field(default_factory=list)
    target_index: Dict[str, Any] = Field(default_factory=dict)
    evidence_index: Dict[str, Any] = Field(default_factory=dict)
    token_budget: Dict[str, Any] = Field(default_factory=dict)
    truncated: bool = False


# ══════════════════════════════════════════════════════════════════
# 输出模型 (LLM 产出, extra='forbid' — AR-45-1)
# ══════════════════════════════════════════════════════════════════

class ReviewFindingOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    finding_id: str
    severity: Severity
    dimension: ReviewDimension
    claim: str
    evidence_refs: List[str] = Field(min_length=1)


class ReviewOpOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    op: Literal["replace"]
    target: str
    old_value: Any
    new_value: Any


class ReviewProposalOutput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    proposal_id: str
    finding_id: str
    ops: List[ReviewOpOutput] = Field(min_length=1)
    rationale: str
    expected_effect: str
    evidence_refs: List[str] = Field(min_length=1)


class ReviewProposalIROutput(BaseModel):
    """插件输出 — 与 src/schemas/static_review_ir.ReviewProposalIR 严格一致"""
    model_config = ConfigDict(extra='forbid')
    run_id: str
    pack_hash: str
    findings: List[ReviewFindingOutput] = Field(default_factory=list)
    proposals: List[ReviewProposalOutput] = Field(default_factory=list)
