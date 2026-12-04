"""Profile-aware prompt renderer — block ordering + dedup + auto-inject."""
from __future__ import annotations
from typing import Dict, List, Optional, Set
from ._profiles_data import normalize_prompt_token
from ._accessors import get_profile


# ═══════════════════════════════════════════════════════════════════════
# Profile-aware Prompt Renderer (P1-1)
# ═══════════════════════════════════════════════════════════════════════

# Heuristic subject-token allowlist — captures 1girl/1boy/solo/multiple_* etc.
# without importing a full NLP classifier.
_SUBJECT_TOKEN_SET: Set[str] = {
    "1girl", "2girls", "3girls", "4girls", "5girls", "6girls", "multiple_girls",
    "1boy", "2boys", "3boys", "4boys", "5boys", "6boys", "multiple_boys",
    "1other", "2others", "3others",
    "solo", "no_humans", "girl", "boy", "male_focus", "female_focus",
    "couple", "genderswap", "androgynous",
}

# Resolution tokens that may appear at the tail
_RESOLUTION_TOKENS: Set[str] = {
    "highres", "absurdres", "lowres",
}


def render_ordered_prompt(
    raw_positive: str,
    profile_name: str,
    *,
    force_include_set: Optional[Set[str]] = None,
    override_output_active: bool = False,
    user_supplied_profile_set: Optional[Set[str]] = None,
) -> tuple:
    """Reorder and deduplicate a positive prompt according to profile ordering policy.

    Args:
        raw_positive: Comma-separated positive prompt string (post-canonical-sweep).
        profile_name: Checkpoint profile name.
        force_include_set: Lowercased set of force-included tokens.
        override_output_active: If True, return raw_positive unchanged.
        user_supplied_profile_set: Lowercased set of profile tokens supplied by
            user (override_output / force_include / human_edits).

    Returns:
        (ordered_positive: str, renderer_trace: dict)
    """
    # normalize_prompt_token is defined in this module (top-level)

    # ── override_output bypass ──
    if override_output_active:
        return raw_positive, {
            "profile_quality_block": [],
            "profile_structure_block": [],
            "explicit_profile_control_block": [],
            "subject_block": [],
            "semantic_tag_block": [],
            "composition_style_block": [],
            "user_force_include_tail": [],
            "resolution_quality_tail": [],
            "deduplicated_tokens": [],
            "bypass_reason": "override_output_active",
        }

    force_include_set = {t.lower() for t in (force_include_set or set())}
    user_supplied_profile_set = {t.lower() for t in (user_supplied_profile_set or set())}

    profile = get_profile(profile_name)
    auto_inject_set = {t.lower() for t in profile.get("auto_inject_tokens", [])}
    protected_set = {t.lower() for t in profile.get("protected_tokens", [])}
    token_metadata = profile.get("token_metadata", {})
    ordering_policy = profile.get("ordering_policy", [])

    # ── Parse tokens preserving raw form (with weight syntax) ──
    raw_tokens = [t.strip() for t in raw_positive.split(",") if t.strip()]
    seen_normalized: Set[str] = set()
    deduplicated_tokens: List[str] = []

    # ── P1 Task 1.4: positive structure constraints set ──
    structure_constraints_set = {
        t.lower() for t in profile.get("positive_structure_constraints", [])
    }

    # ── Pass 1: classify tokens into blocks ──
    quality_block: List[str] = []          # auto_inject=true tokens
    structure_block: List[str] = []         # positive_structure_constraints
    explicit_control_block: List[str] = []  # user-supplied source/rating/date tokens
    subject_block: List[str] = []           # 1girl/solo etc.
    semantic_block: List[str] = []          # everything else
    resolution_block: List[str] = []        # highres/absurdres
    force_include_uncategorized: List[str] = []

    for token_raw in raw_tokens:
        normalized = normalize_prompt_token(token_raw) or token_raw
        norm_lower = normalized.lower()

        # Dedup: skip if already seen
        if norm_lower in seen_normalized:
            deduplicated_tokens.append(token_raw)
            continue
        seen_normalized.add(norm_lower)

        # Classify
        if norm_lower in auto_inject_set:
            quality_block.append(token_raw)
        elif norm_lower in structure_constraints_set:
            structure_block.append(token_raw)
        elif norm_lower in _RESOLUTION_TOKENS and norm_lower not in protected_set:
            resolution_block.append(token_raw)
        elif norm_lower in user_supplied_profile_set:
            explicit_control_block.append(token_raw)
        elif norm_lower in _SUBJECT_TOKEN_SET:
            subject_block.append(token_raw)
        elif norm_lower in force_include_set:
            force_include_uncategorized.append(token_raw)
        else:
            semantic_block.append(token_raw)

    # ── Pass 2: auto-inject tokens that AREN'T already in the prompt ──
    auto_inject_missing: List[str] = []
    for token in profile.get("auto_inject_tokens", []):
        if token.lower() not in seen_normalized:
            auto_inject_missing.append(token)
            seen_normalized.add(token.lower())

    # ── Prepend missing auto-inject tokens to quality_block ──
    # (maintains the profile-defined order from auto_inject_tokens)
    quality_block = auto_inject_missing + quality_block

    # ── Pass 3: inject positive structure constraints missing from prompt ──
    structure_injected: List[str] = []
    for token in profile.get("positive_structure_constraints", []):
        if token.lower() not in seen_normalized:
            structure_injected.append(token)
            seen_normalized.add(token.lower())
    structure_block = structure_injected + structure_block

    # ── Assemble blocks in order ──
    ordered_blocks = []

    # 1. Profile quality block
    if quality_block:
        ordered_blocks.append(", ".join(quality_block))

    # 2. Profile structure block (positive anatomy constraints) — P1 Task 1.4
    if structure_block:
        ordered_blocks.append(", ".join(structure_block))

    # 3. Explicit profile control block (user-supplied source/rating/date)
    if explicit_control_block:
        ordered_blocks.append(", ".join(explicit_control_block))

    # 4. Subject block
    if subject_block:
        ordered_blocks.append(", ".join(subject_block))

    # 5. Semantic tag block (canonical tags + LLM-2 output + everything else)
    if semantic_block:
        ordered_blocks.append(", ".join(semantic_block))

    # 6. Force-include uncategorized tail
    if force_include_uncategorized:
        ordered_blocks.append(", ".join(force_include_uncategorized))

    # 7. Resolution quality tail (highres/absurdres if not auto-injected)
    if resolution_block:
        ordered_blocks.append(", ".join(resolution_block))

    ordered = ", ".join(ordered_blocks) if ordered_blocks else raw_positive

    renderer_trace = {
        "profile_quality_block": quality_block,
        "profile_structure_block": structure_block,
        "explicit_profile_control_block": explicit_control_block,
        "subject_block": subject_block,
        "semantic_tag_block": semantic_block,
        "composition_style_block": [],  # merged into semantic_block for now
        "user_force_include_tail": force_include_uncategorized,
        "resolution_quality_tail": resolution_block,
        "deduplicated_tokens": deduplicated_tokens,
    }

    return ordered, renderer_trace
