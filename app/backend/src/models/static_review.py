"""Phase A 静态审查数据模型

三张独立表，不复用 HumanReviewRecord:
  - StaticReviewSession: 一次审查会话
  - ReviewProposalRecord: 一条审查提案及其决策
  - ReviewLintFailure: linter 硬失败记录
"""

import uuid
from datetime import datetime

from src.core.extensions import db


class StaticReviewSession(db.Model):
    """静态审查会话 — 一次 run 的审查。

    status 流转:
      pack_built → reviewed (linter pass)
      pack_built → lint_failed (linter fail)
      reviewed → decided (全部 proposal 已决策)
      reviewed → stale (任一 proposal 被 yes/other 后其余 stale)
    """

    __tablename__ = "static_review_sessions"
    __table_args__ = {"extend_existing": True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    run_id = db.Column(db.String(36), nullable=False, index=True)
    pack_hash = db.Column(db.String(80), nullable=False, index=True)
    pack_snapshot = db.Column(db.JSON, nullable=False)
    reviewer_llm_config_id = db.Column(db.String(36), nullable=True)
    raw_llm_output = db.Column(db.JSON, nullable=True)
    status = db.Column(
        db.String(20),
        nullable=False,
        default="pack_built",
    )
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow,
    )

    # relationships
    proposals = db.relationship(
        "ReviewProposalRecord", backref="session", lazy="select",
        cascade="all, delete-orphan",
    )
    lint_failures = db.relationship(
        "ReviewLintFailure", backref="session", lazy="select",
        cascade="all, delete-orphan",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "pack_hash": self.pack_hash,
            "pack_snapshot": self.pack_snapshot,
            "reviewer_llm_config_id": self.reviewer_llm_config_id,
            "raw_llm_output": self.raw_llm_output,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ReviewProposalRecord(db.Model):
    """审查提案 — 一条一条独立持久化，逐条人类决策。"""

    __tablename__ = "review_proposal_records"
    __table_args__ = {"extend_existing": True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = db.Column(
        db.String(36),
        db.ForeignKey("static_review_sessions.id"),
        nullable=False,
        index=True,
    )
    finding = db.Column(db.JSON, nullable=False)
    proposal = db.Column(db.JSON, nullable=False)
    decision = db.Column(db.String(20), nullable=False, default="pending")
    # pending | approved | rejected | edited | stale
    human_edited_ops = db.Column(db.JSON, nullable=True)
    decided_by = db.Column(db.String(100), nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)
    applied_run_id = db.Column(db.String(36), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "finding": self.finding,
            "proposal": self.proposal,
            "decision": self.decision,
            "human_edited_ops": self.human_edited_ops,
            "decided_by": self.decided_by,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "applied_run_id": self.applied_run_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ReviewLintFailure(db.Model):
    """Linter 硬失败记录 — linter fail 时写入，不可重试不可 fallback。"""

    __tablename__ = "review_lint_failures"
    __table_args__ = {"extend_existing": True}

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = db.Column(
        db.String(36),
        db.ForeignKey("static_review_sessions.id"),
        nullable=False,
        index=True,
    )
    raw_llm_output = db.Column(db.JSON, nullable=False)
    failed_rules = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "raw_llm_output": self.raw_llm_output,
            "failed_rules": self.failed_rules,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
