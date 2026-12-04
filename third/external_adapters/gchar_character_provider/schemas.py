"""
gchar character provider — shared schemas.

These schemas define the REST API contract between L-Port and the
gchar sidecar. The sidecar is an EXTERNAL_OPTIONAL_NOT_BUNDLED adapter.
"""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional


class SidecarStatus(str, Enum):
    OK = "ok"
    MISS = "miss"
    UNAVAILABLE = "unavailable"
    ERROR = "error"


# ── Request types ────────────────────────────────────────────────────────────

@dataclass
class NameLookupRequest:
    """Look up a character by name."""
    query: str = ""
    locale: str = "zh-CN"
    franchise_hint: str = ""


@dataclass
class FuzzySearchRequest:
    """Fuzzy name search for ambiguous queries."""
    query: str = ""
    locale: str = "zh-CN"
    franchise_hint: str = ""
    max_candidates: int = 5


@dataclass
class DisambiguationRequest:
    """Resolve ambiguity between similar-name characters."""
    query: str = ""
    locale: str = "zh-CN"
    candidates: List[str] = field(default_factory=list)
    franchise_hint: str = ""


# ── Response types ───────────────────────────────────────────────────────────

@dataclass
class CharacterCandidate:
    """A single character candidate from gchar."""
    display_name: str = ""
    aliases: List[str] = field(default_factory=list)
    game: str = ""               # e.g. "Honkai: Star Rail"
    game_entity_id: str = ""     # gchar internal ID
    rarity: str = ""             # e.g. "4****", "5*****"
    metadata: Dict[str, Any] = field(default_factory=dict)  # element, destiny, etc.
    score: float = 0.0           # match score
    risk_flags: List[str] = field(default_factory=list)


@dataclass
class CharacterResponse:
    """Standard gchar sidecar response envelope."""
    provider_id: str = "gchar"
    status: SidecarStatus = SidecarStatus.MISS
    evidence_level: str = "E1_name_only_evidence"
    token_verified: bool = False  # ALWAYS false from gchar
    candidates: List[CharacterCandidate] = field(default_factory=list)
    provenance: Dict[str, Any] = field(default_factory=lambda: {
        "source": "narugo1992/gchar",
        "not_lport_owned_data": True,
        "third_party_data": True,
    })
    diagnostics: Dict[str, Any] = field(default_factory=lambda: {
        "latency_ms": 0.0,
    })
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "status": self.status.value,
            "evidence_level": self.evidence_level,
            "token_verified": self.token_verified,
            "candidates": [
                {
                    "display_name": c.display_name,
                    "aliases": list(c.aliases),
                    "game": c.game,
                    "game_entity_id": c.game_entity_id,
                    "rarity": c.rarity,
                    "metadata": dict(c.metadata),
                    "score": c.score,
                    "risk_flags": list(c.risk_flags),
                }
                for c in self.candidates
            ],
            "provenance": dict(self.provenance),
            "diagnostics": dict(self.diagnostics),
            "risk_flags": list(self.risk_flags),
        }
