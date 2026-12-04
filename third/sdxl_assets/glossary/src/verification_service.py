"""Glossary Verification Service — local, self-contained, no network dependency.

Per SDXL_Translator_Rearchitecture_Plan.md §5.2.1.
This is the executor of the §3.4 canonical verification red line:
every tag entering the final prompt MUST pass verify_canonical().

Usage::

    from .verification_service import GlossaryVerificationService
    svc = GlossaryVerificationService()
    svc.verify_canonical("white_hair")  # True
    svc.lookup_tag("white_hair")        # {en, zh_gloss, category, ...}
    svc.search_by_concept("撑伞", category_hint="pose")  # [candidate tags]
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict, Optional

_GLOSSARY_PATH = Path(__file__).parent.parent / "data/sdxl_visual_glossary.json"


class GlossaryVerificationService:
    """Local glossary lookup + canonical verification.

    Always available — no network, no external API.
    This is the deterministic red line that LLM-2's output must pass through.
    """

    def __init__(self):
        self._entries: List[dict] = []
        self._by_en: Dict[str, dict] = {}
        self._by_zh_gloss: Dict[str, List[dict]] = {}
        self._loaded = False

    def _ensure_loaded(self):
        if self._loaded:
            return
        with open(_GLOSSARY_PATH, "r", encoding="utf-8") as f:
            self._entries = json.load(f)
        for e in self._entries:
            en = e.get("en", "")
            if en:
                self._by_en[en.lower()] = e
            zh = e.get("zh_gloss", "")
            if zh:
                self._by_zh_gloss.setdefault(zh, []).append(e)
        self._loaded = True

    def reload(self):
        """Force reload from disk (e.g. after /api/reload)."""
        self._loaded = False
        self._entries.clear()
        self._by_en.clear()
        self._by_zh_gloss.clear()

    # ── primary API ─────────────────────────────────────────────────

    def lookup_tag(self, tag: str) -> Optional[dict]:
        """Look up a canonical tag by its English name.

        Returns the full glossary entry dict, or None if not found.
        The entry includes: en, zh_gloss, zh_aliases, synonyms, category,
        subcategory, tier, rating, rank, danbooru_safe, source.
        """
        self._ensure_loaded()
        return self._by_en.get(tag.lower())

    def verify_canonical(self, tag: str) -> bool:
        """Check whether a tag exists in the local glossary.

        This is the §3.4 red line: LLM-2's output tags MUST pass this check.
        Returns True if the tag is a real canonical Danbooru tag in our index.
        """
        self._ensure_loaded()
        return tag.lower() in self._by_en

    def verify_canonical_batch(self, tags: List[str]) -> Dict[str, bool]:
        """Batch verification for efficiency."""
        self._ensure_loaded()
        return {tag: tag.lower() in self._by_en for tag in tags}

    def search_by_concept(
        self, concept: str, *, category_hint: str = "", top_k: int = 10
    ) -> List[dict]:
        """Search for canonical tags matching a concept description.

        Used by LLM-2 to land a concrete canonical tag from a miss direction
        (e.g. "holding_umbrella 类" → search_by_concept("holding umbrella")).

        Searches en, zh_gloss, zh_aliases, and synonyms.
        If category_hint is provided, results in that category rank higher.
        """
        self._ensure_loaded()
        concept_lower = concept.lower().strip()
        if not concept_lower:
            return []

        # Normalize space/underscore variants: "holding umbrella" ↔ "holding_umbrella"
        concept_us = concept_lower.replace(" ", "_")
        concept_sp = concept_lower.replace("_", " ")

        scored: List[tuple[float, dict]] = []

        for entry in self._entries:
            en = entry.get("en", "").lower()
            zh = entry.get("zh_gloss", "").lower()
            aliases = [a.lower() for a in (entry.get("zh_aliases") or [])]
            synonyms = [s.lower() for s in entry.get("synonyms", [])]
            en_sp = en.replace("_", " ")  # for space-form matching

            score = 0.0

            # Exact match (try both space and underscore forms)
            if concept_lower == en or concept_lower == zh or concept_us == en:
                score = 1.0
            elif concept_lower in aliases:
                score = 1.0
            elif concept_lower in synonyms:
                score = 0.95
            # Substring match (both forms)
            elif concept_lower in en or concept_us in en:
                score = 0.7
            elif concept_lower in zh:
                score = 0.7
            elif en and (en in concept_lower or en in concept_us or en_sp in concept_lower):
                score = 0.6
            elif any(concept_lower in a for a in aliases):
                score = 0.65
            elif any(concept_lower in s for s in synonyms):
                score = 0.55

            if score <= 0:
                continue

            # Category hint bonus
            cat = entry.get("category", "")
            if category_hint and cat == category_hint:
                score += 0.15

            scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "en": e["en"],
                "zh_gloss": e.get("zh_gloss", ""),
                "category": e.get("category", ""),
                "subcategory": e.get("subcategory", ""),
                "score": round(s, 3),
            }
            for s, e in scored[:top_k]
        ]

    # ── index stats ──────────────────────────────────────────────────

    @property
    def index_size(self) -> int:
        self._ensure_loaded()
        return len(self._entries)

    def categories(self) -> List[str]:
        self._ensure_loaded()
        cats = set()
        for e in self._entries:
            c = e.get("category", "")
            if c:
                cats.add(c)
        return sorted(cats)
