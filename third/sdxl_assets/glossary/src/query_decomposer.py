"""QueryDecomposer — split a user query into visual concept units.

Phase B, first version: deterministic rules, no LLM.

Pipeline:
  1. normalize (traditional→simplified, fullwidth→halfwidth)
  2. longest-match lexicon → ConceptUnit(s) per phrase
  3. jieba + ngram fallback for uncovered spans
  4. visual dimension weighting rules
  5. context word detection (少女/男孩 → 1girl/1boy context hints)
  6. deduplicate overlapping units

§4 Negation Layer (post-demolition, SDXL_Translator_Rearchitecture_Plan.md):
  Scope narrowed to exactly TWO responsibilities — no content moderation:
    1. Context negation removal — negated concepts don't go into positive
    2. Positive/negative grouping — classify each unit's polarity
  Content尺度 (NSFW filtering, rating review) is the artist's responsibility (§0.5).
  Deterministic negation detection: regex markers + standalone 不/非/没 patterns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Literal, Optional

from .query_normalizer import normalize, jieba_tokenize
from .phrase_lexicon import (
    get_lexicon,
    longest_match_phrases,
    get_context_hint,
    is_weak_concept,
    _STOP_WORDS,
)

# ─── ConceptUnit ──────────────────────────────────────────────────────

@dataclass
class ConceptUnit:
    """A single visual concept extracted from the user query.

    Attributes:
        text: The phrase text (e.g. "红瞳", "和服", "樱花树下").
        source: How this unit was identified.
        span: (start, end) in the original normalized query.
        category_hint: Likely glossary categories (from lexicon).
        confidence: How confident we are this is a real concept (0-1).
        weight: Retrieval weight multiplier. Weak concepts (eye color, pose)
                get boosted; context words (少女) get dampened.
    """

    text: str
    source: Literal["lexicon", "jieba_ngram", "context_word"]
    span: Optional[tuple[int, int]] = None
    category_hint: List[str] = field(default_factory=list)
    subcategory_hint: List[str] = field(default_factory=list)
    confidence: float = 0.5
    weight: float = 1.0
    linked_tags: List[str] = field(default_factory=list)
    # H2.6: polarity tagging for exact match gating
    polarity: Literal["positive", "negative", "contrast_negative", "literal", "uncertain"] = "positive"


# ─── weighting constants ──────────────────────────────────────────────

_WEAK_CONCEPT_BOOST = 1.2       # Boost eye color, pose, expression in long queries
_CONTEXT_WORD_DAMPEN = 0.4      # Dampen "少女"/"女孩" — they're context, not content
_LONG_QUERY_THRESHOLD = 15       # Characters — above this, boost weak concepts
_LEXICON_BASE_CONFIDENCE = 0.85
_JIEBA_BASE_CONFIDENCE = 0.40
_NGRAM_BASE_CONFIDENCE = 0.35
_MIN_UNIT_LEN = 2               # Minimum Chinese unit length (forbid single-char)


# ─── main entry point ─────────────────────────────────────────────────

class QueryDecomposer:
    """Decompose a user query into visual concept units.

    Usage::

        decomposer = QueryDecomposer()
        units = decomposer.decompose("白发红瞳少女穿和服在樱花树下撑伞")
        # → [ConceptUnit("白发", ...), ConceptUnit("红瞳", ...), ...]
    """

    def __init__(self, *, lexicon: Optional[dict] = None):
        self._lexicon = lexicon if lexicon is not None else get_lexicon()
        self._last_negated_phrases: List[str] = []
        self._last_negated_positions: set = set()
        self._last_negation_markers: List[dict] = []  # trace for audit
        self._last_literal_spans: List[dict] = []  # literal text preservation trace

    def get_negated_phrases(self) -> List[str]:
        """Return negated concept phrases from the last decompose() call.

        Used by DecomposedHybridRetriever to post-filter whole-query
        vector backdrop candidates.
        """
        return self._last_negated_phrases

    def decompose(self, query: str, *, detect_negation: bool = True) -> List[ConceptUnit]:
        """Split query into concept units.

        Returns an empty list for blank/whitespace-only input.

        Args:
            query: Raw user query.
            detect_negation: If True (default), skip negated concepts
                            ("不要X" → X is not extracted as a unit).
        """
        if not query or not query.strip():
            return []

        normalized = normalize(query)
        if not normalized:
            return []

        is_long = len(normalized) >= _LONG_QUERY_THRESHOLD

        # Step -1: extract literal text spans (before negation and decomposition)
        # "图上写[xxx]" / "招牌写「xxx」" → literal text, not concept/constraint
        literal_spans = _extract_literal_spans(normalized)
        self._last_literal_spans = literal_spans
        literal_positions: set[int] = set()
        for ls in literal_spans:
            for i in range(ls['start'], ls['end']):
                literal_positions.add(i)

        # Step 0: detect negation spans (before any concept extraction)
        negated_positions: set[int] = set()
        if detect_negation:
            # Primary: regex-based negation markers
            negated_positions = _detect_negation_spans(normalized)
            # Secondary: standalone "不X/非X/没X" and contrastive "但...不..." patterns
            extra_negated = _detect_standalone_negation(normalized)
            negated_positions.update(extra_negated)
            # Remove literal span positions from negated set
            # (literal text "不要风" is NOT a negation constraint)
            negated_positions.difference_update(literal_positions)
            self._last_negated_phrases = _extract_negated_concept_phrases(
                normalized, negated_positions
            )
            self._last_negated_positions = negated_positions
            # Collect marker details for audit trace
            self._last_negation_markers = []
            for m in _NEGATION_MARKER_RE.finditer(normalized):
                self._last_negation_markers.append({
                    "marker": m.group(1).rstrip(),
                    "start": m.start(), "end": m.end(),
                })
        else:
            self._last_negated_phrases = []
            self._last_negated_positions = set()
            self._last_negation_markers = []

        # Step 1: longest-match lexicon (skip matches fully inside negated spans)
        lexicon_matches = longest_match_phrases(normalized, self._lexicon)
        covered_positions: set[int] = set()
        covered_positions.update(negated_positions)  # skip negated spans
        covered_positions.update(literal_positions)  # skip literal text spans
        units: List[ConceptUnit] = []

        for start, end, phrase, tag_metas in lexicon_matches:
            # Skip if this match overlaps a negated span
            if any(i in negated_positions for i in range(start, end)):
                continue
            span = (start, end)
            units.append(self._lexicon_to_unit(phrase, span, tag_metas))
            covered_positions.update(range(start, end))

        # Step 2: context word detection (before fallback, to prevent
        # ngram noise spanning context words like 少女/女孩)
        context_units = self._detect_context_words(normalized, units)
        for u in context_units:
            if u.span:
                covered_positions.update(range(u.span[0], u.span[1]))
        units.extend(context_units)

        # Step 3: jieba + ngram for remaining uncovered spans
        uncovered_spans = _find_uncovered_spans(normalized, covered_positions)
        for start, end in uncovered_spans:
            span_text = normalized[start:end]
            if not span_text.strip():
                continue
            fallback_units = self._fallback_decompose(span_text, start, existing_units=units)
            for u in fallback_units:
                u.span = (start + (u.span[0] if u.span else 0),
                           start + (u.span[1] if u.span else len(span_text)))
            units.extend(fallback_units)

        # Step 4: apply visual dimension weighting
        for u in units:
            self._apply_weight_rules(u, is_long)

        # Step 5: assign polarity to each unit (H2.6: polarity-aware exact gate)
        for u in units:
            if u.span:
                u.polarity = _classify_unit_polarity(
                    u.span, negated_positions, literal_positions, normalized
                )

        # Step 6: deduplicate overlapping units (keep higher confidence)
        units = _deduplicate_units(units)

        # Step 6: sort by position
        units.sort(key=lambda u: u.span[0] if u.span else 999)

        return units

    # ── internal methods ──

    def _lexicon_to_unit(
        self, phrase: str, span: tuple[int, int], tag_metas: List[dict]
    ) -> ConceptUnit:
        """Convert lexicon match to ConceptUnit."""
        categories = list({m["category"] for m in tag_metas if m.get("category")})
        subcategories = list({m["subcategory"] for m in tag_metas if m.get("subcategory")})
        max_priority = max((m.get("priority", 0.7) for m in tag_metas), default=0.7)
        tags = [m["en"] for m in tag_metas]

        return ConceptUnit(
            text=phrase,
            source="lexicon",
            span=span,
            category_hint=categories,
            subcategory_hint=subcategories,
            confidence=min(max_priority, 1.0),
            weight=1.0,
            linked_tags=tags,
        )

    def _fallback_decompose(
        self, text: str, offset: int = 0, *, existing_units: Optional[List[ConceptUnit]] = None
    ) -> List[ConceptUnit]:
        """jieba + fuzzy lexicon lookup for spans not covered by exact lexicon."""
        units: List[ConceptUnit] = []
        existing_texts = {u.text for u in (existing_units or [])}

        # jieba tokenization — collect all tokens with positions
        jieba_tokens = jieba_tokenize(text)

        # First pass: process normal tokens, buffer single-CJK chars
        jieba_units: List[ConceptUnit] = []
        single_char_buffer: List[str] = []

        def _flush_single_chars():
            """Combine buffered single CJK chars into 2-char units.

            Only combine when exactly 2 chars are buffered. Three or more
            consecutive single-char tokens likely span concept boundaries
            and create garbage like "膝坐" from "抱"+ "膝"+ "坐".
            """
            nonlocal single_char_buffer
            if len(single_char_buffer) == 2:
                bigram = single_char_buffer[0] + single_char_buffer[1]
                if bigram not in _STOP_WORDS and _is_cjk(bigram):
                    fuzzy = self._fuzzy_lexicon_lookup(bigram)
                    if fuzzy:
                        jieba_units.append(fuzzy)
                    elif _looks_like_concept(bigram):
                        jieba_units.append(ConceptUnit(
                            text=bigram,
                            source="jieba_ngram",
                            confidence=_NGRAM_BASE_CONFIDENCE,
                            weight=0.7,
                        ))
            elif len(single_char_buffer) > 2:
                # Too many consecutive single chars — likely all particles,
                # don't try to combine
                pass
            single_char_buffer = []

        for token in jieba_tokens:
            token_stripped = token.strip()
            if not token_stripped:
                continue
            if token_stripped in _STOP_WORDS:
                _flush_single_chars()
                continue

            # Single CJK char: buffer for combination
            if len(token_stripped) == 1 and _is_cjk(token_stripped):
                single_char_buffer.append(token_stripped)
                continue
            else:
                # Multi-char token: flush buffer first
                _flush_single_chars()

            if len(token_stripped) < _MIN_UNIT_LEN:
                continue

            if _is_cjk(token_stripped):
                fuzzy = self._fuzzy_lexicon_lookup(token_stripped)
                if fuzzy:
                    jieba_units.append(fuzzy)
                else:
                    jieba_units.append(ConceptUnit(
                        text=token_stripped,
                        source="jieba_ngram",
                        confidence=_JIEBA_BASE_CONFIDENCE,
                        weight=0.8,
                    ))
            else:
                if len(token_stripped) >= 2:
                    jieba_units.append(ConceptUnit(
                        text=token_stripped,
                        source="jieba_ngram",
                        confidence=_JIEBA_BASE_CONFIDENCE - 0.1,
                        weight=0.7,
                    ))

        # Flush remaining single chars
        _flush_single_chars()
        units.extend(jieba_units)

        # ngram supplement: 2-4 char sliding window, tightly filtered
        all_existing_texts = existing_texts | {u.text for u in units}
        for n in (4, 3, 2):
            for i in range(len(text) - n + 1):
                ngram = text[i:i + n].strip()
                if not ngram or ngram in existing_texts:
                    continue
                if ngram in _STOP_WORDS:
                    continue
                if not _is_cjk(ngram):
                    continue
                # Don't add if ngram overlaps any existing unit text
                if any(ngram in u.text or u.text in ngram for u in units):
                    continue
                # Only add ngram if it matches the lexicon (fuzzy or exact)
                fuzzy = self._fuzzy_lexicon_lookup(ngram)
                if fuzzy:
                    fuzzy.span = (i, i + n)
                    units.append(fuzzy)
                    all_existing_texts.add(ngram)
                # Bare ngrams without lexicon backing are NOT added —
                # they create too much noise. jieba tokens are the
                # primary fallback for uncovered spans.

        return units

    # Particles that can be stripped when checking "is text ≈ phrase?"
    _STRIPPABLE_PARTICLES = {"着", "了", "过", "在", "的", "地", "得", "一", "个"}

    def _fuzzy_lexicon_lookup(self, text: str) -> Optional[ConceptUnit]:
        """Try to match a text against the lexicon via substring.

        Cases:
        1. text exactly matches a lexicon key
        2. text is a substring of a lexicon key after stripping particles
           (e.g. "撑伞" matches "撑着伞" after stripping "着")
        3. a lexicon key is a substring of text (e.g. "拿着法杖" ⊃ "法杖")
        """
        text_lower = text.lower()

        # Case 1: exact
        if text_lower in self._lexicon:
            return self._metas_to_unit(text, self._lexicon[text_lower], 1.0, 1.0)

        # Case 2a: text ⊂ phrase (direct substring)
        result = self._try_substring_containing(text_lower)
        if result:
            return result

        # Case 2b: text ⊂ phrase after stripping particles from phrase
        # "撑伞" ⊂ "撑着伞" → strip "着" from "撑着伞" → "撑伞" matches
        result = self._try_particle_stripped(text_lower)
        if result:
            return result

        # Case 3: phrase ⊂ text (lexicon key inside longer text)
        result = self._try_substring_contained(text_lower)
        if result:
            return result

        return None

    def _metas_to_unit(
        self, text: str, metas: List[dict], confidence: float, weight: float
    ) -> ConceptUnit:
        cats = list({m["category"] for m in metas if m.get("category")})
        subcats = list({m["subcategory"] for m in metas if m.get("subcategory")})
        tags = [m["en"] for m in metas]
        return ConceptUnit(
            text=text, source="lexicon",
            category_hint=cats, subcategory_hint=subcats,
            confidence=confidence, weight=weight, linked_tags=tags,
        )

    def _try_substring_containing(self, text_lower: str) -> Optional[ConceptUnit]:
        """Case 2a: text is a substring of a lexicon key.

        Only matches when the text makes up a substantial portion of the
        lexicon key (ratio >= 0.67) AND the length difference is small
        (<= 2 chars). This prevents "双手"(2) matching "双手举起"(4) or
        "金色"(2) matching "金色头发"(4).
        """
        best_phrase = None
        best_metas = None
        best_len = 999
        for phrase, metas in self._lexicon.items():
            if text_lower in phrase and len(phrase) < best_len:
                ratio = len(text_lower) / len(phrase)
                len_diff = len(phrase) - len(text_lower)
                # Require: text is >=60% of phrase AND differs by <=2 chars
                # Blocks "双手"(2)⊂"双手举起"(4)=0.50, allows "红瞳"(2)⊂"红瞳孔"(3)=0.67
                if ratio >= 0.60 and len_diff <= 2:
                    best_phrase = phrase
                    best_metas = metas
                    best_len = len(phrase)
        if best_metas:
            return self._metas_to_unit(text_lower, best_metas, 0.70, 0.9)

    def _try_particle_stripped(self, text_lower: str) -> Optional[ConceptUnit]:
        """Case 2b: text matches a lexicon key with particles stripped.

        "撑伞" should match "撑着伞" by stripping "着".
        """
        best_phrase = None
        best_metas = None
        best_len = 999
        for phrase, metas in self._lexicon.items():
            if len(phrase) <= len(text_lower) + 3:  # don't strip very long phrases
                stripped = "".join(ch for ch in phrase if ch not in self._STRIPPABLE_PARTICLES)
                if stripped == text_lower and len(phrase) < best_len:
                    best_phrase = phrase
                    best_metas = metas
                    best_len = len(phrase)
        if best_metas:
            return self._metas_to_unit(text_lower, best_metas, 0.65, 0.85)

    def _try_substring_contained(self, text_lower: str) -> Optional[ConceptUnit]:
        """Case 3: a lexicon key is a substring of text."""
        best_phrase = None
        best_metas = None
        best_len = 0
        for phrase, metas in self._lexicon.items():
            if phrase in text_lower and len(phrase) > best_len and len(phrase) >= 2:
                best_phrase = phrase
                best_metas = metas
                best_len = len(phrase)
        if best_metas and best_len >= 2:
            return self._metas_to_unit(text_lower, best_metas, 0.65, 0.9)

    def _detect_context_words(
        self, text: str, existing_units: List[ConceptUnit]
    ) -> List[ConceptUnit]:
        """Find context words (少女→1girl, 男孩→1boy) not already covered."""
        existing_texts = {u.text for u in existing_units}
        units: List[ConceptUnit] = []

        for word, (tag, weight) in [
            ("少女", ("1girl", _CONTEXT_WORD_DAMPEN)),
            ("女孩", ("1girl", _CONTEXT_WORD_DAMPEN)),
            ("女生", ("1girl", _CONTEXT_WORD_DAMPEN)),
            ("少年", ("1boy", _CONTEXT_WORD_DAMPEN)),
            ("男孩", ("1boy", _CONTEXT_WORD_DAMPEN)),
            ("男生", ("1boy", _CONTEXT_WORD_DAMPEN)),
        ]:
            if word in text and word not in existing_texts:
                # Find position
                idx = text.find(word)
                units.append(ConceptUnit(
                    text=word,
                    source="context_word",
                    span=(idx, idx + len(word)),
                    category_hint=["character"],
                    subcategory_hint=["subject_count"],
                    confidence=0.75,
                    weight=weight,
                    linked_tags=[tag],
                ))

        return units

    def _apply_weight_rules(self, unit: ConceptUnit, is_long_query: bool):
        """Apply visual dimension weighting rules.

        Weak concepts (hair color, eye color, pose, expression) get boosted
        in long queries because they're most easily drowned.
        """
        subcats = unit.subcategory_hint

        # Weak concept boost — only in long queries
        if is_long_query:
            for sc in subcats:
                if is_weak_concept(sc):
                    unit.weight *= _WEAK_CONCEPT_BOOST
                    unit.confidence = min(unit.confidence + 0.05, 1.0)
                    break  # only boost once

        # Context words already dampened in detection


# ─── literal text span extraction ──────────────────────────────────────

# Patterns that introduce literal on-image text.
# Group 1 = the literal content (between delimiters).
_LITERAL_TEXT_PATTERNS = [
    # Chinese: 图上写[xxx] / 图里写[xxx] / 图中写[xxx]
    re.compile(r'(?:图[上中里内]写|画面[上中]写|图片[上中]写)\s*[\[【]([^\]】]+)[\]】]'),
    re.compile(r'(?:图[上中里内]写|画面[上中]写|图片[上中]写)\s*[「『]([^」』]+)[」』]'),
    re.compile(r'(?:图[上中里内]写|画面[上中]写|图片[上中]写)\s*[“"]([^”"]+)[”"]'),
    # 招牌写「xxx」 / 招牌上写着「xxx」
    re.compile(r'招牌[上中]?写[着]?\s*[「『]([^」』]+)[」』]'),
    re.compile(r'招牌[上中]?写[着]?\s*[\[【]([^\]】]+)[\]】]'),
    re.compile(r'招牌[上中]?写[着]?\s*[“"]([^”"]+)[”"]'),
    # 气泡里写"xxx" / 气泡写着"xxx"
    re.compile(r'气泡[里中]?写[着]?\s*[“"]([^”"]+)[”"]'),
    re.compile(r'气泡[里中]?写[着]?\s*[「『]([^」』]+)[」』]'),
    re.compile(r'气泡[里中]?写[着]?\s*[\[【]([^\]】]+)[\]】]'),
    # 海报写[xxx] / 标题写[xxx]
    re.compile(r'(?:海报|标题|标语|横幅|牌子)[上中]?写[着]?\s*[\[【]([^\]】]+)[\]】]'),
    re.compile(r'(?:海报|标题|标语|横幅|牌子)[上中]?写[着]?\s*[「『]([^」』]+)[」』]'),
    # 文字写[xxx] / 写着[xxx] / 文字内容"xxx"
    re.compile(r'文字[内容]?[写为是]?\s*[\[【]([^\]】]+)[\]】]'),
    re.compile(r'写着\s*[「『]([^」』]+)[」』]'),
    re.compile(r'写着\s*[“"]([^”"]+)[”"]'),
    # English: sign says "xxx" / text says "xxx"
    re.compile(r'(?:sign|text|poster|title|banner)\s+says?\s*[“"]([^”"]+)[”"]', re.IGNORECASE),
    re.compile(r'(?:sign|text|poster|title|banner)\s+says?\s*[\[【]([^\]】]+)[\]】]', re.IGNORECASE),
    # 图上文字为"xxx" / 画面文字"xxx"
    re.compile(r'(?:图上|画面|图片)[的]?文字[为是]?\s*[“"]([^”"]+)[”"]'),
]

def _classify_unit_polarity(
    span: tuple, negated_positions: set, literal_positions: set, query: str
) -> str:
    """Classify a concept unit's polarity based on its source span position.

    Returns one of: positive / negative / contrast_negative / literal / uncertain

    H2.7 fixes:
    - Strengthened "不X direct negation" check (was missing standalone patterns)
    - Expanded contrast_negative to cover "一点也不X / 绝对不是X / 绝非X"
    """
    start, end = span
    unit_text = query[start:end]

    # Check literal spans first (highest priority)
    for i in range(start, end):
        if i in literal_positions:
            return "literal"

    # Check negated positions
    negated_overlap = sum(1 for i in range(start, end) if i in negated_positions)
    if negated_overlap >= (end - start) * 0.5:
        return "negative"

    # H2.7: Direct "不X / 非X / 没X" check in the unit's immediate prefix context.
    # This catches patterns where the standalone negation detector failed
    # or where the span boundary is fuzzy.
    prefix = query[max(0, start - 4):start]
    import re as _pol_re
    if _pol_re.search(r'(?:不|非|没|绝不|并不)$', prefix):
        # Check it's not softened: "不只是X" / "不完全X"
        prefix_ext = query[max(0, start - 6):start]
        if not _pol_re.search(r'(?:不只|不完全|不那么|不算是)$', prefix_ext):
            return "negative"

    # H2.7: Expanded contrastive patterns.
    # "一点也不X / 绝对不是X / 绝非X / 一点都不X / 很不X"
    context_before = query[max(0, start - 40):start]
    if _pol_re.search(
        r'(?:一点也不|绝对不是|绝非|一点都不|很不|不太|不是很|并不|完全不)\s*$',
        context_before
    ):
        return "contrast_negative"

    # Original contrastive: "但A不B"
    if _pol_re.search(r'(?:但|但是|然而|可是|不过|却)\s*[^，。！？]*(?:不|非|没)', context_before):
        return "contrast_negative"

    return "positive"


def _extract_literal_spans(text: str) -> List[dict]:
    """Extract literal on-image text spans from the query.

    Returns list of dicts with keys: text (literal content), start, end,
    pattern (which pattern matched), delimiter (bracket type used).

    Literal spans are PROTECTED:
    - NOT used for concept extraction
    - NOT checked for negation
    - NOT attributed in OOI
    - NOT searched via jieba/vector/exact
    """
    spans = []
    for pat in _LITERAL_TEXT_PATTERNS:
        for m in pat.finditer(text):
            literal_content = m.group(1).strip()
            if not literal_content:
                continue
            # Determine the full span (including the wrapper pattern)
            full_start = m.start()
            full_end = m.end()
            # Mark the literal content positions specifically
            content_start = m.start(1)
            content_end = m.end(1)
            spans.append({
                'text': literal_content,
                'start': full_start,
                'end': full_end,
                'content_start': content_start,
                'content_end': content_end,
                'pattern': pat.pattern[:60],
            })
    return spans


# ─── negation detection (H2 rewrite) ──────────────────────────────────

# Negation markers: ordered longest-first to prevent partial matches.
# H2 additions: 不希望/不希望有/避免/严禁/并非/并不/不太/不是很/不怎么/无/非(detached)
_NEGATION_MARKER_RE = re.compile(
    r'(不希望出现|不希望有|不希望|'
    r'不要出现|请不要|不要把|不要将|不要是|'
    r'并不是|并不想|并不希望|并不包含|'
    r'不是很|不怎么|不太会|不太|'
    r'不能有|不能出现|不能包含|'
    r'不需要|请勿|别把|'
    r'不要|不是|不得|不应|不能|'
    r'而非|而不是|'
    r'无需|没有|禁止|严禁|拒绝|杜绝|排除|避免|'
    r'勿|别)'
)

# Degree-modifier buffer: "不太X" / "不是很X" → X is negated
# But "不只是X" / "不完全X" → NOT negated (softened)
_DEGREE_NEGATION_BUFFER = {'只', '只是', '完全', '那么', '算是', '一定', '见得', '限于'}

# For 不要把X画成/当成/误召成/理解成/变成Y → negate both X and Y
_DONT_TREAT_AS_RE = re.compile(
    r'(?:画成|当成|误召成|理解成|变成|当作|看成|写成|误成|认成|当作是|'
    r'等同于|视为|看作|判定为|归为)'
)

# Characters safe to include in a negated concept phrase
_NEGATABLE_CHAR_RE = re.compile(
    r'[一-鿿㐀-䶿a-zA-Z0-9_'
    r'的之得了着过地与把被和或及'  # H2: Chinese grammar particles (don't break negated phrases)
    r'（）()<>《》\[\]「」『』【】'  # H2: paired brackets (common in mid-phrase context)
    r']'
)

# Conjunctions that extend negation scope: "不要X或Y" → negate X, Y
_NEGATION_CONJ_RE = re.compile(r'[或和及与、]')

# Words to skip after negation marker (quantifiers, copulas, light verbs)
_NEGATION_SKIP_WORDS = {
    '任何', '所有', '一切', '一点', '半点', '丝毫', '什么', '啥',
    '是', '为', '会', '要', '能', '可能', '应该',
    '出现', '存在', '有', '包含', '涉及', '加入', '带入',
    '让', '使', '把', '将', '给', '以',
    '她', '他', '它', '她们', '他们', '它们',
    '的', '了', '着', '过',
    '真正', '实际', '任何形式', '任何类型',
}

# Standalone negation particles for "不X" / "非X" detection (post-jieba pass)
_STANDALONE_NEG_PARTICLES = {'不', '非', '别', '没'}

# Contrastive conjunctions: "A但不B" / "A而非B" → B is negated
_CONTRASTIVE_CONJ = {'但', '但是', '然而', '可是', '不过', '却'}


def _detect_standalone_negation(text: str) -> set:
    """Second-pass: detect '不X/非X/没X' and contrastive '但...不...' patterns.

    These patterns are missed by the primary regex because:
    - standalone '不' is too broad to include in _NEGATION_MARKER_RE
    - '但/但是...不X' contrastive structures require context-aware detection

    Returns additional character positions to mark as negated.
    """
    negated = set()
    # Tokenize with jieba to find word boundaries
    tokens = jieba_tokenize(text)

    # Build position map: char_index → token_index
    pos_to_token = {}
    char_pos = 0
    for ti, tok in enumerate(tokens):
        for _ in tok:
            if char_pos < len(text):
                pos_to_token[char_pos] = ti
                char_pos += 1

    # Scan for standalone negation particles followed by a multi-char CJK token
    for ti, tok in enumerate(tokens):
        tok_stripped = tok.strip()
        if tok_stripped in _STANDALONE_NEG_PARTICLES:
            # Check next token
            if ti + 1 < len(tokens):
                next_tok = tokens[ti + 1].strip()
                if len(next_tok) >= 2 and _is_cjk(next_tok):
                    # "不X" → negate X, unless "不只是X" / "不那么X" etc.
                    # Check if there's a buffer word between 不 and X
                    is_softened = any(
                        next_tok.startswith(b) for b in _DEGREE_NEGATION_BUFFER
                    )
                    if not is_softened:
                        # Find char positions of next_tok
                        tok_start = text.find(next_tok, char_pos - len(next_tok) - 5)
                        if tok_start < 0:
                            tok_start = sum(len(t) for t in tokens[:ti + 1])
                        for i in range(tok_start, tok_start + len(next_tok)):
                            negated.add(i)

    # Detect contrastive "但/但是/然而...不X" patterns
    # Find contrastive conjunction, then scan forward for negation particle + adjacent token
    for ti, tok in enumerate(tokens):
        tok_stripped = tok.strip()
        if tok_stripped in _CONTRASTIVE_CONJ:
            # Scan forward (within reasonable window) for "不/非/没" + adj
            for fj in range(ti + 1, min(ti + 12, len(tokens))):
                fwd = tokens[fj].strip()
                if fwd in _STANDALONE_NEG_PARTICLES:
                    if fj + 1 < len(tokens):
                        next_tok = tokens[fj + 1].strip()
                        if len(next_tok) >= 2 and _is_cjk(next_tok):
                            is_softened = any(
                                next_tok.startswith(b) for b in _DEGREE_NEGATION_BUFFER
                            )
                            if not is_softened:
                                tok_start = text.find(next_tok, sum(len(t) for t in tokens[:fj + 1]))
                                if tok_start < 0:
                                    continue
                                for i in range(tok_start, tok_start + len(next_tok)):
                                    negated.add(i)
                    break  # Only first negation after contrastive conj

    return negated


def _detect_negation_spans(text: str) -> set:
    """Detect character positions covered by negation patterns.

    Handles:
      - Simple: 不要X / 不是X / 而非X  → negate X
      - Quantifier skip: 不要任何X → negate X (skip 任何)
      - 把-construction: 不要把X画成Y → negate X and Y
      - 请不要把... → treated as 把-construction
      - Multi-item: 不要X或Y → negate X and Y

    Returns set of character indices excluded from concept extraction.
    """
    negated: set = set()
    seen_spans: set = set()

    for m in _NEGATION_MARKER_RE.finditer(text):
        marker_start = m.start()
        marker_end = m.end()
        marker_text = m.group(1).rstrip()

        if (marker_start, marker_end) in seen_spans:
            continue
        seen_spans.add((marker_start, marker_end))

        # Mark the marker itself
        for i in range(marker_start, marker_end):
            negated.add(i)

        remaining = text[marker_end:]

        # Determine if this is a 把-construction
        # "请不要把" / "也不要吧" / "不要把" / "别把" / "不要将"
        is_ba_construction = marker_text in ('不要把', '别把', '不要将')
        if not is_ba_construction and remaining.startswith('把'):
            is_ba_construction = True
        if not is_ba_construction and len(remaining) >= 2 and remaining[:2] in ('也把', '还把'):
            is_ba_construction = True
            remaining = remaining[1:]  # skip 也/还
            marker_end += 1

        if is_ba_construction:
            # Skip 把 itself
            post_ba = remaining[1:] if remaining else ''
            cheng_m = _DONT_TREAT_AS_RE.search(post_ba)
            if cheng_m:
                # Negate X (before 成) — the object being rejected
                x_phrase = _extract_negatable_phrase(post_ba[:cheng_m.start()], max_chars=6)
                if x_phrase:
                    x_start = marker_end + 1
                    for i in range(x_start, x_start + len(x_phrase)):
                        negated.add(i)
                # Negate Y (after 成) — the rejected result
                post_cheng = post_ba[cheng_m.end():]
                neg_phrase = _extract_negatable_phrase(post_cheng, max_chars=14)
                if neg_phrase:
                    neg_start = marker_end + 1 + cheng_m.end()
                    for i in range(neg_start, neg_start + len(neg_phrase)):
                        negated.add(i)
            else:
                # 不要把X (no 成) → negate X
                neg_phrase = _extract_negatable_phrase(post_ba, max_chars=6)
                if neg_phrase:
                    neg_start = marker_end + 1
                    for i in range(neg_start, neg_start + len(neg_phrase)):
                        negated.add(i)
        else:
            # Simple negation: skip optional quantifier/copula, then negate concept
            phrase_remaining = remaining
            phrase_offset = 0
            # Skip quantifier/copula words
            for qword in _NEGATION_SKIP_WORDS:
                if phrase_remaining.startswith(qword):
                    phrase_offset = len(qword)
                    phrase_remaining = phrase_remaining[phrase_offset:]
                    break

            neg_phrase = _extract_negatable_phrase(phrase_remaining, max_chars=20)
            if not neg_phrase:
                continue

            neg_start = marker_end + phrase_offset
            end_pos = neg_start + len(neg_phrase)
            for i in range(neg_start, end_pos):
                negated.add(i)

            # Chain extensions through 或/和/以及/、: "不要X或Y、Z" → negate X, Y, Z
            while end_pos < len(text) and text[end_pos] in '或和及与、':
                ext_start = end_pos + 1
                ext_text = text[ext_start:]
                ext_phrase = _extract_negatable_phrase(ext_text, max_chars=20)
                if not ext_phrase:
                    break
                for i in range(ext_start, ext_start + len(ext_phrase)):
                    negated.add(i)
                end_pos = ext_start + len(ext_phrase)

    return negated


def _extract_negated_concept_phrases(text: str, negated_positions: set) -> List[str]:
    """Extract actual concept phrases from negated character positions.

    Strips negation markers and quantifier/copula words, keeping only the
    visual concept portions. Used by DecomposedHybridRetriever to post-filter
    whole-query vector backdrop candidates.

    Returns list of negated concept strings (e.g. ["猫耳", "金发"]).
    """
    if not negated_positions:
        return []

    # Find contiguous negated spans
    spans = []
    i = 0
    while i < len(text):
        if i in negated_positions:
            start = i
            while i < len(text) and i in negated_positions:
                i += 1
            spans.append(text[start:i])
        else:
            i += 1

    # From each span, extract the concept part (strip markers/quantifiers)
    phrases = []
    # Words to strip from the beginning of negated spans
    strip_prefixes = _NEGATION_SKIP_WORDS | {
        '不要', '不是', '不得', '不应', '不能', '别', '勿', '没有',
        '不需要', '请不要', '请勿', '禁止', '拒绝', '杜绝', '排除',
        '不要把', '别把', '不要将', '而非', '而不是', '无需',
        '也不要', '还不能', '不要出现',
        # Construction words that precede the actual negated concept
        '理解成', '当成', '画成', '看成', '当作', '变成', '误召成',
        '写成', '误成', '认成', '召回', '加入', '出现',
    }

    for span in spans:
        cleaned = span
        # Try to strip negation prefixes
        for prefix in sorted(strip_prefixes, key=len, reverse=True):
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix):]
                break
        # Also strip leading particles/grammar words
        while cleaned and cleaned[0] in '的着了过在地得把被和与及或、，。！？':
            cleaned = cleaned[1:]
        cleaned = cleaned.strip('，。！？；：、,.;:!? \t')
        if len(cleaned) >= 1:
            # Split on whitespace for English+Chinese mixed phrases
            # e.g. "upskirt 视角" → ["upskirt", "视角"]
            sub_phrases = cleaned.split()
            for sp in sub_phrases:
                sp = sp.strip('，。！？；：、,.;:!? \t')
                if len(sp) >= 1:
                    phrases.append(sp)

    return phrases


def _extract_negatable_phrase(text: str, max_chars: int = 8) -> str:
    """Extract a negatable concept phrase from the start of text.

    Stops at clause boundary, non-negatable char, or max_chars.
    Leading whitespace is skipped.
    """
    # Skip leading whitespace
    text = text.lstrip(' \t')
    result = []
    for i, ch in enumerate(text):
        if i >= max_chars:
            break
        if _NEGATABLE_CHAR_RE.match(ch):
            result.append(ch)
        elif ch in '，。！？；：、,.;:!? \t':
            # Handle punctuation/space boundary
            if ch in ' \t' and i + 1 < len(text) and text[i + 1].isascii() and text[i + 1].isalpha():
                result.append(ch)  # space between English words: "blonde hair"
            else:
                break
        elif ch == '或':
            # 或/and — break but let extension chain handle it
            break
        elif ch in '的着了过在地得':
            # Particle: include only if phrase is short (might be part of noun)
            if len(result) < 2:
                break
            result.append(ch)
        else:
            break
    return ''.join(result)


# ─── helpers ──────────────────────────────────────────────────────────

_CJK_RE = re.compile(r"[一-鿿㐀-䶿]")


def _is_cjk(text: str) -> bool:
    """Check if text contains CJK characters."""
    return bool(_CJK_RE.search(text))


_PUNCT_CHARS = set("，。！？；：、,.;:!?()[]{}「」『』【】\"'（）")

_PARTICLES = {"的", "了", "在", "是", "有", "和", "与", "或", "不",
              "也", "都", "就", "还", "要", "会", "能", "可以",
              "着", "过", "得", "地", "个", "被", "把", "从",
              "对", "向", "到", "让", "给", "为", "以", "而",
              "但", "且", "所", "之", "其", "这", "那", "哪",
              "很", "非常", "太", "更", "最", "比较", "稍微",
              "似乎", "好像", "仿佛", "貌似", "应该", "大概"}


def _contains_punct(text: str) -> bool:
    """Check if text contains punctuation."""
    return any(ch in _PUNCT_CHARS for ch in text)


def _looks_like_concept(text: str) -> bool:
    """Check if a 2-char ngram looks like a visual concept.

    Filters out 2-char sequences that are grammatical particles,
    verb-了 pairs, direction complements, measure words, etc.
    """
    if not _is_cjk(text):
        return False
    # Common non-concept 2-char patterns
    non_concept_patterns = {
        # Particles / grammar
        "了", "的", "着", "过", "得", "地", "吧", "呢", "吗", "啊",
        "这个", "那个", "哪个", "什么", "怎么", "这么", "那么",
        # Verb complements
        "起来", "下来", "出来", "进来", "回去", "过去", "过来",
        "上去", "下去", "进去", "出去", "起去",
        # Common non-visual verbs
        "可以", "应该", "需要", "能够", "可能", "一定", "必须",
        "知道", "觉得", "以为", "认为", "希望", "想要",
        # Direction / position (naked, not as part of concept)
        "上面", "下面", "前面", "后面", "里面", "外面", "旁边",
        "中间", "附近", "周围",
        # Time
        "已经", "正在", "将要", "马上", "刚才", "然后", "以后", "之前",
        # Misc
        "有点", "非常", "特别", "十分", "相当", "比较",
        "不是", "没有", "不要", "不会",
    }
    if text in non_concept_patterns:
        return False
    # Must contain at least one content-bearing character (noun-ish)
    # Reject pure V+V or V+了 patterns
    return True


def _is_meaningful_ngram(ngram: str) -> bool:
    """Heuristic: filter out ngrams that are likely noise.

    Rejects: pure particles, pure numbers, pure punctuation,
    fragments that span word boundaries.
    """
    if not _CJK_RE.search(ngram):
        return False
    if _contains_punct(ngram):
        return False
    # Reject if >50% of characters are common particles
    particle_count = sum(1 for ch in ngram if ch in _PARTICLES)
    if particle_count / len(ngram) > 0.5:
        return False
    # Reject if ngram is a single common particle
    if ngram in _STOP_WORDS:
        return False
    return True


def _find_uncovered_spans(
    text: str, covered: set[int]
) -> List[tuple[int, int]]:
    """Find character positions not covered by lexicon matches."""
    spans: List[tuple[int, int]] = []
    i = 0
    n = len(text)

    while i < n:
        if i not in covered:
            start = i
            while i < n and i not in covered:
                i += 1
            span_text = text[start:i].strip()
            if span_text:
                spans.append((start, i))
        else:
            i += 1

    return spans


def _deduplicate_units(units: List[ConceptUnit]) -> List[ConceptUnit]:
    """Remove overlapping/duplicate units, keeping higher confidence.

    When two units share the exact same text, keep the one with higher confidence.
    When one unit's text fully contains another, keep both (they may be different
    granularities, e.g. "白色和服" and "和服").
    """
    if not units:
        return []

    # Group by exact text — keep highest confidence per text
    text_groups: dict[str, List[ConceptUnit]] = {}
    for u in units:
        text_groups.setdefault(u.text, []).append(u)

    result = []
    for text, group in text_groups.items():
        best = max(group, key=lambda u: (u.confidence, u.weight))
        result.append(best)

    # Sort by position
    result.sort(key=lambda u: u.span[0] if u.span else 999)
    return result
