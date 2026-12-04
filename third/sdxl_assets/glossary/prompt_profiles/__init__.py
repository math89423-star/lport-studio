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

Package structure::

    prompt_profiles/
    ├── __init__.py            # Re-exports — backward-compatible API surface
    ├── _profiles_data.py      # _PROFILES dict + normalize_prompt_token
    ├── _accessors.py          # get_profile / get_*_set / get_default_negative
    ├── _negative_merger.py    # merge_negative_prompt
    ├── _embedding.py          # detect_available_embeddings / resolve_embedding_injection
    └── _renderer.py           # render_ordered_prompt
"""

from ._profiles_data import normalize_prompt_token

from ._accessors import (
    get_profile, get_protected_set, get_auto_inject_set,
    get_requires_explicit_intent_set, get_ambiguous_set,
    get_token_role, list_profiles, get_default_negative,
)

from ._negative_merger import merge_negative_prompt

from ._embedding import (
    detect_available_embeddings, resolve_embedding_injection,
)

from ._renderer import render_ordered_prompt

__all__ = [
    "normalize_prompt_token",
    "get_profile",
    "get_protected_set",
    "get_auto_inject_set",
    "get_requires_explicit_intent_set",
    "get_ambiguous_set",
    "get_token_role",
    "list_profiles",
    "get_default_negative",
    "merge_negative_prompt",
    "detect_available_embeddings",
    "resolve_embedding_injection",
    "render_ordered_prompt",
]
