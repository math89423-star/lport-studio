# backend/app/schemas/static_review.py
"""Phase A API DTO — 请求/响应模型。"""

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field
from src.schemas.static_review_ir import ReviewOp


class CreateStaticReviewRequest(BaseModel):
    run_id: str
    reviewer_llm_config_id: Optional[str] = None
    pack_mode: Literal["standard", "large"] = "standard"


class DecideProposalRequest(BaseModel):
    decision: Literal["yes", "no", "other"]
    edited_ops: Optional[list[ReviewOp]] = None
    decided_by: Optional[str] = None


class StaticReviewSessionDTO(BaseModel):
    session_id: str
    run_id: str
    pack_hash: str
    status: str
    findings: list[dict[str, Any]] = Field(default_factory=list)
    proposals: list[dict[str, Any]] = Field(default_factory=list)
    lint_failures: list[dict[str, Any]] = Field(default_factory=list)
