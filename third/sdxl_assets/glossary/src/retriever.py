"""Glossary retriever — fuzzy search Danbooru tags by concept / keyword."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict, Optional

from .query_normalizer import normalize as _normalize_query
from .query_normalizer import jieba_tokenize

_GLOSSARY_PATH = Path(__file__).parent.parent / "data/sdxl_visual_glossary.json"

# ─── load ────────────────────────────────────────────────────────────

def _load_entries() -> List[dict]:
    with open(_GLOSSARY_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_ENTRIES: Optional[List[dict]] = None


def _entries() -> List[dict]:
    global _ENTRIES
    if _ENTRIES is None:
        all_entries = _load_entries()
        # Filter out incomplete entries for LLM consumption:
        #   _needs_review=true  → newly added from Danbooru, zh_gloss is placeholder
        #   _deprecated_note    → Danbooru deprecated, needs canonical replacement
        _ENTRIES = [
            e for e in all_entries
            if not e.get("_needs_review") and "_deprecated_note" not in e
        ]
    return _ENTRIES


def _raw_entries() -> List[dict]:
    """Load all entries WITHOUT filtering. Used by admin tools (pre_classify, review, etc.)."""
    return _load_entries()


def reload_entries():
    """Force reload from disk on next access."""
    global _ENTRIES
    _ENTRIES = None


# ─── search ───────────────────────────────────────────────────────────

def search(
    query: str,
    *,
    categories: Optional[List[str]] = None,
    top_k: int = 10,
) -> List[dict]:
    """Fuzzy search the glossary for canonical Danbooru tags.

    Args:
        query: Concept keyword(s) — Chinese, English, or mixed.
        categories: Optional filter to specific categories
            (character, body, clothing, pose, expression, composition,
             scene, lighting, object, style, quality).
        top_k: Max results to return (default 10).

    Returns:
        List of matching entries, each with ``en`` (canonical tag),
        ``zh`` (Chinese keywords), ``synonyms``, ``category``, and
        a ``score`` (0-1 relevance).
    """
    if not query or not query.strip():
        return []

    tokens = _tokenize(query)
    if not tokens:
        return []

    scored: List[tuple[float, dict]] = []
    for entry in _entries():
        if categories and entry.get("category") not in categories:
            continue
        score = _score_entry(entry, tokens)
        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    results: List[dict] = []
    for score, entry in scored[:top_k]:
        item = dict(entry)
        item["score"] = round(score, 3)
        results.append(item)
    return results


def lookup_tag(tag: str) -> Optional[dict]:
    """Exact lookup by canonical English tag name (case-insensitive).

    Normalizes spaces to underscores so both ``"long hair"`` and
    ``"long_hair"`` find the canonical ``long_hair`` entry.
    """
    tag_lower = tag.lower().strip().replace(" ", "_")
    for entry in _entries():
        if entry["en"].lower() == tag_lower:
            return dict(entry)
        if tag_lower in (s.lower().replace(" ", "_") for s in entry.get("synonyms", [])):
            return dict(entry)
    return None


# ─── scoring helpers ──────────────────────────────────────────────────

def _tokenize(text: str) -> List[str]:
    """Split on whitespace, punctuation, and common separators."""
    import re
    text = text.lower().strip()
    tokens = re.split(r"[\s,，、。！？；：/\\|()\[\]{}'\"「」『』【】]+", text)
    return [t for t in tokens if t]


def _score_entry(entry: dict, query_tokens: List[str]) -> float:
    """Score entry against query tokens. Exact matches score highest."""
    score = 0.0
    en_lower = entry["en"].lower()
    synonyms_lower = [s.lower() for s in entry.get("synonyms", [])]
    # Support both new (zh_aliases) and legacy (zh) field names
    zh_raw = entry.get("zh_aliases") or entry.get("zh", [])
    zh_keywords = [k.lower() for k in zh_raw]
    zh_gloss = entry.get("zh_gloss", "")
    cat_lower = entry.get("category", "").lower()

    for token in query_tokens:
        # exact match on canonical tag -> strong signal
        if token == en_lower:
            score += 1.0
            continue
        # canonical tag contains token
        if token in en_lower:
            score += 0.7
            continue
        # token is a substring of a synonym
        if any(token in s for s in synonyms_lower):
            score += 0.6
            continue
        # zh keyword is a substring of the query token (e.g. "金发" in "金发少女")
        if any(z in token for z in zh_keywords):
            score += 0.8
            continue
        # zh_gloss exact match (single canonical definition)
        if token == zh_gloss:
            score += 0.9
            continue
        if zh_gloss and token in zh_gloss:
            score += 0.5
            continue
        # token matches category name
        if token in cat_lower:
            score += 0.2
            continue
        # partial match: any word in en/synonyms
        en_words = en_lower.replace("-", " ").replace("_", " ").split()
        if any(token in w for w in en_words):
            score += 0.3
            continue

    return score


# ─── categories ───────────────────────────────────────────────────────

def list_categories() -> List[str]:
    """Return all unique category names in the glossary."""
    cats: set[str] = set()
    for entry in _entries():
        cats.add(entry.get("category", "other"))
    return sorted(cats)


_CATEGORY_LABELS: Dict[str, str] = {
    "character": "身份/角色锚点",
    "body": "身体固有特征",
    "clothing": "服饰",
    "pose": "姿态与动作",
    "expression": "表情情绪",
    "composition": "构图/取景",
    "scene": "场景环境",
    "lighting": "光影",
    "object": "物件道具",
    "style": "画风/媒介",
    "quality": "质量词",
}


def filter_by_tier(
    entries: Optional[List[dict]] = None,
    *,
    tiers: Optional[List[str]] = None,
) -> List[dict]:
    """Filter entries by tier.

    Args:
        entries: Entry list to filter. If None, uses all loaded entries.
        tiers: Tier values to keep (e.g. ["core"], ["core", "common"]).
               If None, defaults to ["core"].
    """
    if tiers is None:
        tiers = ["core"]
    source = entries if entries is not None else _entries()
    return [e for e in source if e.get("tier", "longtail") in tiers]


def get_category_label(cat: str) -> str:
    return _CATEGORY_LABELS.get(cat, cat)


# ─── RetrievalDocument ──────────────────────────────────────────────────

_RETRIEVAL_META_PATH = Path(__file__).parent.parent / "data/retrieval_meta.json"
_RETRIEVAL_META: Optional[dict] = None


def _load_retrieval_meta() -> dict:
    global _RETRIEVAL_META
    if _RETRIEVAL_META is None:
        if _RETRIEVAL_META_PATH.exists():
            with open(_RETRIEVAL_META_PATH, "r", encoding="utf-8") as f:
                _RETRIEVAL_META = json.load(f)
        else:
            _RETRIEVAL_META = {}
    return _RETRIEVAL_META


_REVIEW_STATE_PATH = Path(__file__).parent.parent / "data/review_state.json"


def _load_reviewed_tags() -> set:
    """Load set of tag en names that have been reviewed."""
    if not _REVIEW_STATE_PATH.exists():
        return set()
    with open(_REVIEW_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)
    return {en for en, v in state.items() if isinstance(v, dict) and v.get("reviewed")}


# ─── ExactRetriever ────────────────────────────────────────────────────

class ExactRetriever:
    """Exact/alias match retriever for Phase 0 baseline.

    Index filtered to: core tier, reviewed=true, category!=other,
    no _needs_review, no _deprecated_note.

    Hit rules (by descending priority):
      1. query token == zh_gloss          → 1.0
      2. query token in zh_aliases        → 1.0
      3. query token == en                → 1.0
      4. query token in synonyms          → 0.9
      5. zh_gloss substring in query      → 0.8
      6. zh_alias substring in query      → 0.8
      7. en substring in query            → 0.5
    """

    def __init__(self, entries: Optional[List[dict]] = None, *, use_jieba: bool = False):
        """
        Args:
            entries: Pre-filtered entry list. If None, auto-loads from
                     tags.json filtered to core+reviewed+non-other.
            use_jieba: If True, use jieba for Chinese tokenization instead
                       of regex-only split.
        """
        if entries is None:
            entries = self._build_index_entries()
        self._entries = entries
        self._use_jieba = use_jieba

        # Lookup maps: key → list of entry indices (one key may map to multiple entries)
        self._by_zh_gloss: Dict[str, List[int]] = {}
        self._by_zh_alias: Dict[str, List[int]] = {}
        self._by_en: Dict[str, int] = {}
        self._by_synonym: Dict[str, List[int]] = {}

        for i, entry in enumerate(self._entries):
            en = entry["en"].lower()
            zh_gloss = entry.get("zh_gloss", "").lower()
            zh_aliases = [a.lower() for a in (entry.get("zh_aliases") or entry.get("zh", []))]
            synonyms = [s.lower() for s in entry.get("synonyms", [])]

            self._by_en[en] = i

            if zh_gloss:
                self._by_zh_gloss.setdefault(zh_gloss, []).append(i)

            for alias in zh_aliases:
                if alias:
                    self._by_zh_alias.setdefault(alias, []).append(i)

            for syn in synonyms:
                if syn:
                    self._by_synonym.setdefault(syn, []).append(i)

    @staticmethod
    def _build_index_entries(tiers: Optional[List[str]] = None) -> List[dict]:
        """Load and filter entries for the retrieval index.

        Args:
            tiers: List of tiers to include. Defaults to ['core'] for
                   backward compatibility. Pass ['core', 'common'] to
                   expand the index (recommended for DecomposedHybridRetriever).
        """
        if tiers is None:
            tiers = ["core"]
        all_entries = _raw_entries()
        # tags.json is the authoritative reviewed source (post-audit).
        # review_state.json no longer gates index eligibility.
        return [
            e for e in all_entries
            if e.get("tier") in tiers
            and e.get("category", "other") != "other"
            and not e.get("_needs_review")
            and "_deprecated_note" not in e
        ]

    @property
    def index_size(self) -> int:
        return len(self._entries)

    def exact_search(self, query: str, *, top_k: int = 20) -> List[dict]:
        """Search index by exact/alias matching.

        Args:
            query: User query string (Chinese, English, or mixed).
            top_k: Max results to return.

        Returns:
            Scored result dicts (includes ``score`` key), ordered descending.
        """
        if not query or not query.strip():
            return []

        # Normalize + tokenize
        normalized = _normalize_query(query)
        if self._use_jieba:
            tokens = jieba_tokenize(normalized)
        else:
            tokens = _tokenize(normalized)
        if not tokens:
            return []

        # Build space→underscore and underscore→space variants for en matching
        query_lower = normalized.lower()
        query_underscored = query_lower.replace(" ", "_")

        # Score all candidate entries
        scores: Dict[int, float] = {}

        for token in tokens:
            token_lower = token.lower()

            # Rule 1: token == zh_gloss
            for i in self._by_zh_gloss.get(token_lower, []):
                scores[i] = max(scores.get(i, 0.0), 1.0)

            # Rule 2: token in zh_aliases
            for alias, indices in self._by_zh_alias.items():
                if token_lower == alias:
                    for i in indices:
                        scores[i] = max(scores.get(i, 0.0), 1.0)

            # Rule 3: token == en (also try underscore form for multi-word queries)
            if token_lower in self._by_en:
                i = self._by_en[token_lower]
                scores[i] = max(scores.get(i, 0.0), 1.0)
            else:
                # Try underscore-joined adjacent tokens: "long"+"hair" → "long_hair"
                token_us = token_lower.replace(" ", "_")
                if token_us in self._by_en:
                    i = self._by_en[token_us]
                    scores[i] = max(scores.get(i, 0.0), 1.0)

            # Rule 4: token in synonyms
            for syn, indices in self._by_synonym.items():
                if token_lower == syn:
                    for i in indices:
                        scores[i] = max(scores.get(i, 0.0), 0.9)

        # Rule 5-7: substring matches (scan all entries)
        for i, entry in enumerate(self._entries):
            zh_gloss = entry.get("zh_gloss", "").lower()
            zh_aliases = [a.lower() for a in (entry.get("zh_aliases") or entry.get("zh", []))]
            en = entry["en"].lower()

            # Rule 5: zh_gloss substring in query
            if zh_gloss and zh_gloss in query_lower:
                scores[i] = max(scores.get(i, 0.0), 0.8)

            # Rule 6: zh_alias substring in query
            for alias in zh_aliases:
                if alias and alias in query_lower:
                    scores[i] = max(scores.get(i, 0.0), 0.8)
                    break

            # Rule 7: en substring in query (both space and underscore forms)
            if en in query_lower or en in query_underscored:
                scores[i] = max(scores.get(i, 0.0), 0.5)
            else:
                # Also try: "long_hair" → "long hair" in query with spaces
                en_spaced = en.replace("_", " ")
                if en_spaced != en and en_spaced in query_lower:
                    scores[i] = max(scores.get(i, 0.0), 0.5)

        # Sort by score desc, then build results
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        results: List[dict] = []
        for i, score in ranked[:top_k]:
            doc = build_retrieval_doc(self._entries[i])
            doc["score"] = round(score, 3)
            results.append(doc)
        return results


def build_retrieval_doc(entry: dict) -> dict:
    """Build a RetrievalDocument from a glossary entry.

    The ``embedding_text`` is auto-generated from zh_gloss, zh_aliases,
    en, and synonyms.  ``retrieval_meta`` is loaded from the separate
    ``retrieval_meta.json`` file (keyed by canonical ``en`` tag name).

    Returns a dict with keys: en, zh_gloss, zh_aliases, synonyms,
    category, subcategory, rating, tier, embedding_text, retrieval_meta.
    """
    meta = _load_retrieval_meta()
    en = entry["en"]
    zh_gloss = entry.get("zh_gloss", "")
    zh_aliases = entry.get("zh_aliases") or entry.get("zh", [])
    synonyms = entry.get("synonyms", [])

    # Build embedding_text — space-joined for downstream tokenization
    parts = []
    if zh_gloss:
        parts.append(zh_gloss)
    parts.extend(zh_aliases)
    parts.append(en)
    parts.extend(synonyms)
    embedding_text = "；".join(parts)

    return {
        "en": en,
        "zh_gloss": zh_gloss,
        "zh_aliases": zh_aliases,
        "synonyms": synonyms,
        "category": entry.get("category", "other"),
        "subcategory": entry.get("subcategory", ""),
        "rating": entry.get("rating", "sfw"),
        "tier": entry.get("tier", "longtail"),
        "embedding_text": embedding_text,
        "retrieval_meta": meta.get(en, {}),
    }


# ─── HybridRetriever ──────────────────────────────────────────────────

class HybridRetriever:
    """Fuse ExactRetriever + VectorRetriever results.

    Strategies (tunable on dev set):
      - ``"rrf"``: Reciprocal Rank Fusion — no score calibration needed
      - ``"weighted_sum"``: linear combination of exact/vector scores
      - ``"vector_fallback"``: exact results first, vector fills remaining slots

    Usage::

        hr = HybridRetriever(
            ExactRetriever(use_jieba=True),
            VectorRetriever(),
            strategy="rrf",
        )
        results = hr.hybrid_search("a girl with blue eyes", top_k=10)
    """

    def __init__(
        self,
        exact: "ExactRetriever",
        vector: "VectorRetriever",
        *,
        strategy: str = "rrf",
        exact_weight: float = 0.6,
        vector_weight: float = 0.4,
        rrf_k: int = 60,
        vector_score_threshold: float = 0.55,
    ):
        from .vector_retriever import VectorRetriever as VR
        self._exact = exact
        self._vector: VR = vector
        self.strategy = strategy
        self.exact_weight = exact_weight
        self.vector_weight = vector_weight
        self.rrf_k = rrf_k
        self.vector_score_threshold = vector_score_threshold

    @property
    def index_size(self) -> int:
        return self._exact.index_size

    def hybrid_search(self, query: str, *, top_k: int = 20) -> List[dict]:
        """Fuse Exact + Vector results.

        Returns deduplicated list with ``source`` key per result.
        """
        if not query or not query.strip():
            return []

        exact_results = self._exact.exact_search(query, top_k=top_k * 2)
        vector_results = self._vector.vector_search(
            query, top_k=top_k * 2, score_threshold=self.vector_score_threshold
        )

        if not exact_results:
            for r in vector_results[:top_k]:
                r["source"] = "embedding"
            return vector_results[:top_k]
        if not vector_results:
            for r in exact_results[:top_k]:
                r.setdefault("source", "exact")
            return exact_results[:top_k]

        if self.strategy == "rrf":
            return self._rrf_fusion(exact_results, vector_results, top_k=top_k)
        elif self.strategy == "weighted_sum":
            return self._weighted_fusion(exact_results, vector_results, top_k=top_k)
        elif self.strategy == "vector_fallback":
            return self._vector_fallback(exact_results, vector_results, top_k=top_k)
        else:
            raise ValueError(f"Unknown fusion strategy: {self.strategy}")

    # ── fusion impls ──

    def _rrf_fusion(
        self,
        exact_results: List[dict],
        vector_results: List[dict],
        *,
        top_k: int,
    ) -> List[dict]:
        """Reciprocal Rank Fusion: 1/(k+rank) from each source."""
        k = self.rrf_k
        rrf_scores: Dict[str, float] = {}

        for rank, r in enumerate(exact_results):
            tag = r["en"]
            rrf_scores[tag] = rrf_scores.get(tag, 0.0) + 1.0 / (k + rank + 1)

        for rank, r in enumerate(vector_results):
            tag = r["en"]
            rrf_scores[tag] = rrf_scores.get(tag, 0.0) + 1.0 / (k + rank + 1)

        ranked = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

        # Rebuild results, preferring exact doc when both sources have the tag
        exact_by_tag = {r["en"]: r for r in exact_results}
        vector_by_tag = {r["en"]: r for r in vector_results}

        results: List[dict] = []
        for tag, score in ranked[:top_k]:
            if tag in exact_by_tag:
                doc = dict(exact_by_tag[tag])
                doc["source"] = "exact"
            else:
                doc = dict(vector_by_tag[tag])
                doc["source"] = "embedding"
            doc["score"] = round(score, 3)
            results.append(doc)

        return results

    def _weighted_fusion(
        self,
        exact_results: List[dict],
        vector_results: List[dict],
        *,
        top_k: int,
    ) -> List[dict]:
        """Linear combination: w_e * s_e + w_v * s_v."""
        merged: Dict[str, dict] = {}

        for r in exact_results:
            tag = r["en"]
            merged[tag] = {"doc": r, "exact_score": r["score"], "vector_score": 0.0}

        for r in vector_results:
            tag = r["en"]
            if tag in merged:
                merged[tag]["vector_score"] = r["score"]
            else:
                merged[tag] = {"doc": r, "exact_score": 0.0, "vector_score": r["score"]}

        for data in merged.values():
            combined = (
                self.exact_weight * data["exact_score"]
                + self.vector_weight * data["vector_score"]
            )
            data["doc"]["score"] = round(combined, 3)
            data["doc"]["source"] = (
                "exact" if data["exact_score"] > data["vector_score"] else "embedding"
            )

        ranked = sorted(merged.values(), key=lambda x: x["doc"]["score"], reverse=True)
        return [item["doc"] for item in ranked[:top_k]]

    def _vector_fallback(
        self,
        exact_results: List[dict],
        vector_results: List[dict],
        *,
        top_k: int,
    ) -> List[dict]:
        """Exact first, vector fills gaps."""
        seen: set = set()
        results: List[dict] = []

        for r in exact_results:
            tag = r["en"]
            if tag not in seen:
                r["source"] = "exact"
                results.append(r)
                seen.add(tag)

        for r in vector_results:
            if len(results) >= top_k:
                break
            tag = r["en"]
            if tag not in seen:
                r["source"] = "embedding"
                results.append(r)
                seen.add(tag)

        return results[:top_k]
