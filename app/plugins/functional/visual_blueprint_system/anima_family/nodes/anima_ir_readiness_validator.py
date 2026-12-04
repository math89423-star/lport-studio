"""
Node 0: AnimaIRReadinessValidator — deterministic pre-validation.

Validates whether a VisualBlueprintIR is sufficient for Anima downstream (Node 1-2).
Does NOT modify IR. Does NOT call LLM. Does NOT auto-fill fields.

Blueprint ref: ANIMA_LOCAL_AGENT_EXECUTION_BLUEPRINT_V0_1 §3.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from ..schemas.anima_schemas import (
    AnimaIRReadinessReport,
    IREvidence,
    IRReadinessScores,
    RequiredIRPatch,
)

_logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────

VALID_DIMENSIONS = frozenset({
    "character", "body", "clothing", "pose", "expression",
    "composition", "scene", "lighting", "object", "style", "quality",
})

FORBIDDEN_SDXL_IR_FIELDS = frozenset({
    "text_g", "text_l", "break_chunks", "BREAK", "clip_g", "clip_l",
})

REQUIRED_IR_TOP_FIELDS = frozenset({
    "meta", "panoramic_narrative", "dimension_narratives",
    "provenance", "safety", "key_concepts",
})


# ── Public API ──────────────────────────────────────────────────────────

def validate_ir_readiness(
    visual_blueprint_ir: Dict[str, Any],
    raw_user_intent: str = "",
    case_id: str = "",
    config: Optional[Dict[str, Any]] = None,
) -> AnimaIRReadinessReport:
    """
    Validate whether VisualBlueprintIR is sufficient for Anima downstream.

    Args:
        visual_blueprint_ir: The VisualBlueprintIR dict (v1.3).
        raw_user_intent: Original user intent text (for context).
        case_id: Case identifier.
        config: Optional readiness config overrides.

    Returns:
        AnimaIRReadinessReport with status PASS/CONDITIONAL_PASS/FAIL/BLOCKED.
    """
    cfg = _resolve_config(config)
    ir_id = visual_blueprint_ir.get("ir_id", visual_blueprint_ir.get("meta", {}).get("version", "unknown"))

    report = AnimaIRReadinessReport(
        case_id=case_id,
        source_ir_id=str(ir_id),
        status="FAIL",
    )

    results: Dict[str, Dict[str, Any]] = {}

    # Check 1: JSON integrity
    results["json_integrity"] = _check_json_integrity(visual_blueprint_ir)

    # Check 2: custom dimension leakage
    results["custom_dimension_leakage"] = _check_custom_dimension_leakage(visual_blueprint_ir)

    # Check 3: source trace integrity
    results["source_trace_integrity"] = _check_source_trace_integrity(
        visual_blueprint_ir, cfg
    )

    # Check 4: hard visual coverage
    results["hard_visual_coverage"] = _check_hard_visual_coverage(
        visual_blueprint_ir, cfg
    )

    # Check 5: director notes usability
    results["director_notes_usability"] = _check_director_notes_usability(
        visual_blueprint_ir, cfg
    )

    # Check 6: character anchor presence
    results["character_anchor_presence"] = _check_character_anchor_presence(
        visual_blueprint_ir, cfg
    )

    # Check 7: appearance binding
    results["appearance_binding"] = _check_appearance_binding(
        visual_blueprint_ir, cfg
    )

    # Check 8: negative intent presence
    results["negative_intent_presence"] = _check_negative_intent_presence(
        visual_blueprint_ir, raw_user_intent, cfg
    )

    # Check 9: safety control signal
    results["safety_control_signal"] = _check_safety_control_signal(
        visual_blueprint_ir, cfg
    )

    report.check_results = results

    # ── Compute scores ────────────────────────────────────────────────
    scores = IRReadinessScores()
    scores.hard_visual_coverage = _compute_coverage_score(results["hard_visual_coverage"])
    scores.director_notes_usability = _compute_binary_score(results["director_notes_usability"])
    scores.character_anchor_coverage = _compute_binary_score(results["character_anchor_presence"])
    scores.multi_character_binding = _compute_binary_score(results["appearance_binding"])
    scores.negative_intent_coverage = _compute_binary_score(results["negative_intent_presence"])
    scores.safety_signal_availability = _compute_binary_score(results["safety_control_signal"])
    scores.source_trace_integrity = _compute_binary_score(results["source_trace_integrity"])
    report.readiness_scores = scores

    # ── Collect evidence ──────────────────────────────────────────────
    evidence = _collect_evidence(visual_blueprint_ir, results)
    report.evidence = evidence

    # ── Determine patches needed ──────────────────────────────────────
    patches = _collect_required_patches(results, case_id)
    report.required_ir_patches = patches

    # ── Determine overall status ─────────────────────────────────────
    report.status = _determine_status(results, patches, cfg)

    return report


# ── Individual checks ────────────────────────────────────────────────────

def _check_json_integrity(ir: Dict[str, Any]) -> Dict[str, Any]:
    """Check IR is parseable, has required top-level fields, not truncated."""
    errors = []
    warnings = []

    if not isinstance(ir, dict):
        return {"passed": False, "errors": ["IR is not a dict"], "warnings": []}

    missing = REQUIRED_IR_TOP_FIELDS - set(ir.keys())
    if missing:
        errors.append(f"Missing top-level fields: {sorted(missing)}")

    # Check key_concepts is a list
    kc = ir.get("key_concepts")
    if kc is not None and not isinstance(kc, list):
        errors.append(f"key_concepts is {type(kc).__name__}, expected list")

    # Check for truncation hint — empty key_concepts on intent source
    meta = ir.get("meta", {})
    if meta.get("source_type") == "intent" and isinstance(kc, list) and len(kc) == 0:
        warnings.append("key_concepts is empty for intent IR — possible truncation or pre-v1.2 data")

    # Check panoramic_narrative has content
    pn = ir.get("panoramic_narrative", {})
    if not pn.get("cn") and not pn.get("en"):
        errors.append("panoramic_narrative has no content (both cn and en are empty)")

    passed = len(errors) == 0
    return {"passed": passed, "errors": errors, "warnings": warnings}


def _check_custom_dimension_leakage(ir: Dict[str, Any]) -> Dict[str, Any]:
    """Check no concept has dimension='custom' or unknown dimension."""
    errors = []
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        return {"passed": True, "errors": [], "note": "key_concepts not a list, skipped"}

    for i, kc in enumerate(key_concepts):
        dim = kc.get("dimension", "")
        if dim == "custom":
            errors.append(f"key_concepts[{i}] ({kc.get('concept_id', '?')}): dimension='custom' not allowed")
        elif dim and dim not in VALID_DIMENSIONS:
            errors.append(f"key_concepts[{i}] ({kc.get('concept_id', '?')}): dimension='{dim}' not in valid set {sorted(VALID_DIMENSIONS)}")

    passed = len(errors) == 0
    return {"passed": passed, "errors": errors, "custom_count": len(errors)}


def _check_source_trace_integrity(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check user_stated + core concepts have source traces in provenance."""
    errors = []
    warnings = []
    key_concepts = ir.get("key_concepts", [])
    provenance = ir.get("provenance", {})

    if not isinstance(key_concepts, list):
        return {"passed": True, "errors": [], "note": "key_concepts not a list, skipped"}

    user_stated_set = set(provenance.get("user_stated_fields", []))

    for i, kc in enumerate(key_concepts):
        cid = kc.get("concept_id", f"kc_{i}")
        source = kc.get("source", "")
        importance = kc.get("importance", "")

        # user_stated + core concepts must have provenance entry
        if source == "user_stated" and importance == "core":
            # Check if any provenance path references this concept
            found = any(cid in path for path in user_stated_set)
            if not found and cfg.get("require_source_trace_user_stated_core", True):
                errors.append(
                    f"{cid}: user_stated core concept has no provenance trace in user_stated_fields"
                )

        # Check source is a valid value
        if source not in ("user_stated", "inferred", "defaulted", "low_confidence"):
            warnings.append(f"{cid}: source='{source}' is not a recognized value")

    passed = len(errors) == 0
    return {"passed": passed, "errors": errors, "warnings": warnings}


def _check_hard_visual_coverage(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check subject, appearance, action, scene, key objects are findable from IR."""
    errors = []
    warnings = []
    key_concepts = ir.get("key_concepts", [])
    dim_narratives = ir.get("dimension_narratives", {})

    if not isinstance(key_concepts, list):
        return {"passed": False, "errors": ["key_concepts not a list"], "warnings": []}

    # Check coverage of key visual dimensions
    covered_dims = set()
    for kc in key_concepts:
        dim = kc.get("dimension", "")
        if dim in VALID_DIMENSIONS:
            covered_dims.add(dim)

    # Core visual dimensions that should be covered
    core_visual_dims = {"character", "scene"}
    missing_core = core_visual_dims - covered_dims
    if missing_core:
        # Check if dimension_narratives covers them instead
        for dim in list(missing_core):
            dn = dim_narratives.get(dim, {})
            if dn.get("cn") or dn.get("en"):
                missing_core.discard(dim)

    if missing_core:
        errors.append(f"Core visual dimensions not covered: {sorted(missing_core)}")

    # "style" is desirable but not mandatory — warn only
    if "style" not in covered_dims:
        style_dn = dim_narratives.get("style", {})
        if not (style_dn.get("cn") or style_dn.get("en")):
            warnings.append("No style dimension in key_concepts — renderer will apply default style")

    # Check subject presence
    subject_concepts = [kc for kc in key_concepts if kc.get("dimension") == "character"]
    if not subject_concepts:
        warnings.append("No character-dimension key concepts found — subject may be underspecified")

    # Count hard_visual concepts
    hard_visual_count = sum(
        1 for kc in key_concepts if kc.get("concept_layer") == "hard_visual"
    )
    total_concepts = len(key_concepts)

    # Score: ratio of concepts that are hard_visual (visualizable)
    coverage_ratio = hard_visual_count / max(total_concepts, 1)
    if coverage_ratio < 0.5 and total_concepts > 0:
        warnings.append(
            f"Only {hard_visual_count}/{total_concepts} concepts are hard_visual "
            f"(ratio {coverage_ratio:.2f} < 0.5) — many abstract concepts may not render well"
        )

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "covered_dimensions": sorted(covered_dims),
        "missing_core_dimensions": sorted(missing_core),
        "hard_visual_ratio": coverage_ratio,
    }


def _check_director_notes_usability(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check director_notes are usable as natural language caption input."""
    errors = []
    warnings = []
    dim_narratives = ir.get("dimension_narratives", {})
    if not isinstance(dim_narratives, dict):
        dim_narratives = {}
    director_notes = dim_narratives.get("director_notes", {})
    if isinstance(director_notes, str):
        director_notes = {"cn": director_notes, "en": ""}
    elif not isinstance(director_notes, dict):
        director_notes = {}
    dn_cn = director_notes.get("cn", "")
    dn_en = director_notes.get("en", "")

    if not dn_cn and not dn_en:
        warnings.append("director_notes is empty — atmosphere/lighting/composition guidance unavailable")

    # Check key_concepts with concept_layer=soft_director
    key_concepts = ir.get("key_concepts", [])
    if isinstance(key_concepts, list):
        soft_director = [kc for kc in key_concepts if kc.get("concept_layer") == "soft_director"]
        if soft_director:
            for kc in soft_director:
                text_cn = kc.get("text_cn", "")
                text_en = kc.get("text_en", "")
                if not text_cn and not text_en:
                    warnings.append(
                        f"{kc.get('concept_id', '?')}: soft_director concept has no text content"
                    )

    # Check for assembly_guidance concepts (useful for renderer)
    assembly = [kc for kc in (key_concepts if isinstance(key_concepts, list) else [])
                if kc.get("concept_layer") == "assembly_guidance"]
    usable_count = (1 if (dn_cn or dn_en) else 0) + len(assembly)

    if usable_count == 0:
        if cfg.get("require_director_notes_usability", False):
            errors.append("No director_notes or assembly_guidance concepts — natural language caption may be empty")
        else:
            warnings.append("No director_notes — natural language caption will be minimal or absent (acceptable for tag-heavy cases)")

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "director_notes_present": bool(dn_cn or dn_en),
        "assembly_guidance_count": len(assembly),
    }


def _check_character_anchor_presence(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check if IP/named characters have name anchors preserved in IR."""
    errors = []
    warnings = []
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        return {"passed": True, "errors": [], "note": "key_concepts not a list, skipped"}

    # Find character concepts
    char_concepts = [kc for kc in key_concepts if kc.get("dimension") == "character"]

    # Look for IP character indicators in text content
    # Heuristic: if text mentions a proper name (capitalized, non-generic) it may be an IP character
    # This is an approximation — Node 1 LLM will do the actual IP detection
    # Here we just check that character concepts have identifiable anchors

    for kc in char_concepts:
        cid = kc.get("concept_id", "?")
        text_cn = kc.get("text_cn", "")
        text_en = kc.get("text_en", "")

        # If no text in either language, can't identify character
        if not text_cn.strip() and not text_en.strip():
            errors.append(f"{cid}: character concept has no text content — anchor missing")
            continue

        # Check prompt_role has meaning
        prompt_role = kc.get("prompt_role", "")
        if not prompt_role:
            warnings.append(f"{cid}: character concept has no prompt_role defined")

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "character_concept_count": len(char_concepts),
    }


def _check_appearance_binding(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check multi-character scenarios have per-character independent appearance binding."""
    errors = []
    warnings = []
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        return {"passed": True, "errors": [], "note": "key_concepts not a list, skipped"}

    # Group concepts by subject
    char_concepts = [kc for kc in key_concepts if kc.get("dimension") == "character"]
    char_count = len(char_concepts)

    # Count appearance-related concepts: body/clothing/pose/expression
    # AND character concepts that contain appearance text (multi-char binding)
    appearance_dims = {"body", "clothing", "pose", "expression"}
    appearance_concepts = [kc for kc in key_concepts if kc.get("dimension") in appearance_dims]
    # Character concepts with substantial text are also appearance-bearing
    char_appearance_concepts = [
        kc for kc in char_concepts
        if len(kc.get("text_en", "") + kc.get("text_cn", "")) > 15
    ]
    total_appearance_concepts = len(appearance_concepts) + len(char_appearance_concepts)

    if char_count > 1:
        # Multi-character: need appearance linked to specific characters
        if total_appearance_concepts < char_count:
            errors.append(
                f"Multi-character IR ({char_count} character concepts) has only "
                f"{total_appearance_concepts} appearance-bearing concepts — binding may be insufficient"
            )

        # Check if appearance concepts reference which character they belong to
        for ac in appearance_concepts:
            notes = ac.get("notes", "")
            text_cn = ac.get("text_cn", "")
            # If no character reference in notes or text, binding is ambiguous
            if not _has_character_ref(notes) and not _has_character_ref(text_cn):
                warnings.append(
                    f"{ac.get('concept_id', '?')}: appearance concept not bound to a specific character"
                )

    if char_count == 1 and total_appearance_concepts == 0:
        warnings.append("Single character IR has no appearance-bearing concepts (body/clothing/pose/expression)")

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "character_count": char_count,
        "appearance_concept_count": total_appearance_concepts,
    }


def _check_negative_intent_presence(
    ir: Dict[str, Any], raw_user_intent: str, cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check user explicit negations are preserved in IR for negative prompt."""
    errors = []
    warnings = []
    key_concepts = ir.get("key_concepts", [])
    provenance = ir.get("provenance", {})

    if not isinstance(key_concepts, list):
        return {"passed": True, "errors": [], "note": "key_concepts not a list, skipped"}

    # Check for negative intent in key_concepts
    negative_indicators = ["不要", "别", "禁止", "排除", "avoid", "no ", "not ", "without", "exclude"]
    neg_concepts = []
    for kc in key_concepts:
        text_cn = kc.get("text_cn", "")
        text_en = kc.get("text_en", "")
        combined = f"{text_cn} {text_en}".lower()
        for indicator in negative_indicators:
            if indicator.lower() in combined:
                neg_concepts.append(kc)
                break

    # Check raw user intent for explicit negation
    raw_lower = raw_user_intent.lower()
    has_explicit_negation = any(ind in raw_lower for ind in negative_indicators)

    if has_explicit_negation and cfg.get("require_negative_intent_presence", True):
        if not neg_concepts:
            errors.append(
                "Raw user intent contains negation keywords but IR has no negative-tagged concepts — "
                "negative intent may be lost"
            )

    # Check provenance for user_stated negatives
    user_stated = set(provenance.get("user_stated_fields", []))
    negative_in_provenance = any("negative" in p.lower() or "exclude" in p.lower() for p in user_stated)

    passed = len(errors) == 0
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "explicit_negation_in_raw": has_explicit_negation,
        "negative_concepts_found": len(neg_concepts),
        "negative_in_provenance": negative_in_provenance,
    }


def _check_safety_control_signal(
    ir: Dict[str, Any], cfg: Dict[str, Any]
) -> Dict[str, Any]:
    """Check safe/explicit/unspecified signal is available (IR, renderer default, or PM policy)."""
    errors = []
    warnings = []
    safety = ir.get("safety", {})
    if not isinstance(safety, dict):
        safety = {}

    # Check safety guard statuses
    face_guard = safety.get("face_guard", {})
    story_risk = safety.get("story_risk", {})
    sdxl_pollution = safety.get("sdxl_pollution_risk", {})

    safety_signals = []
    has_explicit_safety = False

    for guard_name, guard in [
        ("face_guard", face_guard),
        ("story_risk", story_risk),
        ("sdxl_pollution_risk", sdxl_pollution),
    ]:
        if isinstance(guard, dict):
            status = guard.get("status", "pass")
            if status == "fail":
                if guard_name == "sdxl_pollution_risk":
                    # SDXL 污染词检测过于敏感（blurred/hidden/covered 等常见艺术描述词），
                    # fail 降级为 warning，不阻塞管线
                    warnings.append(f"{guard_name} status is 'fail' — non-blocking (common art terms may trigger)")
                else:
                    errors.append(f"{guard_name} status is 'fail' — safety risk detected")
            elif status == "warn":
                warnings.append(f"{guard_name} status is 'warn' — inspect for content boundary issues")
            safety_signals.append(f"{guard_name}={status}")

    # Check for explicit safety mode indicators
    # Anima doesn't have an explicit "safety_mode" field in the IR; it's in model_targets or PM policy
    model_targets = ir.get("model_targets", {})
    if isinstance(model_targets, dict):
        anima_target = model_targets.get("anima") or model_targets.get("sdxl")
        if anima_target:
            has_explicit_safety = True

    if not safety_signals:
        if cfg.get("require_safety_signal", True):
            warnings.append(
                "No safety guard signals in IR — renderer will apply default policy. "
                "This is acceptable if PM policy + renderer defaults are in place."
            )

    # This check does NOT fail — safety signal availability is informational
    # The actual safety enforcement happens in Node 1 (PM policy) and Node 2 (renderer default)
    passed = len(errors) == 0  # Only fail on actual safety failures
    return {
        "passed": passed,
        "errors": errors,
        "warnings": warnings,
        "safety_signals": safety_signals,
        "has_explicit_safety_mode": has_explicit_safety,
        "note": "Safety enforcement deferred to Node 1 PM policy + Node 2 renderer default",
    }


# ── Helpers ──────────────────────────────────────────────────────────────

def _has_character_ref(text: str) -> bool:
    """Heuristic: does text reference a specific character (e.g., 'char_a', 'subject_1')?"""
    import re
    if not text:
        return False
    patterns = [
        r'\b(char(acter)?[_ ]?[a-zA-Z0-9]+)\b',
        r'\b(subject[_ ]?[a-zA-Z0-9]+)\b',
        r'\b(person[_ ]?[a-zA-Z0-9]+)\b',
        r'\b(角色[_ ]?[a-zA-Z0-9]*)',
    ]
    for pat in patterns:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return False


def _compute_coverage_score(check_result: Dict[str, Any]) -> float:
    """Compute 0.0-1.0 coverage score from a check result."""
    if not check_result.get("passed", False):
        return 0.5
    # Adjust based on warnings
    warnings = check_result.get("warnings", [])
    if warnings:
        return max(0.7, 1.0 - len(warnings) * 0.1)
    return 1.0


def _compute_binary_score(check_result: Dict[str, Any]) -> float:
    """Binary score: 1.0 if passed, 0.0 if failed."""
    return 1.0 if check_result.get("passed", False) else 0.0


def _resolve_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Resolve config with defaults from blueprint §3.2."""
    defaults = {
        "require_quality_strategy": True,
        "require_character_appearance_binding": True,
        "require_director_notes_usability": False,  # not all IRs need director_notes
        "require_safety_signal": True,
        "require_source_trace_user_stated_core": True,
    }
    if config:
        defaults.update(config)
    return defaults


def _collect_evidence(
    ir: Dict[str, Any], results: Dict[str, Dict[str, Any]]
) -> IREvidence:
    """Collect evidence from check results."""
    key_concepts = ir.get("key_concepts", [])
    if not isinstance(key_concepts, list):
        key_concepts = []

    # Covered core concepts
    hv = results.get("hard_visual_coverage", {})
    covered_dims = set(hv.get("covered_dimensions", []))
    covered = [kc.get("concept_id", f"kc_{i}")
               for i, kc in enumerate(key_concepts)
               if kc.get("dimension") in covered_dims]

    # Missing core concepts
    missing_dims = set(hv.get("missing_core_dimensions", []))
    missing = [kc.get("concept_id", f"kc_{i}")
               for i, kc in enumerate(key_concepts)
               if kc.get("dimension") in missing_dims]

    # Unbound subject attributes
    ab = results.get("appearance_binding", {})
    unbound = []
    if ab.get("character_count", 0) > 1 and ab.get("errors"):
        unbound = ab.get("errors", [])

    # Usable director notes
    dn = results.get("director_notes_usability", {})
    usable = []
    if dn.get("director_notes_present"):
        usable.append("dimension_narratives.director_notes")
    if dn.get("assembly_guidance_count", 0) > 0:
        usable.append("assembly_guidance concepts present")

    # Unusable director notes
    unusable = dn.get("warnings", [])

    return IREvidence(
        covered_core_concepts=covered,
        missing_core_concepts=missing,
        unbound_subject_attributes=unbound,
        usable_director_notes=usable,
        unusable_director_notes=unusable,
    )


def _collect_required_patches(
    results: Dict[str, Dict[str, Any]], case_id: str
) -> List[RequiredIRPatch]:
    """Collect IR patches needed based on check results."""
    patches = []

    patch_map = {
        "json_integrity": ("IR JSON integrity failure", "meta / top-level structure"),
        "custom_dimension_leakage": ("Custom dimension leakage in key_concepts", "key_concepts[].dimension"),
        "source_trace_integrity": ("Missing source trace for user_stated core concepts", "provenance.user_stated_fields / key_concepts[].source"),
        "hard_visual_coverage": ("Insufficient hard_visual coverage", "key_concepts (add hard_visual concepts)"),
        "director_notes_usability": ("Director notes not usable for captioning", "dimension_narratives.director_notes / assembly_guidance concepts"),
        "character_anchor_presence": ("Character anchor missing", "key_concepts (add character name/anchor)"),
        "appearance_binding": ("Multi-character appearance binding insufficient", "key_concepts (bind appearance to characters)"),
        "negative_intent_presence": ("Negative intent not preserved in IR", "key_concepts / negative intent tracking"),
        "safety_control_signal": ("Safety control signal unavailable", "safety guards / PM policy entry"),
    }

    for check_name, check_result in results.items():
        if not check_result.get("passed", False):
            desc, field = patch_map.get(check_name, (f"Check '{check_name}' failed", check_name))
            severity = "error" if check_result.get("errors") else "warning"
            patches.append(RequiredIRPatch(
                patch_type="minimal_ir_patch_required",
                ir_field=field,
                reason=f"{desc}: {'; '.join(check_result.get('errors', ['unknown']))}",
                affected_cases=[case_id],
                severity=severity,
            ))

    return patches


def _determine_status(
    results: Dict[str, Dict[str, Any]],
    patches: List[RequiredIRPatch],
    cfg: Dict[str, Any],
) -> str:
    """Determine overall status: PASS | CONDITIONAL_PASS | FAIL | BLOCKED."""
    error_checks = [
        "json_integrity",
        "custom_dimension_leakage",
        "source_trace_integrity",
        "hard_visual_coverage",
        "character_anchor_presence",
        "appearance_binding",
        "negative_intent_presence",
    ]

    error_count = sum(
        1 for name in error_checks
        if not results.get(name, {}).get("passed", False)
    )

    has_blocking_error = any(
        results.get(name, {}).get("errors")
        for name in ["json_integrity", "source_trace_integrity"]
    )

    if has_blocking_error:
        return "FAIL"

    if error_count == 0:
        # Check for warnings that might downgrade to CONDITIONAL_PASS
        warning_checks = ["director_notes_usability", "safety_control_signal"]
        has_warnings = any(
            results.get(name, {}).get("warnings")
            for name in warning_checks
        )
        return "CONDITIONAL_PASS" if has_warnings else "PASS"

    # Some errors but none blocking — CONDITIONAL_PASS
    error_patches = [p for p in patches if p.severity == "error"]
    if error_patches:
        return "FAIL"

    return "CONDITIONAL_PASS"


# ── Module-level convenience ─────────────────────────────────────────────

def quick_check(ir: Dict[str, Any], case_id: str = "") -> Dict[str, Any]:
    """Quick validation — return dict summary suitable for logging/reporting."""
    report = validate_ir_readiness(ir, case_id=case_id)
    return {
        "case_id": report.case_id,
        "status": report.status,
        "scores": report.readiness_scores,
        "patch_count": len(report.required_ir_patches),
        "errors": [p.reason for p in report.required_ir_patches if p.severity == "error"],
        "warnings": [p.reason for p in report.required_ir_patches if p.severity == "warning"],
    }
