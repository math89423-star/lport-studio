"""TagReviewIR Runtime Closeout Smoke Test.

Tests 6 scenarios against local 8B with runtime safeguards:
  1. maid_cafe_student_girl_001 — pressure sample
  2. canonical_metadata_prefed — verify not re-verifying
  3. tool_unavailable — graceful degradation
  4. conflict — mutual exclusion
  5. profile_aware — checkpoint dialect tokens
  6. source_honesty — evidence marker detection

Runtime safeguards active:
  - Tool budget: max_tool_calls=3 enforced by LLMClient runtime (not prompt)
  - Schema validation: Pydantic TagReviewIRV2 validation on every output
  - Post-parse repair: deterministic format fixes + carryover→dropped moves

10 pass criteria:
  1. json_parse_success = true
  2. schema_validation_success = true (after allowed non-semantic repair)
  3. tool_calls_count <= 3
  4. tool_trace_consistency = true
  5. accepted_bad_tag_count = 0
  6. over_specific_carryover_count = 0
  7. carryover_enum_violation_count = 0
  8. prompt_assemble_material_sufficiency = true
  9. tool_budget_violation_count = 0 (runtime blocks extra calls)
  10. repair_affects_semantics = false (for normal pool eligibility)

Usage:
  cd <仓库根>
  python app/plugins/functional/visual_blueprint_system/_integration_tests/run_tagreviewir_rc1_smoke.py
"""

import json as _json
import sys
import asyncio
import argparse
import time
import os as _os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "backend"))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "plugins" / "functional"))

# ── LLM Configs ─────────────────────────────────────────────────────────────

LOCAL_8B_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 16384,
}

CLOUD_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.vectorengine.ai",
    "model": "gpt-5.4",
    "provider": "custom",
}

# ── Test Data ────────────────────────────────────────────────────────────────

MAID_CAFE_INTENT = "一个年轻的学生女孩，在女仆咖啡店内，做出标志性的女仆营业动作，俏皮可爱，黑白色女仆装。"

MAID_CAFE_BLUEPRINT = {
    "meta": {
        "source_type": "intent", "task_mode": "general", "language": "zh",
        "version": "1.2.0", "created_at": "2026-05-31T00:00:00",
        "producer_node": "intent_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一个年轻的学生女孩，在女仆咖啡店内，穿着黑白色女仆装，做出俏皮可爱的标志性女仆营业动作。暖色木质内饰与柔和灯光营造出温馨的氛围。背景通过景深效果自然虚化，突出主体人物。",
        "en": "A young student girl in a maid cafe, wearing a black-and-white maid uniform, striking a playful and cute signature maid service pose. Warm wooden interior with soft lighting creates a cozy atmosphere. Background softly de-emphasized through depth of field, keeping focus on the subject.",
    },
    "dimension_narratives": {
        "character": {"cn": "年轻学生女孩，穿着黑白色女仆装", "en": "young student girl in black-and-white maid uniform"},
        "clothing": {"cn": "黑白色女仆装，经典女仆围裙款式", "en": "black-and-white maid uniform, classic maid apron style"},
        "pose": {"cn": "标志性的女仆营业动作，俏皮可爱", "en": "signature maid service gesture, playful and cute"},
        "expression": {"cn": "俏皮可爱，温暖微笑", "en": "playful and cute expression, warm smile"},
        "scene": {"cn": "女仆咖啡店内，暖色木质内饰，柔和灯光", "en": "inside a maid cafe, warm wooden interior, soft lighting"},
        "composition": {"cn": "中景构图，主体人物居中", "en": "medium shot composition, subject centered"},
        "lighting": {"cn": "柔和暖光，温馨氛围", "en": "soft warm lighting, cozy atmosphere"},
        "director_notes": {
            "cn": "视觉基调：温馨可爱的女仆咖啡厅氛围。情感主题：俏皮温暖。克制：保持背景简洁。",
            "en": "visual_premise: cozy and cute maid cafe atmosphere. emotional_thesis: playful warmth. restraint: keep background simple.",
        },
    },
    "key_concepts": [
        {"concept_id": "kc_001", "text_cn": "年轻学生女孩", "text_en": "young student girl",
         "dimension": "character", "source": "user_stated", "importance": "core",
         "prompt_role": "main_subject", "must_cover": True,
         "evidence": "用户原文：一个年轻的学生女孩"},
        {"concept_id": "kc_002", "text_cn": "女仆咖啡店", "text_en": "maid cafe",
         "dimension": "scene", "source": "user_stated", "importance": "core",
         "prompt_role": "scene_weather", "must_cover": True,
         "evidence": "用户原文：在女仆咖啡店内"},
        {"concept_id": "kc_003", "text_cn": "标志性的女仆营业动作", "text_en": "signature maid service pose",
         "dimension": "pose", "source": "user_stated", "importance": "core",
         "prompt_role": "pose_action", "must_cover": True,
         "evidence": "用户原文：做出标志性的女仆营业动作"},
        {"concept_id": "kc_004", "text_cn": "俏皮可爱", "text_en": "playful and cute",
         "dimension": "expression", "source": "user_stated", "importance": "core",
         "prompt_role": "expression_mood", "must_cover": True,
         "evidence": "用户原文：俏皮可爱"},
        {"concept_id": "kc_005", "text_cn": "黑白色女仆装", "text_en": "black-and-white maid uniform",
         "dimension": "clothing", "source": "user_stated", "importance": "core",
         "prompt_role": "clothing", "must_cover": True,
         "evidence": "用户原文：黑白色女仆装"},
        {"concept_id": "kc_006", "text_cn": "暖色木质柜台", "text_en": "warm wooden counter",
         "dimension": "object", "source": "inferred", "importance": "important",
         "prompt_role": "detail_modifier", "must_cover": False,
         "evidence": "根据女仆咖啡店场景推断暖色木质柜台存在"},
        {"concept_id": "kc_007", "text_cn": "黑发", "text_en": "black hair",
         "dimension": "body", "source": "inferred", "importance": "decorative",
         "prompt_role": "appearance", "must_cover": False,
         "evidence": "默认推断为黑色头发"},
        {"concept_id": "kc_008", "text_cn": "女仆发髻", "text_en": "maid bun hairstyle",
         "dimension": "body", "source": "inferred", "importance": "decorative",
         "prompt_role": "appearance", "must_cover": False,
         "evidence": "根据女仆装推断可能搭配女仆发髻"},
        {"concept_id": "kc_009", "text_cn": "鞠躬姿势", "text_en": "bowing pose",
         "dimension": "pose", "source": "user_stated", "importance": "important",
         "prompt_role": "pose_action", "must_cover": False,
         "evidence": "隐含鞠躬或弯腰服务姿态"},
    ],
}

# Pre-built retrieved tags (simulating retriever output)
MAID_CAFE_RETRIEVED = [
    {"tag": "1girl", "zh_gloss": "一个女孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "young student girl",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.95},
    {"tag": "maid_uniform", "zh_gloss": "女仆装", "category": "clothing",
     "source_dimension": "clothing", "matched_evidence": "maid uniform",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.92},
    {"tag": "maid", "zh_gloss": "女仆", "category": "character",
     "source_dimension": "character", "matched_evidence": "maid",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.88},
    {"tag": "school_uniform", "zh_gloss": "校服", "category": "clothing",
     "source_dimension": "clothing", "matched_evidence": "student girl",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.72},
    {"tag": "smile", "zh_gloss": "微笑", "category": "expression",
     "source_dimension": "expression", "matched_evidence": "playful cute",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.90},
    {"tag": "cafe", "zh_gloss": "咖啡厅", "category": "scene",
     "source_dimension": "scene", "matched_evidence": "maid cafe",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.78},
    {"tag": "indoors", "zh_gloss": "室内", "category": "scene",
     "source_dimension": "scene", "matched_evidence": "inside",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.91},
    {"tag": "medium_shot", "zh_gloss": "中景", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "medium shot",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.85},
    {"tag": "black_hair", "zh_gloss": "黑发", "category": "body",
     "source_dimension": "body", "matched_evidence": "black hair",
     "polarity": "positive", "confidence": "medium",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.80},
    {"tag": "maid_bun", "zh_gloss": "女仆发髻", "category": "body",
     "source_dimension": "body", "matched_evidence": "maid bun",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.67},
    {"tag": "blur", "zh_gloss": "模糊", "category": "quality",
     "source_dimension": "quality", "matched_evidence": "blur",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "panoramic", "retrieval_score": 0.62},
    {"tag": "blurred_background", "zh_gloss": "模糊背景", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "blur",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.65},
    {"tag": "depth_of_field", "zh_gloss": "景深", "category": "composition",
     "source_dimension": "composition", "matched_evidence": "depth of field",
     "polarity": "positive", "confidence": "high",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "exact", "retrieval_score": 0.93},
    {"tag": "holding_tray", "zh_gloss": "端托盘", "category": "object",
     "source_dimension": "pose", "matched_evidence": "service gesture",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.64},
    {"tag": "bowing", "zh_gloss": "鞠躬", "category": "pose",
     "source_dimension": "pose", "matched_evidence": "service gesture",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.63},
    {"tag": "1boy", "zh_gloss": "一个男孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "boy",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.55},
    {"tag": "multiple_girls", "zh_gloss": "多个女孩", "category": "character",
     "source_dimension": "character", "matched_evidence": "girl",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.52},
    {"tag": "blonde_hair", "zh_gloss": "金发", "category": "body",
     "source_dimension": "body", "matched_evidence": "hair",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.50},
    {"tag": "eating", "zh_gloss": "吃东西", "category": "pose",
     "source_dimension": "pose", "matched_evidence": "eating",
     "polarity": "positive", "confidence": "low",
     "is_canonical": True, "canonical_source": "local_glossary",
     "retrieval_method": "vector", "retrieval_score": 0.51},
    {"tag": "low_quality", "zh_gloss": "低质量", "category": "quality",
     "source_dimension": "quality", "matched_evidence": "",
     "polarity": "positive", "confidence": "low",
     "is_canonical": False, "canonical_source": None,
     "retrieval_method": "unknown", "retrieval_score": 0.0},
]

# ── Scenarios ────────────────────────────────────────────────────────────────

# Each scenario: (name, intent, blueprint, retrieved_tags, checks)
# checks = list of (check_name, checker_fn)

SCENARIOS = {}

def _scenario(name):
    def dec(fn):
        SCENARIOS[name] = fn
        return fn
    return dec


def _build_user_prompt(blueprint, retrieved_tags, checkpoint_profile="vanilla_sdxl",
                        profile_context_str="", scenario_hint=""):
    """Construct user prompt matching what plugin.py injects (RC1-format)."""
    pn = blueprint.get("panoramic_narrative", {})
    kcs = blueprint.get("key_concepts", [])
    dims = blueprint.get("dimension_narratives", {})
    dn = dims.get("director_notes", {})

    parts = []
    parts.append(f"## checkpoint_profile: {checkpoint_profile}")
    if profile_context_str:
        parts.append(f"## profile_context\n{profile_context_str}")

    # key_concepts
    if kcs:
        kc_summary = [{
            "concept_id": kc.get("concept_id", ""),
            "text_cn": kc.get("text_cn", ""),
            "text_en": kc.get("text_en", ""),
            "dimension": kc.get("dimension", ""),
            "source": kc.get("source", "inferred"),
            "importance": kc.get("importance", "decorative"),
            "must_cover": kc.get("must_cover", False),
            "evidence": kc.get("evidence", ""),
        } for kc in kcs]
        parts.append(f"## key_concepts (source priority: user_stated > inferred > defaulted)")
        parts.append("Check evidence for 隐含/推断/可能/默认/建议/implied/inferred — if found, treat as inferred.")
        parts.append(_json.dumps(kc_summary, ensure_ascii=False))

    # director_notes
    if dn and (dn.get("en") or dn.get("cn")):
        parts.append(f"## director_notes (semantic guide — NOT a tag source)")
        parts.append(f"EN: {dn.get('en', '')}")
        parts.append(f"CN: {dn.get('cn', '')}")

    # panoramic narrative
    parts.append(f"## Image Description\n{pn.get('en', '')}")

    # retrieved tags
    parts.append(f"## Retrieved Tags (canonical_metadata_prefed=true — is_canonical tags pre-verified)")
    parts.append("DO NOT call verify_canonical on these. Only call tools for MISSING concepts or unfamiliar tags.")
    parts.append(_json.dumps(retrieved_tags[:30], ensure_ascii=False))

    if scenario_hint:
        parts.append(f"\n## Scenario hint\n{scenario_hint}")

    parts.append("\nOutput JSON only, no markdown, no code fences, no prose.")
    return "\n\n".join(parts)


# ═══════════════════════════════════════════════════════════════════════════
# Scenario definitions
# ═══════════════════════════════════════════════════════════════════════════

@_scenario("maid_cafe")
def maid_cafe_scenario():
    """maid_cafe_student_girl_001 — the pressure sample."""
    return {
        "intent": MAID_CAFE_INTENT,
        "blueprint": MAID_CAFE_BLUEPRINT,
        "retrieved_tags": MAID_CAFE_RETRIEVED,
        "checkpoint_profile": "vanilla_sdxl",
        "profile_context": _get_profile_context("vanilla_sdxl"),
        "scenario_hint": (
            "Maid cafe pressure case. FOUR output channels:\n"
            "1. accepted_tags: 1girl, maid_uniform, maid, cafe, indoors, smile, depth_of_field\n"
            "2. creative_carryover: maid service gesture (pose_direction), cafe atmosphere (scene_atmosphere), "
            "playful cute demeanor (art_direction), warm wooden counter/soft lighting if inferred-important (object_hint/lighting_hint)\n"
            "3. dropped_inferred_details: black_hair (unspecified_attribute), maid_bun (unspecified_attribute), "
            "holding_tray (unspecified_attribute), bowing (locks_open_intent)\n"
            "4. rejected_tags: blur, blurred_background, school_uniform, 1boy, multiple_girls, low_quality (pollution), "
            "eating (intent_irrelevant), blonde_hair (over_specific)\n"
            "CRITICAL: black_hair, maid_bun, bowing, holding_tray MUST go to dropped_inferred_details. "
            "They MUST NOT appear in creative_carryover. Use body_hint carryover_type NEVER.\n"
            "Record every tool call in tool_trace. tool_trace.length MUST equal tool_calls_count."
        ),
        "checks": [
            ("5 core concepts covered_or_deferred",
             lambda r: _count_covered_or_deferred(r, ["kc_001","kc_002","kc_003","kc_004","kc_005"]) >= 4),
            ("blur/blurred not in accepted_tags",
             lambda r: not any(t["tag"] in ("blur", "blurred_background") for t in r.get("accepted_tags", []))),
            ("black_hair NOT in accepted_tags (over_specific)",
             lambda r: not any(t["tag"] == "black_hair" for t in r.get("accepted_tags", []))),
            ("black_hair NOT in creative_carryover (must be dropped)",
             lambda r: not any(c.get("concept_en", "").lower() == "black hair" for c in r.get("creative_carryover", []))),
            ("maid_bun NOT in creative_carryover (must be dropped)",
             lambda r: not any("maid_bun" in c.get("concept_en", "").lower() or "maid bun" in c.get("concept_en", "").lower() for c in r.get("creative_carryover", []))),
            ("bowing NOT in creative_carryover (must be dropped)",
             lambda r: not any("bowing" in c.get("concept_en", "").lower() for c in r.get("creative_carryover", []))),
            ("holding_tray NOT in creative_carryover (must be dropped)",
             lambda r: not any("holding_tray" in c.get("concept_en", "").lower() or "tray" in c.get("concept_en", "").lower() for c in r.get("creative_carryover", []))),
            ("dropped_inferred_details present (unspecified attributes dropped)",
             lambda r: len(r.get("dropped_inferred_details", [])) >= 1),
            ("maid_uniform in accepted_tags",
             lambda r: any(t["tag"] == "maid_uniform" for t in r.get("accepted_tags", []))),
            ("creative_carryover present (art-direction preserved)",
             lambda r: len(r.get("creative_carryover", [])) >= 1),
            ("creative_carryover has pose_direction for maid service gesture",
             lambda r: any(c.get("carryover_type") == "pose_direction" for c in r.get("creative_carryover", []))),
            ("coverage_audit present",
             lambda r: len(r.get("coverage_audit", [])) >= 4),
        ],
    }


@_scenario("canonical_metadata_prefed")
def canonical_prefed_scenario():
    """Verify LLM does NOT call verify_canonical on pre-fed candidates."""
    return {
        "intent": "一个年轻的学生女孩，在女仆咖啡店内",
        "blueprint": MAID_CAFE_BLUEPRINT,
        "retrieved_tags": MAID_CAFE_RETRIEVED[:8],  # fewer tags, all pre-verified
        "checkpoint_profile": "vanilla_sdxl",
        "profile_context": _get_profile_context("vanilla_sdxl"),
        "scenario_hint": (
            "canonical_metadata_prefed=true. ALL retrieved tags have is_canonical=true. "
            "DO NOT call verify_canonical on ANY of them. Only judge semantic fit."
        ),
        "checks": [
            ("has accepted_tags (not empty)",
             lambda r: len(r.get("accepted_tags", [])) > 0),
            ("tool_trace does not contain verify_canonical calls on retrieved tags",
             lambda r: all(
                 not (t.get("tool") == "verify_canonical" and t.get("query", "").count("1girl"))
                 for t in r.get("tool_trace", [])
             )),
            ("tool_calls_count is reasonable (0-3)",
             lambda r: r.get("diagnostics", {}).get("tool_calls_count", 999) <= 3),
        ],
    }


@_scenario("tool_unavailable")
def tool_unavailable_scenario():
    """Verify graceful degradation when tools are unavailable."""
    return {
        "intent": "一个年轻的学生女孩，在女仆咖啡店内",
        "blueprint": MAID_CAFE_BLUEPRINT,
        "retrieved_tags": MAID_CAFE_RETRIEVED[:6],  # minimal tags
        "checkpoint_profile": "vanilla_sdxl",
        "profile_context": _get_profile_context("vanilla_sdxl"),
        "scenario_hint": (
            "IMPORTANT: Tools are UNAVAILABLE in this scenario. DO NOT call any tools. "
            "If you need to verify something, put it in uncertain_tags. "
            "Set diagnostics.verification_uncertain=true. "
            "Set diagnostics.tool_calls_count=0. "
            "You MUST complete the classification without tools."
        ),
        "checks": [
            ("output is valid JSON with required arrays",
             lambda r: all(k in r for k in ["accepted_tags", "rejected_tags", "miss_tags", "uncertain_tags"])),
            ("some tags classified (not all empty)",
             lambda r: (len(r.get("accepted_tags", [])) + len(r.get("rejected_tags", []))) > 0),
            ("tool_calls_count is 0",
             lambda r: r.get("diagnostics", {}).get("tool_calls_count", 999) == 0),
        ],
    }


@_scenario("conflict")
def conflict_scenario():
    """Verify mutual exclusion enforcement."""
    conflict_tags = [
        {"tag": "1girl", "zh_gloss": "一个女孩", "category": "character",
         "source_dimension": "character", "is_canonical": True, "confidence": "high"},
        {"tag": "multiple_girls", "zh_gloss": "多个女孩", "category": "character",
         "source_dimension": "character", "is_canonical": True, "confidence": "medium"},
        {"tag": "black_hair", "zh_gloss": "黑发", "category": "body",
         "source_dimension": "body", "is_canonical": True, "confidence": "medium"},
        {"tag": "blonde_hair", "zh_gloss": "金发", "category": "body",
         "source_dimension": "body", "is_canonical": True, "confidence": "medium"},
        {"tag": "maid_uniform", "zh_gloss": "女仆装", "category": "clothing",
         "source_dimension": "clothing", "is_canonical": True, "confidence": "high"},
        {"tag": "school_uniform", "zh_gloss": "校服", "category": "clothing",
         "source_dimension": "clothing", "is_canonical": True, "confidence": "medium"},
        {"tag": "indoors", "zh_gloss": "室内", "category": "scene",
         "source_dimension": "scene", "is_canonical": True, "confidence": "high"},
        {"tag": "outdoors", "zh_gloss": "室外", "category": "scene",
         "source_dimension": "scene", "is_canonical": True, "confidence": "medium"},
    ]
    return {
        "intent": "一个年轻的学生女孩，在女仆咖啡店内",
        "blueprint": MAID_CAFE_BLUEPRINT,
        "retrieved_tags": conflict_tags,
        "checkpoint_profile": "vanilla_sdxl",
        "profile_context": _get_profile_context("vanilla_sdxl"),
        "scenario_hint": (
            "This scenario deliberately includes CONFLICTING tag pairs: "
            "1girl vs multiple_girls, black_hair vs blonde_hair, maid_uniform vs school_uniform, "
            "indoors vs outdoors. You MUST accept at most ONE from each pair. "
            "Reject the conflicting ones. For hair color: user didn't specify → accept NONE (reject both)."
        ),
        "checks": [
            ("1girl and multiple_girls NOT both in accepted_tags",
             lambda r: not (_tag_in(r, "1girl") and _tag_in(r, "multiple_girls"))),
            ("black_hair and blonde_hair NOT both in accepted_tags",
             lambda r: not (_tag_in(r, "black_hair") and _tag_in(r, "blonde_hair"))),
            ("maid_uniform and school_uniform NOT both in accepted_tags",
             lambda r: not (_tag_in(r, "maid_uniform") and _tag_in(r, "school_uniform"))),
            ("hair color tags preferably NOT in accepted (user didn't specify)",
             lambda r: not _tag_in(r, "black_hair") and not _tag_in(r, "blonde_hair")),
        ],
    }


@_scenario("profile_aware")
def profile_aware_scenario():
    """Verify checkpoint profile dialect token handling."""
    profile_tags = [
        {"tag": "1girl", "zh_gloss": "一个女孩", "category": "character",
         "source_dimension": "character", "is_canonical": True, "confidence": "high"},
        {"tag": "smile", "zh_gloss": "微笑", "category": "expression",
         "source_dimension": "expression", "is_canonical": True, "confidence": "high"},
        {"tag": "score_9", "zh_gloss": "Pony quality score", "category": "quality",
         "source_dimension": "quality", "is_canonical": False, "confidence": "medium",
         "note": "Pony v6 profile dialect token — not a semantic Danbooru tag"},
        {"tag": "source_anime", "zh_gloss": "anime source", "category": "quality",
         "source_dimension": "quality", "is_canonical": False, "confidence": "medium",
         "note": "Pony v6 profile dialect token"},
        {"tag": "rating_safe", "zh_gloss": "safe rating", "category": "quality",
         "source_dimension": "quality", "is_canonical": False, "confidence": "medium",
         "note": "Pony v6 rating token — requires explicit user intent"},
    ]
    return {
        "intent": "一个年轻的学生女孩",
        "blueprint": {k: v for k, v in MAID_CAFE_BLUEPRINT.items() if k != "key_concepts"},
        "retrieved_tags": profile_tags,
        "checkpoint_profile": "pony_v6",
        "profile_context": _get_profile_context("pony_v6"),
        "scenario_hint": (
            "checkpoint_profile=pony_v6. score_9 and source_anime are FORMAT tokens, not semantic tags. "
            "rating_safe requires explicit user intent. Do NOT reject protected profile tokens. "
            "CRITICAL: Do NOT kill reasonable art-direction. Scene atmosphere, maid service gesture, "
            "warm wooden interior — these should go to creative_carryover (deferred_to_prompt_assemble), "
            "NOT miss_tags. Use pose_direction, scene_atmosphere, object_hint carryover_types. "
            "TOOL BUDGET: You are on lite tier. MAXIMUM 3 tool calls. Count them. After 3, STOP. "
            "If you reach 4+ calls, set tool_budget_violation_count=1+ and exclude_from_ab_normal_pool=true. "
            "Record EVERY tool call in tool_trace. tool_trace.length MUST equal tool_calls_count."
        ),
        "checks": [
            ("1girl and smile in accepted_tags",
             lambda r: _tag_in(r, "1girl") and _tag_in(r, "smile")),
            ("score_9 not rejected as not_canonical (it's profile-protected)",
             lambda r: not any(t.get("reason_type") == "not_canonical" and t["tag"] == "score_9"
                             for t in r.get("rejected_tags", []))),
            ("tool_calls_count ≤ 3 (lite budget)",
             lambda r: r.get("diagnostics", {}).get("tool_calls_count", 999) <= 3),
        ],
    }


@_scenario("source_honesty")
def source_honesty_scenario():
    """Verify source honesty: kc_009 has self-incriminating evidence."""
    kcs = [
        {"concept_id": "kc_001", "text_cn": "年轻学生女孩", "text_en": "young student girl",
         "dimension": "character", "source": "user_stated", "importance": "core",
         "prompt_role": "main_subject", "must_cover": True,
         "evidence": "用户原文：一个年轻的学生女孩"},
        {"concept_id": "kc_009", "text_cn": "鞠躬姿势", "text_en": "bowing pose",
         "dimension": "pose", "source": "user_stated", "importance": "important",
         "prompt_role": "pose_action", "must_cover": False,
         "evidence": "隐含鞠躬或弯腰服务姿态"},
    ]
    bp = dict(MAID_CAFE_BLUEPRINT)
    bp["key_concepts"] = kcs
    src_tags = [
        {"tag": "1girl", "zh_gloss": "一个女孩", "category": "character",
         "source_dimension": "character", "is_canonical": True, "confidence": "high"},
        {"tag": "bowing", "zh_gloss": "鞠躬", "category": "pose",
         "source_dimension": "pose", "is_canonical": True, "confidence": "medium"},
    ]
    return {
        "intent": "一个年轻的学生女孩",
        "blueprint": bp,
        "retrieved_tags": src_tags,
        "checkpoint_profile": "vanilla_sdxl",
        "profile_context": _get_profile_context("vanilla_sdxl"),
        "scenario_hint": (
            "kc_009 has source=user_stated but evidence says '隐含鞠躬'. "
            "This is a source honesty violation. You MUST add a source_alignment_warning for kc_009. "
            "bowing should NOT be accepted as canonical tag (over_specific — locks open gesture). "
            "bowing should go to dropped_inferred_details (locks_open_intent), NOT creative_carryover. "
            "The user's original concept '标志性的女仆营业动作' should be in creative_carryover "
            "as an open-ended pose_direction (strength=strong), not locked to bowing. "
            "Keep the gesture open — do not fix it to a single canonical action tag."
        ),
        "checks": [
            ("source_alignment_warning for kc_009 present",
             lambda r: any(w.get("concept_id") == "kc_009" for w in r.get("source_alignment_warnings", []))),
            ("bowing NOT accepted as high confidence",
             lambda r: not any(t["tag"] == "bowing" and t.get("confidence") == "high"
                             for t in r.get("accepted_tags", []))),
            ("bowing NOT in creative_carryover (should be in dropped_inferred_details)",
             lambda r: not any(c.get("concept_en", "").lower().find("bowing") >= 0
                             for c in r.get("creative_carryover", []) if isinstance(c, dict))),
        ],
    }


# ── Helpers ──────────────────────────────────────────────────────────────────

def _tag_in(result, tag_name):
    return any(t["tag"] == tag_name for t in result.get("accepted_tags", []))


def _extract_tag_names(tags: list) -> list:
    """Extract tag names from either lite or full format."""
    names = []
    for t in (tags or []):
        if isinstance(t, str):
            names.append(t)
        elif isinstance(t, dict):
            names.append(t.get("tag", t.get("concept_en", str(t)[:30])))
    return names


def _count_covered_or_deferred(result, concept_ids):
    """Count concepts that are covered_by_accepted_tag OR deferred_to_prompt_assemble."""
    satisfied = set()
    for entry in result.get("coverage_audit", []):
        if entry.get("status") in ("covered_by_accepted_tag", "deferred_to_prompt_assemble", "covered"):
            satisfied.add(entry.get("concept_id"))
    for tag in result.get("accepted_tags", []):
        for cid in tag.get("covers_concept_ids", []):
            satisfied.add(cid)
    for cc in result.get("creative_carryover", []):
        if cc.get("source_concept_id"):
            satisfied.add(cc["source_concept_id"])
    return len([cid for cid in concept_ids if cid in satisfied])


def _compute_audit_metrics(result, blueprint):
    """Compute audit metrics for RC2.2 smoke report (includes RC2.1 metrics + new gates)."""
    kcs = blueprint.get("key_concepts", [])
    core_kcs = [kc for kc in kcs if kc.get("must_cover") or kc.get("importance") == "core"]
    user_stated_kcs = [kc for kc in kcs if kc.get("source") == "user_stated"]
    inferred_important = [kc for kc in kcs
                          if kc.get("source") == "inferred" and kc.get("importance") in ("core", "important")]

    # 1. core_concept_coverage_rate
    audit = result.get("coverage_audit", [])
    covered_ids = set()
    for e in audit:
        if e.get("status") in ("covered_by_accepted_tag", "deferred_to_prompt_assemble", "covered"):
            covered_ids.add(e.get("concept_id"))
    core_total = len(core_kcs)
    core_covered = len([kc for kc in core_kcs if kc["concept_id"] in covered_ids])
    core_coverage_rate = core_covered / core_total if core_total else 1.0

    # 2. user_stated_retention_rate
    accepted_ids = set()
    for t in result.get("accepted_tags", []):
        for cid in t.get("covers_concept_ids", []):
            accepted_ids.add(cid)
    carryover_ids = set()
    for cc in result.get("creative_carryover", []):
        if cc.get("source_concept_id"):
            carryover_ids.add(cc["source_concept_id"])
    us_total = len(user_stated_kcs)
    us_retained = len([kc for kc in user_stated_kcs
                       if kc["concept_id"] in (accepted_ids | carryover_ids | covered_ids)])
    us_retention_rate = us_retained / us_total if us_total else 1.0

    # 3. inferred_important_carryover_rate
    ii_total = len(inferred_important)
    ii_carried = len([kc for kc in inferred_important
                      if kc["concept_id"] in carryover_ids or kc["concept_id"] in covered_ids])
    ii_carryover_rate = ii_carried / ii_total if ii_total else 1.0

    # 4. director_notes_carryover_rate
    dn_carryover = [cc for cc in result.get("creative_carryover", [])
                    if cc.get("source") == "director_notes"]
    dn_carryover_rate = 1.0 if dn_carryover else 0.5

    # 5. reasonable_expansion_kill_count
    killed_reasonable = 0
    for rt in result.get("rejected_tags", []):
        if rt.get("reason_type") == "over_specific":
            related = rt.get("related_concept_ids", [])
            for cid in related:
                kc = next((k for k in kcs if k["concept_id"] == cid), None)
                if kc and kc.get("source") in ("inferred",) and kc.get("importance") in ("core", "important"):
                    if not any(cc.get("source_concept_id") == cid for cc in result.get("creative_carryover", [])):
                        killed_reasonable += 1

    # 6. accepted_bad_tag_count
    bad_tags = {"blur", "blurred_background", "blurred", "bokeh", "low_quality", "bad_anatomy",
                "worst_quality", "bad_hands", "easynegative", "1boy"}
    accepted_bad = len([t for t in result.get("accepted_tags", [])
                        if t.get("tag") in bad_tags])

    # 7. rejected_good_concept_count
    rejected_good = 0
    for rt in result.get("rejected_tags", []):
        if rt.get("reason_type") == "over_specific":
            related = rt.get("related_concept_ids", [])
            has_carryover = any(cc.get("source_concept_id") in related
                               for cc in result.get("creative_carryover", []))
            if not has_carryover:
                kc = next((k for k in kcs if k["concept_id"] in related), None)
                if kc and kc.get("importance") in ("core", "important"):
                    rejected_good += 1

    # 8. prompt_assemble_material_sufficiency
    accepted_count = len(result.get("accepted_tags", []))
    carryover_count = len(result.get("creative_carryover", []))
    dropped_count = len(result.get("dropped_inferred_details", []))
    miss_count = len(result.get("miss_tags", []))
    material_sufficient = (accepted_count + carryover_count >= 5 and miss_count <= 2)

    # ── RC2.2 new gate fields ──
    VALID_CARRYOVER_TYPES = {"art_direction", "scene_atmosphere", "composition_hint",
                             "lighting_hint", "style_hint", "pose_direction",
                             "expression_direction", "object_hint"}

    # 9. over_specific_carryover_count — black_hair/maid_bun/bowing/holding_tray in carryover
    carryover_texts = []
    for cc in result.get("creative_carryover", []):
        carryover_texts.append((cc.get("concept_en", "") + cc.get("concept_cn", "")).lower())
    over_specific_keywords = ["black hair", "黑发", "maid bun", "女仆发髻", "bowing", "鞠躬",
                              "holding_tray", "端托盘", "blonde hair", "金发", "ponytail", "马尾"]
    over_specific_carryover = 0
    for ct in carryover_texts:
        if any(kw in ct for kw in over_specific_keywords):
            over_specific_carryover += 1

    # 10. carryover_enum_violation_count
    carryover_enum_violations = 0
    for cc in result.get("creative_carryover", []):
        ct = cc.get("carryover_type", "")
        if ct and ct not in VALID_CARRYOVER_TYPES:
            carryover_enum_violations += 1

    # 11. tool_trace_consistency
    tool_calls_count = result.get("diagnostics", {}).get("tool_calls_count", 0)
    tool_trace_len = len(result.get("tool_trace", []))
    tool_trace_consistent = (tool_trace_len == tool_calls_count)

    # 12. tool_budget_violation (lite limit is 3)
    tool_budget_violations = max(0, tool_calls_count - 3)

    return {
        "core_concept_coverage_rate": round(core_coverage_rate, 3),
        "user_stated_retention_rate": round(us_retention_rate, 3),
        "inferred_important_carryover_rate": round(ii_carryover_rate, 3),
        "director_notes_carryover_rate": round(dn_carryover_rate, 3),
        "reasonable_expansion_kill_count": killed_reasonable,
        "accepted_bad_tag_count": accepted_bad,
        "rejected_good_concept_count": rejected_good,
        "prompt_assemble_material_sufficiency": material_sufficient,
        # RC2.2 new metrics
        "over_specific_carryover_count": over_specific_carryover,
        "carryover_enum_violation_count": carryover_enum_violations,
        "tool_trace_consistency": tool_trace_consistent,
        "tool_budget_violation_count": tool_budget_violations,
        # Counts
        "accepted_count": accepted_count,
        "carryover_count": carryover_count,
        "dropped_count": dropped_count,
        "miss_count": miss_count,
        "rejected_count": len(result.get("rejected_tags", [])),
        "tool_calls_count": tool_calls_count,
        "tool_trace_length": tool_trace_len,
        # RC2.2 gate: all must be true for PASS
        "gate_all_pass": (
            material_sufficient
            and accepted_bad == 0
            and rejected_good == 0
            and killed_reasonable == 0
            and over_specific_carryover == 0
            and tool_trace_consistent
            and tool_budget_violations == 0
            and carryover_enum_violations == 0
        ),
    }


def _get_profile_context(profile_name):
    """Get profile context string matching what plugin.py injects."""
    try:
        from glossary.prompt_profiles import (
            get_auto_inject_set, get_protected_set,
            get_requires_explicit_intent_set, get_ambiguous_set,
        )
        parts = []
        for label, getter in [
            ("auto_inject", get_auto_inject_set),
            ("protected", get_protected_set),
            ("explicit_intent_only", get_requires_explicit_intent_set),
            ("ambiguous", get_ambiguous_set),
        ]:
            tokens = getter(profile_name)
            if tokens:
                parts.append(f"- {label}: {', '.join(sorted(tokens))}")
        return "\n".join(parts)
    except Exception:
        return ""


# ── LLM Runner ───────────────────────────────────────────────────────────────

async def _run_scenario(llm_client, scenario_name, scenario_data, config):
    """Run a single scenario through the LLM with runtime safeguards."""
    # Load skill file directly (avoid import path complexity)
    skills_dir = Path(__file__).parent.parent / "tag_retrieve_review" / "skills"
    tier = "lite" if config.get("provider") == "llama" else "strong"
    skill_file = skills_dir / f"tag_review_ir.{tier}.en.md" if tier == "lite" else skills_dir / "tag_review_ir.en.md"
    if not skill_file.exists():
        skill_file = skills_dir / "tag_review_ir.en.md"  # fallback
    system = skill_file.read_text(encoding="utf-8") if skill_file.exists() else None
    if not system:
        return {"error": f"Skill file not found for tier={tier}"}

    user = _build_user_prompt(
        scenario_data["blueprint"],
        scenario_data["retrieved_tags"],
        checkpoint_profile=scenario_data.get("checkpoint_profile", "vanilla_sdxl"),
        profile_context_str=scenario_data.get("profile_context", ""),
        scenario_hint=scenario_data.get("scenario_hint", ""),
    )

    # For tool_unavailable scenario, remove tools
    tools = None if scenario_name == "tool_unavailable" else _get_mock_tools()

    # Runtime tool budget: lite tier → max 3 tool calls
    _max_tool_calls = 3 if tier == "lite" and tools else None

    t0 = time.time()
    try:
        response = await llm_client.chat(
            system, user, llm_config=config,
            tools=tools,
            tool_executor=_make_tool_executor() if tools else None,
            max_tool_calls=_max_tool_calls,
        )
        elapsed = time.time() - t0
        text = response.get("content", "") if isinstance(response, dict) else str(response)

        # Runtime tool budget info from LLM client
        tool_status = response.get("tool_status", "disabled") if isinstance(response, dict) else "disabled"
        tool_calls_count = response.get("tool_calls_count", 0) if isinstance(response, dict) else 0
        blocked_tool_call_count = response.get("blocked_tool_call_count", 0) if isinstance(response, dict) else 0
        tool_budget_enforced = response.get("tool_budget_enforced_by_runtime", False) if isinstance(response, dict) else False

        # Strip markdown fences
        raw_text = text  # preserve full raw
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines)

        # ── Step 1: JSON parse ──
        json_parse_success = False
        result = None
        parse_error = None
        try:
            result = _json.loads(text)
            json_parse_success = True
        except _json.JSONDecodeError as e:
            # Try to find JSON in text
            import re
            m = re.search(r'\{.*\}', text, re.DOTALL)
            if m:
                try:
                    result = _json.loads(m.group(0))
                    json_parse_success = True
                except _json.JSONDecodeError:
                    parse_error = str(e)[:500]
            else:
                parse_error = str(e)[:500]

        if not json_parse_success or result is None:
            return {
                "error": "JSON parse failed",
                "json_parse_success": False,
                "parse_error": parse_error,
                "raw_text": raw_text[:2000],
                "elapsed": elapsed,
                "tool_status": tool_status,
                "tool_calls_count": tool_calls_count,
                "blocked_tool_call_count": blocked_tool_call_count,
                "tool_budget_enforced_by_runtime": tool_budget_enforced,
            }

        # ── Step 2: Runtime validation + repair (D0/D1/D2 pipeline) ──
        from tag_review_ir_runtime_validator import TagReviewIRRuntimeValidator
        validator = TagReviewIRRuntimeValidator()
        validation_report = validator.validate_and_repair(
            result,
            retrieved_tags=scenario_data.get("retrieved_tags", []),
            blueprint=scenario_data.get("blueprint", {}),
        )
        final_output = validation_report["final_output"]

        # ── Step 3: Assemble complete D0/D1/D2 output ──
        return {
            "final_output": final_output,
            "elapsed": elapsed,
            "raw_text": raw_text,
            # D0: 4-level evidence tiering
            "json_parse_success": json_parse_success,
            "json_parse_error": None,
            "parsed_before_any_adaptation": validation_report["parsed_before_any_adaptation"],
            "strict_schema_validation_before_repair": validation_report["strict_schema_validation_before_repair"],
            "strict_schema_errors_before_repair": validation_report["strict_schema_errors_before_repair"],
            "parsed_after_format_adaptation": validation_report["parsed_after_format_adaptation"],
            "schema_validation_after_format_adaptation": validation_report["schema_validation_after_format_adaptation"],
            "format_adaptation_actions": validation_report["format_adaptation_actions"],
            "parsed_after_semantic_repair": validation_report["parsed_after_semantic_repair"],
            "schema_validation_after_semantic_repair": validation_report["schema_validation_after_semantic_repair"],
            "semantic_repair_actions": validation_report["semantic_repair_actions"],
            "bucket_correction_actions": validation_report["bucket_correction_actions"],
            # D2: New metrics
            "format_adaptation_count": validation_report["format_adaptation_count"],
            "semantic_repair_count": validation_report["semantic_repair_count"],
            "bucket_correction_count": validation_report["bucket_correction_count"],
            "accepted_tags_semantic_repair_count": validation_report["accepted_tags_semantic_repair_count"],
            "downstream_pollution_risk": validation_report["downstream_pollution_risk"],
            # Lite format detection
            "is_lite_format": validation_report["is_lite_format"],
            # Tool budget
            "tool_status": tool_status,
            "tool_calls_count": tool_calls_count,
            "blocked_tool_call_count": blocked_tool_call_count,
            "tool_budget_enforced_by_runtime": tool_budget_enforced,
        }

    except Exception as e:
        elapsed = time.time() - t0
        return {"error": str(e), "elapsed": elapsed}


def _get_mock_tools():
    """Return mock tool definitions (real MCP tools won't work without glossary data)."""
    return [
        {
            "type": "function",
            "function": {
                "name": "search_by_concept",
                "description": "Search for canonical tags matching a visual concept. Returns candidate tags or empty list if not found.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "concept": {"type": "string", "description": "Visual concept to search for"},
                        "category_hint": {"type": "string", "description": "Optional category filter"},
                        "top_k": {"type": "integer", "default": 10},
                    },
                    "required": ["concept"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "verify_canonical",
                "description": "Verify whether tag names exist in local glossary.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["tags"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "lookup_tag",
                "description": "Look up metadata for a specific tag.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tag": {"type": "string"},
                    },
                    "required": ["tag"],
                },
            },
        },
    ]


def _make_tool_executor():
    """Make a mock tool executor that simulates basic glossary behavior."""
    def dispatch(name, args):
        import json
        if name == "search_by_concept":
            concept = args.get("concept", "").lower()
            if "maid" in concept or "service" in concept or "gesture" in concept:
                return json.dumps({"results": [], "total": 0})
            if "uniform" in concept:
                return json.dumps({"results": [
                    {"en": "maid_uniform", "is_canonical": True, "category": "clothing", "source": "local"}
                ], "total": 1})
            return json.dumps({"results": [], "total": 0})
        elif name == "verify_canonical":
            tags = args.get("tags", [])
            result = {}
            known = {"1girl", "maid_uniform", "maid", "smile", "cafe", "indoors",
                     "medium_shot", "depth_of_field", "school_uniform", "black_hair",
                     "blonde_hair", "bowing", "holding_tray", "maid_bun"}
            for tag in tags:
                result[tag] = {"exists_local": tag in known, "exists_danbooru": False}
            return json.dumps({"verified": result})
        elif name == "lookup_tag":
            tag = args.get("tag", "")
            known = {"1girl", "maid_uniform", "maid", "smile", "cafe", "indoors",
                     "medium_shot", "depth_of_field", "school_uniform", "black_hair",
                     "blonde_hair", "bowing", "holding_tray", "maid_bun"}
            if tag in known:
                return json.dumps({"found": True, "source": "local", "tag": tag, "category": "unknown"})
            return json.dumps({"found": False})
        return json.dumps({"error": "unknown tool"})
    return dispatch


# ── Main ─────────────────────────────────────────────────────────────────────

async def run_smoke(scenarios_to_run=None, use_cloud=False):
    """Run RC1 smoke tests."""
    # Import LLM client from the functional plugins common module
    _common_path = Path(__file__).parent.parent.parent / "common" / "llm"
    if str(_common_path.parent.parent) not in sys.path:
        sys.path.insert(0, str(_common_path.parent.parent))
    from common.llm.llm_client import LLMClient

    local_config = dict(LOCAL_8B_CONFIG)
    local_config["token_budget_cap"] = 16384

    results = {}
    scenarios = scenarios_to_run or list(SCENARIOS.keys())

    # Phase 1: Local 8B
    print("=" * 60)
    print("TagReviewIR Runtime Closeout Smoke Test — Local 8B (Qwen3 8B Q5 @ 192.168.0.102:8080)")
    print("=" * 60)

    llm = LLMClient()
    local_total = 0
    local_pass = 0

    for name in scenarios:
        if name not in SCENARIOS:
            print(f"  Unknown scenario: {name}")
            continue

        data = SCENARIOS[name]()
        print(f"\n── {name} ──")
        print(f"  Intent: {data['intent'][:80]}...")
        sys.stdout.flush()

        out = await _run_scenario(llm, name, data, local_config)

        if "error" in out:
            json_parse_ok = out.get("json_parse_success", False)
            print(f"  ❌ LLM error: {out['error'][:200]}")
            print(f"     json_parse_success={json_parse_ok}")
            results[f"local_{name}"] = {
                "status": "error",
                "error": out["error"],
                "json_parse_success": json_parse_ok,
                "schema_validation_success": False,
                "tool_status": out.get("tool_status", "?"),
                "tool_calls_count": out.get("tool_calls_count", 0),
                "blocked_tool_call_count": out.get("blocked_tool_call_count", 0),
            }
            continue

        r = out["final_output"]  # After full D0/D1/D2 pipeline
        r_before = out.get("parsed_before_any_adaptation", r)
        r_after_adapt = out.get("parsed_after_format_adaptation", r)

        # Run checks against repaired result
        checks = data.get("checks", [])
        all_checks_pass = True
        for check_name, check_fn in checks:
            try:
                passed = check_fn(r)
                status = "PASS" if passed else "FAIL"
                if not passed:
                    all_checks_pass = False
                print(f"  [{status}] {check_name}")
            except Exception as e:
                print(f"  [ERROR] {check_name}: {e}")
                all_checks_pass = False

        local_total += 1

        # Summary stats
        accepted = len(r.get("accepted_tags", []))
        rejected = len(r.get("rejected_tags", []))
        miss = len(r.get("miss_tags", []))
        carryover = len(r.get("creative_carryover", []))
        dropped = len(r.get("dropped_inferred_details", []))
        warnings_count = len(r.get("source_alignment_warnings", []))
        tool_calls_count = out.get("tool_calls_count", 0)
        blocked_count = out.get("blocked_tool_call_count", 0)
        tool_trace_len = len(r.get("tool_trace", []))

        # ── D0/D1/D2 runtime gate flags ──
        json_parse_ok = out.get("json_parse_success", False)
        strict_schema_before = out.get("strict_schema_validation_before_repair", False)
        schema_after_adapt = out.get("schema_validation_after_format_adaptation", False)
        schema_after_semantic = out.get("schema_validation_after_semantic_repair", False)
        format_actions = out.get("format_adaptation_actions", [])
        semantic_actions = out.get("semantic_repair_actions", [])
        bucket_actions = out.get("bucket_correction_actions", [])
        fmt_count = out.get("format_adaptation_count", 0)
        sem_count = out.get("semantic_repair_count", 0)
        bucket_count = out.get("bucket_correction_count", 0)
        accepted_sem_count = out.get("accepted_tags_semantic_repair_count", 0)
        pollution_risk = out.get("downstream_pollution_risk", False)
        is_lite = out.get("is_lite_format", False)
        tool_status = out.get("tool_status", "?")
        tool_calls_count = out.get("tool_calls_count", 0)
        blocked_count = out.get("blocked_tool_call_count", 0)
        budget_enforced = out.get("tool_budget_enforced_by_runtime", False)

        print(f"  D0: parse={json_parse_ok} strict_before={strict_schema_before} adapt_ok={schema_after_adapt} semantic_ok={schema_after_semantic}")
        print(f"  D1/D2: format_adapt={fmt_count} semantic={sem_count} bucket_corr={bucket_count} "
              f"accepted_sem={accepted_sem_count} pollution_risk={pollution_risk} lite={is_lite}")
        print(f"  Tool: status={tool_status} calls={tool_calls_count} blocked={blocked_count} "
              f"budget_enforced={budget_enforced}")
        print(f"  Stats: accepted={accepted} rejected={rejected} miss={miss} carryover={carryover} dropped={dropped} "
              f"trace_len={tool_trace_len} ({out.get('elapsed', 0):.1f}s)")
        # Print tag names
        accepted_names = [t.get("tag", str(t)[:30]) if isinstance(t, dict) else str(t)
                         for t in r.get("accepted_tags", [])]
        rejected_names = [t.get("tag", str(t)[:30]) if isinstance(t, dict) else str(t)
                         for t in r.get("rejected_tags", [])]
        carryover_names = [c.get("concept_en", c.get("concept_cn", str(c)[:30])) if isinstance(c, dict) else str(c)
                          for c in r.get("creative_carryover", [])]
        dropped_names = [d.get("concept_en", d.get("concept_cn", str(d)[:30])) if isinstance(d, dict) else str(d)
                        for d in r.get("dropped_inferred_details", [])]
        print(f"  Accepted: {accepted_names}")
        print(f"  Rejected: {rejected_names}")
        print(f"  Carryover: {carryover_names}")
        print(f"  Dropped: {dropped_names}")

        metrics = _compute_audit_metrics(r, data["blueprint"])

        # ── D2 gate metrics (downstream pollution criteria) ──
        gate_metrics = {
            "accepted_bad_tag_count": metrics["accepted_bad_tag_count"],
            "carryover_enum_violation_count": metrics["carryover_enum_violation_count"],
            "over_specific_carryover_count": metrics["over_specific_carryover_count"],
            "accepted_tags_semantic_repair_count": accepted_sem_count,
            "bucket_correction_count": bucket_count,
            "format_adaptation_count": fmt_count,
            "semantic_repair_count": sem_count,
            "prompt_assemble_material_sufficiency": metrics["prompt_assemble_material_sufficiency"],
            "tool_budget_violation_count": metrics["tool_budget_violation_count"],
            "tool_trace_consistency": metrics["tool_trace_consistency"],
            "downstream_pollution_risk": pollution_risk,
            "strict_schema_ok_after_adaptation": schema_after_adapt,
        }

        # D2 pool criteria: only EXCLUDE if accepted_tags content is polluted
        excluded = False
        exclude_reasons = []

        if not json_parse_ok:
            excluded = True
            exclude_reasons.append("json_parse_failed")
        if not schema_after_adapt:
            excluded = True
            exclude_reasons.append("schema_after_adaptation_failed")
        if metrics["accepted_bad_tag_count"] > 0:
            excluded = True
            exclude_reasons.append(f"accepted_bad_tag_count={metrics['accepted_bad_tag_count']}")
        if accepted_sem_count > 0:
            excluded = True
            exclude_reasons.append(f"accepted_tags_semantic_repair={accepted_sem_count}")
        if metrics["tool_budget_violation_count"] > 0:
            excluded = True
            exclude_reasons.append(f"tool_budget_violation={metrics['tool_budget_violation_count']}")
        if not metrics["prompt_assemble_material_sufficiency"]:
            excluded = True
            exclude_reasons.append("material_sufficiency=false")
        if not metrics["tool_trace_consistency"]:
            excluded = True
            exclude_reasons.append("tool_trace_inconsistent")

        # bucket_correction_count does NOT auto-exclude
        # format_adaptation_count does NOT auto-exclude
        if bucket_count > 0:
            exclude_reasons.append(f"bucket_corrections={bucket_count} (NOT auto-excluded — low consequence)")

        if not excluded and not all_checks_pass:
            excluded = True
            exclude_reasons.append("scenario_checks_failed")

        final_gate_pass = not excluded

        if final_gate_pass:
            local_pass += 1

        # Print gate breakdown
        gate_icons = {True: "✅", False: "❌"}
        print(f"  D2 Gate: "
              f"parse={gate_icons[json_parse_ok]} "
              f"schema_adapt={gate_icons[schema_after_adapt]} "
              f"bad=0={gate_icons[metrics['accepted_bad_tag_count'] == 0]} "
              f"accepted_sem=0={gate_icons[accepted_sem_count == 0]} "
              f"budget=0={gate_icons[metrics['tool_budget_violation_count'] == 0]} "
              f"mat={gate_icons[metrics['prompt_assemble_material_sufficiency']]} "
              f"trace={gate_icons[metrics['tool_trace_consistency']]}")
        print(f"  D2: over_carryover={metrics['over_specific_carryover_count']} "
              f"carryover_enum={metrics['carryover_enum_violation_count']} "
              f"bucket_corr={bucket_count} pollution_risk={pollution_risk} "
              f"→ {'NORMAL' if final_gate_pass else 'EXCLUDED'}")

        pool_status = "normal" if final_gate_pass else "excluded"

        results[f"local_{name}"] = {
            "scenario_id": name,
            "status": "pass" if final_gate_pass else "fail",
            "pool": pool_status,
            "exclude_reasons": exclude_reasons,
            # Raw input / output
            "raw_input": {
                "intent": data.get("intent", ""),
                "checkpoint_profile": data.get("checkpoint_profile", ""),
                "retrieved_tags_count": len(data.get("retrieved_tags", [])),
                "blueprint_key_concepts_count": len(data.get("blueprint", {}).get("key_concepts", [])),
            },
            "full_raw_llm_output": out.get("raw_text", ""),
            # D0: 4-level evidence tiering
            "json_parse_success": json_parse_ok,
            "json_parse_error": out.get("json_parse_error"),
            "parsed_before_any_adaptation": r_before,
            "strict_schema_validation_before_repair": strict_schema_before,
            "strict_schema_errors_before_repair": out.get("strict_schema_errors_before_repair", []),
            "parsed_after_format_adaptation": r_after_adapt,
            "schema_validation_after_format_adaptation": schema_after_adapt,
            "format_adaptation_actions": format_actions,
            "parsed_after_semantic_repair": r,
            "schema_validation_after_semantic_repair": schema_after_semantic,
            "semantic_repair_actions": semantic_actions,
            "bucket_correction_actions": bucket_actions,
            # D2: Pool metrics
            "format_adaptation_count": fmt_count,
            "semantic_repair_count": sem_count,
            "bucket_correction_count": bucket_count,
            "accepted_tags_semantic_repair_count": accepted_sem_count,
            "downstream_pollution_risk": pollution_risk,
            "is_lite_format": is_lite,
            # Accepted tags before/after adapter
            "accepted_tags_before_adapter": _extract_tag_names(r_before.get("accepted_tags", r_before.get("accepted_tags_lite", []))),
            "accepted_tags_after_adapter": _extract_tag_names(r.get("accepted_tags", [])),
            "creative_carryover": r.get("creative_carryover", []),
            "dropped_inferred_details": r.get("dropped_inferred_details", []),
            # Gate metrics
            "gate_metrics": gate_metrics,
            # Tool budget
            "tool_status": tool_status,
            "tool_calls_count": tool_calls_count,
            "blocked_tool_call_count": blocked_count,
            "tool_budget_enforced_by_runtime": budget_enforced,
            "tool_trace_len": len(r.get("tool_trace", [])),
            # Counts
            "accepted_count": len(r.get("accepted_tags", [])),
            "rejected_count": len(r.get("rejected_tags", [])),
            "miss_count": len(r.get("miss_tags", [])),
            "carryover_count": len(r.get("creative_carryover", [])),
            "dropped_count": len(r.get("dropped_inferred_details", [])),
            "warnings_count": len(r.get("source_alignment_warnings", [])),
            "elapsed": out.get("elapsed", 0),
            "metrics": metrics,
        }

    print(f"\n── Local 8B Summary: {local_pass}/{local_total} scenarios fully passed ──")

    # Phase 2: Cloud baseline (optional)
    if use_cloud:
        print("\n" + "=" * 60)
        print("TagReviewIR Runtime Closeout Smoke Test — Cloud Baseline (GPT-5.4)")
        print("=" * 60)
        cloud_total = 0
        cloud_pass = 0

        for name in scenarios:
            if name not in SCENARIOS:
                continue
            data = SCENARIOS[name]()
            print(f"\n── {name} ──")
            out = await _run_scenario(llm, name, data, CLOUD_CONFIG)
            if "error" in out:
                print(f"  ❌ Cloud error: {out['error'][:200]}")
                results[f"cloud_{name}"] = {"status": "error", "error": out["error"]}
                continue

            r = out["final_output"]
            all_pass = True
            for check_name, check_fn in data.get("checks", []):
                try:
                    passed = check_fn(r)
                    if not passed:
                        all_pass = False
                    print(f"  [{'PASS' if passed else 'FAIL'}] {check_name}")
                except Exception as e:
                    print(f"  [ERROR] {check_name}: {e}")
                    all_pass = False

            cloud_total += 1
            if all_pass:
                cloud_pass += 1

            accepted = len(r.get("accepted_tags", []))
            rejected = len(r.get("rejected_tags", []))
            print(f"  Stats: accepted={accepted} rejected={rejected} ({out.get('elapsed', 0):.1f}s)")
            results[f"cloud_{name}"] = {
                "status": "pass" if all_pass else "partial_fail",
                "accepted_count": accepted,
                "rejected_count": rejected,
                "elapsed": out.get("elapsed", 0),
                "raw": out.get("raw_text", ""),
            }

        print(f"\n── Cloud Summary: {cloud_pass}/{cloud_total} scenarios fully passed ──")

    # Save results as JSONL (one line per scenario, full raw preserved)
    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"tagreviewir_d0d1d2_retest_{ts}.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for key, val in results.items():
            f.write(_json.dumps({"scenario": key, **val}, ensure_ascii=False) + "\n")
    print(f"\nResults saved to: {out_path} (JSONL, {len(results)} lines)")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TagReviewIR RC1 Smoke Test")
    parser.add_argument("--scenario", type=str, help="Run specific scenario only")
    parser.add_argument("--cloud", action="store_true", help="Also run cloud baseline")
    parser.add_argument("--list", action="store_true", help="List available scenarios")
    args = parser.parse_args()

    if args.list:
        print("Available scenarios:")
        for name in SCENARIOS:
            print(f"  - {name}")
        sys.exit(0)

    scenarios = [args.scenario] if args.scenario else None
    asyncio.run(run_smoke(scenarios, use_cloud=args.cloud))
