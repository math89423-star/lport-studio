"""
Node R — ExternalAssetResolver enums.

Asset-type-agnostic, character is only the first profile.
Artist profile reuses the same enums (C5).
"""

from enum import Enum


class AssetType(str, Enum):
    CHARACTER = "character"
    ARTIST = "artist"


class TokenFormat(str, Enum):
    CANONICAL_DANBOORU_TAG = "canonical_danbooru_tag"
    ANIMA_ARTIST_AT_TOKEN = "anima_artist_at_token"


class Namespace(str, Enum):
    DANBOORU = "danbooru"
    ANIMA_ARTIST = "anima_artist"


class ResolutionStatus(str, Enum):
    RESOLVED_EXACT = "resolved_exact"
    RESOLVED_FUZZY = "resolved_fuzzy"
    AMBIGUOUS = "ambiguous"
    UNRESOLVED = "unresolved"


class EvidenceLevel(str, Enum):
    """E0–E4 evidence: token source authority.

    E0: LLM guess / raw text / user free input / text_en_hint — token_verified=false
    E1: gchar name hit / deepghs name index hit — no canonical token exact check — token_verified=false
    E2: site_tags snapshot exact match + category correct + series/copyright match — token_verified=true
    E3: Live Danbooru exact match — token_verified=true
    E4: snapshot + live consistent, or snapshot/live + character_index token match — token_verified=true
    """

    E0_NO_EVIDENCE = "E0_no_evidence"
    E1_NAME_ONLY = "E1_name_only_evidence"
    E2_SNAPSHOT_TOKEN_VERIFIED = "E2_snapshot_token_verified"
    E3_LIVE_TOKEN_VERIFIED = "E3_live_token_verified"
    E4_MULTI_SOURCE_VERIFIED = "E4_multi_source_verified"


class RendererGate(str, Enum):
    ALLOW = "allow"
    RESTRICT = "restrict"
    BLOCK = "block"


class AgeClass(str, Enum):
    ADULT = "adult"
    MINOR = "minor"
    UNKNOWN = "unknown"


class ProviderCapability(str, Enum):
    NAME_LOOKUP = "name_lookup"
    TOKEN_LOOKUP = "token_lookup"
    FUZZY_SEARCH = "fuzzy_search"
    APPEARANCE_LOOKUP = "appearance_lookup"
    DISAMBIGUATION = "disambiguation"
    CANONICAL_TOKEN = "canonical_token"


class ProviderStatus(str, Enum):
    """Provider call terminal status.

    C6.2A: MISS / TIMEOUT / UNAVAILABLE / ERROR must be distinguished in
    diagnostics, patrol, and frontend display. They have different blame layers
    and recommended actions.
    """
    OK = "ok"
    MISS = "miss"               # provider responded: no such tag
    TIMEOUT = "timeout"         # provider didn't respond within deadline
    UNAVAILABLE = "unavailable" # provider not running or not reachable
    ERROR = "error"             # provider responded but returned an error
    INVALID_SCHEMA = "invalid_schema"
    SKIPPED = "skipped"         # provider was available but not called (e.g. early exit)


class FallbackMode(str, Enum):
    NONE = "none"
    NO_CHARACTER_TOKEN = "no_character_token"
    DESCRIPTIVE_ENGLISH_MENTION = "descriptive_english_mention"  # C6.1F: unresolved but has cleaned English name


class SafetyRoute(str, Enum):
    SAFE_ONLY = "safe_only"
    STANDARD = "standard"
    EXPLICIT = "explicit"
