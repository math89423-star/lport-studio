"""Negative prompt merger — anti-collapse baseline + LLM negative + user edits + embedding triggers."""
from __future__ import annotations
from typing import Dict, List, Optional, Set
from ._profiles_data import normalize_prompt_token
from ._accessors import get_profile, get_default_negative


def merge_negative_prompt(
    profile_name: str,
    llm_negative: str = "",
    user_negative_tokens: Optional[List[str]] = None,
    *,
    force_exclude_set: Optional[Set[str]] = None,
    force_replace_negative: Optional[Dict[str, str]] = None,
    embedding_negative_triggers: Optional[List[str]] = None,
    max_llm_negative_tokens: int = 40,
    max_llm_negative_chars: int = 600,
    max_per_stem_bucket: int = 3,
) -> tuple:
    """Merge anti-collapse baseline + LLM negative + user edits + embedding triggers.

    Source priority (lowest → highest):
      1. anti_collapse_baseline — deterministic, NEVER trimmed by LLM caps
      2. LLM-2 negative tokens — capped at max_llm_negative_tokens / max_llm_negative_chars
      3. user_negative_edits — appended after LLM cap
      4. embedding_negative_triggers — if detected and profile allows

    Deduplicates while preserving source order.
    Repetition guard applies to LLM + user + embedding only (not baseline).

    Args:
        profile_name: Checkpoint profile name.
        llm_negative: Comma-separated negative prompt from LLM-2.
        user_negative_tokens: User-provided negative tokens to append.
        force_exclude_set: Tokens to force-remove from negative.
        force_replace_negative: {old: new} replacements in negative.
        embedding_negative_triggers: Embedding trigger tokens (only when locally detected).
        max_llm_negative_tokens: Hard cap on LLM negative token count (default 40).
        max_llm_negative_chars: Hard cap on LLM negative character length (default 600).
        max_per_stem_bucket: Max tokens per synonym stem bucket (default 3).

    Returns:
        (merged_negative: str, negative_trace: dict)
    """
    # normalize_prompt_token is defined in this module (top-level)

    profile = get_profile(profile_name)
    # P1 Task 1.1: prefer anti_collapse_baseline; fall back to legacy negative_baseline
    baseline = profile.get("anti_collapse_baseline", None)
    if baseline is None:
        baseline = profile.get("negative_baseline", [])
    user_tokens = [t.strip() for t in (user_negative_tokens or []) if t and t.strip()]
    embedding_tokens = [t.strip() for t in (embedding_negative_triggers or []) if t and t.strip()]
    force_exclude = {t.lower() for t in (force_exclude_set or set())}
    force_replace = force_replace_negative or {}

    seen_normalized: Set[str] = set()
    deduplicated_negative: List[str] = []

    # ═══════════════════════════════════════════════════════════════════════
    # Pass 1: anti_collapse_baseline — NEVER trimmed by LLM caps
    # ═══════════════════════════════════════════════════════════════════════
    baseline_tokens: List[str] = []
    for token in baseline:
        norm = normalize_prompt_token(token).lower() or token.lower()
        if norm in seen_normalized:
            deduplicated_negative.append(token)
            continue
        # Don't add positive-only profile tokens to negative
        if norm in {t.lower() for t in profile.get("quality_prefix", [])}:
            continue
        if norm in {t.lower() for t in profile.get("auto_inject_tokens", [])}:
            continue
        seen_normalized.add(norm)
        baseline_tokens.append(token)

    # ═══════════════════════════════════════════════════════════════════════
    # Pass 2: LLM-2 negative tokens — CAPPED, repetion-guarded
    # ═══════════════════════════════════════════════════════════════════════
    llm_tokens_raw: List[str] = []
    if llm_negative:
        for token in [t.strip() for t in llm_negative.split(",") if t.strip()]:
            norm = normalize_prompt_token(token).lower() or token.lower()
            if norm in seen_normalized:
                deduplicated_negative.append(token)
                continue
            # Apply user replacements
            if norm in force_replace:
                token = force_replace[norm]
                norm = normalize_prompt_token(token).lower() or token.lower()
                if norm in seen_normalized:
                    deduplicated_negative.append(token)
                    continue
            seen_normalized.add(norm)
            llm_tokens_raw.append(token)

    # ── Cap LLM tokens ──
    llm_tokens_limited = list(llm_tokens_raw)
    trimmed_llm_tokens: List[str] = []
    if len(llm_tokens_limited) > max_llm_negative_tokens:
        trimmed_llm_tokens = llm_tokens_limited[max_llm_negative_tokens:]
        llm_tokens_limited = llm_tokens_limited[:max_llm_negative_tokens]

    # ── LLM character cap ──
    trimmed_char_llm: List[str] = []
    while llm_tokens_limited:
        if len(", ".join(llm_tokens_limited)) <= max_llm_negative_chars:
            break
        trimmed_char_llm.append(llm_tokens_limited.pop())

    # ═══════════════════════════════════════════════════════════════════════
    # Pass 3: user negative edits (highest priority)
    # ═══════════════════════════════════════════════════════════════════════
    user_edit_tokens: List[str] = []
    for token in user_tokens:
        norm = normalize_prompt_token(token).lower() or token.lower()
        if norm in seen_normalized:
            deduplicated_negative.append(token)
            continue
        seen_normalized.add(norm)
        user_edit_tokens.append(token)

    # ═══════════════════════════════════════════════════════════════════════
    # Pass 4: embedding negative triggers (only when locally detected)
    # ═══════════════════════════════════════════════════════════════════════
    embedding_injected: List[str] = []
    for token in embedding_tokens:
        norm = normalize_prompt_token(token).lower() or token.lower()
        if norm in seen_normalized:
            deduplicated_negative.append(token)
            continue
        seen_normalized.add(norm)
        embedding_injected.append(token)

    # ── Assemble ──
    non_baseline = llm_tokens_limited + user_edit_tokens + embedding_injected

    # ── force-exclude ──
    if force_exclude:
        non_baseline = [t for t in non_baseline
                        if (normalize_prompt_token(t) or t).lower() not in force_exclude]

    # ── Repetition guard: non-baseline only ──
    trimmed_repetition: List[str] = []
    stem_buckets: Dict[str, List[tuple]] = {}  # stem → [(index, token)]
    for i, token in enumerate(non_baseline):
        parts = token.replace("_", " ").split()
        stem = parts[-1].lower() if parts else token.lower()
        if stem not in stem_buckets:
            stem_buckets[stem] = []
        stem_buckets[stem].append((i, token))

    repetition_guard_applied = False
    for stem, bucket in stem_buckets.items():
        if len(bucket) > max_per_stem_bucket:
            repetition_guard_applied = True
            for _, token in bucket[max_per_stem_bucket:]:
                trimmed_repetition.append(token)

    if trimmed_repetition:
        trimmed_set = set(trimmed_repetition)
        non_baseline = [t for t in non_baseline if t not in trimmed_set]

    final_tokens = baseline_tokens + non_baseline
    merged = ", ".join(final_tokens) if final_tokens else get_default_negative(profile_name)

    # ── Trace ──
    trace = {
        # Source attribution
        "anti_collapse_baseline": baseline_tokens,
        "llm_negative_tokens_raw": llm_tokens_raw,
        "llm_negative_tokens_limited": llm_tokens_limited,
        "user_negative_edits": user_edit_tokens,
        "embedding_negative_triggers": embedding_injected,
        # Trimming
        "trimmed_llm_negative_tokens": trimmed_llm_tokens + trimmed_char_llm,
        "trimmed_repetition_tokens": trimmed_repetition,
        "deduplicated_negative_tokens": deduplicated_negative,
        # Guards
        "repetition_guard_applied": repetition_guard_applied,
        # Baseline guarantees
        "baseline_exempt_from_short_cap": True,
        "baseline_was_trimmed": False,  # Assertion: baseline is NEVER trimmed
        # Counts
        "baseline_token_count": len(baseline_tokens),
        "llm_negative_token_count": len(llm_tokens_limited),
        "embedding_negative_count": len(embedding_injected),
        # Final metrics
        "final_negative_tokens": final_tokens,
        "final_negative_token_count": len(final_tokens),
        "final_negative_char_count": len(merged),
        # Caps
        "max_llm_negative_tokens": max_llm_negative_tokens,
        "max_llm_negative_chars": max_llm_negative_chars,
    }

    return merged, trace

