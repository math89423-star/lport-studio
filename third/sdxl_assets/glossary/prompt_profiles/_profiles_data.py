"""Checkpoint Prompt Profiles — protected token allowlists for canonical redline sweep.

The canonical red line (§3.4) assumes every token in a final SDXL prompt is a Danbooru
canonical tag.  This assumption breaks for Pony/Illustrious/NoobAI-family checkpoints
that require special dialect tokens (score_8_up, source_anime, rating_safe, etc.) to
orient quality and style.  These tokens are NOT Danbooru tags but are ESSENTIAL for
those checkpoints to function correctly.

This module defines per-checkpoint profiles with protected-token allowlists that the
post-LLM canonical sweep must NOT delete, even when verify_exists returns False.

Usage::

    from .prompt_profiles import get_profile, normalize_prompt_token

    profile = get_profile("pony_v6")
    token = normalize_prompt_token("(score_8_up:1.2)")  # → "score_8_up"
    if token in profile["protected_tokens"]:
        ...  # exempt from canonical deletion
"""

from __future__ import annotations

import copy
import re
from typing import Dict, List, Optional, Set

# ═══════════════════════════════════════════════════════════════════════
# Token normalizer
# ═══════════════════════════════════════════════════════════════════════

# Weight / emphasis syntax: (tag:1.2), (tag), ((tag))
_WEIGHT_RE = re.compile(r"^\(+([^:)]+)(?::[\d.]+)?\)+$")
# LoRA trigger: <lora:name:weight>
_LORA_RE = re.compile(r"^<lora:[^>]+>$")


def normalize_prompt_token(raw: str) -> str:
    """Strip SDXL prompt syntax to extract the bare token name.

    >>> normalize_prompt_token("(score_9:1.2)")
    'score_9'
    >>> normalize_prompt_token("((masterpiece))")
    'masterpiece'
    >>> normalize_prompt_token("1girl")
    '1girl'
    >>> normalize_prompt_token("<lora:my_style:0.8>")
    ''
    """
    token = raw.strip()
    if not token:
        return ""
    # LoRA triggers are not tags — skip
    if _LORA_RE.match(token):
        return ""
    # Strip weight parentheses
    m = _WEIGHT_RE.match(token)
    if m:
        return m.group(1).strip()
    return token


# ═══════════════════════════════════════════════════════════════════════
# Checkpoint profiles
# ═══════════════════════════════════════════════════════════════════════

_PROFILES: Dict[str, dict] = {
    "vanilla_sdxl": {
        "name": "Vanilla SDXL / SD 1.5",
        "description": (
            "Standard SDXL checkpoints.  Minimal protected set — only common "
            "quality boosters that are also real Danbooru tags (they already "
            "pass canonical verify, but explicit protection avoids regression)."
        ),
        "quality_prefix": [
            "masterpiece",
            "best quality",
            "highres",
        ],
        "negative_baseline": [
            "lowres",
            "bad anatomy",
            "bad hands",
            "blurry",
            "watermark",
            "signature",
        ],
        "anti_collapse_baseline": [
            "lowres",
            "bad anatomy",
            "bad hands",
            "bad fingers",
            "missing fingers",
            "extra fingers",
            "extra digits",
            "fewer digits",
            "mutated hands",
            "deformed hands",
            "poorly drawn hands",
            "bad proportions",
            "deformed",
            "mutated",
            "malformed limbs",
            "extra limbs",
            "missing limbs",
            "blurry",
            "jpeg artifacts",
            "watermark",
            "signature",
            "text",
        ],
        "allowed_embeddings": [
            "EasyNegative",
            "badhandv4",
            "bad-hands-5",
            "negative_hand",
            "ng_deepnegative_v1_75t",
        ],
        "positive_structure_constraints": [
            "anatomically correct",
            "correct anatomy",
            "natural hands",
        ],
        "ordering_policy": "category_order",  # character→body→...→quality
        "token_metadata": {
            "masterpiece": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Generic quality booster; also a Danbooru tag (other, longtail).",
            },
            "best quality": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Generic quality booster; also a Danbooru tag (other, longtail).",
            },
            "highres": {
                "role": "resolution_hint",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Resolution hint.  Not auto-injected — user/LLM decides.",
            },
            "absurdres": {
                "role": "resolution_hint",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Resolution hint.  Not auto-injected — user/LLM decides.",
            },
        },
    },

    "pony_v6": {
        "name": "Pony Diffusion V6",
        "description": (
            "Pony Diffusion V6 checkpoint family.  Uses score_X_up / score_X tokens "
            "for quality gating, source_* for style direction, rating_* for content "
            "gating.  These are NOT Danbooru tags — they are checkpoint-specific "
            "control tokens (prompt dialect)."
        ),
        "quality_prefix": [
            "score_9",
            "score_8_up",
            "score_7_up",
            "score_6_up",
            "score_5_up",
            "score_4_up",
        ],
        "negative_baseline": [
            "ugly",
            "deformed",
            "disfigured",
            "bad anatomy",
            "bad hands",
        ],
        "anti_collapse_baseline": [
            "ugly",
            "deformed",
            "disfigured",
            "bad anatomy",
            "bad hands",
            "bad fingers",
            "missing fingers",
            "extra fingers",
            "extra digits",
            "fewer digits",
            "mutated hands",
            "deformed hands",
            "bad proportions",
            "malformed limbs",
            "extra limbs",
            "missing limbs",
            "blurry",
            "watermark",
            "signature",
            "text",
        ],
        "allowed_embeddings": [
            "badhandv4",
            "bad-hands-5",
            "negative_hand",
        ],
        "positive_structure_constraints": [
            "anatomically correct",
            "correct anatomy",
            "natural hands",
        ],
        "ordering_policy": [
            "score tags first",
            "source/rating tags after score tags",
            "subject/count after dialect block",
            "semantic tags after subject block",
        ],
        "token_metadata": {
            # ── Quality score tokens (auto-injected) ──
            "score_9": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Highest quality gate.",
            },
            "score_8_up": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Quality gate.  NOT a Danbooru tag.",
            },
            "score_7_up": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Quality gate; also a Danbooru tag (other, longtail).",
            },
            # ── Extended quality scores (protected, NOT auto-injected) ──
            "score_6_up": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Lower quality gate.  NOT a Danbooru tag.",
            },
            "score_5_up": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Lower quality gate.  NOT a Danbooru tag.",
            },
            "score_4_up": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Lowest quality gate.  NOT a Danbooru tag.",
            },
            # ── Legacy score variants (protected, NOT auto-injected) ──
            "score_8": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Legacy variant.  NOT a Danbooru tag.",
            },
            "score_7": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Legacy variant.",
            },
            "score_6": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Legacy variant.",
            },
            "score_5": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Legacy variant.",
            },
            "score_4": {
                "role": "quality_score",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Legacy variant.",
            },
            # ── Data source selectors (protected, NOT auto-injected, explicit intent) ──
            "source_anime": {
                "role": "data_source_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Style direction token.  NOT a Danbooru tag.  Must come from user intent.",
            },
            "source_pony": {
                "role": "data_source_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Style direction token.  NOT a Danbooru tag.",
            },
            "source_furry": {
                "role": "data_source_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Style direction token.  NOT a Danbooru tag.",
            },
            "source_cartoon": {
                "role": "data_source_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Style direction token.  NOT a Danbooru tag.",
            },
            # ── Rating selectors (protected, NOT auto-injected, explicit intent) ──
            "rating_safe": {
                "role": "rating_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Content rating token.  NOT a Danbooru tag (§0.5: checkpoint grammar, not content moderation).",
            },
            "rating_questionable": {
                "role": "rating_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Content rating token.  NOT a Danbooru tag.",
            },
            "rating_explicit": {
                "role": "rating_selector",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Content rating token.  NOT a Danbooru tag.",
            },
        },
    },

    "illustrious_noobai": {
        "name": "Illustrious / NoobAI",
        "description": (
            "Illustrious and NoobAI checkpoint families.  Use masterpiece/best quality/"
            "amazing quality/very aesthetic/absurdres/newest as quality boosters with "
            "strong checkpoint-specific weight.  'amazing quality', 'very aesthetic', "
            "'newest', and date tokens (old/early/mid/recent) are NOT Danbooru tags."
        ),
        "quality_prefix": [
            "masterpiece",
            "best quality",
            "amazing quality",
            "very aesthetic",
            "absurdres",
            "highres",
            "newest",
        ],
        "negative_baseline": [
            "lowres",
            "bad quality",
            "worst quality",
            "bad anatomy",
            "bad proportions",
            "bad perspective",
            "bad hands",
            "extra digits",
            "missing fingers",
            "fewer digits",
            "blurry",
            "jpeg artifacts",
            "signature",
            "watermark",
            "artist name",
            "username",
            "logo",
            "text",
        ],
        "anti_collapse_baseline": [
            "lowres",
            "bad quality",
            "worst quality",
            "bad anatomy",
            "bad proportions",
            "bad perspective",
            "bad hands",
            "bad fingers",
            "missing fingers",
            "extra fingers",
            "extra digits",
            "fewer digits",
            "mutated hands",
            "deformed hands",
            "bad limbs",
            "malformed limbs",
            "extra limbs",
            "missing limbs",
            "blurry",
            "jpeg artifacts",
            "signature",
            "watermark",
            "artist name",
            "username",
            "logo",
            "text",
        ],
        "allowed_embeddings": [
            "EasyNegative",
            "badhandv4",
            "bad-hands-5",
            "negative_hand",
            "ng_deepnegative_v1_75t",
        ],
        "positive_structure_constraints": [
            "anatomically correct",
            "correct anatomy",
            "natural hands",
        ],
        "ordering_policy": [
            "quality tags near front",
            "date/era tags near quality block",
            "subject/count before detailed attributes",
            "absurdres/highres may appear near end",
        ],
        "token_metadata": {
            # ── Quality boosters (auto-injected) ──
            "masterpiece": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Generic quality booster; also a Danbooru tag (other, longtail).",
            },
            "best quality": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Generic quality booster; also a Danbooru tag (other, longtail).",
            },
            "amazing quality": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Quality booster.  NOT a Danbooru tag.",
            },
            "very aesthetic": {
                "role": "quality_booster",
                "protected": True,
                "auto_inject": True,
                "requires_explicit_intent": False,
                "note": "Quality booster.  NOT a Danbooru tag.",
            },
            # ── Resolution hints (protected, NOT auto-injected) ──
            "absurdres": {
                "role": "resolution_hint",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Resolution hint; also a Danbooru tag (quality, core).",
            },
            "highres": {
                "role": "resolution_hint",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": False,
                "note": "Resolution hint; also a Danbooru tag (quality, core).",
            },
            # ── Date / style era tokens (protected, NOT auto-injected, explicit intent) ──
            "old": {
                "role": "date_or_style_era",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "ambiguous_with_semantic_tag": True,
                "note": "Illustrious era token ('dated style').  ALSO a Danbooru tag "
                       "for 'elderly person' (character, core) — ambiguous!",
            },
            "early": {
                "role": "date_or_style_era",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Illustrious era token.  NOT a Danbooru tag.",
            },
            "mid": {
                "role": "date_or_style_era",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Illustrious era token.  NOT a Danbooru tag.",
            },
            "recent": {
                "role": "date_or_style_era",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Illustrious era token.  NOT a Danbooru tag.",
            },
            "newest": {
                "role": "date_or_style_era",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Illustrious era token.  NOT a Danbooru tag.",
            },
            # ── Quality gradient tokens (protected, NOT auto-injected, explicit intent) ──
            "worst quality": {
                "role": "negative_quality",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Negative quality token.  NOT a Danbooru tag.",
            },
            "bad quality": {
                "role": "negative_quality",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Negative quality token.  NOT a Danbooru tag.",
            },
            "average quality": {
                "role": "negative_quality",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Quality gradient token.  NOT a Danbooru tag.",
            },
            "good quality": {
                "role": "negative_quality",
                "protected": True,
                "auto_inject": False,
                "requires_explicit_intent": True,
                "note": "Quality gradient token.  NOT a Danbooru tag.",
            },
        },
    },
}
