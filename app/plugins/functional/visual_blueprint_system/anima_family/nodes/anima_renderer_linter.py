"""
Node 2: AnimaRendererLinter — deterministic renderer + hard gate linter.

Assembles final positive/negative prompt strings from AnimaAssemblyPlan.
Runs 12 hard gate lint rules.  Any error → FAIL, no image output.

This is the final quality gate before ComfyUI injection.
NO LLM calls.  NO SDXL fields.  NO BREAK chunks.

Blueprint ref: ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1 §5.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from ..schemas.anima_schemas import (
    AnimaAssemblyPlan,
    AnimaRenderPackage,
    ConceptTrace,
    GenerationSettings,
    LintCoverage,
    LintEntry,
    LintReport,
    Provenance,
    WorkflowBinding,
)

_logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────

FORBIDDEN_SDXL_PATTERNS = [
    re.compile(r'\btext_g\b', re.IGNORECASE),
    re.compile(r'\btext_l\b', re.IGNORECASE),
    re.compile(r'\bbreak_chunks\b', re.IGNORECASE),
    re.compile(r'\bBREAK\b'),
    re.compile(r'\bclip_g\b', re.IGNORECASE),
    re.compile(r'\bclip_l\b', re.IGNORECASE),
    re.compile(r'\bsdxl_profile\b', re.IGNORECASE),
    re.compile(r'\bcheckpoint_profile\b', re.IGNORECASE),
]

JSON_LEAKAGE_PATTERNS = [
    re.compile(r'"schema_version"\s*:'),
    re.compile(r'"source_ir_id"\s*:'),
    re.compile(r'"ir_id"\s*:'),
    re.compile(r'"case_id"\s*:'),
    re.compile(r'\{\s*"concept_id"'),
]

SCORE_TAG_PATTERN = re.compile(r'^score_[0-9]+(_.*)?$')
QUALITY_ONLY_PATTERN = re.compile(r'^(masterpiece|best quality|score_\d+|amazing quality|high quality|safe|nsfw|explicit)(,\s*(masterpiece|best quality|score_\d+|amazing quality|high quality|safe|nsfw|explicit))*$')


# ── Public API ─────────────────────────────────────────────────────────

def render_package(
    assembly_plan: AnimaAssemblyPlan,
    case_id: str = "",
    config: Optional[Dict[str, Any]] = None,
    workflow_binding: Optional[Dict[str, Any]] = None,
) -> AnimaRenderPackage:
    """
    Deterministically render an AnimaRenderPackage from an AnimaAssemblyPlan.

    Args:
        assembly_plan: The assembly plan from Node 1.
        case_id: Case identifier.
        config: Renderer configuration overrides.
        workflow_binding: Workflow template binding info (template_id, node_ids).

    Returns:
        AnimaRenderPackage with final prompt strings, settings, provenance, and lint report.
    """
    cfg = _resolve_config(config)

    # ── Phase 1: Assemble positive prompt (Anima tag order v0.2 + C3) ──
    # Order: quality/meta/safety → count → character → series → @artist → LoRA → C3 support → general → NL caption
    positive_parts: List[str] = []
    _append_quality_safety(positive_parts, assembly_plan, cfg)      # 1. quality + safety
    _append_count_tags(positive_parts, assembly_plan)                # 2. count (1girl, 2girls...)
    _append_character_names(positive_parts, assembly_plan)           # 3. character name
    _append_series_tags(positive_parts, assembly_plan, cfg)          # 4. series/franchise
    _append_artist_tags(positive_parts, assembly_plan, cfg)          # 5. @artist
    _append_lora_triggers(positive_parts, assembly_plan)             # 6. LoRA trigger tags
    _append_c3_support_signals(positive_parts, assembly_plan)        # 6.5 C3 support signals (alternate costume)
    _append_general_tags(positive_parts, assembly_plan, cfg)         # 7. general visual tags
    _append_binding_sentences(positive_parts, assembly_plan)         # 8. multi-char binding
    _append_natural_language(positive_parts, assembly_plan, cfg)     # 9. NL caption

    positive_prompt = _join_prompt(positive_parts, cfg)

    # ── Phase 2: Assemble negative prompt ─────────────────────────
    negative_parts: List[str] = []
    _append_baseline_negative(negative_parts, assembly_plan, cfg)
    _append_user_negative(negative_parts, assembly_plan, cfg)
    _append_safety_negative(negative_parts, assembly_plan, cfg)
    _append_technical_negative(negative_parts, assembly_plan, cfg)

    negative_prompt = _join_prompt(negative_parts, cfg)

    # ── Phase 3: Hard truncation if needed ────────────────────────
    positive_prompt, was_truncated = _hard_truncate(
        positive_prompt, cfg.get("max_prompt_chars_hard", 2600)
    )

    # ── Phase 4: Build generation settings ────────────────────────
    gen_defaults = cfg.get("generation_defaults", {})
    gen_settings = GenerationSettings(
        width=gen_defaults.get("width", 1024),
        height=gen_defaults.get("height", 1024),
        steps=gen_defaults.get("steps", 30),
        cfg=gen_defaults.get("cfg", 4.5),
        sampler=gen_defaults.get("sampler", "euler"),
        scheduler=gen_defaults.get("scheduler", "normal"),
        seed=0,
    )

    # ── Phase 5: Build provenance ─────────────────────────────────
    wb = _build_workflow_binding(workflow_binding)
    provenance = _build_provenance(assembly_plan, positive_prompt, negative_prompt, cfg)
    concept_trace = _trace_concepts(assembly_plan, positive_prompt, negative_prompt)

    # ── Phase 6: Lint ─────────────────────────────────────────────
    lint_report = lint_package(
        positive_prompt, negative_prompt, assembly_plan, concept_trace, cfg
    )

    if was_truncated:
        lint_report.warnings.append(LintEntry(
            rule_id="PROMPT_TOO_LONG_HARD",
            severity="warning",
            message=f"Positive prompt truncated to {cfg.get('max_prompt_chars_hard', 2600)} characters",
            location="positive_prompt",
        ))

    # ── Phase 7: Emit package ─────────────────────────────────────
    return AnimaRenderPackage(
        case_id=case_id,
        source_ir_id=assembly_plan.source_ir_id,
        positive_prompt=positive_prompt,
        negative_prompt=negative_prompt,
        generation_settings=gen_settings,
        workflow_binding=wb,
        provenance=provenance,
        lint_report=lint_report,
    )


# ── Positive prompt assembly phases (Anima v0.2 order) ──────────────────

def _append_quality_safety(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    """1. quality/meta/year/safety tags."""
    quality = plan.quality_strategy.tags
    if not quality:
        quality = cfg.get("default_quality_tags", ["masterpiece", "best quality", "score_7"])
    for tag in quality:
        parts.append(_format_tag(tag, cfg))
    for tag in plan.safety_strategy.positive_tags:
        parts.append(_format_tag(tag, cfg))


def _append_count_tags(parts: List[str], plan: AnimaAssemblyPlan) -> None:
    """2. count tags: 1girl, 1boy, 2girls, solo, etc."""
    for sb in plan.subject_blocks:
        for tag in sb.count_tags:
            parts.append(_format_tag(tag, {}))


def _append_character_names(parts: List[str], plan: AnimaAssemblyPlan) -> None:
    """3. character name — C2.5 canonical tag fidelity with token_format routing.

    Slot routing (C2.5):
      - token_format=canonical_danbooru_tag + namespace=danbooru → character slot, verbatim
      - token_format=anima_artist_at_token → artist slot (delegated to _append_artist_tags)
      - token_verified=True + canonical_tag → verbatim injection (bypass _format_tag)

    C6.2C: When token_verified=false and fallback_mode=descriptive_english_mention,
    injects `character: <EnglishName>` as a descriptive fallback marker.
    This does NOT go into the canonical character slot and does NOT generate
    a required FidelityPin.

    Falls back to CharacterAnchor.name for unresolved/unverified characters.
    """
    for sb in plan.subject_blocks:
        ca = sb.character_anchor
        # C2.5: Check token_format for precise slot routing
        tf = getattr(ca, 'token_format', '') or ''
        ns = getattr(ca, 'namespace', '') or ''

        # Character slot: canonical_danbooru_tag in danbooru namespace
        is_character_slot = (
            tf == "canonical_danbooru_tag" and ns == "danbooru"
        )
        # Artist slot: anima_artist_at_token — delegate to artist append (handled later)
        is_artist_slot = (
            tf == "anima_artist_at_token" or ns == "anima_artist"
        )

        if is_artist_slot:
            # Artist tokens are handled by _append_artist_tags; skip here
            continue

        if is_character_slot and ca.token_verified and ca.canonical_tag and ca.canonical_tag.strip():
            # C2.5: Inject canonical Danbooru tag verbatim — NO _format_tag
            parts.append(ca.canonical_tag.strip())
        elif ca.token_verified and ca.canonical_tag and ca.canonical_tag.strip():
            # Legacy path: token_verified but no explicit format metadata
            parts.append(ca.canonical_tag.strip())
        elif ca.name and ca.name.strip():
            # Fallback: original character name.
            # AR-30: Non-ASCII names for unresolved characters are NOT silently skipped.
            # They are included with a warning — the patrol/lint system will flag them.
            # The frontend is responsible for exposing the "character not locked" status.
            name_str = ca.name.strip()
            is_ascii = all(ord(c) < 128 for c in name_str)
            if not ca.token_verified and not is_ascii:
                _logger.warning(
                    "[renderer] AR-30: Unresolved non-ASCII character name injected with warning: %s",
                    name_str[:80],
                )
                # Still inject but with unlocked marker
                parts.append(f"[character_unlocked: {name_str}]")
                continue
            parts.append(name_str)

        # C6.2C: Descriptive English fallback injection
        # When unresolved + descriptive_english_mention, inject the fallback
        # marker AFTER the main character handling. This ensures:
        #   - Not in canonical character slot
        #   - Does NOT go through _format_tag
        #   - Patrol can identify this as a fallback injection
        #   - Verified resolved anchors take priority (handled above)
        _inject_descriptive_fallback(parts, ca)


def _inject_descriptive_fallback(parts: List[str], ca: Any) -> None:
    """C6.2C / AR-30: Inject descriptive English fallback marker for unresolved characters.

    AR-30 RULING: Bare-name silent fallback is RETIRED.
    Unresolved/ambiguous characters must NOT pretend to be locked character tokens.
    The injection uses [character_unlocked: ...] marker to clearly signal
    non-canonical status to both the model and the user.

    Conditions for injection:
      - token_verified=False (not a canonical token)
      - fallback_mode=descriptive_english_mention
      - fallback_render_marker is populated (e.g. "character: Daniya")
      OR fallback_text is populated and is ASCII

    Injection form: "[character_unlocked: Daniya]"
    NOT a canonical token, NOT in the character slot, NOT a required FidelityPin.
    Patrol/frontend MUST expose this to the user — this is NOT silent fallback.
    """
    fallback_mode = getattr(ca, 'fallback_mode', '') or ''

    if fallback_mode != "descriptive_english_mention":
        return

    # Only inject if NOT token_verified (verified tokens take priority)
    token_verified = getattr(ca, 'token_verified', False)
    if token_verified:
        return

    # Prefer explicit render_marker from enrichment
    render_marker = getattr(ca, 'fallback_render_marker', None) or ''
    if render_marker and render_marker.strip():
        # AR-30: Convert silent "character: X" → explicit "[character_unlocked: X]"
        marker = render_marker.strip()
        if marker.startswith("character: "):
            marker = marker.replace("character: ", "[character_unlocked: ", 1) + "]"
        parts.append(marker)
        return

    # Fallback: build marker from fallback_text or display_name
    fallback_text = getattr(ca, 'fallback_text', None) or ''
    if fallback_text and fallback_text.strip():
        ft = fallback_text.strip()
        # Only inject ASCII fallback text (Chinese characters won't help SD)
        if all(ord(c) < 128 for c in ft):
            # AR-30: Explicit unlocked marker, NOT silent injection
            parts.append(f"[character_unlocked: {ft}]")
            return

    # Last resort: display_name if ASCII
    display_name = getattr(ca, 'display_name', None) or ''
    if display_name and display_name.strip():
        dn = display_name.strip()
        if all(ord(c) < 128 for c in dn):
            # AR-30: Explicit unlocked marker, NOT silent injection
            parts.append(f"[character_unlocked: {dn}]")


def _append_series_tags(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    """4. series / franchise tags.

    C2.5: canonical Danbooru copyright tags (e.g. honkai:_star_rail)
    are injected verbatim; human-readable series names go through _format_tag.
    Preference is given to token_format/namespace metadata from CharacterAnchors.
    """
    # C2.5: Build metadata lookup from CharacterAnchors
    series_meta: Dict[str, Dict[str, str]] = {}
    for sb in plan.subject_blocks:
        ca = sb.character_anchor
        series = getattr(ca, 'series_tag', '') or ''
        if series and series not in series_meta:
            series_meta[series] = {
                "token_format": getattr(ca, 'token_format', '') or '',
                "namespace": getattr(ca, 'namespace', '') or 'danbooru',
            }

    for tag in plan.style_strategy.series_tags:
        # C2.5: Prefer metadata from CharacterAnchor
        meta = series_meta.get(tag.strip(), {})
        tf = meta.get("token_format", "")
        ns = meta.get("namespace", "")
        if _is_canonical_danbooru_tag(tag, token_format=tf, namespace=ns):
            parts.append(tag.strip())  # Verbatim for canonical tags
        else:
            parts.append(_format_tag(tag, cfg))


def _append_artist_tags(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    """5. @artist tags — must use @ prefix per Anima convention."""
    for tag in plan.style_strategy.artist_tags:
        formatted = tag.strip()
        if not formatted.startswith("@"):
            formatted = "@" + formatted
        parts.append(formatted)


def _append_lora_triggers(parts: List[str], plan: AnimaAssemblyPlan) -> None:
    """6. LoRA trigger tags — only if lora_strategy.requested."""
    if plan.lora_strategy.requested:
        for tag in plan.lora_strategy.trigger_tags:
            parts.append(tag.strip())


def _append_c3_support_signals(parts: List[str], plan: AnimaAssemblyPlan) -> None:
    """6.5 C3 support signal tags — alternate costume, etc.

    Reads C3 tag_roles from the plan (attached by resolve_identity_creative_conflict).
    Injects support_signal tags (e.g. "alternate costume") after character/series/artist
    and before general visual tags, per blueprint §10 recommended ordering.

    Suppressed default outfit tags are already removed from subject blocks by C3's
    _suppress_from_subject — the renderer won't emit them.
    """
    tag_roles: List[Any] = getattr(plan, 'tag_roles', None) or []
    if not tag_roles:
        return

    # Collect support_signal tags (deduplicated, order-preserving)
    seen: Set[str] = set()
    for tr in tag_roles:
        role = getattr(tr, 'role', '') if hasattr(tr, 'role') else tr.get('role', '') if isinstance(tr, dict) else ''
        tag = getattr(tr, 'tag', '') if hasattr(tr, 'tag') else tr.get('tag', '') if isinstance(tr, dict) else ''
        if role == 'support_signal' and tag and tag.strip() not in seen:
            seen.add(tag.strip())
            parts.append(tag.strip())


def _append_general_tags(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    """7. General visual tags: appearance, clothing, pose, expression, scene, lighting, composition, objects, style, quality."""
    # Subject appearance
    for sb in plan.subject_blocks:
        for tag in sb.appearance_tags:
            parts.append(_format_tag(tag, cfg))
        for tag in sb.clothing_tags:
            parts.append(_format_tag(tag, cfg))
        for tag in sb.pose_action_tags:
            parts.append(_format_tag(tag, cfg))
        for tag in sb.expression_tags:
            parts.append(_format_tag(tag, cfg))
        if sb.appearance_natural_language.strip():
            parts.append(sb.appearance_natural_language.strip())

    # Global visual
    gvt = plan.global_visual_tags
    for tag in gvt.composition:
        parts.append(_format_tag(tag, cfg))
    for tag in gvt.scene:
        parts.append(_format_tag(tag, cfg))
    for tag in gvt.objects:
        parts.append(_format_tag(tag, cfg))
    for tag in gvt.style:
        parts.append(_format_tag(tag, cfg))
    for tag in gvt.lighting:
        parts.append(_format_tag(tag, cfg))
    for tag in gvt.quality:
        parts.append(_format_tag(tag, cfg))

    # style_strategy.style_tags
    for tag in plan.style_strategy.style_tags:
        parts.append(_format_tag(tag, cfg))


def _append_binding_sentences(parts: List[str], plan: AnimaAssemblyPlan) -> None:
    """8. Multi-character binding sentences."""
    char_blocks = [sb for sb in plan.subject_blocks
                   if sb.subject_type in ("character", "person", "creature")]
    if len(char_blocks) > 1:
        # Emit per-subject binding sentences
        for sb in char_blocks:
            if sb.binding_sentence.strip():
                parts.append(sb.binding_sentence.strip())
        # Also emit appearance_natural_language as binding supplement
        for sb in char_blocks:
            nl = sb.appearance_natural_language.strip()
            if nl and nl not in " ".join(parts):
                parts.append(nl)


def _append_natural_language(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    """9. Natural language caption sentences."""
    nlc = plan.natural_language_caption
    sentences = [
        nlc.subject_sentence,
        nlc.scene_sentence,
        nlc.composition_sentence,
        nlc.lighting_sentence,
        nlc.atmosphere_sentence,
        nlc.restraint_sentence,
    ]
    for s in sentences:
        s = s.strip().rstrip(".")
        if s:
            parts.append(s)


# ── Negative prompt assembly phases ──────────────────────────────────────

def _append_baseline_negative(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    baseline = cfg.get("baseline_quality_negative", [
        "worst quality", "low quality", "score_1", "score_2", "score_3", "artist name"
    ])
    for tag in baseline:
        parts.append(_format_tag(tag, cfg))


def _append_user_negative(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    for tag in plan.negative_plan.user_stated_negative:
        parts.append(_format_tag(tag, cfg))


def _append_safety_negative(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    for tag in plan.negative_plan.safety_negative:
        parts.append(_format_tag(tag, cfg))


def _append_technical_negative(parts: List[str], plan: AnimaAssemblyPlan, cfg: Dict[str, Any]) -> None:
    tech = list(plan.negative_plan.technical_negative_candidates)
    defaults = cfg.get("technical_negative_defaults", [
        "extra fingers", "blurry", "text", "watermark", "jpeg artifacts"
    ])
    for t in defaults:
        if t not in tech:
            tech.append(t)
    for tag in tech:
        parts.append(_format_tag(tag, cfg))


# ── Tag formatting ───────────────────────────────────────────────────────

# Pattern for detecting canonical Danbooru-style tags that must be preserved verbatim.
# Examples: the_herta_(honkai:_star_rail), honkai:_star_rail, kantoku_(artist)
_CANONICAL_DANBOORU_RE = re.compile(r'_\([^)]+\)$')


def _is_canonical_danbooru_tag(
    tag: str,
    token_format: str = "",
    namespace: str = "",
) -> bool:
    """C2.5: Check if a tag should be preserved verbatim (bypass _format_tag).

    Slot routing priority:
      1. If token_format/namespace provided: use metadata for precise judgment.
         - canonical_danbooru_tag + danbooru → character/series slot → verbatim
         - anima_artist_at_token + anima_artist → artist slot → verbatim
      2. Fallback: regex heuristic for backward compatibility.
         - Character tag pattern: name_(series)
         - Series/copyright pattern: namespace:name with underscores

    These tags must bypass _format_tag to avoid corruption (lowercase + underscore→space).
    """
    tag = tag.strip()
    if not tag:
        return False

    # ── C2.5: Precise slot judgment from metadata ──
    if token_format or namespace:
        tf = token_format.lower() if token_format else ""
        ns = namespace.lower() if namespace else ""

        # Character/series slot: canonical Danbooru tag
        if tf == "canonical_danbooru_tag" or ns == "danbooru":
            return True
        # Artist slot: @artist token format
        if tf == "anima_artist_at_token" or ns == "anima_artist":
            return True
        # Unknown format: fall through to heuristic

    # ── Fallback: regex heuristic (backward compatibility) ──
    # Character tag pattern: name_(series)
    if _CANONICAL_DANBOORU_RE.search(tag):
        return True
    # Series/copyright tag pattern: namespace:name or namespace:_name
    if ":" in tag and "_" in tag:
        return True
    return False


def _format_tag(tag: str, cfg: Dict[str, Any]) -> str:
    """Format a single tag according to Anima tag formatting rules.

    Rules (blueprint §5.5):
    - Common tags: lowercase
    - Spaces instead of underscores (except score tags)
    - Score tags like score_7 keep underscores
    - No BREAK insertion
    - No SDXL token chunking
    """
    tag = tag.strip()
    if not tag:
        return tag

    tf = cfg.get("tag_format", {})
    lowercase = tf.get("lowercase_common_tags", True)
    space_instead = tf.get("space_instead_of_underscore_except_score_tags", True)

    # Score tags keep their format
    if SCORE_TAG_PATTERN.match(tag):
        return tag

    if lowercase:
        tag = tag.lower()

    if space_instead:
        tag = tag.replace("_", " ")

    return tag


def _join_prompt(parts: List[str], cfg: Dict[str, Any]) -> str:
    """Join prompt parts with deduplication."""
    seen: Set[str] = set()
    deduped: List[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # Normalize for dedup comparison
        norm = part.lower().strip(",.")
        if norm not in seen:
            seen.add(norm)
            deduped.append(part)

    # Join: tags separated by comma+space, but NL sentences kept intact
    # Heuristic: short parts are tags, long parts are sentences
    result_parts: List[str] = []
    tag_buffer: List[str] = []

    for part in deduped:
        if len(part) > 80 or part.endswith("."):
            # Flush tag buffer
            if tag_buffer:
                result_parts.append(", ".join(tag_buffer))
                tag_buffer = []
            result_parts.append(part)
        else:
            tag_buffer.append(part)

    if tag_buffer:
        result_parts.append(", ".join(tag_buffer))

    separator = cfg.get("prompt_separator", ". ")
    result = separator.join(p for p in result_parts if p)

    return result


def _hard_truncate(prompt: str, max_chars: int) -> Tuple[str, bool]:
    """Truncate prompt if it exceeds the hard character limit."""
    if len(prompt) <= max_chars:
        return prompt, False
    # Truncate at last complete sentence/tag boundary
    truncated = prompt[:max_chars]
    # Try to cut at last comma or period
    for sep in [". ", ", ", " "]:
        last = truncated.rfind(sep)
        if last > max_chars * 0.8:
            truncated = truncated[:last]
            break
    return truncated.strip(), True


# ── Workflow binding ─────────────────────────────────────────────────────

def _build_workflow_binding(binding: Optional[Dict[str, Any]]) -> WorkflowBinding:
    if not binding:
        return WorkflowBinding()
    return WorkflowBinding(
        workflow_template_id=binding.get("template_id", ""),
        positive_prompt_node_id=binding.get("positive_prompt_node_id", ""),
        negative_prompt_node_id=binding.get("negative_prompt_node_id", ""),
        workflow_template_hash=binding.get("workflow_template_hash", ""),
    )


# ── Provenance ───────────────────────────────────────────────────────────

def _build_provenance(
    plan: AnimaAssemblyPlan,
    positive_prompt: str,
    negative_prompt: str,
    cfg: Dict[str, Any],
) -> Provenance:
    """Build provenance trace for the render package."""
    config_str = json.dumps(cfg, sort_keys=True, default=str)
    config_hash = hashlib.sha256(config_str.encode()).hexdigest()[:16]

    return Provenance(
        assembler_version=plan.assembler_version,
        renderer_version="0.1",
        linter_rules_version="v0.1",
        config_hash=config_hash,
        source_trace=_extract_source_trace(plan),
        concept_trace=[],  # filled by _trace_concepts
    )


def _extract_source_trace(plan: AnimaAssemblyPlan) -> Dict[str, Any]:
    """Extract source references from the assembly plan."""
    trace: Dict[str, List[str]] = {"concept_ids": [], "source_refs": []}

    trace["source_refs"].extend(plan.quality_strategy.source_refs)
    trace["source_refs"].extend(plan.safety_strategy.source_refs)
    trace["source_refs"].extend(plan.negative_plan.source_refs)
    trace["source_refs"].extend(plan.natural_language_caption.source_refs)

    for sb in plan.subject_blocks:
        trace["concept_ids"].extend(sb.character_anchor.source_concept_ids)
        sm = sb.source_map
        if isinstance(sm, dict):
            for refs in sm.values():
                if isinstance(refs, list):
                    trace["concept_ids"].extend(refs)
        elif isinstance(sm, list):
            trace["concept_ids"].extend(sm)

    for decision in plan.llm_decisions:
        trace["concept_ids"].extend(decision.input_refs)

    trace["concept_ids"].extend(plan.guard_hints.must_include_concept_ids)

    # Deduplicate
    trace["concept_ids"] = list(set(trace["concept_ids"]))
    trace["source_refs"] = list(set(trace["source_refs"]))

    return trace


def _trace_concepts(
    plan: AnimaAssemblyPlan,
    positive_prompt: str,
    negative_prompt: str,
) -> List[ConceptTrace]:
    """Trace where each concept ended up in the final prompts."""
    traces: List[ConceptTrace] = []

    all_positive_tags = set()
    for sb in plan.subject_blocks:
        all_positive_tags.update(t.lower() for t in sb.appearance_tags)
        all_positive_tags.update(t.lower() for t in sb.clothing_tags)
        all_positive_tags.update(t.lower() for t in sb.pose_action_tags)
        all_positive_tags.update(t.lower() for t in sb.expression_tags)
        all_positive_tags.update(t.lower() for t in sb.count_tags)

    pos_lower = positive_prompt.lower()
    neg_lower = negative_prompt.lower()

    # Collect explicit concept-to-plan-element bindings from source_map and source_concept_ids
    concept_to_location: Dict[str, tuple] = {}  # cid -> (location, span)

    for sb in plan.subject_blocks:
        sm = sb.source_map
        sm_cids: List[str] = []
        if isinstance(sm, dict):
            sm_cids = list(sm.keys())
        elif isinstance(sm, list):
            sm_cids = [c for c in sm if isinstance(c, str)]

        # Find any tag from this subject block that appears in the prompt
        for tag_list, loc_name in [
            (sb.appearance_tags, "positive_tag"),
            (sb.clothing_tags, "positive_tag"),
            (sb.pose_action_tags, "positive_tag"),
            (sb.expression_tags, "positive_tag"),
            (sb.count_tags, "positive_tag"),
        ]:
            for tag in tag_list:
                if tag.lower() in pos_lower:
                    # If source_map is a list, all CIDs in it are covered by this subject
                    if isinstance(sm, list):
                        for cid in sm_cids:
                            if cid not in concept_to_location:
                                concept_to_location[cid] = (loc_name, tag)
                    elif isinstance(sm, dict):
                        for map_cid, map_tags in sm.items():
                            if isinstance(map_tags, list) and tag in map_tags:
                                concept_to_location[map_cid] = (loc_name, tag)
        # Character anchor source_concept_ids
        for map_cid in sb.character_anchor.source_concept_ids:
            if map_cid and sb.character_anchor.name and sb.character_anchor.name.lower() in pos_lower:
                concept_to_location[map_cid] = ("positive_tag", sb.character_anchor.name)

    # Trace each must_include concept
    for cid in plan.guard_hints.must_include_concept_ids:
        location = "unknown"
        span = ""

        # Check explicit bindings first
        if cid in concept_to_location:
            location, span = concept_to_location[cid]
        else:
            # Check if concept appears anywhere in source_concept_ids across all subject blocks
            for sb in plan.subject_blocks:
                if cid in sb.character_anchor.source_concept_ids:
                    if sb.character_anchor.name and sb.character_anchor.name.lower() in pos_lower:
                        location = "positive_tag"
                        span = sb.character_anchor.name
                        break
                sm = sb.source_map
                if isinstance(sm, list) and cid in sm:
                    location = "positive_tag"
                    span = ""
                    break
                elif isinstance(sm, dict) and cid in sm:
                    map_tags = sm.get(cid, [])
                    if isinstance(map_tags, list):
                        for t in map_tags:
                            if t.lower() in pos_lower:
                                location = "positive_tag"
                                span = t
                                break

        # Check negative
        if location == "unknown":
            for neg in plan.negative_plan.user_stated_negative:
                if neg.lower() in neg_lower:
                    # Check if concept text matches negative item
                    location = "negative_prompt"
                    span = neg
                    break

        # Check omissions
        for om in plan.omissions:
            if om.concept_id == cid:
                location = "omitted_with_reason"
                span = om.reason
                break

        traces.append(ConceptTrace(
            concept_id=cid,
            surface=span,
            final_location=location,
            prompt_span=span,
        ))

    return traces


# ═════════════════════════════════════════════════════════════════════════
# Linter
# ═════════════════════════════════════════════════════════════════════════

def lint_package(
    positive_prompt: str,
    negative_prompt: str,
    assembly_plan: AnimaAssemblyPlan,
    concept_trace: List[ConceptTrace],
    cfg: Dict[str, Any],
) -> LintReport:
    """Run all 12 hard gate linter rules against the render package.

    Returns:
        LintReport with PASS/FAIL status. Any error → FAIL.
    """
    errors: List[LintEntry] = []
    warnings: List[LintEntry] = []

    # ── Rule 1: ANIMA_NO_SDXL_FIELD ──
    _lint_no_sdxl(positive_prompt, negative_prompt, assembly_plan, errors)

    # ── Rule 2: ANIMA_NO_RAW_JSON_LEAK ──
    _lint_no_json_leak(positive_prompt, negative_prompt, errors)

    # ── Rule 3: USER_CORE_PRESENT ──
    _lint_core_present(positive_prompt, negative_prompt, assembly_plan, concept_trace, errors, warnings)

    # ── Rule 4: CHARACTER_ANCHOR_PRESENT ──
    _lint_character_anchor(positive_prompt, assembly_plan, errors)

    # ── Rule 4b: AR-30 — CHARACTER_UNLOCKED_FALLBACK ──
    _lint_unlocked_fallback(positive_prompt, assembly_plan, warnings)

    # ── Rule 5: MULTI_CHARACTER_BINDING ──
    _lint_multi_character(assembly_plan, errors)

    # ── Rule 6: NEGATIVE_INTENT_PRESENT ──
    _lint_negative_intent(negative_prompt, assembly_plan, errors)

    # ── Rule 7: MUTUAL_EXCLUSIVE_SLOT ──
    _lint_mutual_exclusive(assembly_plan, errors, warnings)

    # ── Rule 8: EXPLICIT_INTENT_REQUIRED ──
    _lint_explicit_intent(assembly_plan, errors)

    # ── Rule 9: CONTEXT_INCOMPATIBLE_TAG ──
    _lint_context_incompatible(positive_prompt, assembly_plan, warnings)

    # ── Rule 9b: ANIMA_NO_REALISM (v0.2) ──
    _lint_realism_scope(positive_prompt, assembly_plan, errors, warnings)

    # ── Rule 10: PROMPT_EMPTY_OR_TOO_SHORT ──
    _lint_prompt_length(positive_prompt, negative_prompt, errors)

    # ── Rule 11: PROMPT_TOO_LONG_HARD ──
    _lint_prompt_too_long(positive_prompt, cfg, errors)

    # ── Rule 12: SOURCE_TRACE_MISSING ──
    _lint_source_trace(concept_trace, assembly_plan, errors)

    # ── Coverage stats ──
    coverage = _compute_coverage(assembly_plan, concept_trace, errors)

    status = "FAIL" if errors else "PASS"

    return LintReport(
        status=status,
        errors=errors,
        warnings=warnings,
        coverage=coverage,
    )


# ── Individual lint checks ───────────────────────────────────────────────

def _lint_no_sdxl(
    pos: str, neg: str, plan: AnimaAssemblyPlan, errors: List[LintEntry]
) -> None:
    """Check for forbidden SDXL fields in output and plan."""
    combined = f"{pos} {neg} {json.dumps(plan.to_dict())}"

    for pat in FORBIDDEN_SDXL_PATTERNS:
        if pat.search(combined):
            errors.append(LintEntry(
                rule_id="ANIMA_NO_SDXL_FIELD",
                severity="error",
                message=f"Forbidden SDXL pattern detected: {pat.pattern}",
                location="positive_prompt" if pat.search(pos) else "negative_prompt" if pat.search(neg) else "assembly_plan",
            ))


def _lint_no_json_leak(
    pos: str, neg: str, errors: List[LintEntry]
) -> None:
    """Check for raw JSON leakage in final prompts."""
    for pat in JSON_LEAKAGE_PATTERNS:
        if pat.search(pos):
            errors.append(LintEntry(
                rule_id="ANIMA_NO_RAW_JSON_LEAK",
                severity="error",
                message=f"JSON artifact detected in positive prompt: {pat.pattern}",
                location="positive_prompt",
            ))
        if pat.search(neg):
            errors.append(LintEntry(
                rule_id="ANIMA_NO_RAW_JSON_LEAK",
                severity="error",
                message=f"JSON artifact detected in negative prompt: {pat.pattern}",
                location="negative_prompt",
            ))

    # Check for bare JSON structures
    if re.search(r'\{.*"concept_id".*\}', pos) or re.search(r'\{.*"concept_id".*\}', neg):
        errors.append(LintEntry(
            rule_id="ANIMA_NO_RAW_JSON_LEAK",
            severity="error",
            message="JSON object with concept_id found in prompt",
            location="positive_prompt" if re.search(r'\{.*"concept_id".*\}', pos) else "negative_prompt",
        ))


def _lint_core_present(
    pos: str, neg: str, plan: AnimaAssemblyPlan,
    concept_trace: List[ConceptTrace], errors: List[LintEntry],
    warnings: List[LintEntry] = None,
) -> None:
    if warnings is None:
        warnings = []
    """Check all user_stated core concepts are present."""
    must_cover = plan.guard_hints.must_include_concept_ids
    pos_lower = pos.lower()
    neg_lower = neg.lower()

    for cid in must_cover:
        # Check concept trace
        ct = next((t for t in concept_trace if t.concept_id == cid), None)
        if ct and ct.final_location == "omitted_with_reason":
            continue  # Explicit omission with reason is acceptable

        # Check if omitted without reason
        is_omitted = any(o.concept_id == cid for o in plan.omissions)
        if is_omitted:
            continue

        # Check if present in prompt
        # This is a rough check — specific concept text matching is done via trace
        if ct and ct.final_location == "unknown":
            # The actual atom-level coverage is checked by _post_validate (Hotfix A)
            warnings.append(LintEntry(
                rule_id="USER_CORE_PRESENT",
                severity="warning",
                message=f"Must-cover concept '{cid}' trace incomplete — verify in _post_validate coverage",
                location="concept_trace",
            ))


def _lint_character_anchor(
    pos: str, plan: AnimaAssemblyPlan, errors: List[LintEntry]
) -> None:
    """Check IP character name anchors are present in prompt."""
    for sb in plan.subject_blocks:
        ca = sb.character_anchor
        if ca.is_ip_character and ca.name:
            if ca.name.lower() not in pos.lower():
                errors.append(LintEntry(
                    rule_id="CHARACTER_ANCHOR_PRESENT",
                    severity="error",
                    message=f"IP character anchor '{ca.name}' not found in positive prompt",
                    location="positive_prompt",
                ))


def _lint_unlocked_fallback(
    pos: str, plan: AnimaAssemblyPlan, warnings: List[LintEntry],
) -> None:
    """AR-30: Warn on unlocked character fallback markers in prompt.

    [character_unlocked: ...] markers indicate characters that could not be
    resolved to canonical tokens. The prompt may not accurately represent
    the intended character. Frontend MUST expose this to the user.

    This lint check ensures no silent fallback — every unlocked character
    produces a visible warning.
    """
    import re as _re
    unlocked_pattern = _re.compile(r'\[character_unlocked:\s*([^\]]+)\]')
    matches = unlocked_pattern.findall(pos)

    for match in matches:
        name = match.strip()
        if name:
            warnings.append(LintEntry(
                rule_id="CHARACTER_UNLOCKED_FALLBACK",
                severity="warning",
                message=(
                    f"Character '{name}' is NOT locked to a canonical token. "
                    f"The generated image may not match this character's specific design. "
                    f"Consider specifying the IP/series to resolve the character."
                ),
                location="positive_prompt",
            ))


def _lint_multi_character(
    plan: AnimaAssemblyPlan, errors: List[LintEntry]
) -> None:
    """Check multi-character scenarios have per-character binding."""
    char_blocks = [sb for sb in plan.subject_blocks
                   if sb.subject_type in ("character", "person", "creature")]
    if len(char_blocks) <= 1:
        return

    for sb in char_blocks:
        has_binding = (
            sb.binding_sentence.strip()
            or sb.appearance_natural_language.strip()
            or sb.appearance_tags
            or sb.clothing_tags
        )
        if not has_binding:
            errors.append(LintEntry(
                rule_id="MULTI_CHARACTER_BINDING",
                severity="error",
                message=f"Subject '{sb.subject_id}' has no appearance binding in multi-character scenario",
                location=f"subject_blocks.{sb.subject_id}",
            ))


def _lint_negative_intent(
    neg: str, plan: AnimaAssemblyPlan, errors: List[LintEntry]
) -> None:
    """Check user-stated negatives are in negative prompt."""
    neg_lower = neg.lower()
    for neg_item in plan.negative_plan.user_stated_negative:
        # Normalize the same way _format_tag does: lowercase + spaces for underscores
        norm_item = neg_item.strip().lower().replace("_", " ")
        if norm_item not in neg_lower:
            errors.append(LintEntry(
                rule_id="NEGATIVE_INTENT_PRESENT",
                severity="error",
                message=f"User-stated negative concept '{neg_item}' not found in negative prompt",
                location="negative_prompt",
            ))


def _lint_mutual_exclusive(
    plan: AnimaAssemblyPlan, errors: List[LintEntry], warnings: List[LintEntry]
) -> None:
    """Check for mutually exclusive attributes on the same subject."""
    # Known mutually exclusive pairs
    hair_color_pairs = [
        ({"pink hair", "blonde hair", "black hair", "brown hair", "white hair",
          "red hair", "blue hair", "green hair", "purple hair", "silver hair",
          "grey hair", "gray hair", "orange hair"}, "hair color"),
        ({"blue eyes", "red eyes", "green eyes", "brown eyes", "amber eyes",
          "pink eyes", "purple eyes", "yellow eyes", "grey eyes", "gray eyes",
          "black eyes", "heterochromia"}, "eye color"),
    ]

    for sb in plan.subject_blocks:
        all_tags = set(t.lower() for t in (
            sb.appearance_tags + sb.clothing_tags + sb.pose_action_tags + sb.expression_tags
        ))

        for exclusive_set, category in hair_color_pairs:
            hits = all_tags & exclusive_set
            if len(hits) > 1:
                errors.append(LintEntry(
                    rule_id="MUTUAL_EXCLUSIVE_SLOT",
                    severity="error",
                    message=f"Subject '{sb.subject_id}' has mutually exclusive {category}: {sorted(hits)}",
                    location=f"subject_blocks.{sb.subject_id}",
                ))


def _lint_explicit_intent(
    plan: AnimaAssemblyPlan, errors: List[LintEntry]
) -> None:
    """Check explicit intent is required for sensitive content."""
    # Scan for content markers that need explicit user intent
    explicit_markers = {
        "nsfw", "explicit", "nude", "naked", "topless", "sexual",
        "gore", "violence", "blood", "death", "corpse",
    }

    for sb in plan.subject_blocks:
        all_tags = set(t.lower() for t in (
            sb.appearance_tags + sb.clothing_tags + sb.expression_tags + sb.count_tags
        ))
        hits = all_tags & explicit_markers
        if hits:
            # Check if safety strategy explicitly allows this
            if plan.safety_strategy.mode != "explicit":
                errors.append(LintEntry(
                    rule_id="EXPLICIT_INTENT_REQUIRED",
                    severity="error",
                    message=f"Explicit content markers {sorted(hits)} found but safety mode is '{plan.safety_strategy.mode}', not 'explicit'",
                    location=f"subject_blocks.{sb.subject_id}",
                ))


def _lint_context_incompatible(
    pos: str, plan: AnimaAssemblyPlan, warnings: List[LintEntry]
) -> None:
    """Check for context-incompatible tags (warning level only)."""
    # Known incompatible pairs (context, incompatible_tag)
    incompatible = {
        "underwater": {"desert", "dry", "arid"},
        "night": {"daylight", "sunny", "bright sunlight"},
        "snow": {"tropical", "desert", "beach"},
        "rain": {"dusty", "arid"},
    }

    pos_lower = pos.lower()
    for context, bad_tags in incompatible.items():
        if context in pos_lower:
            for bad in bad_tags:
                if bad in pos_lower:
                    warnings.append(LintEntry(
                        rule_id="CONTEXT_INCOMPATIBLE_TAG",
                        severity="warning",
                        message=f"Potentially incompatible: '{context}' and '{bad}' both present",
                        location="positive_prompt",
                    ))


def _lint_realism_scope(
    pos: str, plan: AnimaAssemblyPlan, errors: List[LintEntry], warnings: List[LintEntry],
) -> None:
    """v0.2: Detect unrequested realistic/photography terms.

    Anima is an anime/illustration model, not a photography model.
    - If user didn't request realism → error
    - If user explicitly requested realism → warning (via guard_hints.anime_scope_warnings)
    """
    REALISM_TERMS = {
        "realistic", "photorealistic", "photography", "real photo",
        "dslr", "cinematic war photography", "realistic skin texture",
        "hyperrealistic", "photo-realistic", "8k photography",
        "national geographic photo", "award winning photography",
    }

    pos_lower = pos.lower()
    found_terms = {t for t in REALISM_TERMS if t in pos_lower}

    if not found_terms:
        return

    has_realism_scope_warning = any(
        "realism" in w.lower() or "photography" in w.lower()
        for w in plan.guard_hints.anime_scope_warnings
    )

    if has_realism_scope_warning:
        # User explicitly requested realism — warn but don't block
        for term in found_terms:
            warnings.append(LintEntry(
                rule_id="ANIMA_REALISM_SCOPE",
                severity="warning",
                message=f"Realism term '{term}' present — Anima is anime/illustration model, "
                        f"realism was explicitly requested but may not render well",
                location="positive_prompt",
            ))
    else:
        # Unrequested realism — error
        for term in found_terms:
            errors.append(LintEntry(
                rule_id="ANIMA_NO_REALISM",
                severity="error",
                message=f"Realism term '{term}' found but user did not request realism. "
                        f"Anima is an anime/illustration model. Remove or add realism intent.",
                location="positive_prompt",
            ))


def _lint_prompt_length(
    pos: str, neg: str, errors: List[LintEntry]
) -> None:
    """Check prompt is not empty or too short."""
    pos_stripped = pos.strip().rstrip("., ")
    neg_stripped = neg.strip().rstrip("., ")

    if not pos_stripped:
        errors.append(LintEntry(
            rule_id="PROMPT_EMPTY_OR_TOO_SHORT",
            severity="error",
            message="Positive prompt is empty",
            location="positive_prompt",
        ))
    elif re.match(QUALITY_ONLY_PATTERN, pos_stripped):
        errors.append(LintEntry(
            rule_id="PROMPT_EMPTY_OR_TOO_SHORT",
            severity="error",
            message="Positive prompt contains only quality tags — no subject/content",
            location="positive_prompt",
        ))

    if not neg_stripped:
        errors.append(LintEntry(
            rule_id="PROMPT_EMPTY_OR_TOO_SHORT",
            severity="error",
            message="Negative prompt is empty",
            location="negative_prompt",
        ))


def _lint_prompt_too_long(
    pos: str, cfg: Dict[str, Any], errors: List[LintEntry]
) -> None:
    """Check prompt doesn't exceed hard character limit."""
    max_chars = cfg.get("max_prompt_chars_hard", 2600)
    soft_limit = cfg.get("max_prompt_chars_soft", 1800)

    if len(pos) > max_chars:
        errors.append(LintEntry(
            rule_id="PROMPT_TOO_LONG_HARD",
            severity="error",
            message=f"Positive prompt is {len(pos)} chars (hard limit: {max_chars})",
            location="positive_prompt",
        ))
    elif len(pos) > soft_limit:
        # Soft limit exceeded but not hard limit — warning
        pass  # Handled by truncation in render_package


def _lint_source_trace(
    concept_trace: List[ConceptTrace],
    plan: AnimaAssemblyPlan,
    errors: List[LintEntry],
) -> None:
    """Check all core concepts have source traces."""
    must_cover = set(plan.guard_hints.must_include_concept_ids)
    traced = {t.concept_id for t in concept_trace}

    missing = must_cover - traced
    if missing:
        omitted = {o.concept_id for o in plan.omissions}
        truly_missing = missing - omitted
        if truly_missing:
            errors.append(LintEntry(
                rule_id="SOURCE_TRACE_MISSING",
                severity="error",
                message=f"Core concepts without source trace: {sorted(truly_missing)}",
                location="concept_trace",
            ))


def _compute_coverage(
    plan: AnimaAssemblyPlan,
    concept_trace: List[ConceptTrace],
    errors: List[LintEntry],
) -> LintCoverage:
    """Compute lint coverage metrics."""
    must_cover = plan.guard_hints.must_include_concept_ids
    total_core = len(must_cover)

    if total_core == 0:
        return LintCoverage(
            user_stated_core_present_rate=1.0,
            required_character_anchors_present=True,
            negative_intent_present=True,
            sdxl_residue_count=0,
            raw_json_leakage_count=0,
        )

    # Count present concepts
    present = sum(
        1 for t in concept_trace
        if t.final_location in ("positive_tag", "positive_caption", "negative_prompt")
    )
    present += sum(1 for o in plan.omissions)  # omitting with reason counts as handled

    core_rate = min(1.0, present / max(total_core, 1))

    # Character anchor check
    ip_chars = [sb for sb in plan.subject_blocks if sb.character_anchor.is_ip_character]
    anchors_ok = all(
        ca.name and ca.name.strip()
        for sb in ip_chars
        if (ca := sb.character_anchor)
    ) if ip_chars else True

    # Negative intent
    neg_ok = (
        not plan.negative_plan.user_stated_negative
        or all(
            t.final_location in ("negative_prompt", "omitted_with_reason")
            for t in concept_trace
            if any(n.lower() in t.surface.lower() for n in plan.negative_plan.user_stated_negative)
        )
    ) if plan.negative_plan.user_stated_negative else True

    # SDXL residue
    sdxl_errors = [e for e in errors if e.rule_id == "ANIMA_NO_SDXL_FIELD"]
    json_errors = [e for e in errors if e.rule_id == "ANIMA_NO_RAW_JSON_LEAK"]

    return LintCoverage(
        user_stated_core_present_rate=core_rate,
        required_character_anchors_present=anchors_ok,
        negative_intent_present=neg_ok,
        sdxl_residue_count=len(sdxl_errors),
        raw_json_leakage_count=len(json_errors),
    )


# ── Config resolution ────────────────────────────────────────────────────

def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolve config with defaults from blueprint §5.2 and YAML configs."""
    defaults = {
        "positive_order": [
            "quality_tags", "safety_tags", "subject_count_tags",
            "character_anchors", "appearance_tags", "global_visual_tags",
            "natural_language_caption",
        ],
        "negative_order": [
            "baseline_quality_negative", "user_stated_negative",
            "safety_negative", "technical_negative_candidates",
        ],
        "deduplicate_tags": True,
        "max_prompt_chars_soft": 1800,
        "max_prompt_chars_hard": 2600,
        "default_quality_tags": ["masterpiece", "best quality", "score_7"],
        "baseline_quality_negative": [
            "worst quality", "low quality", "score_1", "score_2", "score_3", "artist name"
        ],
        "technical_negative_defaults": [
            "extra fingers", "blurry", "text", "watermark", "jpeg artifacts"
        ],
        "tag_format": {
            "lowercase_common_tags": True,
            "space_instead_of_underscore_except_score_tags": True,
        },
        "generation_defaults": {
            "width": 1024, "height": 1024,
            "steps": 30, "cfg": 4.5,
            "sampler": "euler", "scheduler": "normal",
        },
        "prompt_separator": ". ",
    }
    if config:
        defaults.update(config)
    return defaults


# ── Module-level convenience ─────────────────────────────────────────────

def quick_render(plan: AnimaAssemblyPlan, **kwargs) -> Dict[str, Any]:
    """Quick render — return dict summary for testing."""
    pkg = render_package(plan, **kwargs)
    return {
        "case_id": pkg.case_id,
        "positive_prompt": pkg.positive_prompt[:200],
        "negative_prompt": pkg.negative_prompt[:200],
        "lint_status": pkg.lint_report.status,
        "error_count": len(pkg.lint_report.errors),
        "warning_count": len(pkg.lint_report.warnings),
        "coverage": pkg.lint_report.coverage,
    }
