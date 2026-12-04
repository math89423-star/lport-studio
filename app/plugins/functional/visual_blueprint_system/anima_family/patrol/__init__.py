"""
C5.3 — Passive Patrol Report.

Deterministic L0 patrol collector + agent-readable summary.
No LLM calls. No automatic actions. C6-ready data fields only.

Blueprint ref: §C5.3 Passive Patrol Report
"""

from .schemas import (
    PatrolReport,
    PatrolIssue,
    PatrolAssetSummary,
    ReleaseCleanSummary,
)
from .collector import (
    collect_patrol,
    ISSUE_TO_BLAME,
    RECOMMENDED_ACTIONS,
    _severity_for,
    _generate_agent_summary,
)

__all__ = [
    "PatrolReport",
    "PatrolIssue",
    "PatrolAssetSummary",
    "ReleaseCleanSummary",
    "collect_patrol",
    "ISSUE_TO_BLAME",
    "RECOMMENDED_ACTIONS",
    "_severity_for",
    "_generate_agent_summary",
]
