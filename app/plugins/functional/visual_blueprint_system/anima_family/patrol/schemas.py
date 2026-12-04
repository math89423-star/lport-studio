"""
C5.3 — Patrol Report Schemas.

Deterministic, LLM-free patrol report types.
All schemas are asset-type agnostic (character + artist share same types).

Blueprint ref: §C5.3 Passive Patrol Report
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


# ── PatrolIssue ──────────────────────────────────────────────────────────────

@dataclass
class PatrolIssue:
    """A single issue found during deterministic patrol.

    AR-14: L0 patrol is purely deterministic. Severity is computed by fixed rules.
    AR-15: issue_type has 1:1 mapping to blame_layer.
    AR-16: recommended_human_action is a data field only — no execution path.
    """
    issue_id: str = ""
    issue_type: str = ""          # provider_unavailable | unresolved_asset | ...
    severity: str = "info"        # info | warn | block
    asset_type: Optional[str] = None   # character | artist | None (release-wide)
    anchor_id: Optional[str] = None
    blame_layer: str = ""         # external_provider | resolver | fidelity_chain | ...
    evidence: Dict[str, Any] = field(default_factory=dict)
    risk_flags: List[str] = field(default_factory=list)
    recommended_human_action: Optional[str] = None  # C6: data field only

    def to_dict(self) -> Dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "issue_type": self.issue_type,
            "severity": self.severity,
            "asset_type": self.asset_type,
            "anchor_id": self.anchor_id,
            "blame_layer": self.blame_layer,
            "evidence": dict(self.evidence),
            "risk_flags": list(self.risk_flags),
            "recommended_human_action": self.recommended_human_action,
        }


# ── PatrolAssetSummary ───────────────────────────────────────────────────────

@dataclass
class PatrolAssetSummary:
    """Per-asset summary for agent inspection.

    One per ResolvedAssetAnchor — covers resolution, fidelity, safety status.
    """
    asset_type: str = ""              # character | artist
    anchor_id: str = ""
    asset_token: Optional[str] = None
    resolution_status: str = "unresolved"
    token_verified: bool = False
    renderer_gate: str = "restrict"
    fidelity_status: Optional[str] = None    # PASS | HARD_FAIL | None (no pin)
    safety_status: Optional[str] = None      # pass | restrict | block
    provider_sources: List[str] = field(default_factory=list)
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "asset_type": self.asset_type,
            "anchor_id": self.anchor_id,
            "asset_token": self.asset_token,
            "resolution_status": self.resolution_status,
            "token_verified": self.token_verified,
            "renderer_gate": self.renderer_gate,
            "fidelity_status": self.fidelity_status,
            "safety_status": self.safety_status,
            "provider_sources": list(self.provider_sources),
            "risk_flags": list(self.risk_flags),
        }


# ── ReleaseCleanSummary ──────────────────────────────────────────────────────

@dataclass
class ReleaseCleanSummary:
    """Release boundary cleanliness check result.

    C5.5: release clean scanner is part of Patrol.
    release_pollution is a BLOCK issue.
    """
    scanned: bool = False
    clean: bool = True
    third_party_files: List[str] = field(default_factory=list)
    external_source_assets: List[str] = field(default_factory=list)
    unknown_logs_present: bool = False
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scanned": self.scanned,
            "clean": self.clean,
            "third_party_files": list(self.third_party_files),
            "external_source_assets": list(self.external_source_assets),
            "unknown_logs_present": self.unknown_logs_present,
            "notes": self.notes,
        }


# ── PatrolReport ─────────────────────────────────────────────────────────────

@dataclass
class PatrolReport:
    """Deterministic patrol report — C5 core deliverable.

    AR-14:
      - L0 patrol is purely deterministic, no LLM calls.
      - patrol_status / severity / blame_layer computed by fixed rules.
      - agent_readable_summary is derived from L0 data only, never softens/upgrades.

    AR-16:
      - recommended_human_action is a data field only, no execution path.
      - C6 may wire it to action systems, but C5 does not.

    Patrol status rule:
      - Any issue.severity=block → patrol_status=block
      - Else any issue.severity=warn → patrol_status=warn
      - Else patrol_status=pass
    """
    run_id: str = ""
    patrol_status: str = "pass"     # pass | warn | block
    issues: List[PatrolIssue] = field(default_factory=list)
    asset_summaries: List[PatrolAssetSummary] = field(default_factory=list)
    release_summary: Optional[ReleaseCleanSummary] = None
    agent_readable_summary: str = ""
    generated_at: str = ""
    deterministic: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "patrol_status": self.patrol_status,
            "issues": [i.to_dict() for i in self.issues],
            "asset_summaries": [a.to_dict() for a in self.asset_summaries],
            "release_summary": self.release_summary.to_dict() if self.release_summary else None,
            "agent_readable_summary": self.agent_readable_summary,
            "generated_at": self.generated_at,
            "deterministic": self.deterministic,
        }
