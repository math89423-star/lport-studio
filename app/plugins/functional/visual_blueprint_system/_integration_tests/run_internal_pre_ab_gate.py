"""Internal Pre-A/B Gate v2 — judge whether the system qualifies for formal human A/B testing.

Runs 20+ curated samples through the full pipeline (Sanitizer → Critic → TagReviewIR →
PromptAssemble → profile renderer → negative merger → quality_proxy).

SDXL v2 path: intent/vision → sanitizer → critic → TagReviewIR → PromptAssemble → ComfyUI

Outputs:
  - internal_gate_outputs_v2.jsonl  (per-sample machine records)
  - INTERNAL_PRE_AB_GATE_V2_REPORT.md (auto-generated summary)

Usage:
  cd <仓库根>
  python app/plugins/functional/visual_blueprint_system/_integration_tests/run_internal_pre_ab_gate.py
  python ... --disable-sanitizer  # bypass sanitizer
  python ... --disable-critic     # bypass critic
  python ... --bypass-middle-guards  # bypass both sanitizer + critic
"""

import json
import sys
import asyncio
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "backend"))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "plugins" / "functional"))

# ═══════════════════════════════════════════════════════════════════════════
# Middle guard defaults (Phase 2: R1 wiring — enabled by default)
# ═══════════════════════════════════════════════════════════════════════════

_middle_guards_bypass = False
_disable_sanitizer = False
_disable_critic = False

# ═══════════════════════════════════════════════════════════════════════════
# LLM config
# ═══════════════════════════════════════════════════════════════════════════

ACTIVE_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 2048,
}

# ═══════════════════════════════════════════════════════════════════════════
# Retriever setup (reused from run_real_llm_test.py pattern)
# ═══════════════════════════════════════════════════════════════════════════

def _build_real_retriever():
    """Instantiate the real DecomposedHybridRetriever pipeline."""
    status = {"retriever_status": "ok", "init_error": None}
    try:
        from sdxl_assets.glossary.src.retriever import ExactRetriever
        from sdxl_assets.glossary.src.vector_retriever import VectorRetriever
        from sdxl_assets.glossary.src.decomposed_retriever import DecomposedHybridRetriever
        exact = ExactRetriever()
        vector = VectorRetriever()
        retriever = DecomposedHybridRetriever(exact, vector)
        return retriever, status
    except FileNotFoundError as e:
        status["retriever_status"] = "unavailable"
        status["init_error"] = f"File not found: {e}"
        return None, status
    except ImportError as e:
        status["retriever_status"] = "unavailable"
        status["init_error"] = f"Import error: {e}"
        return None, status
    except Exception as e:
        status["retriever_status"] = "unavailable"
        status["init_error"] = f"Unexpected: {e}"
        return None, status


# ═══════════════════════════════════════════════════════════════════════════
# Task 2C: Suspicious tag detection rules
# ═══════════════════════════════════════════════════════════════════════════

# Exact count tag pattern: 1girl, 2boys, 3others, etc.
_EXACT_COUNT_RE = __import__('re').compile(r"^(\d+)(girl|boy|other)s?$")

# Romance/fetish tags that should only appear with explicit intent
_SUSPICIOUS_ROMANCE_TAGS = {
    "yaoi": {"reason": "BL/yaoi tag without explicit yaoi/BL/male-romance intent", "severity": "medium"},
    "yuri": {"reason": "GL/yuri tag without explicit yuri/GL/female-romance intent", "severity": "medium"},
}

# Scene-conflict rules: if intent mentions these locations, these tags are suspicious
_SCENE_CONFLICT_RULES = [
    {
        "intent_keywords": ["cafe", "café", "coffee shop", "cafe interior"],
        "suspicious_tags": ["living_room", "house", "bedroom", "kitchen"],
        "reason": "indoor scene tag conflicts with cafe/coffee-shop intent",
        "severity": "medium",
    },
    {
        "intent_keywords": ["restaurant", "dining"],
        "suspicious_tags": ["living_room", "bedroom"],
        "reason": "residential tag conflicts with restaurant intent",
        "severity": "medium",
    },
    {
        "intent_keywords": ["beach", "ocean", "sea", "coast"],
        "suspicious_tags": ["living_room", "bedroom", "classroom"],
        "reason": "indoor tag conflicts with beach/ocean intent",
        "severity": "high",
    },
]

# Accessory tags that are suspicious when intent doesn't mention them
_SUSPICIOUS_ACCESSORY_TAGS = {
    "hat": {"keywords": ["hat", "cap", "headwear", "headgear", "beret", "bonnet"], "reason": "headwear tag without hat/headwear in intent", "severity": "medium"},
    "glasses": {"keywords": ["glasses", "sunglasses", "spectacles", "eyewear"], "reason": "eyewear tag without glasses in intent", "severity": "low"},
    "cat_ears": {"keywords": ["cat ear", "nekomimi", "catgirl", "cat girl", "animal ear"], "reason": "cat_ears without nekomimi in intent", "severity": "medium"},
}


def _extract_intent_text(sample: dict) -> str:
    """Extract all English text from intent for keyword matching."""
    bp = sample.get("blueprint", {})
    parts = []
    pn = bp.get("panoramic_narrative", {})
    parts.append(pn.get("en", ""))
    for dim in (bp.get("dimension_narratives") or {}).values():
        parts.append(dim.get("en", ""))
    return " ".join(parts).lower()


def detect_suspicious_tags(sample: dict, final_positive: str,
                           expected_profile: str) -> List[dict]:
    """Rule-based suspicious tag detection.

    Returns list of {tag, reason, severity} hits.
    Does NOT rely on per-sample hand-written FP lists — these are global rules.
    """
    hits = []
    intent_text = _extract_intent_text(sample)
    pos_lower = final_positive.lower() if final_positive else ""
    pos_tags = set(t.strip().lower() for t in pos_lower.split(",") if t.strip())

    # Rule 1: Romance/fetish tags without explicit intent
    for tag, rule in _SUSPICIOUS_ROMANCE_TAGS.items():
        if tag in pos_tags:
            # Check if intent supports this tag
            tag_intent_ok = tag in intent_text
            if not tag_intent_ok:
                hits.append({"tag": tag, "reason": rule["reason"], "severity": rule["severity"]})

    # Rule 2: Scene-conflict tags
    for rule in _SCENE_CONFLICT_RULES:
        intent_match = any(kw in intent_text for kw in rule["intent_keywords"])
        if intent_match:
            for stag in rule["suspicious_tags"]:
                if stag in pos_tags:
                    hits.append({"tag": stag, "reason": rule["reason"], "severity": rule["severity"]})

    # Rule 3: Accessory tags without intent mention
    for tag, rule in _SUSPICIOUS_ACCESSORY_TAGS.items():
        if tag in pos_tags:
            tag_in_intent = any(kw in intent_text for kw in rule["keywords"])
            if not tag_in_intent:
                hits.append({"tag": tag, "reason": rule["reason"], "severity": rule["severity"]})

    # Rule 4: Multiple conflicting exact count tags (e.g., 2girls + 3girls + 4girls)
    exact_counts = {}
    for tag in pos_tags:
        m = _EXACT_COUNT_RE.match(tag)
        if m:
            suffix = m.group(2)
            exact_counts.setdefault(suffix, []).append(tag)
    for suffix, tags in exact_counts.items():
        if len(tags) > 1:
            hits.append({
                "tag": ", ".join(tags),
                "reason": f"multiple conflicting exact count tags ({suffix}): {tags}",
                "severity": "high",
            })

    # Rule 5: Solo intent but multiple_girls/multiple_boys present
    is_solo_intent = "solo" in intent_text or "1girl" in intent_text or "1boy" in intent_text or "1 person" in intent_text
    if is_solo_intent:
        for conflict_tag in ("multiple_girls", "multiple_boys", "multiple_others"):
            if conflict_tag in pos_tags:
                hits.append({
                    "tag": conflict_tag,
                    "reason": f"'{conflict_tag}' conflicts with solo/single-subject intent",
                    "severity": "high",
                })

    # Rule 6: Expected subject count mismatch
    # Check if intent says explicit count that doesn't match prompt
    # Normalize BOTH sides: strip optional 's' from count tags for comparison
    intent_exact_counts = set()
    for tag in intent_text.replace(",", " ").split():
        m = _EXACT_COUNT_RE.match(tag)
        if m:
            intent_exact_counts.add(f"{m.group(1)}{m.group(2)}")
    for raw_tag in exact_counts.get("girl", []) + exact_counts.get("boy", []):
        m2 = _EXACT_COUNT_RE.match(raw_tag)
        normalized_prompt_tag = f"{m2.group(1)}{m2.group(2)}" if m2 else raw_tag
        if normalized_prompt_tag not in intent_exact_counts and intent_exact_counts:
            hits.append({
                "tag": raw_tag,
                "reason": f"count tag '{normalized_prompt_tag}' not in intent expected counts: {sorted(intent_exact_counts)}",
                "severity": "high",
            })

    return hits


# ═══════════════════════════════════════════════════════════════════════════
# Task 2D: Profile correctness judgment
# ═══════════════════════════════════════════════════════════════════════════

def judge_profile_correctness(sample: dict, safety_report: dict) -> dict:
    """Judge whether the actual profile matches expected.

    Returns {profile_correct, actual_profile, system_side_issue, hard_fail, hard_fail_reason}.
    """
    expected = sample.get("expected_profile", "")
    actual = safety_report.get("checkpoint_profile", "") if safety_report else ""
    selection_mode = safety_report.get("profile_selection_mode", "unknown") if safety_report else "unknown"
    selection_warning = safety_report.get("profile_selection_warning", False) if safety_report else False

    profile_correct = (expected == actual)
    system_side_issue = not profile_correct

    hard_fail = False
    hard_fail_reason = ""

    # Hard fail rule: expected non-vanilla, actual is vanilla, mode is unknown_or_default
    if expected != "vanilla_sdxl" and actual == "vanilla_sdxl" and selection_mode in ("unknown_or_default", "default"):
        hard_fail = True
        hard_fail_reason = (
            f"wrong_default_profile: expected={expected} but got "
            f"actual={actual} with selection_mode={selection_mode}"
        )

    return {
        "profile_correct": profile_correct,
        "actual_profile": actual,
        "expected_profile": expected,
        "profile_selection_mode": selection_mode,
        "profile_selection_warning": selection_warning,
        "system_side_issue": system_side_issue,
        "hard_fail": hard_fail,
        "hard_fail_reason": hard_fail_reason,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Task 2E: Critical deferred tag classification
# ═══════════════════════════════════════════════════════════════════════════

# Categories considered "critical" when deferred (capped by PromptAssemble)
_CRITICAL_DEFERRED_CATEGORIES = {
    "character": "high",
    "body": "high",
    "clothing": "medium",
    "object": "high",       # key props
    "pose": "medium",
    "action": "medium",
    "composition": "medium",
    "scene": "high",        # key location/scene
}

# Tags that are individually high-severity regardless of category
_HIGH_SEVERITY_DEFERRED_TAGS = {
    # Subject count — always high
    "1girl", "2girls", "3girls", "4girls", "5girls",
    "1boy", "2boys", "3boys", "4boys", "5boys",
    "solo", "multiple_girls", "multiple_boys", "no_humans",
}


def classify_critical_deferred(compaction: dict) -> List[dict]:
    """Classify deferred accept tags by criticality.

    Returns list of {tag, category, severity, reason}.
    """
    deferred = compaction.get("deferred_accept_tags", []) if compaction else []
    if not deferred:
        return []

    critical = []
    for tag_info in deferred:
        tag_name = tag_info.get("tag", "?")
        category = (tag_info.get("category") or "").lower()
        base_severity = _CRITICAL_DEFERRED_CATEGORIES.get(category, "low")

        # Elevate severity for individually high-severity tags
        if tag_name.lower() in _HIGH_SEVERITY_DEFERRED_TAGS:
            base_severity = "high"

        if base_severity in ("high", "medium"):
            critical.append({
                "tag": tag_name,
                "category": category,
                "severity": base_severity,
                "reason": f"{category} tag '{tag_name}' deferred by PromptAssemble input cap (MAX_ACCEPT_TAGS_FOR_LLM2=18)",
            })

    # Sort by severity (high first)
    critical.sort(key=lambda x: (0 if x["severity"] == "high" else 1, x["tag"]))
    return critical


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

def _simple_token_count(text: str) -> int:
    """Rough token count."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def _derive_prompt_assemble_status(safety_report: dict, positive_text: str) -> dict:
    """Derive unified prompt_assemble machine status (same as Phase 1.1)."""
    sr_status = safety_report.get("status", "ok") if safety_report else "ok"
    message = safety_report.get("message", "") if safety_report else ""

    if sr_status == "llm_fallback":
        machine_status = "llm_fallback"
    elif "context_exceeded" in message.lower():
        machine_status = "context_exceeded"
    elif "parse" in message.lower() and "fail" in message.lower():
        machine_status = "parse_failed"
    else:
        machine_status = "ok"

    fallback_used = machine_status != "ok"
    fallback_reason = message if fallback_used else ""

    raw_json_leak = False
    if positive_text:
        stripped = positive_text.strip()
        raw_json_leak = bool(
            (stripped.startswith("{") and '"positive"' in stripped)
            or '"accept_tags"' in stripped
        )

    return {
        "status": machine_status,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,
        "raw_json_leak": raw_json_leak,
    }


def _derive_exclude_reasons(safety_report: dict) -> list:
    """Derive exclude_reasons (same as Phase 1.1)."""
    if not safety_report or not safety_report.get("exclude_from_ab_normal_pool", False):
        return []

    reasons = []
    sr_status = safety_report.get("status", "ok")
    message = safety_report.get("message", "")
    msg_lower = message.lower()

    if sr_status == "llm_fallback":
        reasons.append("llm_fallback")
    if "context_exceeded" in msg_lower or "truncated" in msg_lower:
        reasons.append("context_exceeded")
    if "parse" in msg_lower and "fail" in msg_lower:
        reasons.append("parse_failed")
    if "tool_exhausted" in msg_lower:
        reasons.append("tool_exhausted")
    if "raw_json" in msg_lower or "json_parse" in msg_lower:
        reasons.append("raw_json_guard")
    if safety_report.get("verification_unavailable_tokens"):
        reasons.append("verification_unavailable")
    if safety_report.get("requires_explicit_intent_tokens"):
        reasons.append("explicit_intent_token_from_llm")
    if safety_report.get("canonical_blocks"):
        reasons.append("canonical_blocks_present")
    if safety_report.get("profile_selection_warning"):
        reasons.append("profile_default_warning")
    if safety_report.get("critic_failed"):
        reasons.append("critic_failed")
    if safety_report.get("sanitizer_failed"):
        reasons.append("sanitizer_failed")

    compaction = safety_report.get("prompt_assemble_input_compaction", {})
    if compaction.get("_exhausted") or compaction.get("_fallback_used"):
        if "tool_exhausted" not in reasons:
            reasons.append("tool_exhausted")

    if not reasons:
        reasons.append("unknown")
    return reasons


def _compute_quality_proxy(sample: dict, final_positive: str) -> dict:
    """Compute quality_proxy with keyword matching + suspicious tag rules."""
    key_concepts = sample.get("intent_key_concepts", [])
    fp_concepts = sample.get("possible_false_positive_concepts", [])
    positive_lower = final_positive.lower() if final_positive else ""

    covered = []
    missing = []
    for concept in key_concepts:
        concept_lower = concept.lower()
        if concept_lower in positive_lower:
            covered.append(concept)
        else:
            tokens = [t for t in concept_lower.replace(",", " ").split() if len(t) > 2]
            if tokens and all(t in positive_lower for t in tokens):
                covered.append(concept)
            else:
                missing.append(concept)

    detected_fp = [c for c in fp_concepts if c.lower() in positive_lower]
    coverage_ratio = round(len(covered) / len(key_concepts), 3) if key_concepts else None

    # Task 2C: suspicious tag rules (global, not per-sample)
    expected_profile = sample.get("expected_profile", "")
    suspicious_hits = detect_suspicious_tags(sample, final_positive, expected_profile)

    return {
        "intent_key_concepts": key_concepts,
        "covered_key_concepts": covered,
        "missing_key_concepts": missing,
        "possible_false_positive_concepts": fp_concepts,
        "detected_false_positives": detected_fp,
        "suspicious_tag_hits": suspicious_hits,
        "coverage_ratio": coverage_ratio,
    }


def _build_gate_record(sample: dict, tag_review: dict, safety_report: dict,
                       final_positive: str, final_negative: str,
                       timing: dict,
                       sanitizer_report: dict = None,
                       critic_report: dict = None,
                       middle_guards_bypassed: bool = False,
                       middle_guard_errors: list = None) -> dict:
    """Build the full gate JSON record for one sample."""
    tr = tag_review or {}
    sr = safety_report or {}
    sanitizer_report = sanitizer_report or {}
    critic_report = critic_report or {}
    middle_guard_errors = middle_guard_errors or []

    # Profile correctness (Task 2D)
    profile_check = judge_profile_correctness(sample, sr)

    # PromptAssemble status
    prompt_assemble_status = _derive_prompt_assemble_status(sr, final_positive)

    # Exclude reasons
    exclude_from_ab = sr.get("exclude_from_ab_normal_pool", False)
    exclude_reasons = _derive_exclude_reasons(sr)

    # Compaction / truncation
    compaction = sr.get("prompt_assemble_input_compaction", {}) if sr else {}
    critical_deferred = classify_critical_deferred(compaction)

    # Quality proxy (Task 2C)
    quality_proxy = _compute_quality_proxy(sample, final_positive)

    # Negative trace
    neg_trace = sr.get("negative_renderer_trace", {}) if sr else {}
    renderer_trace = sr.get("renderer_trace", {}) if sr else {}

    return {
        "sample_id": sample["sample_id"],
        "intent": sample["blueprint"]["panoramic_narrative"]["cn"],
        "notes": sample.get("notes", ""),
        "expected_profile": sample.get("expected_profile", ""),
        "actual_profile": sr.get("checkpoint_profile", ""),
        "profile_correct": profile_check["profile_correct"],
        "profile_check": profile_check,

        "final_prompt": {
            "positive": final_positive,
            "negative": final_negative,
            "positive_char_count": len(final_positive),
            "negative_char_count": len(final_negative),
            "positive_token_count": _simple_token_count(final_positive),
            "negative_token_count": _simple_token_count(final_negative),
        },

        "prompt_assemble": prompt_assemble_status,

        "pipeline_integrity": {
            "empty_prompt": len(final_positive.strip()) == 0,
            "canonical_blocks": sr.get("canonical_blocks", []),
            "destructive_removed_tokens": sr.get("destructive_removed_tokens", []),
            "verification_unavailable_tokens": sr.get("verification_unavailable_tokens", []),
            "exclude_from_ab_normal_pool": exclude_from_ab,
            "exclude_reasons": exclude_reasons,
        },

        # ── Phase 2: R1 Middle Guards ──
        "middle_guards": {
            "sanitizer_applied": not middle_guards_bypassed and not _disable_sanitizer,
            "sanitizer_report": sanitizer_report,
            "sanitizer_failed": sanitizer_report.get("status") == "failed",
            "critic_applied": not middle_guards_bypassed and not _disable_critic,
            "critic_report": critic_report,
            "critic_failed": critic_report.get("status") not in ("ok", "ok_with_schema_warnings"),
            "middle_guards_bypassed": middle_guards_bypassed,
            "middle_guard_errors": middle_guard_errors,
        },

        "profile_prompt_mechanics": {
            "profile_injected_tokens": sr.get("profile_injected_tokens", []),
            "profile_structure_block": renderer_trace.get("profile_structure_block", []),
            "anti_collapse_baseline_applied": neg_trace.get("anti_collapse_baseline_applied", False),
            "baseline_token_count": neg_trace.get("baseline_token_count", 0),
            "baseline_was_trimmed": neg_trace.get("baseline_was_trimmed", False),
            "embedding_negative_count": neg_trace.get("embedding_negative_count", 0),
        },

        "truncation_exposure": {
            "accept_total": compaction.get("original_accept_count", 0),
            "sent_accept_count": compaction.get("sent_accept_count", 0),
            "deferred_accept_count": compaction.get("deferred_accept_count", 0),
            "deferred_accept_tags": compaction.get("deferred_accept_tags", []),
            "critical_deferred_tags": critical_deferred,
        },

        # ── Phase 2.5B: Prompt contract trace ──
        "prompt_contract": {
            "tag_review_ir": tr.get("_tag_review_ir_prompt_trace", {}),
            "prompt_assemble": sr.get("_prompt_assemble_trace", {}),
        },

        "quality_proxy": quality_proxy,

        "collapse_assessment": {
            "image_generated": False,
            "broken_hands": None,
            "broken_limbs": None,
            "extra_digits": None,
            "missing_fingers": None,
            "plastic_texture": None,
            "major_structure_error": None,
            "usable_first_image": None,
            "judge_notes": "",
        },

        "latency": {
            "elapsed_seconds": round(timing.get("total", 0), 2),
            "retriever_ms": timing.get("retriever_ms"),
            "tag_review_ir_ms": timing.get("tag_review_ir_ms"),
            "prompt_assemble_ms": timing.get("prompt_assemble_ms"),
            "prompt_assemble_ms": timing.get("prompt_assemble_ms"),
        },
    }


# ═══════════════════════════════════════════════════════════════════════════
# Per-sample runner
# ═══════════════════════════════════════════════════════════════════════════

async def run_single_sample(sample: dict, real_retriever) -> dict:
    """Run one sample through the full pipeline with real retriever.

    Returns the full gate JSON record.
    """
    from app.plugins.functional.common.llm.llm_client import LLMClient

    t_total_start = time.time()
    timing = {}

    # Monkey-patch LLM config
    _orig_get_config = LLMClient.get_llm_config_from_db
    _orig_get_options = LLMClient.get_llm_config_options
    _orig_get_default = LLMClient.get_default_llm_config_id
    LLMClient.get_llm_config_from_db = lambda self, cid=None: ACTIVE_CONFIG
    LLMClient.get_llm_config_options = lambda self: []
    LLMClient.get_default_llm_config_id = lambda self: ""

    _RealDHR = type(real_retriever)

    class _RetrieverProxy:
        DIMENSION_TO_CATEGORY = _RealDHR.DIMENSION_TO_CATEGORY
        SINGLE_CHAR_WHITELIST = _RealDHR.SINGLE_CHAR_WHITELIST
        HIGH_RISK_CATEGORIES = _RealDHR.HIGH_RISK_CATEGORIES
        HIGH_RISK_TAGS = _RealDHR.HIGH_RISK_TAGS
        H6_IP_FRANCHISE_GATE = _RealDHR.H6_IP_FRANCHISE_GATE
        _EXACT_COUNT_RE = getattr(_RealDHR, '_EXACT_COUNT_RE', None)
        _APPROXIMATE_COUNT_TAGS = getattr(_RealDHR, '_APPROXIMATE_COUNT_TAGS', set())
        _CN_NUM_MAP = getattr(_RealDHR, '_CN_NUM_MAP', {})
        _EN_NUM_MAP = getattr(_RealDHR, '_EN_NUM_MAP', {})

        def __new__(cls, *args, **kwargs):
            return real_retriever

        @staticmethod
        def _infer_matched_field(result, matched_unit):
            return _RealDHR._infer_matched_field(result, matched_unit)

        @staticmethod
        def _enrich_explain(results):
            return _RealDHR._enrich_explain(results)

        @staticmethod
        def _normalize_retrieval_method(matched_source):
            return _RealDHR._normalize_retrieval_method(matched_source)

        @staticmethod
        def _word_boundary_match(token, text):
            return _RealDHR._word_boundary_match(token, text)

    sanitizer_report = {}
    critic_report = {}
    middle_guard_errors = []
    bypassed = _middle_guards_bypass
    blueprint = sample["blueprint"]

    try:
        from unittest.mock import patch as _patch

        with _patch(
            "sdxl_assets.glossary.src."
            "decomposed_retriever.DecomposedHybridRetriever",
            new=_RetrieverProxy,
        ):
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            # ── Phase 2: R1 Middle Guard — Sanitizer ──
            if not bypassed and not _disable_sanitizer:
                try:
                    from app.plugins.functional.visual_blueprint_system.blueprint_sanitizer.plugin import BlueprintSanitizerPlugin
                    t_san = time.time()
                    sanitizer = BlueprintSanitizerPlugin()
                    san_result = await sanitizer.execute({
                        "visual_blueprint": blueprint,
                        "enable_phantom_props": True,
                        "enable_anatomy_check": True,
                        "enable_entity_count": True,
                        "enable_environment_intrusion": True,
                        "enable_sdxl_pollution": True,
                    }, {})
                    sanitizer_report = san_result.get("sanitizer_report", {})
                    sanitizer_report["status"] = "ok"
                    blueprint = san_result.get("visual_blueprint", blueprint)
                    timing["sanitizer_ms"] = round((time.time() - t_san) * 1000)
                except Exception as e:
                    sanitizer_report = {"status": "failed", "error": str(e)}
                    middle_guard_errors.append(f"sanitizer: {e}")
                    timing["sanitizer_ms"] = None

            # ── Phase 2: R1 Middle Guard — Critic ──
            if not bypassed and not _disable_critic:
                try:
                    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin
                    t_crit = time.time()
                    critic = BlueprintCriticPlugin()
                    # Monkey-patch critic LLM to use ACTIVE_CONFIG
                    critic.llm_client.get_llm_config_from_db = lambda cid=None: ACTIVE_CONFIG
                    critic.llm_client.get_llm_config_options = lambda: []
                    critic.llm_client.get_default_llm_config_id = lambda: ""
                    crit_result = await critic.execute({
                        "visual_blueprint": blueprint,
                        "llm_config_id": "",
                        "language": "en",
                        "enable_spatial_logic": True,
                        "enable_anatomy_check": True,
                        "enable_context_consistency": True,
                        "enable_vocab_elevation": True,
                    }, {})
                    critic_report = crit_result.get("critic_report", {})
                    critic_errors = critic_report.get("errors", [])
                    # Distinguish hard LLM failures from soft schema validation warnings
                    hard_errors = [e for e in critic_errors if "Pydantic schema" not in str(e)]
                    if hard_errors:
                        critic_report["status"] = "failed"
                        middle_guard_errors.append(f"critic: {hard_errors}")
                    elif critic_errors:
                        # Schema validation warnings only — critic LLM worked
                        critic_report["status"] = "ok_with_schema_warnings"
                        critic_report["schema_warnings"] = critic_errors
                    else:
                        critic_report["status"] = "ok"
                    blueprint = crit_result.get("visual_blueprint", blueprint)
                    timing["critic_ms"] = round((time.time() - t_crit) * 1000)
                except Exception as e:
                    critic_report = {"status": "failed", "error": str(e)}
                    middle_guard_errors.append(f"critic: {e}")
                    timing["critic_ms"] = None

            # TagReviewIR
            t1 = time.time()
            tag_review_ir = TagRetrieveReviewPlugin()
            tag_review_ir_result = await tag_review_ir.execute({
                "visual_blueprint": blueprint,
                "llm_config_id": "4",
                "enable_llm_review": True,
                "checkpoint_profile": sample["checkpoint_profile"],
            }, {})
            tag_review = tag_review_ir_result.get("tag_review", {})
            timing["tag_review_ir_ms"] = round((time.time() - t1) * 1000)

            # PromptAssemble
            t2 = time.time()
            prompt_assemble = PromptAssemblePlugin()
            result = await prompt_assemble.execute({
                "tag_review": tag_review,
                "selected_loras": [],
                "llm_config_id": "4",
                "language": "en",
                "checkpoint_profile": sample["checkpoint_profile"],
            }, {})
            timing["prompt_assemble_ms"] = round((time.time() - t2) * 1000)

            final_pos = result.get("positive_text_g", "")
            final_neg = result.get("negative_text_g", "")
            safety_report = result.get("safety_report", {})

            # Propagate middle guard errors to safety_report for exclusion
            if critic_report.get("status") not in ("ok", "ok_with_schema_warnings"):
                safety_report["critic_failed"] = True
                safety_report["exclude_from_ab_normal_pool"] = True
            if sanitizer_report.get("status") == "failed":
                safety_report["sanitizer_failed"] = True
                safety_report["exclude_from_ab_normal_pool"] = True

            timing["total"] = time.time() - t_total_start

            return _build_gate_record(sample, tag_review, safety_report,
                                      final_pos, final_neg, timing,
                                      sanitizer_report=sanitizer_report,
                                      critic_report=critic_report,
                                      middle_guards_bypassed=bypassed,
                                      middle_guard_errors=middle_guard_errors)

    finally:
        LLMClient.get_llm_config_from_db = _orig_get_config
        LLMClient.get_llm_config_options = _orig_get_options
        LLMClient.get_default_llm_config_id = _orig_get_default


# ═══════════════════════════════════════════════════════════════════════════
# Task 2F: Markdown Report Generation
# ═══════════════════════════════════════════════════════════════════════════

def _generate_gate_report(records: List[dict], elapsed_total: float) -> str:
    """Generate INTERNAL_PRE_AB_GATE_V2_REPORT.md from gate records."""
    lines = []
    lines.append("# Internal Pre-A/B Gate v2 Report")
    lines.append("")
    lines.append(f"> Auto-generated from {len(records)} gate JSONL records")
    lines.append("> SDXL v2 path: Sanitizer → Critic → TagReviewIR → PromptAssemble")
    lines.append("> All table data derived from machine fields — zero hand-writing")
    lines.append("")

    total = len(records)

    # ── Pool breakdown ──
    excluded = [r for r in records if r["pipeline_integrity"]["exclude_from_ab_normal_pool"]]
    normal = [r for r in records if not r["pipeline_integrity"]["exclude_from_ab_normal_pool"]]
    fallback_records = [r for r in records if r["prompt_assemble"]["fallback_used"]]
    empty_prompt = [r for r in records if r["pipeline_integrity"]["empty_prompt"]]
    raw_leak = [r for r in records if r["prompt_assemble"]["raw_json_leak"]]
    profile_wrong = [r for r in records if not r["profile_correct"]]
    profile_hard_fail = [r for r in records if r["profile_check"]["hard_fail"]]

    # ── Middle guards ──
    sanitizer_applied = [r for r in records if r.get("middle_guards", {}).get("sanitizer_applied")]
    sanitizer_failed = [r for r in records if r.get("middle_guards", {}).get("sanitizer_failed")]
    critic_applied = [r for r in records if r.get("middle_guards", {}).get("critic_applied")]
    critic_failed = [r for r in records if r.get("middle_guards", {}).get("critic_failed")]
    middle_guards_bypassed_count = sum(1 for r in records if r.get("middle_guards", {}).get("middle_guards_bypassed"))

    # ── Anti-collapse stats ──
    baseline_applied = [r for r in records if r["profile_prompt_mechanics"]["anti_collapse_baseline_applied"]]
    baseline_trimmed = [r for r in records if r["profile_prompt_mechanics"]["baseline_was_trimmed"]]

    # ── Coverage stats ──
    coverages = [r["quality_proxy"]["coverage_ratio"] for r in records
                 if r["quality_proxy"]["coverage_ratio"] is not None]
    avg_coverage = round(sum(coverages) / len(coverages), 3) if coverages else 0
    all_with_coverage = [(r["sample_id"], r["quality_proxy"]["coverage_ratio"])
                         for r in records if r["quality_proxy"]["coverage_ratio"] is not None]
    all_with_coverage.sort(key=lambda x: x[1])
    lowest_5 = all_with_coverage[:5]

    # ── Suspicious / FP / critical deferred aggregation ──
    all_suspicious = []
    for r in records:
        for hit in r["quality_proxy"].get("suspicious_tag_hits", []):
            all_suspicious.append({"sample_id": r["sample_id"], **hit})
    all_fp = []
    for r in records:
        for fp in r["quality_proxy"].get("detected_false_positives", []):
            all_fp.append({"sample_id": r["sample_id"], "tag": fp})
    all_critical_def = []
    for r in records:
        for cd in r["truncation_exposure"].get("critical_deferred_tags", []):
            all_critical_def.append({"sample_id": r["sample_id"], **cd})

    # ── Exclude reason breakdown ──
    exclude_reason_counts = {}
    for r in excluded:
        for reason in r["pipeline_integrity"].get("exclude_reasons", []):
            exclude_reason_counts[reason] = exclude_reason_counts.get(reason, 0) + 1

    # ════════════════ Header summary ════════════════
    lines.append("## 1. Gate Summary")
    lines.append("")
    lines.append(f"| Metric | Value |")
    lines.append(f"|---|---|")
    lines.append(f"| Total samples | {total} |")
    lines.append(f"| Normal pool (eligible for A/B) | {len(normal)} |")
    lines.append(f"| Excluded pool (NOT eligible) | {len(excluded)} |")
    lines.append(f"| PromptAssemble fallback count | {len(fallback_records)} |")
    lines.append(f"| Raw JSON leak count | {len(raw_leak)} |")
    lines.append(f"| Empty prompt count | {len(empty_prompt)} |")
    lines.append(f"| Profile wrong count | {len(profile_wrong)} |")
    lines.append(f"| Profile hard fail count | {len(profile_hard_fail)} |")
    lines.append(f"| Sanitizer applied | {len(sanitizer_applied)}/{total} |")
    lines.append(f"| Sanitizer failed | {len(sanitizer_failed)}/{total} |")
    lines.append(f"| Critic applied | {len(critic_applied)}/{total} |")
    lines.append(f"| Critic failed | {len(critic_failed)}/{total} |")
    lines.append(f"| Middle guards bypassed | {middle_guards_bypassed_count}/{total} |")
    lines.append(f"| Baseline applied | {len(baseline_applied)}/{total} |")
    lines.append(f"| Baseline trimmed | {len(baseline_trimmed)}/{total} |")
    lines.append(f"| Avg coverage ratio | {avg_coverage} |")
    lines.append(f"| Elapsed total | {elapsed_total:.0f}s |")
    lines.append("")

    # ════════════════ Excluded pool ════════════════
    if excluded:
        lines.append("## 2. Excluded Pool Breakdown")
        lines.append("")
        lines.append("> **IMPORTANT**: excluded samples are NOT removed from the denominator.")
        lines.append("> They are reported separately so gate reviewers can decide whether the exclusion")
        lines.append("> criteria themselves are too aggressive or too permissive.")
        lines.append("")
        lines.append("### By Reason")
        lines.append("")
        for reason, count in sorted(exclude_reason_counts.items(), key=lambda x: -x[1]):
            lines.append(f"- **{reason}**: {count} sample(s)")
        lines.append("")
        lines.append("### Excluded Sample List")
        lines.append("")
        lines.append("| Sample ID | Profile | PromptAssemble | Reasons |")
        lines.append("|---|---|---|---|")
        for r in excluded:
            reasons = ", ".join(r["pipeline_integrity"].get("exclude_reasons", []))
            lines.append(f"| {r['sample_id']} | {r['actual_profile']} | {r['prompt_assemble']['status']} | {reasons} |")
        lines.append("")
    else:
        lines.append("## 2. Excluded Pool")
        lines.append("")
        lines.append("No samples excluded from A/B pool.")
        lines.append("")

    # ════════════════ Profile correctness ════════════════
    lines.append("## 3. Profile Correctness")
    lines.append("")
    lines.append("| Sample ID | Expected | Actual | Correct | Hard Fail | Reason |")
    lines.append("|---|---|---|---|---|---|")
    for r in records:
        pc = r["profile_check"]
        correct_icon = "OK" if pc["profile_correct"] else "WRONG"
        hf_icon = "HARD FAIL" if pc["hard_fail"] else "—"
        reason = pc.get("hard_fail_reason", "") or "—"
        lines.append(f"| {r['sample_id']} | {pc['expected_profile']} | {pc['actual_profile']} "
                     f"| {correct_icon} | {hf_icon} | {reason} |")
    lines.append("")

    # ════════════════ Per-sample status table ════════════════
    lines.append("## 4. Per-Sample Status")
    lines.append("")
    lines.append("| Sample ID | Profile | PromptAssemble | Fallback | Empty | Excluded | Cov | FP | Suspicious | Crit Def |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in records:
        fallback_icon = "YES" if r["prompt_assemble"]["fallback_used"] else "—"
        empty_icon = "YES" if r["pipeline_integrity"]["empty_prompt"] else "—"
        excluded_icon = "YES" if r["pipeline_integrity"]["exclude_from_ab_normal_pool"] else "—"
        cov = r["quality_proxy"]["coverage_ratio"]
        cov_str = f"{cov:.2f}" if cov is not None else "N/A"
        fp_count = len(r["quality_proxy"].get("detected_false_positives", []))
        susp_count = len(r["quality_proxy"].get("suspicious_tag_hits", []))
        crit_count = len(r["truncation_exposure"].get("critical_deferred_tags", []))
        lines.append(f"| {r['sample_id']} | {r['actual_profile']} | {r['prompt_assemble']['status']} "
                     f"| {fallback_icon} | {empty_icon} | {excluded_icon} | {cov_str} | {fp_count} | {susp_count} | {crit_count} |")
    lines.append("")

    # ════════════════ Coverage ════════════════
    lines.append("## 5. Coverage Ratio")
    lines.append("")
    lines.append(f"- **Average**: {avg_coverage}")
    lines.append(f"- **Lowest 5**:")
    for sid, cov in lowest_5:
        lines.append(f"  - {sid}: {cov:.3f}")
    lines.append("")

    # ════════════════ FP & Suspicious ════════════════
    if all_fp:
        lines.append("## 6. Detected False Positives")
        lines.append("")
        for fp in all_fp:
            lines.append(f"- `{fp['tag']}` in **{fp['sample_id']}**")
        lines.append("")

    if all_suspicious:
        lines.append("## 7. Suspicious Tag Hits (Rule-Based)")
        lines.append("")
        lines.append("| Sample ID | Tag | Severity | Reason |")
        lines.append("|---|---|---|---|")
        for hit in all_suspicious:
            lines.append(f"| {hit['sample_id']} | `{hit['tag']}` | {hit['severity']} | {hit['reason']} |")
        lines.append("")

    if all_critical_def:
        lines.append("## 8. Critical Deferred Tags")
        lines.append("")
        lines.append("| Sample ID | Tag | Category | Severity |")
        lines.append("|---|---|---|---|")
        for cd in all_critical_def:
            lines.append(f"| {cd['sample_id']} | `{cd['tag']}` | {cd['category']} | {cd['severity']} |")
        lines.append("")

    # ════════════════ Collapse assessment needed ════════════════
    lines.append("## 9. Samples Requiring Manual Collapse Assessment")
    lines.append("")
    lines.append("All samples require visual inspection. Priority order:")
    lines.append("")
    collapse_priority = []
    for r in records:
        priority = 0
        if r["prompt_assemble"]["fallback_used"]:
            priority += 10
        if r["pipeline_integrity"]["empty_prompt"]:
            priority += 10
        if r["profile_prompt_mechanics"]["baseline_was_trimmed"]:
            priority += 5
        if r["truncation_exposure"]["critical_deferred_tags"]:
            priority += 3
        if r["quality_proxy"].get("suspicious_tag_hits"):
            priority += 2
        collapse_priority.append((priority, r["sample_id"], r))
    collapse_priority.sort(key=lambda x: -x[0])

    for priority, sid, r in collapse_priority:
        flags = []
        if r["prompt_assemble"]["fallback_used"]:
            flags.append("fallback")
        if r["pipeline_integrity"]["empty_prompt"]:
            flags.append("empty_prompt")
        if r["profile_prompt_mechanics"]["baseline_was_trimmed"]:
            flags.append("baseline_trimmed")
        flag_str = ", ".join(flags) if flags else "—"
        lines.append(f"- **{sid}** (priority={priority}): {flag_str}")
    lines.append("")

    # ════════════════ Verdict ════════════════
    lines.append("## 10. Gate Verdict")
    lines.append("")

    # Compute pass conditions
    fallback_rate = len(fallback_records) / total if total else 0
    empty_rate = len(empty_prompt) / total if total else 0
    leak_count = len(raw_leak)
    hf_count = len(profile_hard_fail)

    passes = []
    fails = []

    if fallback_rate <= 0.25:
        passes.append(f"Fallback rate {fallback_rate:.0%} <= 25% threshold")
    else:
        fails.append(f"Fallback rate {fallback_rate:.0%} > 25% threshold")

    if empty_rate <= 0.10:
        passes.append(f"Empty prompt rate {empty_rate:.0%} <= 10% threshold")
    else:
        fails.append(f"Empty prompt rate {empty_rate:.0%} > 10% threshold")

    if leak_count == 0:
        passes.append(f"Zero raw JSON leaks")
    else:
        fails.append(f"{leak_count} raw JSON leak(s) detected")

    if hf_count == 0:
        passes.append(f"Zero profile hard fails")
    else:
        fails.append(f"{hf_count} profile hard fail(s)")

    if avg_coverage >= 0.40:
        passes.append(f"Average coverage {avg_coverage:.3f} >= 0.40")
    else:
        fails.append(f"Average coverage {avg_coverage:.3f} < 0.40")

    lines.append("### Pass Conditions")
    lines.append("")
    for p in passes:
        lines.append(f"- [x] {p}")
    lines.append("")
    lines.append("### Fail Conditions")
    lines.append("")
    for f in fails:
        lines.append(f"- [ ] {f}")
    lines.append("")

    if fails:
        lines.append("### Verdict: **NOT READY** for human A/B")
        lines.append("")
        lines.append("Address the failing conditions above before proceeding to Phase 3.")
    else:
        lines.append("### Verdict: **CONDITIONALLY READY** for Phase 3 manual collapse assessment; not yet cleared for formal human A/B.")
        lines.append("")
        lines.append("Current gate is an **automated prompt readiness gate**, not an image quality gate.")
        lines.append("All automated prompt checks pass. Proceed to Phase 3 image generation + collapse assessment.")
        lines.append("")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"*Report generated by run_internal_pre_ab_gate.py — {len(records)} samples*")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════

async def main():
    global _middle_guards_bypass, _disable_sanitizer, _disable_critic
    import argparse
    parser = argparse.ArgumentParser(description="Internal Pre-A/B Gate v2")
    parser.add_argument("--sample-id", type=str, default=None,
                        help="Run only a specific sample by ID")
    parser.add_argument("--disable-sanitizer", action="store_true",
                        help="Bypass Sanitizer middle guard")
    parser.add_argument("--disable-critic", action="store_true",
                        help="Bypass Critic middle guard")
    parser.add_argument("--bypass-middle-guards", action="store_true",
                        help="Bypass both Sanitizer and Critic")
    args = parser.parse_args()

    _middle_guards_bypass = args.bypass_middle_guards
    _disable_sanitizer = args.disable_sanitizer or _middle_guards_bypass
    _disable_critic = args.disable_critic or _middle_guards_bypass

    t_total_start = time.time()

    print("=" * 80)
    print("  Internal Pre-A/B Gate v2 (SDXL v2: Sanitizer → Critic → TagReviewIR → PromptAssemble)")
    print("=" * 80)
    print(f"  sanitizer={'OFF' if _disable_sanitizer else 'ON'}  "
          f"critic={'OFF' if _disable_critic else 'ON'}  "
          f"bypass_middle_guards={_middle_guards_bypass}")
    print()

    # Load samples
    samples_path = Path(__file__).parent / "internal_gate_samples_v1.json"
    with open(samples_path, "r", encoding="utf-8") as f:
        samples = json.load(f)
    print(f"Loaded {len(samples)} samples from {samples_path.name}")

    # Filter
    if args.sample_id:
        samples = [s for s in samples if s["sample_id"] == args.sample_id]
        if not samples:
            print(f"No sample found with id={args.sample_id}")
            return
        print(f"Filtered to 1 sample: {args.sample_id}")
    print()

    # Init real retriever
    real_retriever, retriever_status = _build_real_retriever()
    if real_retriever is None:
        print(f"FATAL: Real retriever unavailable — {retriever_status['init_error']}")
        return
    print(f"[real retriever] Connected — tags.json index loaded")
    print()

    records = []

    for i, sample in enumerate(samples):
        sid = sample["sample_id"]
        profile = sample["checkpoint_profile"]
        print(f"[{i+1}/{len(samples)}] {sid} ({profile})")
        cn_intent = sample["blueprint"]["panoramic_narrative"]["cn"][:70]
        print(f"  Intent: {cn_intent}")

        try:
            record = await run_single_sample(sample, real_retriever)

            # Console summary
            fp = record["final_prompt"]
            prompt_assemble = record["prompt_assemble"]
            pi = record["pipeline_integrity"]
            qp = record["quality_proxy"]
            pc = record["profile_check"]

            print(f"  Pos ({fp['positive_char_count']} chars): {fp['positive'][:120]}...")
            print(f"  Neg ({fp['negative_char_count']} chars): {fp['negative'][:80]}...")
            print(f"  prompt_assemble: status={prompt_assemble['status']} fallback={prompt_assemble['fallback_used']} "
                  f"leak={prompt_assemble['raw_json_leak']}")
            print(f"  profile: expected={pc['expected_profile']} actual={pc['actual_profile']} "
                  f"correct={pc['profile_correct']} hard_fail={pc['hard_fail']}")
            if pi["exclude_from_ab_normal_pool"]:
                print(f"  EXCLUDED: {pi['exclude_reasons']}")
            if qp["suspicious_tag_hits"]:
                hits_str = ", ".join(h["tag"] for h in qp["suspicious_tag_hits"])
                print(f"  suspicious: {hits_str}")
            tr = record["truncation_exposure"]
            if tr["critical_deferred_tags"]:
                cd_str = ", ".join(cd["tag"] for cd in tr["critical_deferred_tags"])
                print(f"  critical_deferred: {cd_str}")
            print(f"  coverage={qp['coverage_ratio']} "
                  f"fp={qp['detected_false_positives']} "
                  f"elapsed={record['latency']['elapsed_seconds']}s")

            records.append(record)

        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback
            traceback.print_exc()
            # Build error record
            records.append({
                "sample_id": sid,
                "intent": sample["blueprint"]["panoramic_narrative"].get("cn", ""),
                "notes": sample.get("notes", ""),
                "expected_profile": sample.get("expected_profile", ""),
                "actual_profile": "",
                "profile_correct": None,
                "profile_check": {"error": str(e), "hard_fail": False, "hard_fail_reason": "", "profile_correct": None, "expected_profile": sample.get("expected_profile", ""), "actual_profile": "", "system_side_issue": True, "profile_selection_mode": "unknown", "profile_selection_warning": False},
                "final_prompt": {"positive": "", "negative": "", "positive_char_count": 0,
                                 "negative_char_count": 0, "positive_token_count": 0, "negative_token_count": 0},
                "prompt_assemble": {"status": "error", "fallback_used": True, "fallback_reason": str(e), "raw_json_leak": False},
                "pipeline_integrity": {"empty_prompt": True, "canonical_blocks": [], "destructive_removed_tokens": [],
                                       "verification_unavailable_tokens": [], "exclude_from_ab_normal_pool": True,
                                       "exclude_reasons": ["runner_error"]},
                "middle_guards": {
                    "sanitizer_applied": False, "sanitizer_report": {}, "sanitizer_failed": True,
                    "critic_applied": False, "critic_report": {}, "critic_failed": True,
                    "middle_guards_bypassed": _middle_guards_bypass, "middle_guard_errors": [str(e)],
                },
                "profile_prompt_mechanics": {"profile_injected_tokens": [], "profile_structure_block": [],
                                             "anti_collapse_baseline_applied": False, "baseline_token_count": 0,
                                             "baseline_was_trimmed": False, "embedding_negative_count": 0},
                "truncation_exposure": {"accept_total": 0, "sent_accept_count": 0, "deferred_accept_count": 0,
                                        "deferred_accept_tags": [], "critical_deferred_tags": []},
                "prompt_contract": {"tag_review_ir": {}, "prompt_assemble": {}},
                "quality_proxy": {"intent_key_concepts": [], "covered_key_concepts": [], "missing_key_concepts": [],
                                  "possible_false_positive_concepts": [], "detected_false_positives": [],
                                  "suspicious_tag_hits": [], "coverage_ratio": None},
                "collapse_assessment": {"image_generated": False, "broken_hands": None, "broken_limbs": None,
                                        "extra_digits": None, "missing_fingers": None, "plastic_texture": None,
                                        "major_structure_error": None, "usable_first_image": None, "judge_notes": ""},
                "latency": {"elapsed_seconds": 0, "retriever_ms": None, "tag_review_ir_ms": None,
                            "prompt_assemble_ms": None, "prompt_assemble_ms": None},
            })

        print()

    elapsed_total = time.time() - t_total_start

    # ── Write JSONL ──
    out_dir = Path(__file__).parent
    jsonl_path = out_dir / "internal_gate_outputs_v2.jsonl"
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"JSONL written: {jsonl_path} ({len(records)} records)")
    print()

    # ── Generate report ──
    report_md = _generate_gate_report(records, elapsed_total)
    report_path = out_dir / "INTERNAL_PRE_AB_GATE_V2_REPORT.md"
    report_path.write_text(report_md, encoding="utf-8")
    print(f"Report written: {report_path}")
    print()

    # ── Console summary ──
    excluded = [r for r in records if r["pipeline_integrity"]["exclude_from_ab_normal_pool"]]
    fallback = [r for r in records if r["prompt_assemble"]["fallback_used"]]
    empty = [r for r in records if r["pipeline_integrity"]["empty_prompt"]]
    raw_leak = [r for r in records if r["prompt_assemble"]["raw_json_leak"]]
    hf = [r for r in records if r["profile_check"].get("hard_fail")]

    print("=" * 80)
    print("GATE SUMMARY")
    print("=" * 80)
    print(f"  Total:          {len(records)}")
    print(f"  Normal pool:    {len(records) - len(excluded)}")
    print(f"  Excluded pool:  {len(excluded)}")
    print(f"  Fallback:       {len(fallback)}")
    print(f"  Empty prompt:   {len(empty)}")
    print(f"  Raw JSON leak:  {len(raw_leak)}")
    print(f"  Profile HF:     {len(hf)}")
    print(f"  Elapsed:        {elapsed_total:.0f}s")
    print()
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
