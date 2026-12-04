"""Retrieval → TagAligner data contract.

Defines the Pydantic models that ContextPrep passes to TagAligner.
Freeze after Phase 0 sign-off — changes require gold set re-evaluation.
"""

from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field


class TagHint(BaseModel):
    """A single retrieved tag hint."""

    tag: str = Field(description="Canonical Danbooru tag name (en)")
    zh: str = Field(default="", description="zh_gloss — Chinese gloss")
    score: float = Field(ge=0.0, le=1.0, description="Retrieval relevance score")
    category: str = Field(default="", description="category/subcategory, e.g. 'body/hair_color'")
    source: Literal["exact", "lexical", "embedding"] = Field(
        default="exact", description="Which retrieval path produced this hint"
    )


class RetrievedHints(BaseModel):
    """Confidence-tiered retrieval results."""

    high_confidence: List[TagHint] = Field(
        default_factory=list, description="score >= 0.7 — auto-apply candidate"
    )
    medium_confidence: List[TagHint] = Field(
        default_factory=list, description="0.4 <= score < 0.7 — suggest, user confirms"
    )
    low_confidence: List[TagHint] = Field(
        default_factory=list, description="score < 0.4 — weak signal, may discard"
    )
    expansion_candidates: List[TagHint] = Field(
        default_factory=list, description="Co-occurrence expansion hints (Phase 2+)"
    )


class RetrievalConstraints(BaseModel):
    """Guardrails applied during retrieval → alignment."""

    do_not_force_all_hints: bool = Field(
        default=True, description="Only apply hints that align with user intent"
    )
    respect_user_intent: bool = Field(
        default=True, description="User's semantic focus overrides retriever scores"
    )
    prefer_canonical_danbooru_tags: bool = Field(
        default=True, description="Prefer canonical form over alias/synonym"
    )


class RetrievalResult(BaseModel):
    """Top-level envelope passed from ContextPrep to TagAligner."""

    user_prompt: str = Field(description="Original user query string")
    retrieved_hints: RetrievedHints = Field(default_factory=RetrievedHints)
    constraints: RetrievalConstraints = Field(default_factory=RetrievalConstraints)
