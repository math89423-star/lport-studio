"""Checkpoint Profile accessors — SSOT-derived helpers and get_profile/get_*_set."""
from __future__ import annotations
import copy
from typing import Dict, List, Optional, Set
from ._profiles_data import _PROFILES


# ═══════════════════════════════════════════════════════════════════════
# Derived helpers (SSOT = token_metadata)
# ═══════════════════════════════════════════════════════════════════════


def _derive_protected_tokens(profile: dict) -> list:
    """Derive protected_tokens from token_metadata (SSOT).
    Preserves profile-declared order (token_metadata insertion order)."""
    return [
        token for token, meta in profile.get("token_metadata", {}).items()
        if meta.get("protected")
    ]


def _derive_auto_inject_tokens(profile: dict) -> list:
    """Derive auto_inject tokens from token_metadata (SSOT).
    Preserves profile-declared order (token_metadata insertion order)."""
    return [
        token for token, meta in profile.get("token_metadata", {}).items()
        if meta.get("auto_inject")
    ]


def _derive_requires_explicit_intent_tokens(profile: dict) -> list:
    """Tokens that require explicit user intent — warn if supplied by LLM."""
    return [
        token for token, meta in profile.get("token_metadata", {}).items()
        if meta.get("requires_explicit_intent")
    ]


def _derive_ambiguous_tokens(profile: dict) -> list:
    """Tokens whose profile meaning conflicts with a Danbooru semantic meaning."""
    return [
        token for token, meta in profile.get("token_metadata", {}).items()
        if meta.get("ambiguous_with_semantic_tag")
    ]


def get_profile(name: str) -> dict:
    """Return a checkpoint profile by name.

    Args:
        name: One of "vanilla_sdxl", "pony_v6", "illustrious_noobai".

    Returns:
        Profile dict with keys: name, description, quality_prefix, negative_baseline,
        protected_tokens (derived), ordering_policy, token_metadata.
        Also includes derived convenience fields: auto_inject_tokens,
        requires_explicit_intent_tokens, ambiguous_tokens.

    Raises:
        ValueError: if name is not a valid profile.
    """
    if name not in _PROFILES:
        raise ValueError(
            f"Unknown checkpoint profile: {name!r}. "
            f"Valid profiles: {sorted(_PROFILES.keys())}"
        )
    profile = copy.deepcopy(_PROFILES[name])
    # Inject derived fields for consumers that still expect protected_tokens
    profile["protected_tokens"] = _derive_protected_tokens(profile)
    profile["auto_inject_tokens"] = _derive_auto_inject_tokens(profile)
    profile["requires_explicit_intent_tokens"] = _derive_requires_explicit_intent_tokens(profile)
    profile["ambiguous_tokens"] = _derive_ambiguous_tokens(profile)
    return profile


def get_protected_set(name: str) -> Set[str]:
    """Return the protected_tokens set for a profile (lowercased, for fast lookup)."""
    profile = get_profile(name)
    return {t.lower() for t in profile["protected_tokens"]}


def get_auto_inject_set(name: str) -> Set[str]:
    """Return the auto_inject tokens set for a profile (lowercased, for fast lookup)."""
    profile = get_profile(name)
    return {t.lower() for t in profile.get("auto_inject_tokens", [])}


def get_requires_explicit_intent_set(name: str) -> Set[str]:
    """Return the requires_explicit_intent tokens set (lowercased)."""
    profile = get_profile(name)
    return {t.lower() for t in profile.get("requires_explicit_intent_tokens", [])}


def get_ambiguous_set(name: str) -> Set[str]:
    """Return the ambiguous_with_semantic_tag tokens set (lowercased)."""
    profile = get_profile(name)
    return {t.lower() for t in profile.get("ambiguous_tokens", [])}


def get_token_role(profile_name: str, token: str) -> Optional[str]:
    """Return the role of a token in a profile, or None."""
    profile = get_profile(profile_name)
    meta = profile.get("token_metadata", {}).get(token.lower())
    if meta:
        return meta.get("role")
    return None


def list_profiles() -> List[str]:
    """Return sorted list of available profile names."""
    return sorted(_PROFILES.keys())


def get_default_negative(profile_name: str) -> str:
    """Build a default negative prompt from the profile's negative_baseline."""
    profile = get_profile(profile_name)
    return ", ".join(profile["negative_baseline"])

