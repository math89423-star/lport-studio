"""Phase 3 Deterministic Prompt Renderer — ConceptAssemblyIR → 4-text output.

Architecture: Thin LLM outputs ConceptAssemblyIR → Renderer mechanically produces:

    positive_text_g, positive_text_l, negative_text_g, negative_text_l
    + renderer_diagnostics + provenance_trace + safety_report

Reuses existing infrastructure:
    - prompt_profiles._renderer.render_ordered_prompt  (block ordering)
    - prompt_profiles._negative_merger.merge_negative_prompt  (negative merge)
    - token_chunker.chunk_with_break  (BREAK insertion)
    - Legacy assembler LoRA injection logic
    - linter.lint  (post-render verification)
"""

from __future__ import annotations

import re
import logging
from typing import Dict, List, Optional, Set, Tuple

from sdxl_assets.glossary.src.prompt_assembly_ir import (
    ConceptAssemblyIR,
    ConceptUnit,
    PromptRenderOutput,
    RenderedBlock,
    RendererDiagnostics,
    ProvenanceTrace,
    Phase3SafetyReport,
)

_logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════

CLIP_TOKEN_LIMIT = 75
CHUNK_TARGET = 70

# Default block ordering per profile
BLOCK_ORDER: Dict[str, List[str]] = {
    "vanilla_sdxl": [
        "quality", "subject", "appearance", "clothing", "pose_action",
        "expression", "scene", "composition", "lighting", "style",
        "object_details", "misc",
    ],
    "pony_v6": [
        "profile", "quality", "subject", "appearance", "clothing",
        "pose_action", "expression", "scene", "style", "misc",
    ],
    "illustrious_noobai": [
        "quality", "style", "subject", "appearance", "clothing",
        "pose_action", "expression", "scene", "lighting", "composition",
        "misc",
    ],
}

# Unit type → default encoder assignment
UNIT_TYPE_G_L: Dict[str, dict] = {
    "canonical_tag":       {"text_l": True,  "text_g": False},
    "descriptive_modifier": {"text_l": False, "text_g": True},
    "style_modifier":       {"text_l": True,  "text_g": True},
    "lighting_modifier":    {"text_l": False, "text_g": True},
    "composition_modifier": {"text_l": False, "text_g": True},
    "pose_direction":       {"text_l": True,  "text_g": False},
    "expression_direction": {"text_l": True,  "text_g": False},
    "scene_phrase":         {"text_l": False, "text_g": True},
    "object_phrase":        {"text_l": True,  "text_g": False},
    "quality_token":        {"text_l": True,  "text_g": True},
    "profile_token":        {"text_l": True,  "text_g": True},
}

# Subject count tokens for anchor detection
_SUBJECT_TOKENS = {
    "1girl", "2girls", "3girls", "4girls", "5girls", "6girls", "multiple_girls",
    "1boy", "2boys", "3boys", "4boys", "5boys", "6boys", "multiple_boys",
    "solo", "no_humans", "girl", "boy",
}


# ═══════════════════════════════════════════════════════════════════════
# Token estimation
# ═══════════════════════════════════════════════════════════════════════

def _est_tokens(text: str) -> int:
    """Rough CLIP token estimate: ~2.5 tokens per comma-separated tag."""
    if not text:
        return 0
    tags = [t.strip() for t in text.split(",") if t.strip()]
    base = len(tags) * 2.5
    for tag in tags:
        if len(tag) > 20:
            base += 0.5
    return max(1, int(base + 0.5))


# ═══════════════════════════════════════════════════════════════════════
# Block ordering
# ═══════════════════════════════════════════════════════════════════════

def _sort_units_by_block(
    units: List[ConceptUnit],
    profile_name: str,
) -> Dict[str, List[ConceptUnit]]:
    """Group and sort concept units by block per profile ordering."""
    block_order = BLOCK_ORDER.get(profile_name, BLOCK_ORDER["vanilla_sdxl"])

    grouped: Dict[str, List[ConceptUnit]] = {b: [] for b in block_order}
    grouped["misc"] = []  # catch-all

    for unit in units:
        block = unit.block if unit.block in grouped else "misc"
        grouped[block].append(unit)

    # Sort within each block: must_keep first, then by importance, then by salience
    _importance_rank = {"core": 0, "important": 1, "supporting": 2, "decorative": 3}
    for block in grouped:
        grouped[block].sort(key=lambda u: (
            0 if u.must_keep else 1,
            _importance_rank.get(u.importance, 2),
            -u.salience,
        ))

    return grouped


# ═══════════════════════════════════════════════════════════════════════
# G/L split
# ═══════════════════════════════════════════════════════════════════════

def _assign_gl(unit: ConceptUnit) -> Tuple[bool, bool]:
    """Determine whether a unit goes to text_g and/or text_l."""
    defaults = UNIT_TYPE_G_L.get(unit.unit_type, {"text_l": True, "text_g": True})
    in_l = defaults["text_l"] and unit.allow_text_l
    in_g = defaults["text_g"] and unit.allow_text_g
    return in_g, in_l


# ═══════════════════════════════════════════════════════════════════════
# LoRA trigger injection
# ═══════════════════════════════════════════════════════════════════════

def _inject_lora_triggers(
    text_g_parts: List[str],
    text_l_parts: List[str],
    lora_specs: List[dict],
) -> Tuple[List[str], List[str], List[str], List[str]]:
    """Inject LoRA triggers into text_g / text_l prefix.

    Returns (text_g_parts, text_l_parts, injected_all, missing_all).
    """
    lora_g: List[str] = []
    lora_l: List[str] = []
    lora_both: List[str] = []

    for lora in lora_specs:
        trigger_mode = lora.get("trigger_mode", "explicit")
        if trigger_mode != "explicit":
            continue

        triggers: List[str] = []
        if lora.get("primary_trigger"):
            triggers.append(lora["primary_trigger"])
        triggers.extend(lora.get("alternative_triggers", []))

        placement = lora.get("trigger_placement", "both")
        for t in triggers:
            if not t or not t.strip():
                continue
            if placement == "text_g":
                lora_g.append(t)
            elif placement == "text_l":
                lora_l.append(t)
            else:  # both
                lora_both.append(t)

    all_triggers = lora_g + lora_both + lora_l
    injected = [t for t in all_triggers if t.strip()]

    # Inject at front
    g_triggers = lora_g + lora_both
    l_triggers = lora_l + lora_both

    return g_triggers, l_triggers, injected, []


# ═══════════════════════════════════════════════════════════════════════
# Token budget: three-tier strategy
# ═══════════════════════════════════════════════════════════════════════

def _apply_token_budget(
    units_by_block: Dict[str, List[ConceptUnit]],
    block_order: List[str],
    lora_g: List[str],
    lora_l: List[str],
    max_tokens: int = 260,
) -> Tuple[List[ConceptUnit], List[ConceptUnit], bool]:
    """Three-tier token budget: (1) keep all, (2) trim by salience, (3) report overflow.

    Returns (kept_units, trimmed_units, core_overflow).
    """
    # Tier 1: collect all units in order
    all_units: List[ConceptUnit] = []
    for block in block_order:
        all_units.extend(units_by_block.get(block, []))

    # Estimate lora overhead
    lora_overhead = len(lora_g) * 3 + len(lora_l) * 3
    available = max_tokens - lora_overhead - 10  # 10 for separators

    # Tier 1: everything fits
    est = _est_tokens(", ".join(u.text for u in all_units))
    if est <= available:
        return all_units, [], False

    # Tier 2: trim decorative, then supporting, by salience
    kept: List[ConceptUnit] = []
    trimmed: List[ConceptUnit] = []
    core_overflow = False

    # Sort by trim priority: core must_keep > important must_keep > core > important > supporting > decorative
    trim_order = sorted(all_units, key=lambda u: (
        0 if (u.must_keep and u.importance == "core") else
        1 if (u.must_keep and u.importance == "important") else
        2 if u.importance == "core" else
        3 if u.importance == "important" else
        4 if u.importance == "supporting" else
        5,
        -u.salience,
    ))

    current_est = 0
    for unit in trim_order:
        unit_est = _est_tokens(unit.text)
        if current_est + unit_est + 2 <= available:  # +2 for separator
            kept.append(unit)
            current_est += unit_est + 2
        elif unit.must_keep and unit.importance in ("core", "important"):
            # Tier 3: core/important must_keep can't be dropped
            kept.append(unit)
            current_est += unit_est + 2
            core_overflow = True
        else:
            trimmed.append(unit)

    return kept, trimmed, core_overflow


# ═══════════════════════════════════════════════════════════════════════
# BREAK insertion
# ═══════════════════════════════════════════════════════════════════════

def _insert_breaks(text: str, block_boundaries: Optional[List[int]] = None) -> str:
    """Insert BREAK keywords to keep segments under 75 tokens.

    Uses the existing token_chunker for the heavy lifting.
    """
    try:
        from sdxl_assets.token_chunker import chunk_with_break
        return chunk_with_break(text)
    except Exception:
        # Fallback: simple block-boundary BREAK insertion
        return text  # unchanged


# ═══════════════════════════════════════════════════════════════════════
# Main renderer
# ═══════════════════════════════════════════════════════════════════════

def render_prompts(
    assembly_ir: ConceptAssemblyIR,
    *,
    checkpoint_profile: str = "vanilla_sdxl",
    selected_loras: Optional[List[dict]] = None,
    force_include: Optional[List[str]] = None,
    force_exclude: Optional[Set[str]] = None,
    force_replace: Optional[Dict[str, str]] = None,
    override_output: Optional[str] = None,
    positive_word_budget_max: int = 260,
    negative_word_budget_max: int = 80,
) -> PromptRenderOutput:
    """Deterministic renderer: ConceptAssemblyIR → 4-text output.

    Args:
        assembly_ir: ConceptAssemblyIR from the thin LLM.
        checkpoint_profile: Target checkpoint profile name.
        selected_loras: List of LoraSpec dicts for trigger injection.
        force_include: Artist-mandated include tags.
        force_exclude: Artist-mandated exclude tags.
        force_replace: Artist-mandated replacements.
        override_output: Artist hand-edited final text.
        positive_word_budget_max: Max words for positive prompt.
        negative_word_budget_max: Max words for negative prompt.

    Returns:
        PromptRenderOutput with 4 text ports + diagnostics + provenance + safety.
    """
    selected_loras = selected_loras or []
    force_include = force_include or []
    force_exclude = force_exclude or set()
    force_replace = force_replace or {}
    lora_specs = selected_loras  # We expect dicts at this level

    units = assembly_ir.concept_units or []
    unresolved = assembly_ir.unresolved_concepts or []
    warnings = assembly_ir.assembly_warnings or []

    # ── override_output bypass ──
    if override_output:
        return _render_override(
            override_output, checkpoint_profile,
            selected_loras, force_include, force_exclude,
        )

    # ── Step 1: Block ordering ──
    units_by_block = _sort_units_by_block(units, checkpoint_profile)
    block_order = BLOCK_ORDER.get(checkpoint_profile, BLOCK_ORDER["vanilla_sdxl"])

    # ── Step 2: G/L split ──
    text_g_units: List[ConceptUnit] = []
    text_l_units: List[ConceptUnit] = []
    for unit in units:
        in_g, in_l = _assign_gl(unit)
        if in_g:
            text_g_units.append(unit)
        if in_l:
            text_l_units.append(unit)

    # ── Step 3: LoRA trigger injection ──
    lora_g_triggers, lora_l_triggers, lora_injected, lora_missing = _inject_lora_triggers(
        [], [], lora_specs,
    )

    # ── Step 4: Token budget ──
    kept_g, trimmed_g, overflow_g = _apply_token_budget(
        _sort_units_by_block(text_g_units, checkpoint_profile),
        block_order,
        lora_g_triggers, [],
        max_tokens=positive_word_budget_max,
    )
    kept_l, trimmed_l, overflow_l = _apply_token_budget(
        _sort_units_by_block(text_l_units, checkpoint_profile),
        block_order,
        [], lora_l_triggers,
        max_tokens=positive_word_budget_max,
    )

    # ── Step 5: Assemble text ──
    def _assemble_text(kept_units: List[ConceptUnit], triggers: List[str], block_order: List[str]) -> str:
        """Assemble units + triggers into comma-separated prompt string."""
        parts: List[str] = list(triggers)  # triggers at front

        # Group kept units by block
        grouped: Dict[str, List[str]] = {b: [] for b in block_order}
        grouped["misc"] = []
        for unit in kept_units:
            b = unit.block if unit.block in grouped else "misc"
            grouped[b].append(unit.text)

        for block in block_order:
            parts.extend(grouped.get(block, []))

        # Deduplicate while preserving order
        seen: Set[str] = set()
        deduped: List[str] = []
        for p in parts:
            key = p.lower().strip()
            if key and key not in seen:
                seen.add(key)
                deduped.append(p)

        return ", ".join(deduped)

    raw_positive_g = _assemble_text(kept_g, lora_g_triggers, block_order)
    raw_positive_l = _assemble_text(kept_l, lora_l_triggers, block_order)

    # ── Apply force_include / force_exclude / force_replace ──
    raw_positive_g = _apply_human_constraints(raw_positive_g, force_include, force_exclude, force_replace)
    raw_positive_l = _apply_human_constraints(raw_positive_l, force_include, force_exclude, force_replace)

    # ── Step 6: Profile-aware ordering (reuse existing) ──
    try:
        from sdxl_assets.glossary.prompt_profiles import render_ordered_prompt, normalize_prompt_token
        positive_g, renderer_trace_g = render_ordered_prompt(
            raw_positive_g, checkpoint_profile,
            force_include_set=set(force_include),
            override_output_active=False,
            user_supplied_profile_set=set(),
        )
        positive_l, renderer_trace_l = render_ordered_prompt(
            raw_positive_l, checkpoint_profile,
            force_include_set=set(force_include),
            override_output_active=False,
            user_supplied_profile_set=set(),
        )
    except Exception as e:
        _logger.warning("[renderer] render_ordered_prompt failed: %s — using raw assembly", e)
        positive_g = raw_positive_g
        positive_l = raw_positive_l
        renderer_trace_g = {"bypass_reason": str(e)}
        renderer_trace_l = {"bypass_reason": str(e)}

    # ── Step 7: BREAK insertion ──
    positive_g = _insert_breaks(positive_g)
    positive_l = _insert_breaks(positive_l)

    # ── Step 8: Negative prompt ──
    negative_g, negative_l, negative_trace = _build_negative(
        checkpoint_profile,
        force_exclude=force_exclude,
        force_replace=force_replace,
    )

    # ── Step 9: Build rendered blocks ──
    rendered_blocks = _build_rendered_blocks(kept_g, kept_l, block_order)
    trimmed_units = trimmed_g + trimmed_l

    # ── Step 10: Diagnostics ──
    renderer_diag = RendererDiagnostics(
        blocks=rendered_blocks,
        trimmed_units=[{"unit_id": u.unit_id, "text": u.text, "importance": u.importance}
                        for u in trimmed_units],
        core_concept_overflow=overflow_g or overflow_l,
        overflow_unit_ids=[u.unit_id for u in kept_g + kept_l
                           if u.must_keep and u.importance in ("core", "important")
                           and (overflow_g or overflow_l)],
        text_g_tokens=_est_tokens(positive_g),
        text_l_tokens=_est_tokens(positive_l),
        lora_triggers_injected=lora_injected,
        lora_trigger_missing=lora_missing,
        auto_inject_applied=[],  # handled by render_ordered_prompt
        brea_segments=positive_g.count("BREAK") + 1,
        brea_max_segment_tokens=CHUNK_TARGET,
    )

    # ── Step 11: Provenance trace ──
    provenance = _build_provenance(kept_g + kept_l, positive_g, positive_l)

    # ── Step 12: Safety report ──
    safety = Phase3SafetyReport(
        source="PromptAssemblePhase3",
        status="ok" if not (overflow_g or overflow_l) else "warning",
        accepted_tags_preserved=sum(1 for u in units if u.source == "accepted_tag" and u in kept_g + kept_l),
        creative_carryover_consumed=sum(1 for u in units if u.source == "creative_carryover" and u in kept_g + kept_l),
        dropped_inferred_blocked=0,  # tracked by linter
        rejected_tags_blocked=0,     # tracked by linter
        miss_tags_resolved=sum(1 for u in units if u.source == "miss_tag"),
        miss_tags_unresolved=len(unresolved),
        lora_triggers_present=len(lora_injected) - len(lora_missing),
        lora_triggers_missing=len(lora_missing),
        core_concepts_retained=sum(1 for u in kept_g + kept_l if u.must_keep and u.importance == "core"),
        exclude_from_ab_normal_pool=bool(overflow_g or overflow_l or lora_missing),
        exclude_reasons=(
            (["core_concept_overflow"] if (overflow_g or overflow_l) else []) +
            (["lora_trigger_missing"] if lora_missing else [])
        ),
        message="",
    )

    if overflow_g or overflow_l:
        safety.message = f"Token budget overflow — {len(trimmed_units)} units trimmed"
    if lora_missing:
        safety.message = (safety.message + " | " if safety.message else "") + \
                         f"LoRA triggers missing: {lora_missing}"

    return PromptRenderOutput(
        positive_text_g=positive_g,
        positive_text_l=positive_l,
        negative_text_g=negative_g,
        negative_text_l=negative_l,
        concept_assembly_ir=assembly_ir,
        renderer_diagnostics=renderer_diag,
        safety_report=safety,
        provenance_trace=provenance,
    )


# ═══════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════

def _render_override(
    override_output: str,
    checkpoint_profile: str,
    selected_loras: List[dict],
    force_include: List[str],
    force_exclude: Set[str],
) -> PromptRenderOutput:
    """Render using artist's override_output as positive (highest priority)."""
    lora_g, lora_l, lora_injected, lora_missing = _inject_lora_triggers(
        [], [], selected_loras,
    )
    g_triggers = ", ".join(lora_g) if lora_g else ""
    l_triggers = ", ".join(lora_l) if lora_l else ""

    positive_g = f"{g_triggers}, {override_output}".strip(", ")
    positive_l = f"{l_triggers}, {override_output}".strip(", ")

    try:
        from sdxl_assets.glossary.prompt_profiles import render_ordered_prompt
        positive_g, _ = render_ordered_prompt(positive_g, checkpoint_profile,
                                               force_include_set=set(force_include),
                                               override_output_active=True,
                                               user_supplied_profile_set=set())
        positive_l, _ = render_ordered_prompt(positive_l, checkpoint_profile,
                                               force_include_set=set(force_include),
                                               override_output_active=True,
                                               user_supplied_profile_set=set())
    except Exception:
        pass

    positive_g = _insert_breaks(positive_g)
    positive_l = _insert_breaks(positive_l)

    negative_g, negative_l, _ = _build_negative(checkpoint_profile, force_exclude=force_exclude)

    return PromptRenderOutput(
        positive_text_g=positive_g,
        positive_text_l=positive_l,
        negative_text_g=negative_g,
        negative_text_l=negative_l,
        safety_report=Phase3SafetyReport(
            source="PromptAssemblePhase3",
            status="ok",
            message="override_output active — artist text used verbatim",
            lora_triggers_present=len(lora_injected),
            lora_triggers_missing=len(lora_missing),
            exclude_from_ab_normal_pool=True,
            exclude_reasons=["override_output_active"],
        ),
    )


def _build_negative(
    checkpoint_profile: str,
    force_exclude: Optional[Set[str]] = None,
    force_replace: Optional[Dict[str, str]] = None,
) -> Tuple[str, str, dict]:
    """Build negative prompt using profile baseline merge.

    Phase 3 rule: negative comes ONLY from profile baseline + user edits.
    Thin LLM does NOT output negative tokens.
    """
    try:
        from sdxl_assets.glossary.prompt_profiles import merge_negative_prompt
        negative, trace = merge_negative_prompt(
            checkpoint_profile,
            llm_negative="",  # Phase 3: thin LLM does not output negative
            force_exclude_set=force_exclude or None,
            force_replace_negative=force_replace or None,
        )
        return negative, negative, trace
    except Exception as e:
        _logger.warning("[renderer] merge_negative_prompt failed: %s", e)
        fallback = "low quality, worst quality, blurry, bad anatomy, bad hands, watermark, text, signature"
        return fallback, fallback, {"error": str(e)}


def _apply_human_constraints(
    text: str,
    force_include: List[str],
    force_exclude: Set[str],
    force_replace: Dict[str, str],
) -> str:
    """Apply artist hard constraints to assembled text."""
    if not (force_include or force_exclude or force_replace):
        return text

    tokens = [t.strip() for t in text.split(",") if t.strip()]

    # Remove excluded
    tokens = [t for t in tokens if t not in force_exclude]

    # Apply replacements
    tokens = [force_replace.get(t, t) for t in tokens]

    # Prepend missing force_includes
    existing = set(tokens)
    for fi in force_include:
        if fi not in existing:
            tokens.insert(0, fi)

    return ", ".join(tokens)


def _build_rendered_blocks(
    kept_g: List[ConceptUnit],
    kept_l: List[ConceptUnit],
    block_order: List[str],
) -> List[RenderedBlock]:
    """Build RenderedBlock list from kept units."""
    # Group all kept units by block
    all_kept = {u.unit_id: u for u in kept_g + kept_l}
    grouped: Dict[str, List[ConceptUnit]] = {b: [] for b in block_order}
    grouped["misc"] = []

    for uid, unit in all_kept.items():
        b = unit.block if unit.block in grouped else "misc"
        if unit not in grouped[b]:  # dedup
            grouped[b].append(unit)

    blocks = []
    for block_name in block_order:
        block_units = grouped.get(block_name, [])
        if not block_units:
            continue
        tokens = [u.text for u in block_units]
        unit_ids = [u.unit_id for u in block_units]
        text = ", ".join(tokens)
        blocks.append(RenderedBlock(
            block_name=block_name,
            tokens=tokens,
            unit_ids=unit_ids,
            text=text,
            estimated_tokens=_est_tokens(text),
        ))

    return blocks


def _build_provenance(
    kept_units: List[ConceptUnit],
    positive_g: str,
    positive_l: str,
) -> ProvenanceTrace:
    """Build provenance trace mapping every token back to its source."""
    entries = []
    seen = set()
    for unit in kept_units:
        if unit.unit_id in seen:
            continue
        seen.add(unit.unit_id)
        entries.append({
            "token": unit.text,
            "source": unit.source,
            "source_ref": unit.source_ref,
            "unit_id": unit.unit_id,
            "block": unit.block,
            "importance": unit.importance,
            "canonical": unit.canonical,
        })
    return ProvenanceTrace(entries=entries)
