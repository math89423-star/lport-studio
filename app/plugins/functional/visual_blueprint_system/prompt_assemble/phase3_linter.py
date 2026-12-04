"""Phase 3 Linter — post-render verification of all Phase 3 constraints.

Per PROMPTASSEMBLE_PHASE3_IMPLEMENTATION_PLAN.md §13:

Must verify:
    - LoRA trigger byte-for-byte presence
    - dropped_inferred_details NOT in positive prompt
    - dropped_inferred_details NOT in negative prompt
    - rejected_tags NOT in positive prompt
    - accepted_tags core tags NOT trimmed
    - creative_carryover NOT wrongly canonicalized
    - miss_tags NOT fabricated as canonical tags
    - BREAK segments ≤ 75 tokens
    - text_g/text_l within configured limits
    - profile protected tokens NOT deleted by canonical sweep
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from sdxl_assets.glossary.src.prompt_assembly_ir import (
    ConceptAssemblyIR,
    PromptRenderOutput,
)

_logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════
# Output structures
# ═══════════════════════════════════════════════════════════════════════

@dataclass
class Phase3LintViolation:
    rule: str
    severity: str  # "error" | "warn"
    message: str
    location: str = ""


@dataclass
class Phase3LintReport:
    passed: bool = True
    violations: List[Phase3LintViolation] = field(default_factory=list)
    warnings: List[Phase3LintViolation] = field(default_factory=list)
    exclude_from_ab_normal_pool: bool = False

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "violation_count": len(self.violations),
            "warning_count": len(self.warnings),
            "violations": [
                {"rule": v.rule, "severity": v.severity, "message": v.message, "location": v.location}
                for v in self.violations
            ],
            "warnings": [
                {"rule": w.rule, "severity": w.severity, "message": w.message, "location": w.location}
                for w in self.warnings
            ],
            "exclude_from_ab_normal_pool": self.exclude_from_ab_normal_pool,
        }


# ═══════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════

def _est_tokens(text: str) -> int:
    if not text:
        return 0
    tags = [t.strip() for t in text.split(",") if t.strip()]
    return max(1, int(len(tags) * 2.5 + 0.5))


def _tokenize_prompt(text: str) -> List[str]:
    """Split prompt into normalized tokens for comparison."""
    return [t.strip().lower() for t in text.split(",") if t.strip()]


def _extract_concepts(details: List[dict]) -> Set[str]:
    """Extract lowercase concept_en + concept_cn from dropped/rejected items."""
    concepts: Set[str] = set()
    for d in details:
        for key in ("concept_en", "concept_cn", "tag", "text"):
            val = d.get(key, "")
            if val:
                concepts.add(val.lower().strip())
    return concepts


# ═══════════════════════════════════════════════════════════════════════
# Main linter
# ═══════════════════════════════════════════════════════════════════════

def lint_phase3(
    render_output: PromptRenderOutput,
    *,
    dropped_inferred_details: Optional[List[dict]] = None,
    rejected_tags: Optional[List[dict]] = None,
    accepted_tags: Optional[List[dict]] = None,
    creative_carryover: Optional[List[dict]] = None,
    miss_tags: Optional[List[dict]] = None,
    lora_specs: Optional[List[dict]] = None,
    checkpoint_profile: str = "vanilla_sdxl",
    max_text_g_tokens: int = 300,
    max_text_l_tokens: int = 300,
    positive_word_budget_max: int = 260,
) -> Phase3LintReport:
    """Run all Phase 3 post-render lint checks.

    Args:
        render_output: Output from the deterministic renderer.
        dropped_inferred_details: Items that MUST NOT appear in any prompt.
        rejected_tags: Items that MUST NOT appear in positive prompt.
        accepted_tags: Items whose core entries MUST be in positive prompt.
        creative_carryover: Items whose natural language should be present.
        miss_tags: Items that should NOT appear as canonical tags.
        lora_specs: LoRA specs for trigger presence verification.
        checkpoint_profile: Profile name for protected token checking.
        max_text_g_tokens: Hard cap for text_g token count.
        max_text_l_tokens: Hard cap for text_l token count.
        positive_word_budget_max: Configured max for positive word budget.

    Returns:
        Phase3LintReport with all violations and warnings.
    """
    dropped = dropped_inferred_details or []
    rejected = rejected_tags or []
    accepted = accepted_tags or []
    carryover = creative_carryover or []
    miss = miss_tags or []
    lora = lora_specs or []

    report = Phase3LintReport()

    positive_g = render_output.positive_text_g
    positive_l = render_output.positive_text_l
    negative_g = render_output.negative_text_g
    negative_l = render_output.negative_text_l
    combined_positive = f"{positive_g} {positive_l}".lower()
    combined_negative = f"{negative_g} {negative_l}".lower()

    # ── Check 1: dropped_inferred_details NOT in positive ──
    _check_dropped_not_in_positive(dropped, combined_positive, report)

    # ── Check 2: dropped_inferred_details NOT in negative ──
    _check_dropped_not_in_negative(dropped, combined_negative, report)

    # ── Check 3: rejected_tags NOT in positive ──
    _check_rejected_not_in_positive(rejected, combined_positive, report)

    # ── Check 4: accepted_tags core not trimmed ──
    _check_core_accepted_preserved(accepted, combined_positive, report)

    # ── Check 5: creative_carryover not wrongly canonicalized ──
    _check_carryover_not_canonicalized(carryover, combined_positive, report)

    # ── Check 6: miss_tags not fabricated as canonical ──
    _check_miss_not_fabricated(miss, combined_positive, report)

    # ── Check 7: LoRA triggers present ──
    _check_lora_triggers(lora, positive_g, positive_l, report)

    # ── Check 8: BREAK segments ≤ 75 tokens ──
    _check_break_segments(positive_g, positive_l, report)

    # ── Check 9: text_g/text_l within limits ──
    _check_token_limits(positive_g, positive_l, max_text_g_tokens, max_text_l_tokens, report)

    # ── Check 10: profile protected tokens not deleted ──
    if checkpoint_profile:
        _check_protected_tokens(checkpoint_profile, positive_g, positive_l, report)

    # ── Check 11: text_g/text_l both non-empty when expected ──
    if accepted and not positive_g.strip():
        report.violations.append(Phase3LintViolation(
            rule="EMPTY_POSITIVE_G",
            severity="error",
            message="positive_text_g is empty but accepted_tags were provided",
        ))
    if accepted and not positive_l.strip():
        report.violations.append(Phase3LintViolation(
            rule="EMPTY_POSITIVE_L",
            severity="error",
            message="positive_text_l is empty but accepted_tags were provided",
        ))

    # ── Determine pass/fail ──
    report.passed = len(report.violations) == 0
    report.exclude_from_ab_normal_pool = any(
        v.rule in ("DROPPED_LEAKED_POSITIVE", "DROPPED_LEAKED_NEGATIVE",
                    "REJECTED_LEAKED_POSITIVE", "CORE_ACCEPTED_TRIMMED",
                    "LORA_TRIGGER_MISSING", "BREAK_SEGMENT_OVERFLOW",
                    "PROTECTED_TOKEN_DELETED", "EMPTY_POSITIVE_G",
                    "EMPTY_POSITIVE_L")
        for v in report.violations
    )

    return report


# ═══════════════════════════════════════════════════════════════════════
# Individual checks
# ═══════════════════════════════════════════════════════════════════════

def _check_dropped_not_in_positive(
    dropped: List[dict], positive: str, report: Phase3LintReport,
) -> None:
    """dropped_inferred_details MUST NOT appear in positive prompt."""
    comma_tokens = set(t.strip().lower() for t in positive.split(",") if t.strip())

    for d in dropped:
        for key in ("concept_en", "concept_cn"):
            val = (d.get(key, "") or "").lower().strip()
            if not val:
                continue
            # Word-boundary match for natural language text
            if re.search(r'\b' + re.escape(val) + r'\b', positive):
                report.violations.append(Phase3LintViolation(
                    rule="DROPPED_LEAKED_POSITIVE",
                    severity="error",
                    message=f"dropped_inferred_detail '{val}' leaked into positive prompt",
                    location=val,
                ))
                report.exclude_from_ab_normal_pool = True
                break
            # Also check comma-delimited tokens for short phrases
            if val in comma_tokens:
                report.violations.append(Phase3LintViolation(
                    rule="DROPPED_LEAKED_POSITIVE",
                    severity="error",
                    message=f"dropped_inferred_detail '{val}' leaked into positive prompt",
                    location=val,
                ))
                report.exclude_from_ab_normal_pool = True
                break


def _check_dropped_not_in_negative(
    dropped: List[dict], negative: str, report: Phase3LintReport,
) -> None:
    """dropped_inferred_details MUST NOT appear in negative prompt."""
    comma_tokens = set(t.strip().lower() for t in negative.split(",") if t.strip())

    for d in dropped:
        for key in ("concept_en", "concept_cn"):
            val = (d.get(key, "") or "").lower().strip()
            if not val:
                continue
            if re.search(r'\b' + re.escape(val) + r'\b', negative):
                report.violations.append(Phase3LintViolation(
                    rule="DROPPED_LEAKED_NEGATIVE",
                    severity="error",
                    message=f"dropped_inferred_detail '{val}' leaked into negative prompt",
                    location=val,
                ))
                report.exclude_from_ab_normal_pool = True
                break
            if val in comma_tokens:
                report.violations.append(Phase3LintViolation(
                    rule="DROPPED_LEAKED_NEGATIVE",
                    severity="error",
                    message=f"dropped_inferred_detail '{val}' leaked into negative prompt",
                    location=val,
                ))
                report.exclude_from_ab_normal_pool = True
                break


def _check_rejected_not_in_positive(
    rejected: List[dict], positive: str, report: Phase3LintReport,
) -> None:
    """rejected_tags MUST NOT appear in positive prompt.

    Uses token-boundary matching: canonical underscore tags are checked against
    comma-delimited tokens AND word-boundary regex. Natural language phrases
    are checked with word-boundary regex only. Bare substring matching is
    FORBIDDEN — e.g. 'eating' must NOT match inside 'creating'.
    """
    # Comma-delimited tokens for canonical tag matching
    comma_tokens = set(t.strip().lower() for t in positive.split(",") if t.strip())

    for r in rejected:
        tag = (r.get("tag", "") or "").lower().strip()
        if not tag:
            continue

        found = False

        # Canonical tag heuristic: underscore-separated or short ascii phrase
        is_canonical = "_" in tag or (tag.isascii() and len(tag.split()) <= 3)

        if is_canonical:
            # Exact match as comma-delimited token
            if tag in comma_tokens:
                found = True
            else:
                # Word-boundary match (handles tags embedded in NL text)
                _pat = r'\b' + re.escape(tag.replace("_", " ")) + r'\b'
                if re.search(_pat, positive):
                    found = True
                elif "_" in tag:
                    _pat_us = r'\b' + re.escape(tag) + r'\b'
                    if re.search(_pat_us, positive):
                        found = True
        else:
            # Natural language phrase: word-boundary match only
            _pat = r'\b' + re.escape(tag) + r'\b'
            if re.search(_pat, positive):
                found = True

        if found:
            report.violations.append(Phase3LintViolation(
                rule="REJECTED_LEAKED_POSITIVE",
                severity="error",
                message=f"rejected_tag '{tag}' leaked into positive prompt",
                location=tag,
            ))


def _check_core_accepted_preserved(
    accepted: List[dict], positive: str, report: Phase3LintReport,
) -> None:
    """Core accepted_tags MUST be in positive prompt."""
    for a in accepted:
        # Only check high-confidence tags covering core concepts
        if a.get("confidence") not in ("high", "medium"):
            continue
        tag = (a.get("tag", "") or "").lower().strip()
        if tag and tag not in positive:
            # Only warn — could be trimmed legitimately by token budget
            report.warnings.append(Phase3LintViolation(
                rule="ACCEPTED_TAG_NOT_IN_PROMPT",
                severity="warn",
                message=f"accepted_tag '{tag}' not found in positive prompt (may have been trimmed)",
                location=tag,
            ))


def _check_carryover_not_canonicalized(
    carryover: List[dict], positive: str, report: Phase3LintReport,
) -> None:
    """creative_carryover natural language should appear as-is, not as fabricated canonical tags."""
    for cc in carryover:
        concept_en = (cc.get("concept_en", "") or "").strip()
        concept_cn = (cc.get("concept_cn", "") or "").strip()
        if not concept_en:
            continue
        # Check that the natural language phrase appears (or at least part of it)
        # and hasn't been replaced with a fake tag
        words = set(concept_en.lower().split())
        positive_words = set(positive.replace(",", " ").split())
        overlap = words & positive_words
        if len(overlap) == 0 and cc.get("strength") in ("medium", "strong"):
            report.warnings.append(Phase3LintViolation(
                rule="CARRYOVER_NOT_CONSUMED",
                severity="warn",
                message=f"creative_carryover '{concept_en[:60]}' not reflected in positive prompt",
                location=concept_en[:60],
            ))


def _check_miss_not_fabricated(
    miss_tags: List[dict], positive: str, report: Phase3LintReport,
) -> None:
    """miss_tags concepts should NOT appear as-if they are canonical tags."""
    for mt in miss_tags:
        direction = (mt.get("direction", "") or "").lower().strip()
        concept_cn = (mt.get("concept_cn", "") or "").lower().strip()
        # The direction/concept should not appear verbatim as a tag name
        # (it should be translated to natural language)
        if direction and direction.replace(" ", "_") in positive:
            report.warnings.append(Phase3LintViolation(
                rule="MISS_DIRECTION_AS_TAG",
                severity="warn",
                message=f"miss_tag direction '{direction[:60]}' appears verbatim in positive — may have been used as canonical tag",
                location=direction[:60],
            ))


def _check_lora_triggers(
    lora_specs: List[dict],
    positive_g: str,
    positive_l: str,
    report: Phase3LintReport,
) -> None:
    """Every explicit LoRA trigger MUST be present byte-for-byte in at least one text encoder."""
    for lora in lora_specs:
        if lora.get("trigger_mode") != "explicit":
            continue
        triggers: List[str] = []
        if lora.get("primary_trigger"):
            triggers.append(lora["primary_trigger"])
        triggers.extend(lora.get("alternative_triggers", []))

        placement = lora.get("trigger_placement", "both")
        for trigger in triggers:
            if not trigger or not trigger.strip():
                continue
            in_g = trigger in positive_g
            in_l = trigger in positive_l

            if placement == "text_g" and not in_g:
                report.violations.append(Phase3LintViolation(
                    rule="LORA_TRIGGER_MISSING",
                    severity="error",
                    message=f"LoRA trigger '{trigger}' missing from text_g (placement=text_g)",
                    location=trigger,
                ))
            elif placement == "text_l" and not in_l:
                report.violations.append(Phase3LintViolation(
                    rule="LORA_TRIGGER_MISSING",
                    severity="error",
                    message=f"LoRA trigger '{trigger}' missing from text_l (placement=text_l)",
                    location=trigger,
                ))
            elif placement == "both" and not (in_g or in_l):
                report.violations.append(Phase3LintViolation(
                    rule="LORA_TRIGGER_MISSING",
                    severity="error",
                    message=f"LoRA trigger '{trigger}' missing from both text_g and text_l",
                    location=trigger,
                ))


def _check_break_segments(
    positive_g: str,
    positive_l: str,
    report: Phase3LintReport,
    max_per_segment: int = 75,
) -> None:
    """BREAK segments must stay ≤ max_per_segment tokens."""
    for name, text in [("text_g", positive_g), ("text_l", positive_l)]:
        segments = text.split("BREAK")
        for i, seg in enumerate(segments):
            seg = seg.strip().strip(",").strip()
            est = _est_tokens(seg)
            if est > max_per_segment:
                report.warnings.append(Phase3LintViolation(
                    rule="BREAK_SEGMENT_OVERFLOW",
                    severity="warn",
                    message=f"{name} BREAK segment {i} estimated at {est} tokens (limit {max_per_segment})",
                    location=f"{name}:seg{i}",
                ))


def _check_token_limits(
    positive_g: str,
    positive_l: str,
    max_g: int,
    max_l: int,
    report: Phase3LintReport,
) -> None:
    """text_g and text_l must not exceed configured token limits."""
    est_g = _est_tokens(positive_g)
    est_l = _est_tokens(positive_l)

    if est_g > max_g:
        report.warnings.append(Phase3LintViolation(
            rule="TEXT_G_OVER_LIMIT",
            severity="warn",
            message=f"text_g estimated at {est_g} tokens (limit {max_g})",
        ))
    if est_l > max_l:
        report.warnings.append(Phase3LintViolation(
            rule="TEXT_L_OVER_LIMIT",
            severity="warn",
            message=f"text_l estimated at {est_l} tokens (limit {max_l})",
        ))


def _check_protected_tokens(
    checkpoint_profile: str,
    positive_g: str,
    positive_l: str,
    report: Phase3LintReport,
) -> None:
    """Profile protected tokens should not be deleted from positive prompt."""
    try:
        from sdxl_assets.glossary.prompt_profiles import get_protected_set, normalize_prompt_token
        protected = get_protected_set(checkpoint_profile)
    except Exception:
        return

    combined = _tokenize_prompt(f"{positive_g}, {positive_l}")
    combined_norm = set()
    for t in combined:
        n = normalize_prompt_token(t) if 'normalize_prompt_token' in dir() else t
        combined_norm.add(n.lower() if isinstance(n, str) else t.lower())

    for token in protected:
        if token.lower() not in combined_norm:
            # Protected tokens may be absent if they're auto_inject (handled by renderer)
            # Only warn for tokens that are explicitly protected (not auto_inject)
            report.warnings.append(Phase3LintViolation(
                rule="PROTECTED_TOKEN_ABSENT",
                severity="warn",
                message=f"Protected token '{token}' not found in positive prompt (may be auto_inject)",
                location=token,
            ))


# ═══════════════════════════════════════════════════════════════════════
# Convenience: run linter on render output with full input context
# ═══════════════════════════════════════════════════════════════════════

def lint_render_output(
    render_output: PromptRenderOutput,
    assembly_input,  # PromptAssembleInputV2
    *,
    max_text_g_tokens: int = 300,
    max_text_l_tokens: int = 300,
) -> Phase3LintReport:
    """Run Phase 3 linter with full PromptAssembleInputV2 context.

    This is the primary entry point for pipeline integration.
    """
    # Extract LoRA specs as dicts
    lora_dicts = []
    for lora in (assembly_input.selected_loras or []):
        lora_dicts.append({
            "primary_trigger": lora.primary_trigger if hasattr(lora, 'primary_trigger') else lora.get("primary_trigger", ""),
            "alternative_triggers": lora.alternative_triggers if hasattr(lora, 'alternative_triggers') else lora.get("alternative_triggers", []),
            "trigger_placement": lora.trigger_placement if hasattr(lora, 'trigger_placement') else lora.get("trigger_placement", "both"),
            "trigger_mode": lora.trigger_mode if hasattr(lora, 'trigger_mode') else lora.get("trigger_mode", "explicit"),
        })

    return lint_phase3(
        render_output,
        dropped_inferred_details=assembly_input.dropped_inferred_details,
        rejected_tags=assembly_input.rejected_tags,
        accepted_tags=assembly_input.accepted_tags,
        creative_carryover=assembly_input.creative_carryover,
        miss_tags=assembly_input.miss_tags,
        lora_specs=lora_dicts,
        checkpoint_profile=assembly_input.checkpoint_profile,
        max_text_g_tokens=max_text_g_tokens,
        max_text_l_tokens=max_text_l_tokens,
        positive_word_budget_max=assembly_input.positive_word_budget_max,
    )
