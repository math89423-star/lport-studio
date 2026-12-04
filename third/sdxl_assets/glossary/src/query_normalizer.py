"""QueryNormalizer — mechanical text cleaning, no semantic modification.

Phase 0 scope:
  1. Traditional → Simplified Chinese (zhconv)
  2. Token cleaning: redundant whitespace, fullwidth→halfwidth, punctuation norm

Phase 1:
  3. jieba Chinese word segmentation (jieba_tokenize)
"""

from __future__ import annotations

import re
from typing import List

import jieba
import zhconv

# jieba: set default to quiet to suppress "Building prefix dict" output
jieba.setLogLevel(20)


def normalize(query: str) -> str:
    """Traditional→Simplified Chinese + token cleaning.

    Does NOT perform semantic corrections (e.g. "银毛"→"银发").
    This is purely mechanical, lossless normalization.
    """
    if not query or not query.strip():
        return ""

    # 1. Traditional → Simplified
    text = zhconv.convert(query, "zh-cn")

    # 2. Fullwidth → halfwidth for ASCII range
    text = _normalize_fullwidth(text)

    # 3. Collapse redundant whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    # 4. Strip leading/trailing whitespace per line (preserve intentional newlines)
    text = text.strip()

    return text


def _normalize_fullwidth(text: str) -> str:
    """Convert fullwidth ASCII punctuation/letters to halfwidth.

    Unicode ranges:
      FF01-FF5E → 0021-007E (fullwidth punctuation + letters)
      3000       → 0020       (ideographic space)
    """
    result = []
    for ch in text:
        cp = ord(ch)
        if cp == 0x3000:
            result.append(" ")
        elif 0xFF01 <= cp <= 0xFF5E:
            result.append(chr(cp - 0xFEE0))
        else:
            result.append(ch)
    return "".join(result)


# ── jieba tokenization ──

_CJK_RE = re.compile(r"([一-鿿]+)")
_PUNCT_SPLIT_RE = re.compile(
    r"[\s,，、。！？；：/\\|()\[\]{}'\"「」『』【】]+"
)


def jieba_tokenize(text: str) -> List[str]:
    """Segment Chinese text with jieba, preserving non-Chinese token handling.

    Only CJK Unified Ideograph runs (U+4E00-U+9FFF) are segmented by jieba.
    Non-Chinese segments (English words, emoticons like ``:>``, etc.) keep
    the existing regex-based punctuation split.

    Returns an empty list for blank/whitespace-only input.
    """
    if not text or not text.strip():
        return []

    text = text.strip()

    segments = _CJK_RE.split(text)
    tokens: List[str] = []

    for seg in segments:
        if not seg:
            continue
        if _CJK_RE.match(seg):
            # Chinese run: jieba precise segmentation
            cut = jieba.lcut(seg, HMM=True)
            tokens.extend(t for t in cut if t.strip())
        else:
            # Non-Chinese: existing regex punctuation split
            subtokens = _PUNCT_SPLIT_RE.split(seg)
            tokens.extend(t for t in subtokens if t.strip())

    return tokens
