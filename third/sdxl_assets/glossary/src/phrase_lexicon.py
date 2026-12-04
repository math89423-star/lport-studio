"""Phrase lexicon — maps Chinese/English phrases to canonical Danbooru tags.

Built from reviewed core glossary entries. Used by QueryDecomposer for
longest-match concept unit extraction.

Key design: one phrase can map to multiple tags (e.g. "白发红瞳" → both
white_hair and red_eyes if it's in the lexicon as a compound — but compounds
are rare; the decomposer handles multi-concept phrases via segmentation).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

_GLOSSARY_DIR = Path(__file__).parent.parent


# ─── stop words — filtered from phrase candidates ─────────────────────

_STOP_WORDS: set[str] = {
    "一个", "一位", "少女", "角色", "画面", "看起来", "有点",
    "非常", "正在", "里面", "旁边", "上面", "下面", "前面", "后面",
    "整个", "全部", "各种", "那种", "这种", "什么", "怎么",
    "就是", "像是", "好像", "比如", "例如", "包括",
    "以及", "还有", "另外", "此外", "除了",
    "可以", "应该", "需要", "想要", "希望",
    "戴着", "穿着", "拿着", "站在", "坐在", "看上去",
    "看起来", "起来", "有点", "不是", "没有",
}

# Characters that double as context hints but shouldn't dominate retrieval
_CONTEXT_WORDS: Dict[str, tuple[str, float]] = {
    "少女": ("1girl", 0.4),
    "女孩": ("1girl", 0.4),
    "女生": ("1girl", 0.4),
    "少年": ("1boy", 0.4),
    "男孩": ("1boy", 0.4),
    "男生": ("1boy", 0.4),
    "女性": ("1girl", 0.3),
    "男性": ("1boy", 0.3),
    "女孩子": ("1girl", 0.4),
    "男孩子": ("1boy", 0.4),
}

# Visual dimension subcategories that get weight boost in long queries
_WEAK_CONCEPT_SUBCATEGORIES: set[str] = {
    "hair_color", "eye_color",       # body — easily drowned
    "body_pose", "gesture", "action", "gaze",  # pose — Round2 weakest
    "emotion", "mouth", "eye_expression",       # expression — subtle
}

_STRONG_CONCEPT_SUBCATEGORIES: set[str] = {
    "upper_body", "lower_body", "dress", "outerwear",  # clothing — dominates
    "location", "background",                           # scene — dominates
}


def _is_stop_word(text: str) -> bool:
    return text.strip() in _STOP_WORDS


# ─── phrase extraction ────────────────────────────────────────────────

def build_phrase_lexicon(
    entries: Optional[List[dict]] = None,
    *,
    tiers: Optional[List[str]] = None,
) -> Dict[str, List[dict]]:
    """Build phrase→tag mapping from reviewed core+common entries.

    Each phrase maps to a list of possible tag matches with metadata:
      {"en": "red_eyes", "category": "body", "subcategory": "eye_color",
       "priority": 1.0, "source": "zh_gloss"}

    Priority by source:
      zh_gloss   → 1.0  (canonical Chinese name)
      zh_aliases → 0.95 (verified aliases)
      en         → 0.7  (English canonical — users sometimes type English)
      synonyms   → 0.6  (English synonyms)

    Args:
        entries: Pre-filtered entry list. If None, auto-loads from
                 tags.json with tier filter (default: core+common).
        tiers: Override tier filter when entries is None.
               Defaults to ['core', 'common'].
    """
    if entries is None:
        entries = _load_reviewed_lexicon_entries(tiers=tiers)

    lexicon: Dict[str, List[dict]] = {}

    for entry in entries:
        en = entry["en"]
        cat = entry.get("category", "other")
        subcat = entry.get("subcategory", "")
        zh_gloss = entry.get("zh_gloss", "").strip()
        zh_aliases = [a.strip() for a in (entry.get("zh_aliases") or entry.get("zh", []))]
        synonyms = [s.strip() for s in entry.get("synonyms", [])]

        base_meta = {"en": en, "category": cat, "subcategory": subcat}

        # zh_gloss — highest priority
        if zh_gloss and not _is_stop_word(zh_gloss) and len(zh_gloss) >= 2:
            _add_phrase(lexicon, zh_gloss, {**base_meta, "priority": 1.0, "source": "zh_gloss"})

        # zh_aliases
        for alias in zh_aliases:
            if alias and not _is_stop_word(alias) and len(alias) >= 2:
                _add_phrase(lexicon, alias, {**base_meta, "priority": 0.95, "source": "zh_alias"})

        # en — normalize underscores to spaces for matching
        en_spaced = en.replace("_", " ")
        if en_spaced != en:
            _add_phrase(lexicon, en_spaced, {**base_meta, "priority": 0.7, "source": "en"})
        # Also add underscore form for exact match
        _add_phrase(lexicon, en, {**base_meta, "priority": 0.7, "source": "en"})

        # synonyms
        for syn in synonyms:
            if syn and len(syn) >= 2:
                syn_spaced = syn.replace("_", " ")
                if syn_spaced != syn:
                    _add_phrase(lexicon, syn_spaced, {**base_meta, "priority": 0.6, "source": "synonym"})
                _add_phrase(lexicon, syn, {**base_meta, "priority": 0.6, "source": "synonym"})

    return lexicon


def _add_phrase(lexicon: Dict[str, List[dict]], phrase: str, meta: dict):
    """Add phrase→tag mapping, deduplicating by tag en."""
    phrase_lower = phrase.lower()
    if phrase_lower not in lexicon:
        lexicon[phrase_lower] = []
    existing = {m["en"] for m in lexicon[phrase_lower]}
    if meta["en"] not in existing:
        lexicon[phrase_lower].append(meta)


def _load_reviewed_lexicon_entries(tiers: Optional[List[str]] = None) -> List[dict]:
    """Load reviewed entries for the phrase lexicon.

    Args:
        tiers: List of tiers to include. Defaults to ['core', 'common'].
               Previously was hardcoded to core-only.
    """
    if tiers is None:
        tiers = ["core", "common"]

    tags_path = _GLOSSARY_DIR / "data" / "sdxl_visual_glossary.json"
    review_path = _GLOSSARY_DIR / "data" / "review_state.json"

    with open(tags_path, "r", encoding="utf-8") as f:
        all_entries = json.load(f)

    if review_path.exists():
        with open(review_path, "r", encoding="utf-8") as f:
            review_state = json.load(f)
    else:
        review_state = {}

    return [
        e for e in all_entries
        if e.get("tier") in tiers
        and e.get("en") in review_state
        and review_state[e["en"]].get("reviewed")
        and e.get("category", "other") != "other"
        and not e.get("_needs_review")
        and "_deprecated_note" not in e
    ]


# ─── longest-match lookup ─────────────────────────────────────────────

# Max phrase length in characters (Chinese: rarely >6 chars for a concept)
_MAX_PHRASE_LEN = 10

# Pattern to identify Chinese character runs
_CJK_RUN = re.compile(r"[一-鿿]+")


def longest_match_phrases(
    text: str,
    lexicon: Dict[str, List[dict]],
    *,
    max_len: int = _MAX_PHRASE_LEN,
) -> List[tuple[int, int, str, List[dict]]]:
    """Find longest-matching lexicon phrases in text.

    Uses greedy longest-match: at each position, tries the longest
    substring present in the lexicon before advancing.

    Args:
        text: Normalized query text.
        lexicon: Phrase→tag mapping from build_phrase_lexicon().
        max_len: Max phrase length to consider.

    Returns:
        List of (start, end, phrase, tag_metas) tuples, ordered by position.
    """
    matches: List[tuple[int, int, str, List[dict]]] = []
    text_lower = text.lower()
    n = len(text_lower)
    i = 0

    while i < n:
        best = None
        best_len = 0

        # Try longest first (greedy longest-match)
        for j in range(min(i + max_len, n), i, -1):
            substr = text_lower[i:j]
            if substr in lexicon:
                best = substr
                best_len = j - i
                break

        if best is not None:
            matches.append((i, i + best_len, best, lexicon[best]))
            i += best_len
        else:
            i += 1

    return matches


def get_context_hint(text: str) -> Optional[tuple[str, float]]:
    """Check if a phrase is a context word (少女/女孩/etc.)."""
    return _CONTEXT_WORDS.get(text.strip())


def is_weak_concept(subcategory: str) -> bool:
    return subcategory in _WEAK_CONCEPT_SUBCATEGORIES


def is_strong_concept(subcategory: str) -> bool:
    return subcategory in _STRONG_CONCEPT_SUBCATEGORIES


# ─── singleton cache ──────────────────────────────────────────────────

_LEXICON_CACHE: Optional[Dict[str, List[dict]]] = None


def get_lexicon(tiers: Optional[List[str]] = None) -> Dict[str, List[dict]]:
    """Return the singleton phrase lexicon (core+common by default)."""
    global _LEXICON_CACHE
    if _LEXICON_CACHE is None:
        _LEXICON_CACHE = build_phrase_lexicon(tiers=tiers)
    return _LEXICON_CACHE


def reload_lexicon():
    """Invalidate the phrase lexicon cache (call after tags.json changes)."""
    global _LEXICON_CACHE
    _LEXICON_CACHE = None
