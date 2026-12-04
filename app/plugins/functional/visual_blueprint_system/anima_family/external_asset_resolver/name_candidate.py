"""
Node R — NameCandidate extraction and Q-CLEAN cleaning.

Extracts English name candidates from VisualBlueprintIR text_en fields,
cleans them into structured NameCandidate objects, and generates
token candidates for provider verification.

Hard constraints:
  - text_en is ALWAYS a candidate, NEVER directly canonical_tag
  - token_verified=true only from site_tags/Live exact check
  - No Chinese→English translation (LLM already did that)
  - No hardcoded character mappings
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

import logging

_logger = logging.getLogger(__name__)


# ── NameCandidate ──────────────────────────────────────────────────────────────

CandidateSource = Literal[
    "ir_text_en",
    "ir_asset_mention",
    "gchar",
    "raw_text_cn",
    "user_typed_token",
]


@dataclass
class NameCandidate:
    """A cleaned English name candidate extracted from IR text_en or other sources.

    This is E0/E1 evidence ONLY — never token_verified.
    Token verification requires a separate site_tags/Live exact check.
    """

    value: str  # Original cleaned value (preserving case)
    normalized_value: str  # Lowercased, normalized
    source: CandidateSource
    source_concept_id: Optional[str] = None
    source_mention_id: Optional[str] = None
    series_candidate: Optional[str] = None
    confidence_hint: float = 0.5
    evidence_level: str = "E0_name_candidate"
    risk_flags: List[str] = field(default_factory=list)
    raw_value: str = ""  # Unprocessed original text

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": self.value,
            "normalized_value": self.normalized_value,
            "source": self.source,
            "source_concept_id": self.source_concept_id,
            "source_mention_id": self.source_mention_id,
            "series_candidate": self.series_candidate,
            "confidence_hint": self.confidence_hint,
            "evidence_level": self.evidence_level,
            "risk_flags": self.risk_flags,
            "raw_value": self.raw_value,
        }


# ── Q-CLEAN descriptor patterns ───────────────────────────────────────────────

# Descriptors to strip from end of name (case-insensitive)
_DESCRIPTOR_PATTERNS = [
    r"\bcharacter\b",
    r"\bgame\s+character\b",
    r"\banime\s+character\b",
    r"\bplayable\s+character\b",
    r"\bfrom\s+\S+(?:\s+\S+){0,3}\s*$",  # "from Honkai Star Rail"
    r"\bin\s+\S+(?:\s+\S+){0,3}\s*$",  # "in Honkai Star Rail"
    r"\bunit\b",
    r"\bplayable\b",
]

# Words that indicate a descriptive phrase rather than a character name
_NO_NAME_INDICATORS = [
    r"^a\s+\S+\s+girl",
    r"^a\s+\S+\s+boy",
    r"^a\s+\S+\s+woman",
    r"^a\s+\S+\s+man",
    r"^a\s+\S+\s+person",
    r"^a\s+\S+\s+character",
    r"^a\s+\S+[-]?haired",
    r"^an?\s+anime\s+girl",
    r"^an?\s+anime\s+boy",
    r"^the\s+character\b",
    r"^some\s+\S+\s+girl",
    r"^unknown\s+character",
]


# ── Extraction ─────────────────────────────────────────────────────────────────


def extract_name_candidates(visual_blueprint: Dict[str, Any]) -> List[NameCandidate]:
    """Extract NameCandidate objects from a VisualBlueprintIR dict.

    Sources (in priority order):
      1. key_concepts with dimension=character → text_en
      2. asset_mentions → text_en_hint (if present)
      3. panoramic_narrative.en (low priority, only if subject is clear)

    Each extracted candidate goes through Q-CLEAN.
    """
    candidates: List[NameCandidate] = []
    seen_normalized: set = set()

    # ── Source 1: key_concepts (character dimension) ─────────────────────
    for kc in visual_blueprint.get("key_concepts", []) or []:
        if not isinstance(kc, dict):
            continue
        dim = kc.get("dimension", "")
        if dim != "character":
            continue
        text_en = (kc.get("text_en") or "").strip()
        if not text_en:
            continue

        cleaned = clean_name_candidate(
            raw_text=text_en,
            source="ir_text_en",
            source_concept_id=kc.get("concept_id"),
            source_mention_id=None,
        )

        if cleaned is None:
            continue  # no_clear_name_candidate

        key = cleaned.normalized_value
        if cleaned.series_candidate:
            key += "|" + cleaned.series_candidate
        if key not in seen_normalized:
            seen_normalized.add(key)
            candidates.append(cleaned)

    # ── Source 2: asset_mentions text_en_hint ────────────────────────────
    for mention in visual_blueprint.get("asset_mentions", []) or []:
        if not isinstance(mention, dict):
            continue
        text_en_hint = (mention.get("text_en_hint") or "").strip()
        if not text_en_hint:
            continue

        cleaned = clean_name_candidate(
            raw_text=text_en_hint,
            source="ir_asset_mention",
            source_concept_id=None,
            source_mention_id=mention.get("mention_id"),
        )

        if cleaned is None:
            continue

        key = cleaned.normalized_value
        if cleaned.series_candidate:
            key += "|" + cleaned.series_candidate
        if key not in seen_normalized:
            seen_normalized.add(key)
            candidates.append(cleaned)

    # ── Source 3: panoramic_narrative.en (low priority) ──────────────────
    pn = visual_blueprint.get("panoramic_narrative", {}) or {}
    pn_en = (pn.get("en") or "").strip()
    if pn_en and len(candidates) == 0:
        # Only use as last resort if no structured candidates found.
        # Extract first proper noun phrase as tentative name.
        cleaned = _extract_subject_from_narrative(pn_en)
        if cleaned is not None:
            key = cleaned.normalized_value
            if cleaned.series_candidate:
                key += "|" + cleaned.series_candidate
            if key not in seen_normalized:
                seen_normalized.add(key)
                candidates.append(cleaned)

    return candidates


# ── Q-CLEAN ────────────────────────────────────────────────────────────────────


def clean_name_candidate(
    raw_text: str,
    source: CandidateSource = "ir_text_en",
    source_concept_id: Optional[str] = None,
    source_mention_id: Optional[str] = None,
) -> Optional[NameCandidate]:
    """Clean a raw text_en string into a structured NameCandidate.

    Q-CLEAN steps:
      1. Trim whitespace
      2. Normalize quotes, fullwidth spaces, dashes
      3. Remove trailing punctuation
      4. Lowercase for normalized_value, preserve original for value
      5. Extract series from parenthetical content
      6. Remove trailing descriptors
      7. Generate alias variants (de-articled, etc.)
      8. Return None if no clear name candidate

    Example:
        "The Herta (Honkai: Star Rail character)"
        → NameCandidate(value="The Herta", normalized_value="the herta",
                        series_candidate="honkai: star rail")

    Returns None if text is purely descriptive with no identifiable name.
    """
    if not raw_text or not raw_text.strip():
        return None

    text = raw_text.strip()

    # Step 2: Normalize quotes, fullwidth spaces, dashes
    text = text.replace("“", '"').replace("”", '"')  # curly quotes
    text = text.replace("‘", "'").replace("’", "'")  # curly single quotes
    text = text.replace("　", " ")  # fullwidth space
    text = text.replace("－", "-")  # fullwidth dash

    # Step 3: Remove trailing punctuation (but preserve internal punctuation)
    text = re.sub(r'[.!?,;:]+$', '', text).strip()

    # Step 4: Check for no_clear_name_candidate patterns
    lower_text = text.lower().strip()
    for pattern in _NO_NAME_INDICATORS:
        if re.match(pattern, lower_text):
            return None

    # Step 5: Extract series from parenthetical content
    name_part = text
    series_candidate: Optional[str] = None
    removed_descriptors: List[str] = []

    # Find parenthetical content
    paren_match = re.search(r'\(([^)]+)\)$', text)
    if paren_match:
        paren_content = paren_match[1].strip()
        lower_paren = paren_content.lower()

        # Check if parenthetical is descriptive (series, "character", etc.)
        is_descriptive = any(kw in lower_paren for kw in [
            "character", "game", "series", "from", "honkai", "genshin",
            "star rail", "impact", "wuthering", "arknights",
        ])

        if is_descriptive:
            # Extract series candidate from parenthetical
            name_part = text[:paren_match.start()].strip()
            extracted_series = _extract_series_from_text(paren_content)
            if extracted_series:
                series_candidate = extracted_series
            # Track removed content
            removed_descriptors.append(paren_content)
        else:
            # Parenthetical might be part of the name (e.g., puppet variant)
            # Keep it as a candidate variant
            pass

    # Step 6: Remove trailing descriptors
    for pattern in _DESCRIPTOR_PATTERNS:
        m = re.search(pattern, name_part, re.IGNORECASE)
        if m:
            removed_descriptors.append(m.group(0))
            name_part = name_part[:m.start()].strip()

    # Clean up any remaining parenthetical in name_part (from mid-string parens)
    name_part = re.sub(r'\s*\([^)]*\)\s*', ' ', name_part).strip()
    # Clean up multiple spaces
    name_part = re.sub(r'\s+', ' ', name_part).strip()

    if not name_part or len(name_part) < 2:
        return None

    # Re-check after cleaning
    lower_name = name_part.lower().strip()
    for pattern in _NO_NAME_INDICATORS:
        if re.match(pattern, lower_name):
            return None

    # Step 7: Generate normalized value
    normalized = lower_name

    risk_flags: List[str] = []
    if removed_descriptors:
        risk_flags.append("descriptors_removed")
    if series_candidate is None:
        risk_flags.append("no_series_extracted")

    # Step 8: Build NameCandidate
    return NameCandidate(
        value=name_part,
        normalized_value=normalized,
        source=source,
        source_concept_id=source_concept_id,
        source_mention_id=source_mention_id,
        series_candidate=series_candidate,
        confidence_hint=0.7 if series_candidate else 0.4,
        evidence_level="E0_name_candidate",
        risk_flags=risk_flags,
        raw_value=raw_text,
    )


def generate_variants(candidate: NameCandidate) -> List[NameCandidate]:
    """Generate alias variants from a cleaned NameCandidate.

    Variants:
      - De-articled: "the herta" → "herta"
      - With article preserved: "the herta" (higher priority)
    """
    variants: List[NameCandidate] = []

    nv = candidate.normalized_value
    # De-article: remove leading "the ", "a ", "an "
    for article in ["the ", "a ", "an "]:
        if nv.startswith(article):
            de_articled = nv[len(article):]
            variant = NameCandidate(
                value=candidate.value[len(article):].strip(),
                normalized_value=de_articled,
                source=candidate.source,
                source_concept_id=candidate.source_concept_id,
                source_mention_id=candidate.source_mention_id,
                series_candidate=candidate.series_candidate,
                confidence_hint=candidate.confidence_hint - 0.1,
                evidence_level="E0_name_candidate",
                risk_flags=candidate.risk_flags + ["de_articled_variant"],
                raw_value=candidate.raw_value,
            )
            variants.append(variant)
            break

    return variants


# ── Token candidate generation ─────────────────────────────────────────────────


def generate_token_candidates(
    candidate: NameCandidate,
    series_tag: str = "",
) -> List[str]:
    """Generate possible Danbooru token forms from a name + series.

    Example:
        name="the herta", series="honkai:_star_rail"
        → ["the_herta_(honkai:_star_rail)"]

    Rules:
      - Lowercase
      - Spaces → underscores
      - Preserve numbers and necessary symbols
      - Series uses canonical copyright tag format

    Does NOT verify — generated tokens must pass site_tags/Live exact check.
    """
    tokens: List[str] = []

    name_normalized = candidate.normalized_value.replace(" ", "_")
    # Remove any characters that aren't valid in Danbooru tags
    name_normalized = re.sub(r'[^a-z0-9_()\-.]', '', name_normalized)

    if not name_normalized:
        return tokens

    series_normalized = series_tag.strip().lower().replace(" ", "_") if series_tag else ""
    if series_normalized:
        tokens.append(f"{name_normalized}_({series_normalized})")
    tokens.append(name_normalized)  # without series as fallback

    return tokens


# ── Helpers ────────────────────────────────────────────────────────────────────


def _extract_series_from_text(text: str) -> Optional[str]:
    """Extract a franchise/series name from descriptive text.

    Uses a thin mapping of known series names (franchise → canonical).
    Does NOT contain character name mappings.
    """
    lower = text.lower().strip()

    # Thin franchise alias map — series names only, no character content
    series_keywords = {
        "honkai: star rail": "honkai:_star_rail",
        "honkai star rail": "honkai:_star_rail",
        "star rail": "honkai:_star_rail",
        "hsr": "honkai:_star_rail",
        "honkai impact 3rd": "honkai_impact_3rd",
        "honkai impact": "honkai_impact_3rd",
        "genshin impact": "genshin_impact",
        "genshin": "genshin_impact",
        "wuthering waves": "wuthering_waves",
        "wuthering": "wuthering_waves",
        "zenless zone zero": "zenless_zone_zero",
        "zzz": "zenless_zone_zero",
        "arknights": "arknights",
    }

    for keyword, canonical in series_keywords.items():
        if keyword in lower:
            return canonical

    return None


def _extract_subject_from_narrative(narrative_en: str) -> Optional[NameCandidate]:
    """Extract a tentative name candidate from a narrative English sentence.

    This is a low-priority fallback when no structured candidates exist.
    Looks for proper noun patterns and character name indicators.
    """
    if not narrative_en or not narrative_en.strip():
        return None

    # Try to find a proper name pattern: Capitalized words that look like names
    # Simple heuristic: find "named X" or "called X" or proper noun phrases
    name_patterns = [
        r'(?:named|called)\s+["“]?([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})',  # "named Herta"
        r'\b([A-Z][a-z]+\s+(?:the\s+)?[A-Z][a-z]+)\b',  # "The Herta" or "March 7th"
    ]

    for pattern in name_patterns:
        m = re.search(pattern, narrative_en)
        if m:
            name = m.group(1).strip()
            if len(name) >= 3:
                # Check it's not purely descriptive
                lower = name.lower()
                is_descriptive = any(
                    re.match(ind, lower) for ind in _NO_NAME_INDICATORS
                )
                if not is_descriptive:
                    return NameCandidate(
                        value=name,
                        normalized_value=lower,
                        source="ir_text_en",
                        source_concept_id=None,
                        source_mention_id=None,
                        series_candidate=None,
                        confidence_hint=0.3,
                        evidence_level="E0_name_candidate",
                        risk_flags=["extracted_from_narrative", "low_confidence"],
                        raw_value=narrative_en,
                    )

    return None
