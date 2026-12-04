"""PromptAssemble input compaction — sort, cap, and compact accept_tags + miss_tags.

P1-4.1: Reduces PromptAssemble prompt tokens by ~80% through priority-based capping
and metadata stripping.  Prevents context overflow in local 8B models with
16K context windows.

Extracted from prompt_assemble/plugin.py to keep the plugin file manageable.
"""

import re
import json as _json

# ── Constants ──

MAX_ACCEPT_TAGS_FOR_PROMPT_ASSEMBLE = 18
MAX_MISS_ITEMS_FOR_PROMPT_ASSEMBLE = 6

# Category → priority tier for accept_tag sorting (lower = more important, sent first)
_CATEGORY_PRIORITY = {
    # Tier 1: subject/count tokens (handled separately in _tag_sort_priority)
    "character": 2,   # core subject
    "body": 2,        # body parts
    "clothing": 2,    # clothing/outfit
    "object": 2,      # held/worn objects
    "pose": 3,        # pose/gesture
    "expression": 3,  # expression
    "action": 3,      # action
    "scene": 4,       # scene/setting
    "composition": 4, # composition
    "lighting": 5,    # lighting
    "style": 5,       # style
    "quality": 6,     # quality tags
}

_COUNT_TAG_PATTERNS = (
    re.compile(r"^\d+(?:girl|boy|other)s?$"),  # exact: 1girl, 2boys
    frozenset({  # approximate / group
        "multiple_girls", "multiple_boys", "multiple_others",
        "solo", "no_humans", "crowd", "group",
    }),
)


# ── Helpers ──

def _tag_sort_priority(tag: dict) -> int:
    """Assign numeric sort priority to an accept_tag. Lower = more important."""
    tag_name = (tag.get("tag") or tag.get("en", "")).lower()
    # Tier 1: subject count tags
    if tag_name in _COUNT_TAG_PATTERNS[1]:
        return 1
    if _COUNT_TAG_PATTERNS[0].match(tag_name):
        return 1
    # Tier based on category
    category = (tag.get("category") or "").lower()
    return _CATEGORY_PRIORITY.get(category, 6)


def _compact_accept_tag(tag: dict) -> dict:
    """Reduce an accept_tag to PromptAssemble compact form.

    Removes verbose retrieval metadata, tool traces, and redundant fields.
    """
    return {
        "tag": tag.get("tag") or tag.get("en", ""),
        "category": (tag.get("category") or ""),
        "source_dimension": (tag.get("source_dimension") or "unknown"),
        "confidence": (tag.get("confidence") or "low"),
    }


def _compact_miss_tag(miss: dict) -> dict:
    """Reduce a miss_tag entry to PromptAssemble compact form."""
    return {
        "concept": (miss.get("concept") or "?"),
        "direction": (miss.get("suggested_direction") or ""),
        "priority": (miss.get("priority") or "medium"),
    }


def _compute_prompt_assemble_compaction(accept_tags: list, miss_tags: list,
                               estimate_fn=None) -> dict:
    """Sort, cap, and compact accept_tags + miss_tags for PromptAssemble input.

    Args:
        accept_tags: Raw accept_tags from TagReviewIR.
        miss_tags: Raw miss_tags from TagReviewIR.
        estimate_fn: Optional callable(tags_json_str) → estimated token count.

    Returns:
        dict with keys: sent_accept_tags, deferred_accept_tags,
        sent_miss_items, deferred_miss_items, original_accept_count,
        sent_accept_count, deferred_accept_count, original_miss_count,
        sent_miss_count, deferred_miss_count.
    """
    # ── Accept tags: sort then cap ──
    sorted_accept = sorted(accept_tags, key=_tag_sort_priority)
    sent_accept = sorted_accept[:MAX_ACCEPT_TAGS_FOR_PROMPT_ASSEMBLE]
    deferred_accept = sorted_accept[MAX_ACCEPT_TAGS_FOR_PROMPT_ASSEMBLE:]

    sent_accept_compact = [_compact_accept_tag(t) for t in sent_accept]
    deferred_accept_compact = [_compact_accept_tag(t) for t in deferred_accept]

    # ── Miss items: cap ──
    sent_miss = miss_tags[:MAX_MISS_ITEMS_FOR_PROMPT_ASSEMBLE]
    deferred_miss = miss_tags[MAX_MISS_ITEMS_FOR_PROMPT_ASSEMBLE:]

    sent_miss_compact = [_compact_miss_tag(m) for m in sent_miss]
    deferred_miss_compact = [_compact_miss_tag(m) for m in deferred_miss]

    # ── Token estimates ──
    before_full = _json.dumps(accept_tags, ensure_ascii=False)
    after_compact = _json.dumps(sent_accept_compact, ensure_ascii=False)
    estimated_before = estimate_fn(before_full) if estimate_fn else len(before_full) // 4
    estimated_after = estimate_fn(after_compact) if estimate_fn else len(after_compact) // 4

    return {
        "sent_accept_tags": sent_accept_compact,
        "deferred_accept_tags": deferred_accept_compact,
        "sent_miss_items": sent_miss_compact,
        "deferred_miss_items": deferred_miss_compact,
        "original_accept_count": len(accept_tags),
        "sent_accept_count": len(sent_accept_compact),
        "deferred_accept_count": len(deferred_accept_compact),
        "original_miss_count": len(miss_tags),
        "sent_miss_count": len(sent_miss_compact),
        "deferred_miss_count": len(deferred_miss_compact),
        "estimated_prompt_tokens_before": estimated_before,
        "estimated_prompt_tokens_after": estimated_after,
    }
