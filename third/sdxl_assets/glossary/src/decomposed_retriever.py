"""DecomposedHybridRetriever — per-concept-unit retrieval with fusion.

Each concept unit is searched independently against Exact + Vector retrievers,
then results are merged with:
  - Exact unit hits prioritized (confidence=high)
  - Vector unit hits as supplement (confidence=medium)
  - Whole-query hits as backdrop (confidence=low)
  - Per-unit cap to prevent one unit from flooding results
"""

from __future__ import annotations

from typing import List, Dict, Optional, Set

from .retriever import ExactRetriever, build_retrieval_doc
from .vector_retriever import VectorRetriever
from .query_decomposer import QueryDecomposer, ConceptUnit
from .context_gates import ContextGateApplier


class DecomposedHybridRetriever:
    """Retrieve tags by decomposing query into concept units.

    Each concept unit is searched independently. Results carry matched_unit
    attribution for explainability.

    Usage::

        decomposer = QueryDecomposer()
        exact = ExactRetriever()
        vector = VectorRetriever()
        retriever = DecomposedHybridRetriever(exact, vector, decomposer)
        results = retriever.search("白发红瞳少女穿和服在樱花树下撑伞", top_k=20)
        # results contain confidence tier + matched_unit per tag
    """

    def __init__(
        self,
        exact: Optional[ExactRetriever] = None,
        vector: Optional[VectorRetriever] = None,
        decomposer: Optional[QueryDecomposer] = None,
        *,
        expand_tiers: bool = True,
        vector_threshold: float = 0.60,
        per_unit_exact_k: int = 5,
        per_unit_vector_k: int = 5,
        whole_query_k: int = 5,
        per_unit_tag_cap: int = 3,
        exact_weight: float = 1.0,
        vector_weight: float = 0.7,
        whole_query_weight: float = 0.3,
        category_match_bonus: float = 0.15,
    ):
        """
        Args:
            exact: ExactRetriever instance (auto-created with expand_tiers if None).
            vector: VectorRetriever instance (auto-created with expand_tiers if None).
            decomposer: QueryDecomposer (created with defaults if None).
            expand_tiers: When True (default), build Exact/Vector index from
                          core+common tiers (~10.7K entries) instead of
                          core-only (~2.9K). Expands phrase_lexicon accordingly.
            vector_threshold: Minimum cosine similarity for vector hits.
            per_unit_exact_k: Exact candidates per concept unit.
            per_unit_vector_k: Vector candidates per concept unit.
            whole_query_k: Whole-query vector backdrop candidates.
            per_unit_tag_cap: Max tags contributed by a single concept unit.
            exact_weight: Score multiplier for exact unit hits.
            vector_weight: Score multiplier for vector unit hits.
            whole_query_weight: Score multiplier for whole-query backdrop hits.
            category_match_bonus: Bonus when tag category matches unit category_hint.
        """
        if expand_tiers:
            expanded = ExactRetriever._build_index_entries(tiers=["core", "common"])
            self._exact = exact or ExactRetriever(entries=expanded)
            self._vector = vector or VectorRetriever(entries=expanded)
            # Phrase lexicon also uses core+common (default in get_lexicon)
            self._decomposer = decomposer or QueryDecomposer()
        else:
            self._exact = exact or ExactRetriever()
            self._vector = vector or VectorRetriever()
            self._decomposer = decomposer or QueryDecomposer()
        self._vector_threshold = vector_threshold
        self._per_unit_exact_k = per_unit_exact_k
        self._per_unit_vector_k = per_unit_vector_k
        self._whole_query_k = whole_query_k
        self._per_unit_tag_cap = per_unit_tag_cap
        self._exact_weight = exact_weight
        self._vector_weight = vector_weight
        self._whole_query_weight = whole_query_weight
        self._category_match_bonus = category_match_bonus

        # Load retrieval_meta for pollution/confusion penalties
        self._retrieval_meta = self._load_retrieval_meta()

        # Trace collection for audit
        self._last_post_filter_trace = {"backdrop_removed": [], "penalty_zeroed": []}
        self._last_score_changes = []  # candidate_score_before_after
        self._last_polarity_exact_trace = []  # H2.6 polarity-aware exact gate trace
        # H6: confidence gate traces (negation + IP/franchise only)
        self._last_h6_trace = {
            "negation_provenance": [],
            "ip_franchise_gate": [],
        }

    @property
    def index_size(self) -> int:
        return self._exact.index_size

    @property
    def retriever_diagnostics(self) -> dict:
        """Return diagnostics for the most recent search() call.

        Includes:
          - filtered_candidates: list of {tag, score, source, reason} noise tokens removed
          - filtered_count: total count of single-letter tokens filtered
        """
        filtered = getattr(self, "_last_single_letter_filtered", [])
        return {
            "filtered_candidates": [
                {"tag": r["en"], "score": r.get("score", 0),
                 "source": r.get("source", "unknown"),
                 "reason": "single_letter_noise"}
                for r in filtered
            ],
            "filtered_count": len(filtered),
        }

    # ── main search ──

    def search(self, query: str, *, top_k: int = 20) -> List[dict]:
        """Decompose query → per-unit retrieval → merge → return top_k tags.

        Returns list of dicts with keys:
          en, zh_gloss, zh_aliases, category, subcategory, score, source,
          confidence (high/medium/low), matched_unit, matched_source, embedding_text
        """
        if not query or not query.strip():
            return []

        # Reset trace collections for this search call
        self._last_post_filter_trace = {"backdrop_removed": [], "penalty_zeroed": []}
        self._last_score_changes = []
        self._last_polarity_exact_trace = []
        self._last_single_letter_filtered = []

        # 1. Decompose
        units = self._decomposer.decompose(query)
        negated_phrases = self._decomposer.get_negated_phrases()

        # Single-letter noise filter (see step 7 for rationale)
        _SINGLE_LETTER_WHITELIST: Set[str] = {"x"}

        if not units:
            # Fallback: whole-query only
            results = self._whole_query_fallback(query, top_k)
            # Apply single-letter filter
            results = [r for r in results
                       if not (len(r["en"]) == 1 and r["en"].isalpha()
                               and r["en"].lower() not in _SINGLE_LETTER_WHITELIST)]
            if negated_phrases:
                results = self._filter_negated_backdrop(results, negated_phrases)
                # Also apply penalty to remaining
                result_dict = {r["en"]: r for r in results}
                self._apply_negation_penalty(result_dict, negated_phrases)
                results = sorted(result_dict.values(), key=lambda r: r["score"], reverse=True)
            return results[:top_k]

        # 2. Per-unit search
        unit_results: Dict[str, dict] = {}  # tag en → aggregated result

        for unit in units:
            unit_hits = self._search_unit(query, unit)
            self._merge_unit_results(unit_results, unit_hits, unit)

        # 3. Whole-query backdrop (post-filtered against negated phrases)
        whole_hits = self._search_whole_query(query)
        if negated_phrases:
            whole_hits = self._filter_negated_backdrop(whole_hits, negated_phrases)
        self._merge_whole_query_results(unit_results, whole_hits)

        # 4. Pollution penalty (retrieval_meta near_neighbor_groups)
        self._apply_pollution_penalties(unit_results)

        # 5. Negation penalty — penalize vector-sourced tags matching negated phrases
        if negated_phrases:
            self._apply_negation_penalty(unit_results, negated_phrases)

        # 5.5. Standalone negation filter: "不X" / "非X" pattern
        self._apply_standalone_negation_filter(unit_results, query)

        # 6. Context-aware penalties (delegated to ContextGateApplier)
        gate_changes = ContextGateApplier.apply(unit_results, query, units)
        self._last_score_changes.extend(gate_changes)

        # 7. Single-letter noise filter: alphabetic single-char tokens are
        #    vector search artifacts (e.g. "w" appearing in 4/5 smoke intents).
        #    No legitimate single-letter tags exist in the 35K glossary.
        #    Valid single-char concepts (e.g. "X" shape) can be whitelisted.
        self._last_single_letter_filtered: List[dict] = []
        _SINGLE_LETTER_WHITELIST: Set[str] = {"x"}  # X-shaped composition, etc.
        single_letter_filtered = [
            r for r in unit_results.values()
            if len(r["en"]) == 1 and r["en"].isalpha()
            and r["en"].lower() not in _SINGLE_LETTER_WHITELIST
        ]
        if single_letter_filtered:
            self._last_single_letter_filtered = single_letter_filtered
            for r in single_letter_filtered:
                unit_results.pop(r["en"], None)

        # 8. Rank and return top_k (exclude score-crushed tags)
        ranked = sorted(unit_results.values(), key=lambda r: r["score"], reverse=True)
        ranked = [r for r in ranked if r["score"] > 0.001]
        ranked = ranked[:top_k]

        # 8.5. Store decomposition trace for atomic query audit
        self._last_decomposition_units = [
            {
                "text": u.text,
                "source": u.source,
                "span": list(u.span) if u.span else None,
                "category_hint": u.category_hint,
                "subcategory_hint": u.subcategory_hint,
                "confidence": u.confidence,
                "weight": u.weight,
                "linked_tags": u.linked_tags,
                "polarity": u.polarity,
            }
            for u in units
        ]
        self._last_negation_trace = {
            "negated_phrases": negated_phrases,
            "negation_markers": self._decomposer._last_negation_markers,
        }

        return self._enrich_explain(ranked)

    # ── per-unit search ──

    def _search_unit(self, full_query: str, unit: ConceptUnit) -> List[dict]:
        """Search for a single concept unit. Returns scored hits."""
        hits: Dict[str, dict] = {}
        unit_text = unit.text

        # Exact search
        exact_results = self._exact.exact_search(unit_text, top_k=self._per_unit_exact_k)
        unit_polarity = getattr(unit, 'polarity', 'positive')
        unit_span = getattr(unit, 'span', None)

        for r in exact_results:
            tag = r["en"]
            # H4: Block single-char zh_gloss exact matches against multi-char units.
            zh_gloss = r.get("zh_gloss", "")
            if (len(zh_gloss) == 1 and
                    len(unit_text) > 1 and
                    zh_gloss != unit_text):
                continue

            # H2.6: Polarity-aware exact gate.
            # Only clean_positive unit_exact is immune from penalties.
            # negative/literal polarity → block exact match entirely
            # contrast_negative → demote to low-confidence vector-equivalent score
            if unit_polarity == "negative" or unit_polarity == "literal":
                self._last_polarity_exact_trace.append({
                    "tag": tag,
                    "matched_unit": unit_text,
                    "source_span": list(unit_span) if unit_span else None,
                    "unit_polarity": unit_polarity,
                    "matched_field": self._infer_matched_field(r, unit_text),
                    "score_before": self._exact_weight * r.get("score", 0.5) * unit.weight,
                    "score_after": 0.001,
                    "filter_reason": f"polarity_{unit_polarity}_exact_blocked",
                })
                continue  # Block: don't add to hits

            score = self._exact_weight * r.get("score", 0.5) * unit.weight
            # Category match bonus
            if unit.category_hint and r.get("category") in unit.category_hint:
                score += self._category_match_bonus

            source = "unit_exact"
            if unit_polarity == "contrast_negative":
                # Demote: reduce score significantly but don't block entirely
                score = score * 0.2  # 80% penalty for contrastive context
                source = "unit_exact_contrast"
                self._last_polarity_exact_trace.append({
                    "tag": tag,
                    "matched_unit": unit_text,
                    "source_span": list(unit_span) if unit_span else None,
                    "unit_polarity": unit_polarity,
                    "matched_field": self._infer_matched_field(r, unit_text),
                    "score_before": score / 0.2,
                    "score_after": score,
                    "filter_reason": "polarity_contrast_negative_demoted",
                })
            elif unit_polarity == "uncertain":
                source = "unit_exact_uncertain"

            hits[tag] = {
                **r,
                "score": round(min(score, 2.0), 3),
                "matched_unit": unit.text,
                "matched_source": source,
                "_unit_polarity": unit_polarity,
                "_source_span": list(unit_span) if unit_span else None,
            }

        # Vector search
        vector_results = self._vector.vector_search(
            unit_text, top_k=self._per_unit_vector_k,
            score_threshold=self._vector_threshold,
        )
        for r in vector_results:
            tag = r["en"]
            vec_score = self._vector_weight * r.get("score", 0.0) * unit.weight
            if unit.category_hint and r.get("category") in unit.category_hint:
                vec_score += self._category_match_bonus

            if tag in hits:
                # Both exact and vector hit → boost
                hits[tag]["score"] = round(hits[tag]["score"] + vec_score, 3)
                hits[tag]["matched_source"] = "unit_exact+vector"
            else:
                hits[tag] = {
                    **r,
                    "score": round(min(vec_score, 2.0), 3),
                    "matched_unit": unit.text,
                    "matched_source": "unit_vector",
                    "_unit_polarity": unit_polarity,
                    "_source_span": list(unit_span) if unit_span else None,
                }

        # Linked-tag boost: when the lexicon mapped this unit to specific
        # canonical tags, either retrieve them directly or boost existing
        # vector hits. This closes the gap where fuzzy lexicon lookup
        # finds a link (e.g. "霓虹" → neon_lights via "霓虹灯" substring)
        # but the ExactRetriever can't match unit_text alone to the tag.
        linked_tags = getattr(unit, 'linked_tags', []) or []
        for tag_en in linked_tags:
            # Look up tag by en in exact retriever's index
            tag_entry = self._exact._by_en.get(tag_en)
            if tag_entry is None:
                continue
            entry = self._exact._entries[tag_entry]
            linked_score = round(min(unit.confidence * unit.weight * 0.85, 2.0), 3)

            if tag_en in hits:
                # Already found (typically via unit_vector with low score).
                # Boost score to linked confidence level and upgrade source.
                existing = hits[tag_en]
                if existing.get("matched_source") != "unit_exact" and linked_score > existing.get("score", 0):
                    existing["score"] = linked_score
                    existing["matched_source"] = "unit_linked"
            else:
                doc = build_retrieval_doc(entry)
                hits[tag_en] = {
                    **doc,
                    "score": linked_score,
                    "matched_unit": unit.text,
                    "matched_source": "unit_linked",
                    "_unit_polarity": unit_polarity,
                    "_source_span": list(unit_span) if unit_span else None,
                }

        # Per-unit cap: keep only top N tags from this unit
        sorted_hits = sorted(hits.values(), key=lambda r: r["score"], reverse=True)
        return sorted_hits[:self._per_unit_tag_cap]

    # ── whole-query backdrop ──

    def _search_whole_query(self, query: str) -> List[dict]:
        """Whole-query vector search as contextual backdrop."""
        return self._vector.vector_search(
            query, top_k=self._whole_query_k,
            score_threshold=self._vector_threshold,
        )

    def _whole_query_fallback(self, query: str, top_k: int) -> List[dict]:
        """When no units are extracted, fall back to whole-query only."""
        exact_results = self._exact.exact_search(query, top_k=top_k)
        vector_results = self._vector.vector_search(
            query, top_k=top_k, score_threshold=self._vector_threshold,
        )

        merged: Dict[str, dict] = {}
        for r in exact_results:
            tag = r["en"]
            merged[tag] = {
                **r,
                "matched_unit": query,
                "matched_source": "whole_exact",
                "confidence": "medium",
            }
        for r in vector_results:
            tag = r["en"]
            if tag in merged:
                merged[tag]["score"] = max(merged[tag]["score"], r["score"])
            else:
                merged[tag] = {
                    **r,
                    "matched_unit": query,
                    "matched_source": "whole_vector",
                    "confidence": "low",
                }

        ranked = sorted(merged.values(), key=lambda r: r["score"], reverse=True)
        return ranked[:top_k]

    # ── merge ──

    def _merge_unit_results(
        self, aggregated: Dict[str, dict], unit_hits: List[dict], unit: ConceptUnit
    ):
        """Merge one unit's results into the aggregated dict.

        H6.2: Accumulates _all_source_spans for scope-aware confidence gating.
        """
        unit_polarity = getattr(unit, 'polarity', 'positive')
        unit_span = getattr(unit, 'span', None)
        unit_source_type = "unit"

        for hit in unit_hits:
            tag = hit["en"]
            # Build source span entry for this contribution
            span_entry = {
                "span": list(unit_span) if unit_span else None,
                "polarity": unit_polarity,
                "source": hit.get("matched_source", "unit_vector"),
                "matched_unit": hit.get("matched_unit", unit.text),
            }
            if tag in aggregated:
                existing = aggregated[tag]
                # Multi-unit coverage bonus
                existing["score"] = round(existing["score"] + 0.10, 3)
                # Prefer unit_exact source
                if "exact" in hit.get("matched_source", ""):
                    existing["matched_source"] = hit["matched_source"]
                # Track all matched units
                if "all_matched_units" not in existing:
                    existing["all_matched_units"] = [existing.get("matched_unit", "")]
                existing["all_matched_units"].append(hit.get("matched_unit", ""))
                # H6.2: accumulate all source spans
                if "_all_source_spans" not in existing:
                    existing["_all_source_spans"] = []
                existing["_all_source_spans"].append(span_entry)
            else:
                hit["all_matched_units"] = [hit.get("matched_unit", "")]
                hit["_all_source_spans"] = [span_entry]
                aggregated[tag] = hit

    def _merge_whole_query_results(
        self, aggregated: Dict[str, dict], whole_hits: List[dict]
    ):
        """Merge whole-query backdrop hits at low weight."""
        for r in whole_hits:
            tag = r["en"]
            wq_score = self._whole_query_weight * r.get("score", 0.0)
            if tag in aggregated:
                aggregated[tag]["score"] = round(
                    aggregated[tag]["score"] + wq_score, 3
                )
            else:
                aggregated[tag] = {
                    **r,
                    "score": round(wq_score, 3),
                    "matched_unit": "_whole_query_",
                    "matched_source": "whole_vector",
                    "all_matched_units": ["_whole_query_"],
                }

    # ── penalties ──

    def _apply_pollution_penalties(self, aggregated: Dict[str, dict]):
        """Apply score penalties for known near-neighbor confusion tags."""
        for tag, result in aggregated.items():
            meta = self._retrieval_meta.get(tag, {})
            if "near_neighbor_groups" in meta:
                # Tag is in confusion groups — slight penalty to avoid
                # it crowding out the truly-correct tag
                result["score"] = round(result["score"] * 0.95, 3)
                if "warnings" not in result:
                    result["warnings"] = []
                result["warnings"].append(f"near_neighbor: {meta['near_neighbor_groups']}")

    def _load_retrieval_meta(self) -> dict:
        import json
        from pathlib import Path
        meta_path = Path(__file__).parent.parent / "data/retrieval_meta.json"
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    # ── standalone negation ──

    def _apply_standalone_negation_filter(self, aggregated: Dict[str, dict], query: str):
        """Detect '不X' / '非X' / '并不X' standalone negation patterns.

        When a tag's zh_gloss or zh_alias appears in the query immediately
        preceded by a negation particle ('不', '非', '并不', '不太',
        '不是很'), suppress the tag from entering high/medium confidence
        later (score crushed to 0.001).

        Exceptions (not suppressed):
          - 不只是X / 不完全X → '只/完全' softens negation
          - 不那么X但仍X → degree modifier, not direct negation
        """
        import re as _neg_re

        _SOFT_NEGATION_BUFFER = {'只', '只是', '完全', '那么', '算是', '一定', '见得',
                                '见得是', '限于', '止是', '单是', '光是'}
        _NEG_PREFIXES = ['不', '非', '并不', '不太', '不是很', '不怎么']

        for tag, result in list(aggregated.items()):
            zh_gloss = result.get("zh_gloss", "")
            zh_aliases_raw = result.get("zh_aliases", []) or []
            if isinstance(zh_aliases_raw, str):
                zh_aliases_raw = [zh_aliases_raw]
            all_candidates = [zh_gloss] + [a for a in zh_aliases_raw if a]

            matched_unit = result.get("matched_unit", "")
            # Only penalize non-exact sources (vector drift into negated territory)
            source = result.get("matched_source", "")
            if "unit_exact" in source:
                continue

            for candidate in all_candidates:
                if not candidate or len(candidate) < 2:
                    continue
                # Find candidate in query preceded by negation particle
                for prefix in _NEG_PREFIXES:
                    pattern = prefix + candidate
                    idx = query.find(pattern)
                    if idx == -1:
                        continue
                    # Check if there's a softening word BEFORE the prefix
                    # e.g., "不只是严肃" → don't suppress
                    pre_context = query[max(0, idx - 2):idx]
                    is_softened = any(b in pre_context for b in _SOFT_NEGATION_BUFFER)
                    # Also check pattern like "只不X" or "不X而"
                    post_char = query[idx + len(pattern):idx + len(pattern) + 1] if idx + len(pattern) < len(query) else ""
                    if not is_softened and post_char not in ('只', '只是', '完全'):
                        score_before = result["score"]
                        result["score"] = 0.001
                        if "warnings" not in result:
                            result["warnings"] = []
                        prefix_label = prefix
                        result["warnings"].append(f"standalone_negation:{prefix_label}{candidate}")
                        self._last_score_changes.append({
                            "tag": tag, "score_before": score_before,
                            "score_after": 0.001,
                            "source": source,
                            "matched_unit": matched_unit,
                            "reason": f"standalone_negation:{prefix_label}{candidate}",
                        })
                    break  # Don't check other prefixes for this candidate

    @staticmethod
    def _infer_matched_field(result: dict, matched_unit: str) -> str:
        """Infer which field caused the match (trace utility)."""
        if not matched_unit:
            return "unknown"
        zh_gloss = result.get("zh_gloss", "")
        zh_aliases = result.get("zh_aliases", []) or []
        en = result.get("en", "")
        if matched_unit == zh_gloss:
            return "zh_gloss"
        if matched_unit in zh_aliases:
            return "zh_aliases"
        if matched_unit == en:
            return "en"
        return "embedding_text"

    @staticmethod
    def _normalize_retrieval_method(matched_source: str) -> str:
        """Map matched_source to a canonical retrieval_method label.

        Direction Five (§3.2A): LLM-1 needs to know HOW a candidate was retrieved
        to assess its reliability without calling verify_canonical.
        """
        if not matched_source:
            return "unknown"
        if "unit_exact+vector" in matched_source:
            return "hybrid"
        if "unit_exact" in matched_source:
            return "exact"
        if "unit_vector" in matched_source:
            return "vector"
        if "fact_card_anchor" in matched_source:
            return "exact"
        if "whole_exact" in matched_source:
            return "exact"
        if "whole_vector" in matched_source:
            return "vector"
        if "panoramic_backdrop" in matched_source:
            return "vector"
        return "unknown"

    def get_last_trace(self) -> dict:
        """Return the full trace from the most recent search() call.

        Includes:
          - decomposition_units: all concept units extracted
          - negation_trace: negated phrases and markers
          - score_changes: all penalty/suppression actions
          - single_letter_filtered: noise tokens removed
          - h6_trace: confidence gate decisions
          - polarity_exact_trace: polarity-aware exact gate decisions
        """
        return {
            "decomposition_units": getattr(self, '_last_decomposition_units', []),
            "negation_trace": getattr(self, '_last_negation_trace', {}),
            "score_changes": getattr(self, '_last_score_changes', []),
            "single_letter_filtered": [
                r["en"] for r in getattr(self, '_last_single_letter_filtered', [])
            ],
            "h6_trace": getattr(self, '_last_h6_trace', {}),
            "polarity_exact_trace": getattr(self, '_last_polarity_exact_trace', []),
            "post_filter_trace": getattr(self, '_last_post_filter_trace', {}),
        }

    def _enrich_explain(self, results: List[dict]) -> List[dict]:
        """Attach §5.4 explain_retrieval trace fields + Direction Five canonical metadata.

        Fields added:
          _explain.matched_field    — which field matched (en/zh_gloss/zh_aliases/embedding_text)
          _explain.source           — exact / lexical / vector / panoramic / reranked
          _explain.polarity         — unit_polarity from decomposer
          _explain.score            — final score
          _explain.atomic_trace     — decomposition units + matching path

        Direction Five (§3.2A) canonical metadata (top-level on each candidate):
          is_canonical              — True (all candidates come from local glossary)
          canonical_source          — "local_glossary"
          retrieval_method          — normalized: exact|vector|hybrid|unknown
          retrieval_score           — same as score, explicit for LLM-1 consumption
        """
        # Build a lookup from decomposition unit text → unit info
        unit_lookup: Dict[str, dict] = {}
        for u in getattr(self, '_last_decomposition_units', []) or []:
            unit_lookup[u["text"]] = u

        for r in results:
            matched_unit = r.get("matched_unit", "")
            matched_source = r.get("matched_source", "unknown")
            unit_info = unit_lookup.get(matched_unit, {})

            # Derive matching_path for atomic trace
            matched_field = DecomposedHybridRetriever._infer_matched_field(r, matched_unit)
            if "unit_exact" in matched_source:
                matching_path = f"exact:{matched_field}:{r.get('score', 0):.2f}"
            elif "unit_vector" in matched_source:
                matching_path = f"vector:unit:{r.get('score', 0):.2f}"
            elif "whole_vector" in matched_source:
                matching_path = f"vector:whole_query:{r.get('score', 0):.2f}"
            else:
                matching_path = f"other:{matched_source}:{r.get('score', 0):.2f}"

            r["_explain"] = {
                "matched_field": matched_field,
                "matched_unit": matched_unit,
                "source": matched_source,
                "source_dimension": r.get("source_dimension", ""),
                "polarity": r.get("_unit_polarity", "positive"),
                "score": r.get("score", 0.0),
                "confidence": r.get("confidence", "low"),
                "category": r.get("category", ""),
                "atomic_trace": {
                    "matching_path": matching_path,
                    "decomposition_unit_source": unit_info.get("source", "unknown"),
                    "decomposition_unit_confidence": unit_info.get("confidence", 0),
                    "decomposition_unit_weight": unit_info.get("weight", 0),
                    "category_hint": unit_info.get("category_hint", []),
                    "linked_tags": unit_info.get("linked_tags", []),
                },
            }
            # Direction Five: canonical metadata prefeeding (§3.2A)
            # All candidates from this retriever are local glossary entries.
            r["is_canonical"] = True
            r["canonical_source"] = "local_glossary"
            r["retrieval_method"] = DecomposedHybridRetriever._normalize_retrieval_method(
                r.get("matched_source", "unknown")
            )
            r["retrieval_score"] = r.get("score", 0.0)
        return results

    # ── negation backdrop filter ──

    def _filter_negated_backdrop(
        self, candidates: List[dict], negated_phrases: List[str]
    ) -> List[dict]:
        """Remove whole-query backdrop candidates whose
        embedding_text matches a negated phrase from the query.

        A tag is filtered if any of its zh_gloss, zh_aliases, or en
        matches a negated concept phrase (substring in either direction).
        """
        if not negated_phrases or not candidates:
            return candidates

        filtered = []
        for r in candidates:
            if _tag_matches_negated_phrase(r, negated_phrases):
                self._last_post_filter_trace["backdrop_removed"].append({
                    "tag": r["en"], "score": r.get("score", 0),
                    "zh_gloss": r.get("zh_gloss", ""),
                })
                continue
            filtered.append(r)
        return filtered

    # ── global negation penalty (post-merge) ──

    def _apply_negation_penalty(
        self, aggregated: Dict[str, dict], negated_phrases: List[str]
    ):
        """Penalize tags that match negated phrases.

        Per-unit exact matches are immune (decomposer already filters negated spans).
        Per-unit vector matches: score crushed to near-zero (vector drift).
        Whole-query backdrop matches: removed entirely by _filter_negated_backdrop.
        """
        if not negated_phrases:
            return

        for tag, result in list(aggregated.items()):
            source = result.get("matched_source", "")
            # H2.6: Only clean positive unit_exact is immune.
            # unit_exact_contrast / unit_exact_uncertain are NOT immune.
            if source == "unit_exact":
                continue

            if _tag_matches_negated_phrase(result, negated_phrases):
                score_before = result["score"]
                # Crush score to push it out of top_k
                result["score"] = 0.001
                if "warnings" not in result:
                    result["warnings"] = []
                result["warnings"].append("negated_concept_removed")
                self._last_post_filter_trace["penalty_zeroed"].append({
                    "tag": tag, "score_before": score_before, "score_after": 0.001,
                    "source": source, "matched_unit": result.get("matched_unit", ""),
                })
                self._last_score_changes.append({
                    "tag": tag, "score_before": score_before, "score_after": 0.001,
                    "source": source, "matched_unit": result.get("matched_unit", ""),
                })

    # ── confidence tier assignment (post-processing) ──

    # Single-char zh_gloss whitelist: tags whose zh_gloss is a single Chinese
    # character but are allowed to enter high/medium confidence anyway.
    # Default empty — single-char glosses like wind "风" must prove relevance
    # via exact match (unit_exact) only.
    SINGLE_CHAR_WHITELIST: set = set()

    # H3: Categories that require strong evidence (unit_exact or
    # unit_exact+vector) to enter high/medium confidence.  Tags in these
    # categories from whole_vector, whole_exact, or unit_vector-only sources
    # are capped at low_confidence.
    HIGH_RISK_CATEGORIES = frozenset({
        # Material/color ambiguity
        'material',  # (conceptual — gold/silver/crystal/glass/ice)
        # Hair length (high confusion rate)
        'hair_style',  # (long_hair/short_hair/medium_hair — conceptual)
        # IP / franchise
        'franchise',  # (conceptual — genshin_impact/zenless_zone_zero etc.)
    })

    # Tags that must have unit_exact evidence for high/medium confidence.
    # These are known-ambiguous tags where vector-only matches are unreliable.
    HIGH_RISK_TAGS = frozenset({
        # Material/color ambiguity
        'gold', 'silver', 'bronze', 'iron', 'steel', 'crystal', 'diamond',
        'glass', 'ice',
        # Hair length (high substring confusion)
        'long_hair', 'short_hair', 'medium_hair', 'very_long_hair',
        # Single-char gloss tags (vector drift risk)
        'wind', 'rain', 'snow', 'ice', 'fire', 'water', 'blood', 'cloud',
        'bird', 'cat', 'dog', 'fish', 'snake', 'dragon',
        'gun', 'sword', 'pen', 'book', 'bed', 'door', 'bridge',
        'bowl', 'ball', 'bell', 'card', 'bag', 'bucket',
        'paper', 'tea', 'mountain',
        # IP / franchise (abbreviation risk)
        'zenless_zone_zero', 'genshin_impact', 'honkai:_star_rail',
        'hatsune_miku',
    })

    # ═══════════════════════════════════════════════════════════════════
    # H6: Confidence Gates (post-demolition — negation + IP/franchise only)
    # ═══════════════════════════════════════════════════════════════════
    #
    # After SDXL_Translator_Rearchitecture_Plan §1 demolition:
    #   Gate 1: Polarity Final — structural negation check (KEPT)
    #   Gate 2: IP/Franchise Context — prevents 东方→touhou, bl→yaoi (KEPT)
    #   Gates 3-6 (Specificity, High-risk Category, Attribute, Evidence Contracts):
    #     REMOVED — semantic contracts become unnecessary with dimension-aware recall
    # ═══════════════════════════════════════════════════════════════════

    # ── Gate 1: Polarity Final Gate ───────────────────────────────────
    #
    # Principle: a concept unit extracted from a negation/prohibition/
    # contrastive/literal clause CANNOT produce high/medium confidence hints.
    # Only clean_positive units may enter high confidence.
    # This gate is purely structural — no hardcoded tag list.

    # ── Gate 2: IP / Franchise Context Gate ────────────────────────────
    #
    # Principle: IP/franchise tags (touhou, yaoi) require explicit franchise
    # context evidence in the query.  A generic homograph match ("东方女性"→touhou,
    # "bl" substring→yaoi) without franchise context MUST NOT produce high/medium
    # confidence IP tag hints.
    #
    # This is the ONLY surviving contract from Evidence Contracts v1 (§1.1).
    # IP/franchise false positives are structural hard errors that dimension-aware
    # recall alone cannot prevent — they require deterministic context gating.

    H6_IP_FRANCHISE_GATE = {
        "touhou": {
            "required": {"touhou", "东方project", "东方Project", "幻想乡",
                         "博丽灵梦", "雾雨魔理沙", "十六夜咲夜", "魂魄妖梦",
                         "红魔乡", "妖妖梦", "永夜抄", "地灵殿", "星莲船",
                         "神灵庙", "辉针城", "绀珠传", "天空璋", "鬼形兽",
                         "虹龙洞", "獣王园", "zun", "上海爱丽丝幻乐团"},
            "blockers": set(),
        },
        "yaoi": {
            "required": {"bl", "boy's love", "boys love", "boy love",
                         "男男", "耽美", "yaoi", "BL", "boys_love", "shounen_ai",
                         "bara", "耽美向"},
            "blockers": set(),
        },
    }

    # ── Gate evaluation logic ─────────────────────────────────────────

    @staticmethod
    def _word_boundary_match(token: str, text: str) -> bool:
        """Match token in text with word-boundary awareness.

        For short Latin tokens (≤3 chars), requires the match to be a
        standalone word (bounded by spaces, punctuation, or string edges).
        Prevents "bl" matching inside "Table", "yaoi" matching in "yaoiland", etc.

        For Chinese/CJK tokens and longer Latin tokens, uses standard substring.
        """
        if not token or token not in text:
            return False
        # Short Latin/alphanumeric tokens: require word boundaries
        is_short_latin = len(token) <= 3 and all(c.isascii() and (c.isalpha() or c.isdigit() or c == '_') for c in token)
        if is_short_latin:
            import re as _wb_re
            pattern = r'(?<![a-zA-Z0-9_])' + _wb_re.escape(token) + r'(?![a-zA-Z0-9_])'
            return bool(_wb_re.search(pattern, text))
        return True  # CJK or longer Latin: standard substring OK

    def _has_any_source_in_negated_context(self, r: dict) -> bool:
        """Check if ANY source span for this candidate overlaps negated positions.

        H6.2: Uses span-overlap (not substring) against _last_negated_positions.
        This catches cases where the matched_unit text appears in a negated
        clause even if the substring check would miss it.
        """
        negated_positions = self._decomposer._last_negated_positions
        if not negated_positions:
            return False

        # Check primary source span
        source_span = r.get("_source_span", None)
        if source_span and len(source_span) == 2:
            if any(i in negated_positions for i in range(source_span[0], source_span[1])):
                return True

        # Check all accumulated source spans
        all_spans = r.get("_all_source_spans", [])
        for se in all_spans:
            span = se.get("span")
            if span and len(span) == 2:
                if any(i in negated_positions for i in range(span[0], span[1])):
                    return True
            # Also check by polarity
            if se.get("polarity") in ("negative", "literal", "contrast_negative"):
                return True

        return False

    def _is_evidence_scope_clean(self, evidence_word: str, query: str,
                                  exclude_span: tuple | None = None) -> bool:
        """Check if an evidence word appears in a CLEAN (non-negated) context.

        Returns True only if the evidence word is found in the query:
        1. OUTSIDE any negated positions (from last_negated_positions)
        2. OUTSIDE the exclude_span (e.g. the matched_unit's own span — prevents circular evidence)
        3. NOT immediately prefixed by 不/非/没 (Chinese negation characters that
           invert the evidence word's meaning: "不透明"≠transparent, "非金属"≠metal)

        If the evidence word only appears inside negated spans, within the
        exclude_span, or prefixed by negation characters, it cannot serve
        as positive evidence.
        """
        negated_positions = self._decomposer._last_negated_positions
        _negation_prefixes = {'不', '非', '没'}

        idx = 0
        found_any = False
        while True:
            idx = query.find(evidence_word, idx)
            if idx == -1:
                break
            found_any = True

            ev_end = idx + len(evidence_word)

            # Check 1: NOT inside exclude_span (circular evidence from matched_unit itself)
            if exclude_span and len(exclude_span) == 2:
                if idx >= exclude_span[0] and ev_end <= exclude_span[1]:
                    idx = ev_end
                    continue

            # Check 2: NOT inside negated positions
            if negated_positions:
                if any(i in negated_positions for i in range(idx, ev_end)):
                    idx = ev_end
                    continue

            # Check 3: NOT prefixed by Chinese negation character
            # "不透明" contains "透明" but means OPAQUE — opposite of transparent
            if idx > 0 and query[idx - 1] in _negation_prefixes:
                idx = ev_end
                continue

            # All checks passed — found a clean occurrence
            return True

        return False  # No clean occurrence found

    def _is_unit_in_negated_context(self, matched_unit: str) -> bool:
        """Check if matched_unit text appears within negated/prohibited positions.

        H6.2: Uses span-overlap (via _last_negated_positions).  Falls back
        to substring match against negated_phrases if positions are sparse.
        """
        if not matched_unit or len(matched_unit) < 1:
            return False

        # Primary: check via span overlap if positions are available
        negated_positions = self._decomposer._last_negated_positions
        negated_phrases = self._decomposer._last_negated_phrases

        # Substring fallback: matched_unit text in negated_phrases
        for np_text in (negated_phrases or []):
            if not np_text or len(np_text) < 1:
                continue
            if matched_unit in np_text or np_text in matched_unit:
                return True
        return False

    def _apply_h6_confidence_gate(
        self, r: dict, query: str
    ) -> str | None:
        """Apply H6 confidence gates. Returns 'low' to downgrade, or None.

        After SDXL_Translator_Rearchitecture_Plan §1 demolition, only 2 gates survive:
        Gate 1: Polarity Final Gate — structural negation check
        Gate 2: IP/Franchise Context Gate — prevents 东方→touhou, bl→yaoi
        Semantic gates (Specificity/High-risk/Attribute/Evidence Contracts) removed.
        """
        tag_en = r.get("en", "")
        matched_unit = r.get("matched_unit", "")
        matched_source = r.get("matched_source", "")
        unit_polarity = r.get("_unit_polarity", "positive")

        # ═══ Gate 1: Polarity Final Gate ═══
        # Only clean_positive source spans can support high/medium confidence.

        if unit_polarity in ("negative", "literal", "contrast_negative"):
            self._last_h6_trace["negation_provenance"].append({
                "tag": tag_en, "matched_unit": matched_unit,
                "matched_source": matched_source,
                "unit_polarity": unit_polarity,
                "gate": "polarity_final→low",
                "reason": f"primary unit_polarity={unit_polarity}",
            })
            return "low"

        if self._has_any_source_in_negated_context(r):
            self._last_h6_trace["negation_provenance"].append({
                "tag": tag_en, "matched_unit": matched_unit,
                "matched_source": matched_source,
                "unit_polarity": unit_polarity,
                "gate": "polarity_final→low",
                "reason": "source_span overlaps negated_positions",
            })
            return "low"

        if self._is_unit_in_negated_context(matched_unit):
            self._last_h6_trace["negation_provenance"].append({
                "tag": tag_en, "matched_unit": matched_unit,
                "matched_source": matched_source,
                "unit_polarity": unit_polarity,
                "gate": "polarity_final→low",
                "reason": "matched_unit text found in negated_phrases",
            })
            return "low"

        # ═══ Gate 2: IP / Franchise Context Gate ═══
        if tag_en in self.H6_IP_FRANCHISE_GATE:
            gate_def = self.H6_IP_FRANCHISE_GATE[tag_en]
            required = gate_def.get("required", set())
            blockers = gate_def.get("blockers", set())

            has_required = False
            if required:
                for ctx in required:
                    if self._word_boundary_match(ctx, query) and self._is_evidence_scope_clean(ctx, query):
                        has_required = True
                        break

            has_blocker = any(b in query for b in blockers) if blockers else False

            if has_blocker and not has_required:
                self._last_h6_trace["ip_franchise_gate"].append({
                    "tag": tag_en, "matched_unit": matched_unit,
                    "matched_source": matched_source,
                    "gate": "ip_franchise→low",
                    "reason": "blocker found without clean required context",
                })
                return "low"

            if required and not has_required and not has_blocker:
                self._last_h6_trace["ip_franchise_gate"].append({
                    "tag": tag_en, "matched_unit": matched_unit,
                    "matched_source": matched_source,
                    "gate": "ip_franchise→low",
                    "reason": f"no clean required context; need one of: {sorted(required)[:8]}",
                })
                return "low"

        return None

    def search_with_confidence(
        self, query: str, *, top_k: int = 20
    ) -> Dict[str, List[dict]]:
        """Search and return results split into confidence tiers.

        H3 confidence caps:
        - whole_vector source → max low_confidence
        - HIGH_RISK_TAGS without unit_exact evidence → capped at low
        - Single-char zh_gloss without unit_exact → low

        H6 confidence gates (applied BEFORE H3 rules, post-§1 demolition):
        - Gate 1: Polarity Final — negative/literal/contrast_negative units → low
        - Gate 2: IP/Franchise Context — touhou/yaoi require franchise evidence
        - Gates 3-6 (Specificity/High-risk/Attribute/Evidence Contracts): REMOVED

        Returns:
            {"high_confidence": [...], "medium_confidence": [...],
             "low_confidence": [...]}
        """
        results = self.search(query, top_k=top_k)
        caps_applied = []

        # Reset H6 trace
        self._last_h6_trace = {
            "negation_provenance": [],
            "ip_franchise_gate": [],
        }

        high = []
        medium = []
        low = []

        for r in results:
            source = r.get("matched_source", "")
            score = r.get("score", 0.0)
            zh_gloss = r.get("zh_gloss", "")
            matched_unit = r.get("matched_unit", "")
            tag_en = r.get("en", "")
            category = r.get("category", "")

            # ── H6: Confidence gate check (runs BEFORE H3 rules) ──
            h6_downgrade = self._apply_h6_confidence_gate(r, query)
            if h6_downgrade == "low":
                r["confidence"] = "low"
                low.append(r)
                caps_applied.append({"tag": tag_en, "cap": "H6→low",
                                     "source": source, "score": score})
                continue

            # ── H3: Source-based confidence caps ──

            # Rule 1: whole_vector → always low (backdrop noise)
            if "whole_vector" in source and "unit_" not in source:
                r["confidence"] = "low"
                low.append(r)
                caps_applied.append({"tag": tag_en, "cap": "whole_vector→low",
                                     "source": source, "score": score})
                continue

            # Rule 2: Single-char zh_gloss vector drift check
            single_char_penalty = False
            if (len(zh_gloss) == 1 and
                    zh_gloss != matched_unit and
                    source != "unit_exact" and
                    tag_en not in self.SINGLE_CHAR_WHITELIST):
                single_char_penalty = True

            # Rule 3: HIGH_RISK_TAGS without unit_exact → low
            high_risk_penalty = False
            if tag_en in self.HIGH_RISK_TAGS and source != "unit_exact":
                high_risk_penalty = True

            if single_char_penalty:
                r["confidence"] = "low"
                low.append(r)
                caps_applied.append({"tag": tag_en, "cap": "single_char→low",
                                     "source": source, "score": score,
                                     "zh_gloss": zh_gloss, "matched_unit": matched_unit})
            elif high_risk_penalty:
                r["confidence"] = "low"
                low.append(r)
                caps_applied.append({"tag": tag_en, "cap": "high_risk_tag→low",
                                     "source": source, "score": score,
                                     "reason": "HIGH_RISK_TAGS without unit_exact"})
            elif "unit_exact" in source:
                r["confidence"] = "high"
                high.append(r)
            elif "unit_vector" in source and score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            elif "whole_exact" in source and score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            else:
                r["confidence"] = "low"
                low.append(r)

        self._last_confidence_caps = caps_applied

        return {
            "high_confidence": high,
            "medium_confidence": medium,
            "low_confidence": low,
        }

    # ── polarity-aware search (feeds TagReviewIR) ─────────────────────

    def search_with_polarity(
        self, query: str, *, top_k: int = 20
    ) -> dict:
        """Search with polarity grouping for TagReviewIR consumption.

        Per §4: the negation layer is narrowed to two responsibilities:
          1. Context negation removal — negated concepts don't go into positive
          2. Positive/negative grouping — assign polarity to each tag

        This method returns results split by polarity so the TagReviewIR
        can route tags to the correct prompt (positive vs negative).
        No content moderation is performed — content尺度 is the artist's
        responsibility (§0.5).

        Returns:
            {
                "positive_tags": [{en, zh_gloss, category, confidence, ...}],
                "negative_tags": [{en, zh_gloss, category, ...}],
                "negation_trace": {
                    "negated_phrases": [...],
                    "polarity_downgrades": [...],
                },
            }
        """
        tiered = self.search_with_confidence(query, top_k=top_k)

        positive_tags = []
        negative_tags = []
        polarity_downgrades = []

        # Collect all results from all confidence tiers
        all_results = (
            tiered.get("high_confidence", []) +
            tiered.get("medium_confidence", []) +
            tiered.get("low_confidence", [])
        )

        for r in all_results:
            polarity = r.get("_unit_polarity", "positive")

            tag_info = {
                "en": r.get("en", ""),
                "zh_gloss": r.get("zh_gloss", ""),
                "category": r.get("category", ""),
                "subcategory": r.get("subcategory", ""),
                "confidence": r.get("confidence", "low"),
                "score": r.get("score", 0.0),
                "matched_unit": r.get("matched_unit", ""),
                "matched_source": r.get("matched_source", ""),
                "polarity": polarity,
            }

            if polarity == "positive":
                positive_tags.append(tag_info)
            elif polarity in ("negative", "contrast_negative", "literal"):
                negative_tags.append(tag_info)
                polarity_downgrades.append({
                    "tag": r.get("en", ""),
                    "polarity": polarity,
                    "reason": f"unit_polarity={polarity}",
                })
            else:
                # uncertain → default to positive but flag
                tag_info["polarity"] = "uncertain"
                positive_tags.append(tag_info)

        return {
            "positive_tags": positive_tags,
            "negative_tags": negative_tags,
            "negation_trace": {
                "negated_phrases": self._decomposer._last_negated_phrases,
                "polarity_downgrades": polarity_downgrades,
                "h6_gate_trace": self._last_h6_trace,
            },
        }

    # ── dimension-aware recall (from VisualBlueprintIR) ────────────────

    # §3.1: dimension → category mapping for cross-category pollution prevention.
    # Each dimension's narrative text only recalls tags in its corresponding
    # glossary category.  custom maps to None (unconstrained).
    DIMENSION_TO_CATEGORY = {
        "character": "character",
        "body": "body",
        "clothing": "clothing",
        "pose": "pose",
        "expression": "expression",
        "composition": "composition",
        "scene": "scene",
        "lighting": "lighting",
        "object": "object",
        "style": "style",
        "quality": "quality",
        "custom": None,
    }

    def search_from_blueprint(
        self,
        blueprint: dict,
        *,
        top_k: int = 20,
        per_dimension_k: int = 8,
        vector_threshold: float = 0.65,
        panoramic_low_conf_k: int = 5,
    ) -> dict:
        """Dimension-aware recall from VisualBlueprintIR (§3 primary path).

        Pipeline:
          1. For each dimension with content → search dimension text with
             category constraint (structurally prevents cross-category pollution)
          2. fact_card field anchors → exact high-precision recall
          3. panoramic_narrative → low-confidence 补漏
          4. Merge with source_dimension tagging → TagReviewIR-compatible output

        Args:
            blueprint: VisualBlueprintIR dict (already validated by Pydantic).
            top_k: Total results to return.
            per_dimension_k: Max candidates per dimension.
            vector_threshold: Minimum cosine similarity for vector hits.
            panoramic_low_conf_k: Max low-confidence全景补漏 candidates.

        Returns:
            {
                "dimension_hits": {dim_name: [tag_results]},
                "fact_card_hits": [tag_results],
                "panoramic_hits": [tag_results],
                "merged": {
                    "high_confidence": [...],
                    "medium_confidence": [...],
                    "low_confidence": [...],
                },
            }
        """
        dims = blueprint.get("dimension_narratives", {})
        fact_card = blueprint.get("fact_card")
        panoramic = blueprint.get("panoramic_narrative", {})

        dimension_hits: Dict[str, list] = {}
        all_tag_results: Dict[str, dict] = {}

        # ═══ Step 1: Per-dimension recall with category constraint ═══
        for dim_name, category in self.DIMENSION_TO_CATEGORY.items():
            dim_data = dims.get(dim_name, {}) if dims else {}
            dim_en = (dim_data.get("en", "") or "").strip()
            dim_cn = (dim_data.get("cn", "") or "").strip()
            dim_text = f"{dim_cn} {dim_en}".strip()

            if not dim_text or len(dim_text) < 2:
                continue

            # Search this dimension's text
            dim_results = self._search_dimension_text(
                dim_text, category=category, top_k=per_dimension_k,
                vector_threshold=vector_threshold,
            )

            # Tag each result with its source dimension
            for r in dim_results:
                r["source_dimension"] = dim_name
                tag_en = r.get("en", "")
                if tag_en not in all_tag_results:
                    all_tag_results[tag_en] = r
                else:
                    # Merge: keep higher score and track multi-dimension evidence
                    existing = all_tag_results[tag_en]
                    if r.get("score", 0) > existing.get("score", 0):
                        all_tag_results[tag_en] = r
                    # Record that this tag was supported by multiple dimensions
                    prev_dims = existing.get("_source_dimensions", [existing.get("source_dimension", "")])
                    prev_dims.append(dim_name)
                    all_tag_results[tag_en]["_source_dimensions"] = list(set(prev_dims))

            dimension_hits[dim_name] = dim_results

        # ═══ Step 2: fact_card field anchors (exact, high precision) ═══
        fact_card_hits = []
        if fact_card:
            fact_card_hits = self._search_fact_card_anchors(fact_card)
            for r in fact_card_hits:
                r["source_dimension"] = "fact_card"
                tag_en = r.get("en", "")
                if tag_en not in all_tag_results or r.get("score", 0) > all_tag_results[tag_en].get("score", 0):
                    all_tag_results[tag_en] = r

        # ═══ Step 3: panoramic_narrative low-confidence 补漏 ═══
        panoramic_hits = []
        pn_en = (panoramic.get("en", "") or "").strip()
        if pn_en:
            panoramic_hits = self._search_panoramic_backdrop(
                pn_en, top_k=panoramic_low_conf_k,
                vector_threshold=vector_threshold,
            )
            for r in panoramic_hits:
                r["source_dimension"] = "panoramic"
                r["_panoramic_backdrop"] = True
                tag_en = r.get("en", "")
                # Only add if not already found (补漏 — fill gaps, don't override)
                if tag_en not in all_tag_results:
                    r["confidence"] = "low"
                    all_tag_results[tag_en] = r

        # ═══ Step 4: Merge + confidence assignment ═══
        return {
            "dimension_hits": dimension_hits,
            "fact_card_hits": fact_card_hits,
            "panoramic_hits": panoramic_hits,
            "merged": self._assign_blueprint_confidence(
                list(all_tag_results.values()), top_k=top_k,
            ),
            "retriever_diagnostics": self.retriever_diagnostics,
        }

    def _search_dimension_text(
        self, text: str, *, category: str | None, top_k: int,
        vector_threshold: float,
    ) -> List[dict]:
        """Search a single dimension's narrative text.

        If category is set, results are filtered to only include tags
        whose category matches.  This is the core of §3.2:
        dimension → category constraint → structural cross-category prevention.
        """
        if not text or len(text) < 2:
            return []

        # Use existing per-unit search pipeline on the dimension text
        raw_results = self.search(text, top_k=top_k)

        # Category filter (structural pollution prevention)
        if category:
            raw_results = [r for r in raw_results if r.get("category", "") == category]

        return raw_results

    def _search_fact_card_anchors(self, fact_card: dict) -> List[dict]:
        """Extract and search structured fields from fact_card for exact recall.

        fact_card fields are precise anchors — they directly name visual features
        (e.g. "blonde_hair", "red_dress").  We do exact search only (no vector)
        for these, giving them high confidence.
        """
        hits: Dict[str, dict] = {}
        anchors: List[str] = []

        subjects = fact_card.get("subjects") or []
        for s in subjects:
            appearance = s.get("appearance", {})
            if isinstance(appearance, dict):
                anchors.append(appearance.get("hair", ""))
                anchors.append(appearance.get("outfit", ""))
                for acc in (appearance.get("accessories") or []):
                    anchors.append(str(acc))

            pose = s.get("pose", {})
            if isinstance(pose, dict):
                anchors.append(pose.get("body_pose", ""))

            for prop in (s.get("props") or []):
                anchors.append(str(prop))

        # Scene/Lighting/Style facts as anchors
        scene = fact_card.get("scene", {})
        if isinstance(scene, dict):
            anchors.append(scene.get("type", ""))

        style = fact_card.get("style", {})
        if isinstance(style, dict):
            for k in ("medium", "rendering", "quality_tier"):
                anchors.append(style.get(k, ""))

        # Search each anchor with exact retriever
        for anchor in anchors:
            anchor = anchor.strip()
            if not anchor or len(anchor) < 2:
                continue
            exact_results = self._exact.exact_search(anchor, top_k=3)
            for r in exact_results:
                tag_en = r.get("en", "")
                if tag_en not in hits:
                    r["score"] = 0.9  # fact_card anchors are high confidence
                    r["matched_source"] = "fact_card_anchor"
                    r["matched_unit"] = anchor
                    r["_unit_polarity"] = "positive"
                    hits[tag_en] = r

        return list(hits.values())

    def _search_panoramic_backdrop(
        self, text: str, *, top_k: int, vector_threshold: float,
    ) -> List[dict]:
        """Low-confidence panoramic narrative补漏.

        These are NOT category-constrained — the panoramic narrative describes
        the full scene.  All results are marked low confidence and only fill
        gaps left by dimension-aware recall.
        """
        if not text or len(text) < 10:
            return []

        results = self.search(text, top_k=top_k)
        for r in results:
            r["confidence"] = "low"
            r["matched_source"] = "panoramic_backdrop"
        return results

    def _assign_blueprint_confidence(
        self, results: List[dict], *, top_k: int = 20,
    ) -> Dict[str, List[dict]]:
        """Assign confidence tiers to blueprint-aware results.

        Rules (simpler than text-based H3 because category constraint
        already eliminates most cross-category noise):

        - fact_card_anchor → high
        - unit_exact from dimension → high
        - unit_vector from dimension (score >= 0.5) → medium
        - panoramic_backdrop → low
        - everything else → low
        """
        high, medium, low = [], [], []

        for r in results:
            source = r.get("matched_source", "")
            score = r.get("score", 0.0)
            is_panoramic = r.get("_panoramic_backdrop", False)

            if is_panoramic:
                r["confidence"] = "low"
                low.append(r)
            elif source == "fact_card_anchor":
                r["confidence"] = "high"
                high.append(r)
            elif "unit_exact" in source and "contrast" not in source:
                r["confidence"] = "high"
                high.append(r)
            elif "unit_vector" in source and score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            elif "whole_exact" in source and score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            else:
                r["confidence"] = "low"
                low.append(r)

        # Sort each tier by score descending
        for tier in (high, medium, low):
            tier.sort(key=lambda x: x.get("score", 0), reverse=True)

        return {
            "high_confidence": self._enrich_explain(high[:top_k]),
            "medium_confidence": self._enrich_explain(medium[:top_k]),
            "low_confidence": self._enrich_explain(low[:top_k]),
        }

    # ── LLM-0I structured concept consumption (Phase 3) ───────────────

    # Priority weights for LLM-0I concept layers.
    # soft_director concepts skip glossary retrieval entirely.
    _CONCEPT_PRIORITY_WEIGHTS = {
        "hard_visual_core": 1.5,
        "hard_visual": 1.2,
        "visual_observed": 1.0,
        "inferred": 0.7,
        "assembly_guidance": 0.5,
        "soft_director": 0.0,  # skip — goes to director_notes
    }

    def consume_concepts(
        self,
        concepts: List[dict],
        *,
        top_k: int = 20,
    ) -> Dict[str, List[dict]]:
        """Accept pre-decomposed concept list from LLM-0I and retrieve tags.

        This method is designed to consume the structured output of LLM-0I
        after its three-layer concept classification (hard_visual /
        soft_director / assembly_guidance). It bypasses the QueryDecomposer
        and uses the LLM-0I concepts directly as retrieval units.

        Each concept dict should have:
          - text (str): The concept phrase (Chinese or English).
          - priority (str): One of hard_visual_core, hard_visual,
            visual_observed, inferred, assembly_guidance, soft_director.
          - category_hint (list[str], optional): Glossary categories.
          - concept_id (str, optional): For trace attribution.

        Priority ordering:
          1. hard_visual_core (user_stated, most reliable)
          2. hard_visual
          3. visual_observed
          4. inferred
          5. assembly_guidance (searched but lower weight)
          6. soft_director (SKIPPED — these are narrative/emotional
             directives, not visual features)

        Args:
            concepts: List of concept dicts from LLM-0I.
            top_k: Max results to return.

        Returns:
            Dict with high_confidence, medium_confidence, low_confidence lists.
        """
        aggregated: Dict[str, dict] = {}
        skipped_count = 0

        for concept in concepts:
            text = (concept.get("text", "") or "").strip()
            priority = concept.get("priority", "visual_observed")
            weight = self._CONCEPT_PRIORITY_WEIGHTS.get(priority, 0.5)
            concept_id = concept.get("concept_id", "")
            category_hint = concept.get("category_hint", [])

            if weight <= 0 or not text:
                skipped_count += 1
                continue

            # Build a temporary ConceptUnit for _search_unit
            from .query_decomposer import ConceptUnit
            unit = ConceptUnit(
                text=text,
                source="lexicon",  # LLM-0I concepts are lexicon-quality
                category_hint=list(category_hint) if category_hint else [],
                confidence=0.9 if "core" in priority else 0.7,
                weight=weight,
                polarity="positive",
            )

            unit_hits = self._search_unit(text, unit)

            # Apply priority weight to scores
            for hit in unit_hits:
                hit["score"] = round(hit.get("score", 0) * weight, 3)
                hit["matched_source"] = f"llm_concept:{priority}"
                if concept_id:
                    hit["matched_unit"] = f"{text} [{concept_id}]"

            self._merge_unit_results(aggregated, unit_hits, unit)

        # Light whole-query backdrop (optional, can be disabled)
        # Not adding backdrop here — LLM-0I concepts are sufficient coverage

        # Apply standard post-processing
        self._apply_pollution_penalties(aggregated)
        gate_changes = ContextGateApplier.apply(aggregated, "", [])
        self._last_score_changes.extend(gate_changes)

        # Store trace
        self._last_decomposition_units = [
            {
                "text": c.get("text", ""),
                "source": "llm_0i",
                "priority": c.get("priority", ""),
                "concept_id": c.get("concept_id", ""),
                "category_hint": c.get("category_hint", []),
                "skipped": self._CONCEPT_PRIORITY_WEIGHTS.get(
                    c.get("priority", ""), 0) <= 0,
            }
            for c in concepts
        ]

        # Rank and split into confidence tiers
        ranked = sorted(aggregated.values(), key=lambda r: r["score"], reverse=True)
        ranked = [r for r in ranked if r["score"] > 0.001]
        ranked = ranked[:top_k * 3]  # wider pool for tier splitting

        high, medium, low = [], [], []
        for r in ranked:
            source = r.get("matched_source", "")
            score = r.get("score", 0.0)

            if "hard_visual_core" in source and "unit_exact" in source:
                r["confidence"] = "high"
                high.append(r)
            elif "hard_visual" in source and "unit_exact" in source:
                r["confidence"] = "high"
                high.append(r)
            elif "unit_exact" in source and score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            elif score >= 0.5:
                r["confidence"] = "medium"
                medium.append(r)
            else:
                r["confidence"] = "low"
                low.append(r)

        for tier in (high, medium, low):
            tier.sort(key=lambda x: x.get("score", 0), reverse=True)

        return {
            "high_confidence": self._enrich_explain(high[:top_k]),
            "medium_confidence": self._enrich_explain(medium[:top_k]),
            "low_confidence": self._enrich_explain(low[:top_k]),
        }


def _tag_matches_negated_phrase(tag_dict: dict, negated_phrases: List[str]) -> bool:
    """Check if a tag result matches any negated phrase.

    Checks zh_gloss, zh_aliases, en, and synonyms against negated phrases.
    Matches exact, substring, and reverse-substring.
    """
    tag_en = tag_dict.get("en", "").lower()
    tag_zh_gloss = tag_dict.get("zh_gloss", "").lower()
    tag_zh_aliases = [a.lower() for a in (tag_dict.get("zh_aliases", []) or tag_dict.get("zh", []))]
    tag_synonyms = [s.lower() for s in tag_dict.get("synonyms", [])]

    # Collect all tag text fields into one searchable set
    tag_texts = [tag_en, tag_zh_gloss] + tag_zh_aliases + tag_synonyms

    for phrase in negated_phrases:
        phrase_lower = phrase.lower().strip()
        if not phrase_lower or len(phrase_lower) < 1:
            continue
        for tt in tag_texts:
            if not tt:
                continue
            # Bidirectional substring match
            if phrase_lower == tt or phrase_lower in tt or tt in phrase_lower:
                return True
    return False
