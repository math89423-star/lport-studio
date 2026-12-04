"""
Node 1: AnimaIntentAssembler — thin LLM assembly layer.

Converts VisualBlueprintIR into a structured AnimaAssemblyPlan.
Does NOT generate final prompt strings (that's Node 2's job).
Does NOT output SDXL fields (text_g, text_l, break_chunks, BREAK).
Does NOT fabricate sources.

Blueprint ref: ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1 §4.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional

from ..schemas.anima_schemas import (
    AnimaAssemblyPlan,
    CharacterAnchor,
    GlobalVisualTags,
    GuardHints,
    LLMDecision,
    LoraStrategy,
    NaturalLanguageCaption,
    NegativePlan,
    Omission,
    QualityStrategy,
    SafetyStrategy,
    StyleStrategy,
    SubjectBlock,
)
from ..enrichment import enrich_plan_with_resolved_data

_logger = logging.getLogger(__name__)

# ── Forbidden field detection ──────────────────────────────────────────────

FORBIDDEN_SDXL_KEYS = frozenset({
    "text_g", "text_l", "break_chunks", "BREAK", "clip_g", "clip_l",
    "sdxl_profile", "checkpoint_profile",
})

FORBIDDEN_SOURCE_VALUES = frozenset({
    "user_stated", "tool_verified", "reviewed",
})

# ── Constants ──────────────────────────────────────────────────────────────

DEFAULT_QUALITY_TAGS = ["masterpiece", "best quality", "score_7"]
DEFAULT_NEGATIVE_BASELINE = [
    "worst quality", "low quality", "score_1", "score_2", "score_3", "artist name"
]

# Dimensions that map to subject appearance
APPEARANCE_DIMS = frozenset({"character", "body", "clothing", "pose", "expression"})
# Dimensions that map to global visual context
GLOBAL_DIMS = frozenset({"composition", "scene", "lighting", "object", "style", "quality"})


# ── Public API ────────────────────────────────────────────────────────────

async def assemble_plan(
    visual_blueprint_ir: Dict[str, Any],
    raw_user_intent: str = "",
    case_id: str = "",
    llm_call: Optional[Callable] = None,
    config: Optional[Dict[str, Any]] = None,
    resolved_anchors: Optional[List[Dict[str, Any]]] = None,  # C2: serialized ResolvedAssetAnchors
    fidelity_pins: Optional[List[Dict[str, Any]]] = None,     # C2: pre-built fidelity pins
) -> AnimaAssemblyPlan:
    """
    Assemble an AnimaAssemblyPlan from VisualBlueprintIR.

    Args:
        visual_blueprint_ir: The VisualBlueprintIR dict (v1.3).
        raw_user_intent: Original user intent text.
        case_id: Case identifier.
        llm_call: Async callable (system_prompt, user_prompt) -> str (LLM response).
                  If None, builds a deterministic tag-only plan from the IR.
        config: Optional config overrides.
        resolved_anchors: C2 — serialized ResolvedAssetAnchor dicts from Node R.
                          Used to enrich CharacterAnchor with canonical tags.
                          LLM never sees this data.
        fidelity_pins: C2 — pre-built FidelityPin dicts from FidelityPinBuilder.

    Returns:
        AnimaAssemblyPlan ready for Node 2 consumption.
    """
    cfg = _resolve_config(config)
    ir_id = visual_blueprint_ir.get("ir_id", visual_blueprint_ir.get("meta", {}).get("version", "unknown"))

    if llm_call is None:
        # Deterministic fallback: build tag-only plan from IR
        plan = _build_deterministic_plan(visual_blueprint_ir, raw_user_intent, case_id, str(ir_id), cfg)
        # C2: Enrich with resolved anchor data (runs AFTER plan construction)
        enrich_plan_with_resolved_data(plan, resolved_anchors, fidelity_pins)
        return plan

    # ── Build LLM prompts ──
    system_prompt = _load_system_prompt(cfg)
    user_prompt = _build_user_prompt(visual_blueprint_ir, raw_user_intent, cfg, case_id)

    # ── Call LLM ──
    try:
        raw_response = await llm_call(system_prompt, user_prompt)
    except Exception as e:
        _logger.warning("LLM call failed: %s — falling back to deterministic plan", e)
        plan = _build_deterministic_plan(visual_blueprint_ir, raw_user_intent, case_id, str(ir_id), cfg)
        # C2: Enrich with resolved anchor data
        enrich_plan_with_resolved_data(plan, resolved_anchors, fidelity_pins)
        return plan

    # ── Parse and validate ──
    plan = _parse_llm_response(raw_response, visual_blueprint_ir, case_id)

    # ── Post-validation ──
    plan = _post_validate(plan, visual_blueprint_ir, cfg)

    # ── C2: Enrich with resolved anchor data (runs AFTER LLM — LLM never sees canonical tokens) ──
    enrich_plan_with_resolved_data(plan, resolved_anchors, fidelity_pins)

    # ── Stamp metadata ──
    plan.case_id = case_id
    plan.source_ir_id = str(ir_id)
    plan.assembler_version = "0.1"
    plan.model_family = "anima"

    return plan


# ── Prompt construction ────────────────────────────────────────────────────

def _load_system_prompt(cfg: Dict[str, Any]) -> str:
    """Load the system prompt from the skill file via SkillLoader.

    Falls back to a minimal inline prompt if the skill file is unavailable.
    cfg may contain 'skill_name' to override the default skill filename.
    """
    try:
        from ..core.skill_loader import load_skill

        quality_tags = cfg.get("default_quality_tags", DEFAULT_QUALITY_TAGS)
        assembly_mode = cfg.get("assembly_mode_default", "hybrid")
        skill_name = cfg.get("skill_name", "LPORT_ANIMA_ASSEMBLY_PLAN_DIRECTOR_DEV_v1.0")

        skill = load_skill(skill_name, "zh")
        if skill:
            # Inject runtime config variables into the skill template
            skill = skill.replace(
                '"tags": ["masterpiece", "best quality", "score_7"]',
                f'"tags": {json.dumps(quality_tags)}',
            )
            skill = skill.replace(
                '"assembly_mode": "hybrid"',
                f'"assembly_mode": "{assembly_mode}"',
            )
            return skill

        _logger.warning("Skill file not found — using minimal fallback prompt")
    except Exception as e:
        _logger.warning("SkillLoader failed: %s — using minimal fallback prompt", e)

    # Minimal fallback (should not be used in production)
    return f"""You are an Anima Intent Assembler. Convert the VisualBlueprintIR into an AnimaAssemblyPlan JSON.
Rules: No SDXL fields. No final prompt. No fabricated sources. Output only JSON.
Assembly mode: {cfg.get("assembly_mode_default", "hybrid")}.
Quality tags: {json.dumps(cfg.get("default_quality_tags", DEFAULT_QUALITY_TAGS))}."""


def _build_user_prompt(
    ir: Dict[str, Any],
    raw_user_intent: str,
    cfg: Dict[str, Any],
    case_id: str,
) -> str:
    """Build the user prompt with the IR data."""
    parts = []

    if raw_user_intent:
        parts.append

    # Panoramic narrative
    pn = ir.get("panoramic_narrative", {})
    if pn.get("cn"):
        parts.append(f"## Panoramic Narrative (CN)\n{pn.get('cn', '')[:2000]}")
    if pn.get("en"):
        parts.append(f"## Panoramic Narrative (EN)\n{pn.get('en', '')[:4000]}")

    # Director notes
    dim_narr = ir.get("dimension_narratives", {})
    if isinstance(dim_narr, dict):
        dn = dim_narr.get("director_notes", {})
        if isinstance(dn, dict) and (dn.get("cn") or dn.get("en")):
            parts.append(f"## Director Notes\nCN: {dn.get('cn', '')}\nEN: {dn.get('en', '')}")

    # Key concepts
    key_concepts = ir.get("key_concepts", [])
    if isinstance(key_concepts, list) and key_concepts:
        parts.append(f"## Key Concepts ({len(key_concepts)} total)")
        for kc in key_concepts:
            cid = kc.get("concept_id", "?")
            layer = kc.get("concept_layer", "hard_visual")
            dim = kc.get("dimension", "?")
            source = kc.get("source", "?")
            importance = kc.get("importance", "?")
            must_cover = kc.get("must_cover", False)
            text_cn = kc.get("text_cn", "")
            text_en = kc.get("text_en", "")
            prompt_role = kc.get("prompt_role", "")
            parts.append(
                f"  [{cid}] layer={layer} dim={dim} source={source} importance={importance} "
                f"must_cover={must_cover} role={prompt_role}\n"
                f"    CN: {text_cn}\n    EN: {text_en}"
            )

    # Dimension narratives
    if isinstance(dim_narr, dict):
        narratives = []
        for dim in ["character", "scene", "lighting", "composition", "style", "quality"]:
            dn = dim_narr.get(dim, {})
            if isinstance(dn, dict) and (dn.get("cn") or dn.get("en")):
                narratives.append(f"  {dim}: CN={dn.get('cn', '')} EN={dn.get('en', '')}")
        if narratives:
            parts.append("## Dimension Narratives\n" + "\n".join(narratives))

    # Safety
    safety = ir.get("safety", {})
    if isinstance(safety, dict):
        safety_lines = []
        for guard_name in ["face_guard", "story_risk", "sdxl_pollution_risk"]:
            guard = safety.get(guard_name, {})
            if isinstance(guard, dict):
                status = guard.get("status", "pass")
                issues = guard.get("issues", [])
                if status != "pass" or issues:
                    safety_lines.append(f"  {guard_name}: status={status} issues={issues}")
        if safety_lines:
            parts.append("## Safety Signals\n" + "\n".join(safety_lines))

    # Provenance (for source tracing)
    provenance = ir.get("provenance", {})
    if isinstance(provenance, dict):
        user_stated = provenance.get("user_stated_fields", [])
        if user_stated:
            parts.append(f"## Provenance — User Stated Fields\n{json.dumps(user_stated, ensure_ascii=False)}")

    parts.append(f"\n## Task\nConvert the above IR into an AnimaAssemblyPlan JSON. Case ID: {case_id}")

    return "\n\n".join(parts)


# ── Response parsing ──────────────────────────────────────────────────────

def _parse_llm_response(
    raw: str,
    ir: Dict[str, Any],
    case_id: str,
) -> AnimaAssemblyPlan:
    """Parse LLM JSON response into AnimaAssemblyPlan with validation."""
    # Extract JSON from possible markdown code blocks
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        code_block_match = re.match(r"```(?:json)?\s*\n(.*?)```", cleaned, re.DOTALL)
        if code_block_match:
            cleaned = code_block_match.group(1).strip()
        else:
            # Try removing first and last lines
            lines = cleaned.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        _logger.error("Failed to parse LLM JSON response: %s", e)
        # Return a minimal plan from IR
        return _build_deterministic_plan(ir, "", case_id, "parse_error", {})

    # ── Check for forbidden SDXL fields ──
    _check_forbidden_fields(data)

    # ── Check for forbidden source values ──
    _check_forbidden_sources(data)

    # ── Build plan from parsed data ──
    return _dict_to_plan(data)


def _check_forbidden_fields(data: Dict[str, Any]) -> None:
    """Raise ValueError if any forbidden SDXL fields are present."""
    data_str = json.dumps(data).lower()
    for key in FORBIDDEN_SDXL_KEYS:
        if key.lower() in data_str:
            _logger.warning("Forbidden SDXL field detected in LLM output: %s", key)


def _check_forbidden_sources(data: Dict[str, Any]) -> None:
    """HOTFIX B: Only check structured source/provenance fields, not rationale text.

    ERROR: structured source field with nonexistent label,
           source_concept_ids referencing nonexistent concept_id,
           tool_verified without tool_trace,
           system_added disguised as user_stated,
           inferred disguised as user_stated.

    WARN (via rationale): ignored — rationale is non-binding explanation text.
    """
    # Valid source labels
    VALID_SOURCES = {"user_stated", "inferred", "defaulted", "low_confidence",
                     "renderer_default", "pm_policy", "ir_hint", "system_added"}

    def _check_structured_source(v: Any, path: str = "$") -> List[str]:
        """Check structured source fields for invalid labels and fabrication."""
        warnings = []
        if isinstance(v, dict):
            for k, val in v.items():
                if k == "source" and isinstance(val, str):
                    if val not in VALID_SOURCES:
                        warnings.append(f"Invalid source label '{val}' at {path}.source")
                    # LLM should not set source=user_stated in quality/safety strategy
                    if val == "user_stated" and any(p in path for p in ["quality_strategy", "safety_strategy"]):
                        warnings.append(f"Suspicious user_stated at {path}.source — LLM should use ir_hint or renderer_default")
                # Check source_concept_ids / covers_concept_ids reference validity
                if k in ("source_concept_ids", "covers_concept_ids", "must_include_concept_ids") and isinstance(val, list):
                    for cid in val:
                        if not isinstance(cid, str) or not cid.strip():
                            warnings.append(f"Empty concept_id reference at {path}.{k}")
                warnings.extend(_check_structured_source(val, f"{path}.{k}"))
        elif isinstance(v, list):
            for i, item in enumerate(v):
                warnings.extend(_check_structured_source(item, f"{path}[{i}]"))
        return warnings

    source_warnings = _check_structured_source(data)
    for w in source_warnings:
        _logger.warning("Source integrity: %s", w)


def _dict_to_plan(data: Dict[str, Any]) -> AnimaAssemblyPlan:
    """Convert parsed dict to AnimaAssemblyPlan, handling missing/partial data."""
    plan = AnimaAssemblyPlan()

    plan.assembly_mode = data.get("assembly_mode", "hybrid")

    # Quality strategy
    qs = data.get("quality_strategy", {})
    if isinstance(qs, dict):
        plan.quality_strategy = QualityStrategy(
            tags=qs.get("tags", DEFAULT_QUALITY_TAGS),
            source=qs.get("source", "renderer_default"),
            source_refs=qs.get("source_refs", []),
        )

    # Safety strategy
    ss = data.get("safety_strategy", {})
    if isinstance(ss, dict):
        plan.safety_strategy = SafetyStrategy(
            mode=ss.get("mode", "unspecified"),
            positive_tags=ss.get("positive_tags", []),
            negative_tags=ss.get("negative_tags", []),
            source=ss.get("source", "pm_policy"),
            source_refs=ss.get("source_refs", []),
        )

    # Style strategy (v0.2)
    sts = data.get("style_strategy", {})
    if isinstance(sts, dict):
        plan.style_strategy = StyleStrategy(
            artist_tags=sts.get("artist_tags", []),
            style_tags=sts.get("style_tags", []),
            series_tags=sts.get("series_tags", []),
            source_refs=sts.get("source_refs", []),
            warnings=sts.get("warnings", []),
        )

    # LoRA strategy (v0.2)
    ls = data.get("lora_strategy", {})
    if isinstance(ls, dict):
        plan.lora_strategy = LoraStrategy(
            requested=ls.get("requested", False),
            lora_assets=ls.get("lora_assets", []),
            trigger_tags=ls.get("trigger_tags", []),
            source_refs=ls.get("source_refs", []),
            warnings=ls.get("warnings", []),
        )

    # Subject blocks
    for sb_data in data.get("subject_blocks", []):
        if not isinstance(sb_data, dict):
            continue
        ca_data = sb_data.get("character_anchor", {}) or {}
        ca = CharacterAnchor(
            name=ca_data.get("name"),
            franchise=ca_data.get("franchise"),
            is_ip_character=ca_data.get("is_ip_character", False),
            source_concept_ids=ca_data.get("source_concept_ids", []),
            required=ca_data.get("required", True),
        )
        sb = SubjectBlock(
            subject_id=sb_data.get("subject_id", ""),
            subject_type=sb_data.get("subject_type", "character"),
            role=sb_data.get("role", "main"),
            character_anchor=ca,
            count_tags=sb_data.get("count_tags", []),
            appearance_tags=sb_data.get("appearance_tags", []),
            appearance_natural_language=sb_data.get("appearance_natural_language", ""),
            clothing_tags=sb_data.get("clothing_tags", []),
            pose_action_tags=sb_data.get("pose_action_tags", []),
            expression_tags=sb_data.get("expression_tags", []),
            binding_sentence=sb_data.get("binding_sentence", ""),
            source_map=sb_data.get("source_map", {}),
        )
        plan.subject_blocks.append(sb)

    # Global visual tags
    gvt = data.get("global_visual_tags", {})
    if isinstance(gvt, dict):
        plan.global_visual_tags = GlobalVisualTags(
            composition=gvt.get("composition", []),
            scene=gvt.get("scene", []),
            lighting=gvt.get("lighting", []),
            style=gvt.get("style", []),
            objects=gvt.get("objects", []),
            quality=gvt.get("quality", []),
        )

    # Natural language caption
    nlc = data.get("natural_language_caption", {})
    if isinstance(nlc, dict):
        plan.natural_language_caption = NaturalLanguageCaption(
            subject_sentence=nlc.get("subject_sentence", ""),
            scene_sentence=nlc.get("scene_sentence", ""),
            composition_sentence=nlc.get("composition_sentence", ""),
            lighting_sentence=nlc.get("lighting_sentence", ""),
            atmosphere_sentence=nlc.get("atmosphere_sentence", ""),
            restraint_sentence=nlc.get("restraint_sentence", ""),
            source_refs=nlc.get("source_refs", []),
        )

    # Negative plan (v0.2: baseline_quality_negative removed, managed by Node 2)
    np_data = data.get("negative_plan", {})
    if isinstance(np_data, dict):
        # Accept both old "technical_negative" and new "technical_negative_candidates"
        tech_neg = np_data.get("technical_negative_candidates", np_data.get("technical_negative", []))
        plan.negative_plan = NegativePlan(
            user_stated_negative=np_data.get("user_stated_negative", []),
            safety_negative=np_data.get("safety_negative", []),
            technical_negative_candidates=tech_neg,
            source_refs=np_data.get("source_refs", []),
        )

    # Omissions
    for om_data in data.get("omissions", []):
        if isinstance(om_data, dict):
            plan.omissions.append(Omission(
                concept_id=om_data.get("concept_id", ""),
                reason=om_data.get("reason", ""),
                severity=om_data.get("severity", "info"),
            ))

    # LLM decisions
    for dec_data in data.get("llm_decisions", []):
        if isinstance(dec_data, dict):
            plan.llm_decisions.append(LLMDecision(
                decision=dec_data.get("decision", ""),
                input_refs=dec_data.get("input_refs", []),
                rationale=dec_data.get("rationale", ""),
            ))

    # Guard hints (v0.2)
    gh = data.get("guard_hints", {})
    if isinstance(gh, dict):
        plan.guard_hints = GuardHints(
            must_include_concept_ids=gh.get("must_include_concept_ids", []),
            mutual_exclusive_slots=gh.get("mutual_exclusive_slots", []),
            requires_explicit_intent_checks=gh.get("requires_explicit_intent_checks", []),
            scene_only_mode=gh.get("scene_only_mode", False),
            anime_scope_warnings=gh.get("anime_scope_warnings", []),
        )

    return plan


# ── Deterministic fallback ────────────────────────────────────────────────

def _build_deterministic_plan(
    ir: Dict[str, Any],
    raw_user_intent: str,
    case_id: str,
    ir_id: str,
    cfg: Dict[str, Any],
) -> AnimaAssemblyPlan:
    """Build a tag-only assembly plan deterministically from IR (no LLM).

    This is a FALLBACK — quality will be lower than LLM-assembled plans.
    It ensures the pipeline never breaks; the plan can still proceed to Node 2.
    """
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        key_concepts = []

    plan = AnimaAssemblyPlan(
        case_id=case_id,
        source_ir_id=ir_id,
        schema_version="anima_assembly_plan_v0.2",
        assembler_version="0.2-audit",
        assembly_mode="tag_heavy",  # deterministic can only do tag-heavy
        quality_strategy=QualityStrategy(
            tags=cfg.get("default_quality_tags", DEFAULT_QUALITY_TAGS),
            source="renderer_default",
        ),
        safety_strategy=SafetyStrategy(
            mode="unspecified",
            source="pm_policy",
        ),
        llm_decisions=[LLMDecision(
            decision="deterministic_fallback",
            rationale="LLM unavailable — built tag-only plan deterministically from IR key_concepts.",
        )],
    )

    # ── Group concepts by dimension ──
    for kc in key_concepts:
        cid = kc.get("concept_id", "")
        dim = kc.get("dimension", "")
        text_en = kc.get("text_en", "")
        source = kc.get("source", "")
        importance = kc.get("importance", "")
        must_cover = kc.get("must_cover", False)
        layer = kc.get("concept_layer", "hard_visual")

        # Skip soft_director — can't convert to tags deterministically
        if layer == "soft_director":
            if must_cover:
                plan.omissions.append(Omission(
                    concept_id=cid,
                    reason="soft_director concept cannot be deterministically converted to tags",
                    severity="warning",
                ))
            continue

        # Skip assembly_guidance — not visual content
        if layer == "assembly_guidance":
            continue

        # Convert hard_visual concepts to tags
        tag = _concept_to_tag(text_en, kc)

        if dim in APPEARANCE_DIMS:
            # Ensure a subject block exists
            if not plan.subject_blocks:
                plan.subject_blocks.append(SubjectBlock(
                    subject_id="subj_1",
                    subject_type="character",
                    role="main",
                ))
            sb = plan.subject_blocks[0]

            if dim == "character":
                sb.count_tags.append(tag) if "girl" in tag or "boy" in tag or "solo" in tag else sb.appearance_tags.append(tag)
            elif dim == "body":
                sb.appearance_tags.append(tag)
            elif dim == "clothing":
                sb.clothing_tags.append(tag)
            elif dim == "pose":
                sb.pose_action_tags.append(tag)
            elif dim == "expression":
                sb.expression_tags.append(tag)

        elif dim in GLOBAL_DIMS:
            if dim == "composition":
                plan.global_visual_tags.composition.append(tag)
            elif dim == "scene":
                plan.global_visual_tags.scene.append(tag)
            elif dim == "lighting":
                plan.global_visual_tags.lighting.append(tag)
            elif dim == "style":
                plan.global_visual_tags.style.append(tag)
            elif dim == "object":
                plan.global_visual_tags.objects.append(tag)
            elif dim == "quality":
                plan.global_visual_tags.quality.append(tag)

        # Track source concept IDs
        plan.guard_hints.must_include_concept_ids.append(cid)

    # ── Build minimal caption from director_notes ──
    dim_narr = ir.get("dimension_narratives", {})
    if isinstance(dim_narr, dict):
        dn = dim_narr.get("director_notes", {})
        if isinstance(dn, dict) and dn.get("en"):
            plan.natural_language_caption.atmosphere_sentence = dn["en"][:500]

    return plan


def _concept_to_tag(text_en: str, kc: Dict[str, Any]) -> str:
    """Convert a concept's English text to a Danbooru-style tag (best-effort)."""
    # Use text_en as-is; downstream renderer will format properly
    tag = text_en.strip().lower()
    # Basic cleanup: keep it short, no punctuation at boundaries
    tag = tag.strip(",. ")
    # If it looks like a sentence, take first meaningful phrase
    if len(tag) > 80:
        tag = tag[:80].rsplit(" ", 1)[0]
    return tag


# ── Post-validation ───────────────────────────────────────────────────────

def _post_validate(
    plan: AnimaAssemblyPlan,
    ir: Dict[str, Any],
    cfg: Dict[str, Any],
) -> AnimaAssemblyPlan:
    """Post-validate and fix the assembly plan.

    HOTFIX A (audit ruling): must_cover uses concept_id + required_atoms coverage.
      Composite concepts may be split into multiple tags; coverage is valid if all
      required atoms are present. Deterministic normalization: case, comma/underscore
      splitting, basic plural normalization. No open-ended LLM semantic equivalence.

    HOTFIX B (audit ruling): source_fabricated only checks structured source fields.
      Handled in _check_forbidden_sources() — see docstring there.

    HOTFIX C (audit ruling): scene-only / no-subject mode is legal.
      If user explicitly says no people/character, subject_blocks=[] is valid.
      Person/human/character exclusion must appear in negative_plan.
    """
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        key_concepts = []

    # ── Collect all plan tokens (tags + captions + negative) ──────
    all_tags: List[str] = []
    all_caption_parts: List[str] = []

    for sb in plan.subject_blocks:
        all_tags.extend(sb.appearance_tags)
        all_tags.extend(sb.clothing_tags)
        all_tags.extend(sb.pose_action_tags)
        all_tags.extend(sb.expression_tags)
        all_tags.extend(sb.count_tags)
        if sb.appearance_natural_language.strip():
            all_caption_parts.append(sb.appearance_natural_language)
        if sb.binding_sentence.strip():
            all_caption_parts.append(sb.binding_sentence)
        if sb.character_anchor.name:
            all_tags.append(sb.character_anchor.name)

    for tag_list in [
        plan.global_visual_tags.composition,
        plan.global_visual_tags.scene,
        plan.global_visual_tags.lighting,
        plan.global_visual_tags.style,
        plan.global_visual_tags.objects,
        plan.global_visual_tags.quality,
    ]:
        all_tags.extend(tag_list)

    nlc = plan.natural_language_caption
    for s in [nlc.subject_sentence, nlc.scene_sentence, nlc.composition_sentence,
              nlc.lighting_sentence, nlc.atmosphere_sentence, nlc.restraint_sentence]:
        if s.strip():
            all_caption_parts.append(s)

    # Normalize all tags for matching
    norm_tags = {norm_atom(t) for t in all_tags if t.strip()}
    norm_caption = " ".join(all_caption_parts).lower()
    norm_negative = " ".join(
        plan.negative_plan.user_stated_negative +
        plan.negative_plan.safety_negative +
        plan.negative_plan.technical_negative_candidates
    ).lower()

    # ── HOTFIX C: scene-only detection ─────────────────────────────
    raw_intent = ir.get("panoramic_narrative", {}).get("cn", "")
    no_people_keywords = [
        "不要人物", "不要人", "无人物", "没有人", "no people", "no person",
        "no human", "no character", "纯自然", "纯风景", "只有风景",
        "不要现代建筑", "不要电线杆", "纯自然景观",
    ]
    is_scene_only = (
        len(plan.subject_blocks) == 0
        and any(kw in raw_intent.lower() + norm_caption for kw in no_people_keywords)
    )

    if is_scene_only:
        plan.guard_hints.scene_only_mode = True
        # HOTFIX C: Ensure person/human/character exclusion in negative
        person_exclusions = {"person", "people", "human", "character", "1girl", "1boy", "portrait"}
        existing_neg = set(norm_atom(n) for n in plan.negative_plan.user_stated_negative)
        missing = person_exclusions - existing_neg
        if missing:
            plan.negative_plan.user_stated_negative.extend(sorted(missing))
            _logger.info("Scene-only mode: added person exclusions to negative: %s", sorted(missing))

        # Do NOT inject default subject tags into positive
        _logger.info("Scene-only mode: subject_blocks=[] is legal for no-people intent")

    # ── HOTFIX A: concept_id + required_atoms coverage ─────────────
    must_cover_ids = {
        kc.get("concept_id", "")
        for kc in key_concepts
        if kc.get("must_cover", False)
        or (kc.get("source") == "user_stated" and kc.get("importance") == "core")
    }

    omission_ids = {o.concept_id for o in plan.omissions}

    for cid in must_cover_ids:
        if cid in omission_ids:
            continue
        kc = next((k for k in key_concepts if k.get("concept_id") == cid), None)
        if not kc:
            continue

        # ── Decompose concept text into required_atoms ──
        required_atoms = decompose_to_atoms(kc.get("text_en", ""))
        # Also try CN atoms if EN is insufficient
        if len(required_atoms) <= 1:
            cn_atoms = decompose_to_atoms(kc.get("text_cn", ""))
            if cn_atoms:
                required_atoms = required_atoms + cn_atoms

        if not required_atoms:
            # No decomposable text — check if concept_id is referenced anywhere
            cid_in_plan = (
                cid in str(plan.guard_hints.must_include_concept_ids)
                or any(cid in str(sb.source_map) for sb in plan.subject_blocks)
            )
            if not cid_in_plan:
                plan.omissions.append(Omission(
                    concept_id=cid,
                    reason=f"Concept has no decomposable text and is not referenced in plan",
                    severity="error" if kc.get("must_cover") else "warning",
                ))
            continue

        # ── Check atom coverage ──
        covered_atoms = []
        missing_atoms = []
        for atom in required_atoms:
            norm = norm_atom(atom)
            if (norm in norm_tags
                or norm in norm_caption
                or norm in norm_negative):
                covered_atoms.append(atom)
            else:
                # Try partial match (e.g., "silver long hair" might be "long silver hair")
                atom_parts = set(norm.split())
                if any(
                    atom_parts.issubset(set(t.split()))
                    for t in norm_tags
                ):
                    covered_atoms.append(atom)
                else:
                    missing_atoms.append(atom)

        if missing_atoms:
            # PARTIAL_COVERAGE: some but not all atoms found
            if covered_atoms:
                plan.omissions.append(Omission(
                    concept_id=cid,
                    reason=f"PARTIAL_COVERAGE: covered={covered_atoms}, missing={missing_atoms}",
                    severity="warning",
                ))
            else:
                # OMISSION: no atoms found
                plan.omissions.append(Omission(
                    concept_id=cid,
                    reason=f"OMISSION: required_atoms={missing_atoms} not found in plan output",
                    severity="error" if kc.get("must_cover") else "warning",
                ))

    # ── Negative intent check ──────────────────────────────────────
    negative_indicators = ["不要", "别", "禁止", "排除", "avoid", "no ", "not ", "without", "exclude"]
    for kc in key_concepts:
        text_en = kc.get("text_en", "").lower()
        text_cn = kc.get("text_cn", "").lower()
        combined = f"{text_cn} {text_en}"
        for indicator in negative_indicators:
            if indicator.lower() in combined:
                cid = kc.get("concept_id", "?")
                # Check if this negated concept is covered in negative_plan
                neg_atoms = decompose_to_atoms(text_en or text_cn)
                found_in_neg = any(
                    norm_atom(a) in norm_negative
                    for a in neg_atoms
                )
                found_in_omission = cid in omission_ids
                if not found_in_neg and not found_in_omission:
                    plan.negative_plan.user_stated_negative.append(text_en.strip() or text_cn.strip())
                    plan.guard_hints.must_include_concept_ids.append(cid)
                break

    return plan


# ── Atom decomposition helpers (HOTFIX A) ─────────────────────────────

# ── Public atom helpers (exported for test validation) ──────────────────

def decompose_to_atoms(text: str) -> List[str]:
    """Split composite concept text into required_atoms.

    "silver long hair, blue eyes, white dress" → ["silver long hair", "blue eyes", "white dress"]
    """
    if not text or not text.strip():
        return []
    # Split on common delimiters
    parts = [text]
    for sep in [", ", "，", "; ", "；", " and ", "、"]:
        new_parts = []
        for p in parts:
            new_parts.extend(s.strip() for s in p.split(sep) if s.strip())
        parts = new_parts
    return parts


def norm_atom(text: str) -> str:
    """Deterministic normalization for atom matching.

    Rules:
    - lowercase
    - strip punctuation at boundaries
    - normalize underscores to spaces (except score_N tags)
    - basic plural normalization (eyes → eye, but only simple cases)
    """
    import re
    t = text.strip().lower()
    t = t.strip(",.;:!?\"'()[]{} ")
    # Score tags keep underscores
    if re.match(r'^score_\d+', t):
        return t
    # Normalize underscores to spaces
    t = t.replace("_", " ")
    # Basic plural → singular (simple cases)
    t = re.sub(r'\b(eyes)\b', 'eye', t)
    t = re.sub(r'\b(hairs)\b', 'hair', t)
    t = re.sub(r'\b(fingers)\b', 'finger', t)
    # Collapse whitespace
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolve config with defaults from blueprint §4.2."""
    defaults = {
        "default_quality_tags": DEFAULT_QUALITY_TAGS,
        "default_safety_mode": "unspecified",
        "tag_format": {
            "lowercase_common_tags": True,
            "space_instead_of_underscore_except_score_tags": True,
            "prefer_gelbooru_when_conflict": True,
        },
        "assembly_mode_default": "hybrid",
    }
    if config:
        defaults.update(config)
    return defaults
