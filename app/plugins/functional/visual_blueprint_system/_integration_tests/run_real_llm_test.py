"""Real LLM test: Vision IR -> TagRetrieveReview (LLM-1) -> PromptAssemble (LLM-2)

Supports --real-retriever and --mock-retriever modes.
Real mode uses the full DecomposedHybridRetriever pipeline against tags.json (35k tags).
Mock mode uses a small hand-picked tag set for fast smoke testing.

Usage:
  cd <仓库根>
  # Real retriever (default):
  python app/plugins/functional/visual_blueprint_system/_integration_tests/run_real_llm_test.py
  # Mock retriever:
  python app/plugins/functional/visual_blueprint_system/_integration_tests/run_real_llm_test.py --mock-retriever
  # Specific profile:
  python .../run_real_llm_test.py --profile pony_v6
"""

import json
import sys
import asyncio
import argparse
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

# Ensure project root + backend + plugins on path
_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "backend"))
sys.path.insert(0, str(_PROJECT_ROOT / "app" / "plugins" / "functional"))

# ═══════════════════════════════════════════════════════════════════════════
# Model configs
# ═══════════════════════════════════════════════════════════════════════════

GPT54_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.vectorengine.ai",
    "model": "gpt-5.4",
    "provider": "custom",
}

QWEN_INSTRUCT_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 2048,
}

QWEN_THINKING_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 5120,
}

ACTIVE_CONFIG = QWEN_INSTRUCT_CONFIG

# ═══════════════════════════════════════════════════════════════════════════
# Mock retriever (fast smoke test)
# ═══════════════════════════════════════════════════════════════════════════

MOCK_RECALL = {
    "merged": {
        "high_confidence": [
            {"en": "watercolor", "category": "style", "source_dimension": "style",
             "matched_unit": "watercolor", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "no_humans", "category": "character", "source_dimension": "character",
             "matched_unit": "no person", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "autumn", "category": "scene", "source_dimension": "scene",
             "matched_unit": "autumn forest", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "forest", "category": "scene", "source_dimension": "scene",
             "matched_unit": "forest path", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "crepuscular_rays", "category": "lighting", "source_dimension": "lighting",
             "matched_unit": "sunlight", "_unit_polarity": "positive", "confidence": "high"},
            {"en": "impressionism", "category": "style", "source_dimension": "style",
             "matched_unit": "impressionist", "_unit_polarity": "positive", "confidence": "high"},
        ],
        "medium_confidence": [
            {"en": "path", "category": "scene", "source_dimension": "scene",
             "matched_unit": "winding path", "_unit_polarity": "positive", "confidence": "medium"},
            {"en": "soft_brushwork", "category": "style", "source_dimension": "style",
             "matched_unit": "soft brushwork", "_unit_polarity": "positive", "confidence": "medium"},
        ],
        "low_confidence": [],
    },
}

VISION_STYLE_REF_IR = {
    "meta": {
        "source_type": "image", "task_mode": "style_reference", "language": "zh",
        "version": "1.0.0", "created_at": "2026-05-14T00:00:00Z",
        "producer_node": "vision_blueprint_node",
    },
    "panoramic_narrative": {
        "cn": "一幅手绘水彩风格的风景画，秋日森林小径。",
        "en": "A hand-painted watercolor landscape, autumn forest path.",
    },
    "dimension_narratives": {
        "character": {"cn": "无", "en": "none"},
        "scene": {"cn": "秋日森林小径", "en": "autumn forest path"},
        "lighting": {"cn": "柔光透过树冠", "en": "soft light through canopy"},
        "style": {"cn": "手绘水彩，印象派", "en": "watercolor, impressionist"},
    },
    "fact_card": {
        "subjects": [
            {"id": "s1", "face_classification": "B",
             "safe_face_description_sdxl": ["facing away", "back of head visible"],
             "back_view": True},
        ],
        "scene": {"type": "autumn forest path", "foreground_elements": ["fallen leaves"]},
        "lighting": {"source": "sunlight through canopy", "mood": "warm"},
        "style": {"medium": "watercolor", "color_palette": "golden yellow, deep red"},
    },
    "provenance": {},
    "safety": {"face_guard": {"status": "pass", "issues": []}},
}

# ═══════════════════════════════════════════════════════════════════════════
# Real retriever setup
# ═══════════════════════════════════════════════════════════════════════════

def _build_real_retriever():
    """Instantiate the real DecomposedHybridRetriever pipeline.

    Returns (retriever, status_dict) or raises on fatal error.
    status_dict has keys: retriever_status, init_error.
    """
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
# Smoke test intents (minimal VisualBlueprintIR per intent)
# ═══════════════════════════════════════════════════════════════════════════

SMOKE_INTENTS = [
    {
        "id": "pony_rooftop",
        "profile": "pony_v6",
        "intent_key_concepts": [
            "blue hair", "short hair", "girl", "1girl",
            "city rooftop", "night", "backlit", "city lights",
            "holding umbrella", "dynamic composition",
        ],
        "possible_false_positive_concepts": [],
        "blueprint": {
            "meta": {"source_type": "intent", "task_mode": "style_reference",
                     "language": "zh", "version": "1.0.0",
                     "producer_node": "test_smoke"},
            "panoramic_narrative": {
                "cn": "一个蓝色短发女孩，夜晚城市屋顶，背光，动态构图，手持雨伞",
                "en": "A girl with short blue hair on a city rooftop at night, backlit, dynamic composition, holding an umbrella.",
            },
            "dimension_narratives": {
                "character": {"cn": "蓝色短发女孩", "en": "girl with short blue hair"},
                "scene": {"cn": "夜晚城市屋顶", "en": "city rooftop at night"},
                "lighting": {"cn": "背光，城市灯光", "en": "backlit, city lights"},
                "pose": {"cn": "手持雨伞，动态构图", "en": "holding umbrella, dynamic pose"},
                "composition": {"cn": "动态构图", "en": "dynamic composition"},
            },
            "fact_card": {},
            "provenance": {},
            "safety": {},
        },
    },
    {
        "id": "pony_beach",
        "profile": "pony_v6",
        "intent_key_concepts": [
            "2girls", "two characters", "beach", "sunset",
            "running", "telephoto lens", "wind", "hair", "happy",
        ],
        "possible_false_positive_concepts": [],
        "blueprint": {
            "meta": {"source_type": "intent", "task_mode": "style_reference",
                     "language": "zh", "version": "1.0.0",
                     "producer_node": "test_smoke"},
            "panoramic_narrative": {
                "cn": "两名角色在海边奔跑，夕阳，长焦镜头，风吹头发",
                "en": "Two characters running on a beach at sunset, telephoto lens, wind blowing hair.",
            },
            "dimension_narratives": {
                "character": {"cn": "两名角色", "en": "two characters, 2girls"},
                "scene": {"cn": "海边沙滩，夕阳", "en": "beach, sunset"},
                "lighting": {"cn": "夕阳暖光", "en": "warm sunset light"},
                "pose": {"cn": "奔跑", "en": "running"},
                "expression": {"cn": "开心", "en": "happy"},
            },
            "fact_card": {},
            "provenance": {},
            "safety": {},
        },
    },
    {
        "id": "illustrious_dress",
        "profile": "illustrious_noobai",
        "intent_key_concepts": [
            "1girl", "white dress", "indoor", "window",
            "soft backlight", "watercolor",
        ],
        "possible_false_positive_concepts": [],
        "blueprint": {
            "meta": {"source_type": "intent", "task_mode": "style_reference",
                     "language": "zh", "version": "1.0.0",
                     "producer_node": "test_smoke"},
            "panoramic_narrative": {
                "cn": "白色连衣裙少女，室内窗边，柔和逆光，水彩风格",
                "en": "A girl in a white dress by an indoor window, soft backlight, watercolor style.",
            },
            "dimension_narratives": {
                "character": {"cn": "白色连衣裙少女", "en": "girl in white dress"},
                "scene": {"cn": "室内窗边", "en": "indoor by window"},
                "lighting": {"cn": "柔和逆光", "en": "soft backlight"},
                "style": {"cn": "水彩风格", "en": "watercolor style"},
            },
            "fact_card": {},
            "provenance": {},
            "safety": {},
        },
    },
    {
        "id": "vanilla_cyberpunk",
        "profile": "vanilla_sdxl",
        "intent_key_concepts": [
            "cyberpunk", "street", "neon lights", "rainy night",
            "low-angle shot", "solo", "1 person",
        ],
        "possible_false_positive_concepts": [],
        "blueprint": {
            "meta": {"source_type": "intent", "task_mode": "style_reference",
                     "language": "zh", "version": "1.0.0",
                     "producer_node": "test_smoke"},
            "panoramic_narrative": {
                "cn": "赛博朋克街道，霓虹灯，雨夜，低角度镜头，一个人站在画面中央",
                "en": "A cyberpunk street, neon lights, rainy night, low-angle shot, a person standing in the center.",
            },
            "dimension_narratives": {
                "character": {"cn": "一个人站在画面中央", "en": "a person standing in center, solo"},
                "scene": {"cn": "赛博朋克街道，雨夜", "en": "cyberpunk street, rainy night"},
                "lighting": {"cn": "霓虹灯光", "en": "neon lights"},
                "composition": {"cn": "低角度镜头", "en": "low-angle shot"},
            },
            "fact_card": {},
            "provenance": {},
            "safety": {},
        },
    },
    {
        "id": "multi_cafe",
        "profile": "vanilla_sdxl",
        "intent_key_concepts": [
            "3girls", "three people", "cafe interior", "chatting",
            "cake", "coffee", "warm lighting", "depth of field",
        ],
        "possible_false_positive_concepts": [
            "living_room", "house", "hat",
        ],
        "blueprint": {
            "meta": {"source_type": "intent", "task_mode": "style_reference",
                     "language": "zh", "version": "1.0.0",
                     "producer_node": "test_smoke"},
            "panoramic_narrative": {
                "cn": "三个人在咖啡馆聊天，桌上有蛋糕和咖啡，暖色灯光，景深",
                "en": "Three people chatting in a cafe, cake and coffee on the table, warm lighting, depth of field.",
            },
            "dimension_narratives": {
                "character": {"cn": "三个人", "en": "three people, 3girls"},
                "scene": {"cn": "咖啡馆室内", "en": "cafe interior"},
                "lighting": {"cn": "暖色灯光", "en": "warm lighting"},
                "object": {"cn": "蛋糕，咖啡", "en": "cake, coffee"},
                "composition": {"cn": "景深", "en": "depth of field"},
            },
            "fact_card": {},
            "provenance": {},
            "safety": {},
        },
    },
]


# ═══════════════════════════════════════════════════════════════════════════
# Diagnostic helpers — derive machine-readable fields from safety_report
# ═══════════════════════════════════════════════════════════════════════════

def _simple_token_count(text: str) -> int:
    """Rough token count: ~4 chars per token for English text (SDXL tags)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def _derive_llm2_status(safety_report: dict, positive_text: str) -> dict:
    """Derive unified llm2 machine status from safety_report fields.

    Rules (order matters — first match wins):
      - safety_report.status == "llm_fallback"       → llm_fallback
      - message contains "context_exceeded"           → context_exceeded
      - message contains "parse"                      → parse_failed
      - else                                          → ok
    """
    sr_status = safety_report.get("status", "ok") if safety_report else "ok"
    message = safety_report.get("message", "") if safety_report else ""
    compaction = safety_report.get("llm2_input_compaction", {}) if safety_report else {}

    # Determine machine status
    if sr_status == "llm_fallback":
        machine_status = "llm_fallback"
    elif "context_exceeded" in message.lower():
        machine_status = "context_exceeded"
    elif "parse" in message.lower() and "fail" in message.lower():
        machine_status = "parse_failed"
    else:
        machine_status = "ok"

    # Fallback detection
    fallback_used = machine_status != "ok"
    fallback_reason = message if fallback_used else ""

    # Raw JSON leak detection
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
    """Derive exclude_reasons from safety_report.

    Only meaningful when exclude_from_ab_normal_pool is True.
    Each reason is a machine-readable slug.
    """
    if not safety_report:
        return []
    if not safety_report.get("exclude_from_ab_normal_pool", False):
        return []

    reasons = []
    sr_status = safety_report.get("status", "ok")
    message = safety_report.get("message", "")

    # Status-based
    if sr_status == "llm_fallback":
        reasons.append("llm_fallback")

    # Message-based
    msg_lower = message.lower()
    if "context_exceeded" in msg_lower or "truncated" in msg_lower:
        reasons.append("context_exceeded")
    if "parse" in msg_lower and "fail" in msg_lower:
        reasons.append("parse_failed")
    if "tool_exhausted" in msg_lower:
        reasons.append("tool_exhausted")
    if "raw_json" in msg_lower or "json_parse" in msg_lower:
        reasons.append("raw_json_guard")

    # Token-based
    if safety_report.get("verification_unavailable_tokens"):
        reasons.append("verification_unavailable")
    if safety_report.get("requires_explicit_intent_tokens"):
        reasons.append("explicit_intent_token_from_llm")
    if safety_report.get("canonical_blocks"):
        reasons.append("canonical_blocks_present")

    # Profile-based
    if safety_report.get("profile_selection_warning"):
        reasons.append("profile_default_warning")

    # Compaction-based
    compaction = safety_report.get("llm2_input_compaction", {})
    if compaction.get("_exhausted") or compaction.get("_fallback_used"):
        if "tool_exhausted" not in reasons:
            reasons.append("tool_exhausted")

    # If somehow no specific reason found but excluded is True
    if not reasons:
        reasons.append("unknown")

    return reasons


def _compute_quality_proxy(intent: dict, final_positive: str) -> dict:
    """Minimal quality_proxy pre-fill for Phase 2 gate trial run.

    - intent_key_concepts: from sample config (hand-written)
    - covered: keyword match in final_prompt.positive (case-insensitive)
    - missing: intent_key_concepts not in covered
    - possible_false_positive_concepts: from sample config
    - coverage_ratio: len(covered) / len(intent_key_concepts)
    """
    key_concepts = intent.get("intent_key_concepts", [])
    fp_concepts = intent.get("possible_false_positive_concepts", [])

    if not key_concepts:
        return {
            "intent_key_concepts": [],
            "covered_key_concepts": [],
            "missing_key_concepts": [],
            "possible_false_positive_concepts": fp_concepts,
            "coverage_ratio": None,
        }

    positive_lower = final_positive.lower() if final_positive else ""

    covered = []
    missing = []
    for concept in key_concepts:
        # Match whole concept or its key sub-words
        concept_lower = concept.lower()
        if concept_lower in positive_lower:
            covered.append(concept)
        else:
            # Check if key sub-words match (>2 char tokens)
            tokens = [t for t in concept_lower.replace(",", " ").split() if len(t) > 2]
            if tokens and all(t in positive_lower for t in tokens):
                covered.append(concept)
            else:
                missing.append(concept)

    # Detect false positives: check if any fp_concept appears in positive
    detected_fp = [c for c in fp_concepts if c.lower() in positive_lower]

    coverage_ratio = round(len(covered) / len(key_concepts), 3) if key_concepts else None

    return {
        "intent_key_concepts": key_concepts,
        "covered_key_concepts": covered,
        "missing_key_concepts": missing,
        "possible_false_positive_concepts": fp_concepts,
        "detected_false_positives": detected_fp,
        "coverage_ratio": coverage_ratio,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Main test runner
# ═══════════════════════════════════════════════════════════════════════════

def _build_patches(use_mock_retriever=True):
    """Build mock patches for test execution.

    When use_mock_retriever=True, replaces the real retriever with a mock.
    When use_mock_retriever=False, ONLY patches the LLM config DB lookup.
    """
    LLM_PATH = "app.plugins.functional.common.llm.llm_client.LLMClient"

    patches = [
        patch(f"{LLM_PATH}.get_llm_config_from_db", return_value=ACTIVE_CONFIG),
        patch(f"{LLM_PATH}.get_llm_config_options", return_value=[]),
        patch(f"{LLM_PATH}.get_default_llm_config_id", return_value=""),
    ]

    if use_mock_retriever:
        mock_retriever_instance = MagicMock()
        mock_retriever_instance.search_from_blueprint.return_value = MOCK_RECALL
        mock_retriever_class = MagicMock(return_value=mock_retriever_instance)

        patches += [
            patch("sdxl_assets.glossary."
                  "decomposed_retriever.DecomposedHybridRetriever", mock_retriever_class),
            patch("sdxl_assets.glossary."
                  "retriever.ExactRetriever", MagicMock()),
            patch("sdxl_assets.glossary."
                  "vector_retriever.VectorRetriever", MagicMock()),
        ]

    return patches


def _compute_diagnostic(intent, tag_review, safety_report, retriever_status, recall_result,
                        tool_info, elapsed, final_positive="", final_negative=""):
    """Build structured diagnostic JSON for a single intent run."""
    tr = tag_review or {}
    sr = safety_report or {}

    # Candidate stats from recall
    merged = recall_result.get("merged", {}) if recall_result else {}
    candidates_by_dim = {}
    if recall_result:
        for dim_name, hits in (recall_result.get("dimension_hits") or {}).items():
            candidates_by_dim[dim_name] = len(hits)

    # Direction Five diagnostics
    retrieved_with_metadata = 0
    retrieved_missing_metadata = 0
    verify_calls_on_retrieved = 0
    tool_calls_for_unknown = tool_info.get("tool_calls_count", 0)

    if recall_result:
        for tier in ("high_confidence", "medium_confidence", "low_confidence"):
            for c in merged.get(tier, []):
                if c.get("is_canonical") is True:
                    retrieved_with_metadata += 1
                else:
                    retrieved_missing_metadata += 1

    # ── Phase 1.1: Derive llm2 machine status ──
    llm2_status = _derive_llm2_status(sr, final_positive)

    # ── Phase 1.1: Derive exclude_reasons ──
    exclude_reasons = _derive_exclude_reasons(sr)

    # ── Phase 1.1: Compute quality_proxy ──
    quality_proxy = _compute_quality_proxy(intent, final_positive)

    # ── Phase 1.1: Final prompt delivery ──
    final_prompt = {
        "positive": final_positive,
        "negative": final_negative,
        "positive_char_count": len(final_positive),
        "negative_char_count": len(final_negative),
        "positive_token_count": _simple_token_count(final_positive),
        "negative_token_count": _simple_token_count(final_negative),
    }

    return {
        "intent_id": intent["id"],
        "profile": intent["profile"],
        "elapsed_seconds": round(elapsed, 2),
        "retriever_mode": "mock" if recall_result is MOCK_RECALL else "real",
        "retriever_status": retriever_status,
        # ── Phase 1.1: Final delivery prompt (authoritative) ──
        "final_prompt": final_prompt,
        # ── Phase 1.1: Unified LLM-2 machine status ──
        "llm2": llm2_status,
        "candidate_total": sum(len(v) for v in (merged or {}).values()),
        "candidate_by_dimension": candidates_by_dim,
        "high_confidence_count": len(merged.get("high_confidence", [])),
        "medium_confidence_count": len(merged.get("medium_confidence", [])),
        "low_confidence_count": len(merged.get("low_confidence", [])),
        "llm1": {
            "accepted_count": len(tr.get("accept_tags", [])),
            "wrong_count": len(tr.get("wrong_tags", [])),
            "unknown_count": len(tr.get("unknown_tags", [])),
            "miss_count": len(tr.get("miss_tags", [])),
            "accepted_examples": [t.get("tag") for t in tr.get("accept_tags", [])[:10]],
            "wrong_examples": [t.get("tag") for t in tr.get("wrong_tags", [])[:5]],
            "unknown_examples": [t.get("tag") for t in tr.get("unknown_tags", [])[:5]],
            "miss_examples": [t.get("concept") for t in tr.get("miss_tags", [])[:5]],
            "llm1_status": tr.get("llm1_status", "?"),
        },
        "tool_info": tool_info,
        "prompt_assemble": {
            "checkpoint_profile": sr.get("checkpoint_profile", "?"),
            "canonical_blocks": sr.get("canonical_blocks", []),
            "verification_unavailable_tokens": sr.get("verification_unavailable_tokens", []),
            "protected_noncanonical_tokens": sr.get("protected_noncanonical_tokens", []),
            "profile_injected_tokens": sr.get("profile_injected_tokens", []),
            "destructive_removed_tokens": sr.get("destructive_removed_tokens", []),
            "requires_explicit_intent_tokens": sr.get("requires_explicit_intent_tokens", []),
            "exclude_from_ab_normal_pool": sr.get("exclude_from_ab_normal_pool", False),
            # ── Phase 1.1: Exclude reasons (machine-readable) ──
            "exclude_reasons": exclude_reasons,
            "renderer_trace": sr.get("renderer_trace", {}),
            "negative_renderer_trace": sr.get("negative_renderer_trace", {}),
            "llm2_input_compaction": sr.get("llm2_input_compaction", {}),
            "llm2_fallback_reason": sr.get("message", ""),
            "profile_selection_mode": sr.get("profile_selection_mode", "unknown"),
            "profile_selection_warning": sr.get("profile_selection_warning", False),
        },
        # ── Phase 2 gate schema pre-burial ──
        "collapse_assessment": {
            "broken_hands": None,
            "broken_limbs": None,
            "extra_digits": None,
            "missing_fingers": None,
            "plastic_texture": None,
            "major_structure_error": None,
            "usable_first_image": None,
            "judge_notes": "",
        },
        # ── Phase 1.1: quality_proxy with actual pre-fill ──
        "quality_proxy": quality_proxy,
        "anti_collapse_negative": {
            "deterministic_baseline_applied": bool(
                sr.get("negative_renderer_trace", {}).get("baseline_token_count", 0) > 0
            ),
            "baseline_token_count": sr.get("negative_renderer_trace", {}).get("baseline_token_count", 0),
            "llm_negative_token_count": sr.get("negative_renderer_trace", {}).get("llm_negative_token_count", 0),
            "embedding_negative_count": sr.get("negative_renderer_trace", {}).get("embedding_negative_count", 0),
            "baseline_exempt_from_short_cap": sr.get("negative_renderer_trace", {}).get("baseline_exempt_from_short_cap", False),
            "was_baseline_trimmed": sr.get("negative_renderer_trace", {}).get("baseline_was_trimmed", False),
        },
        "direction_five": {
            "canonical_metadata_prefed": True,
            "retrieved_candidates_with_metadata": retrieved_with_metadata,
            "retrieved_candidates_missing_metadata": retrieved_missing_metadata,
            "verify_calls_on_retrieved_candidates": verify_calls_on_retrieved,
            "tool_calls_for_unknown_concepts": tool_calls_for_unknown,
        },
    }


async def run_single_intent(intent, use_mock_retriever=True):
    """Run one intent through the full LLM-1 -> LLM-2 pipeline.

    Returns (diagnostic_dict, final_positive, final_negative, safety_report).
    """
    t0 = time.time()
    import os as _os
    _env_max_turns = _os.environ.get("LLM_TOOL_MAX_TURNS", "5")
    tool_info = {"tool_calls_count": 0, "exhausted": False, "max_turns": int(_env_max_turns)}
    retriever_status = "ok"
    recall_result = None

    patches = _build_patches(use_mock_retriever=use_mock_retriever)

    # Pre-init real retriever if needed
    real_retriever = None
    if not use_mock_retriever:
        real_retriever, retriever_status_dict = _build_real_retriever()
        if real_retriever is None:
            retriever_status = retriever_status_dict["retriever_status"]
            print(f"  !! Real retriever unavailable: {retriever_status_dict['init_error']}")
            return _compute_diagnostic(intent, None, None, retriever_status, None,
                                       tool_info, time.time() - t0), "", "", None

    if use_mock_retriever:
        # ── Mock path ──
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5]:
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            print("  [mock retriever] Using 8 hand-picked tags")

            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": intent.get("blueprint", VISION_STYLE_REF_IR),
                "llm_config_id": "4",
                "enable_llm_review": True,
            }, {})
            tag_review = llm1_result["tag_review"]

            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": tag_review,
                "selected_loras": [],
                "llm_config_id": "4",
                "language": "en",
                "checkpoint_profile": intent["profile"],
            }, {})

            elapsed = time.time() - t0
            final_pos = result.get("positive_text_g", "")
            final_neg = result.get("negative_text_g", "")
            diagnostic = _compute_diagnostic(intent, tag_review, result.get("safety_report", {}),
                                             "ok", MOCK_RECALL, tool_info, elapsed,
                                             final_positive=final_pos, final_negative=final_neg)
            return diagnostic, final_pos, final_neg, result["safety_report"]

    # ── Real retriever path ──
    # Use direct method assignment (no MagicMock) to avoid serialization leaks.
    from app.plugins.functional.common.llm.llm_client import LLMClient

    _orig_get_config = LLMClient.get_llm_config_from_db
    _orig_get_options = LLMClient.get_llm_config_options
    _orig_get_default = LLMClient.get_default_llm_config_id
    LLMClient.get_llm_config_from_db = lambda self, cid=None: ACTIVE_CONFIG
    LLMClient.get_llm_config_options = lambda self: []
    LLMClient.get_default_llm_config_id = lambda self: ""

    # Build a lightweight class proxy: instantiation returns real_retriever,
    # but class-level static methods / attributes are delegated to the real class.
    _RealDHR = type(real_retriever)

    class _RetrieverProxy:
        """Returns real_retriever on __new__, delegates class attr access to _RealDHR."""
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

    try:
        from unittest.mock import patch as _patch

        with _patch(
            "sdxl_assets.glossary."
            "decomposed_retriever.DecomposedHybridRetriever",
            new=_RetrieverProxy,
        ):
            from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin
            from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

            print("  [real retriever] Connected — tags.json index loaded")

            # LLM-1
            llm1 = TagRetrieveReviewPlugin()
            llm1_result = await llm1.execute({
                "visual_blueprint": intent["blueprint"],
                "llm_config_id": "4",
                "enable_llm_review": True,
            }, {})
            tag_review = llm1_result.get("tag_review", {})

            # Build recall stats from retriever diagnostics
            accept_tags = tag_review.get("accept_tags", [])
            recall_result = {"merged": {
                "high_confidence": accept_tags,
                "medium_confidence": [],
                "low_confidence": [],
            }}

            # Track tool usage from LLM-1 response
            tool_info["llm1_status"] = tag_review.get("llm1_status", "?")

            # LLM-2
            llm2 = PromptAssemblePlugin()
            result = await llm2.execute({
                "tag_review": tag_review,
                "selected_loras": [],
                "llm_config_id": "4",
                "language": "en",
                "checkpoint_profile": intent["profile"],
            }, {})

            elapsed = time.time() - t0
            final_pos = result.get("positive_text_g", "")
            final_neg = result.get("negative_text_g", "")
            diagnostic = _compute_diagnostic(intent, tag_review, result.get("safety_report", {}),
                                             "ok", recall_result, tool_info, elapsed,
                                             final_positive=final_pos, final_negative=final_neg)
            return diagnostic, final_pos, final_neg, result["safety_report"]

    finally:
        LLMClient.get_llm_config_from_db = _orig_get_config
        LLMClient.get_llm_config_options = _orig_get_options
        LLMClient.get_default_llm_config_id = _orig_get_default


async def main():
    parser = argparse.ArgumentParser(description="Real LLM SDXL Translator test")
    parser.add_argument("--mock-retriever", action="store_true",
                        help="Use mock retriever (8 clean tags, fast smoke test)")
    parser.add_argument("--real-retriever", action="store_true", default=True,
                        help="Use real DecomposedHybridRetriever (default)")
    parser.add_argument("--profile", type=str, default=None,
                        help="Run only intents matching this profile (pony_v6|illustrious_noobai|vanilla_sdxl)")
    parser.add_argument("--intent-id", type=str, default=None,
                        help="Run only a specific intent by id")
    args = parser.parse_args()

    use_mock = args.mock_retriever

    # Filter intents
    intents = SMOKE_INTENTS
    if args.profile:
        intents = [i for i in intents if i["profile"] == args.profile]
    if args.intent_id:
        intents = [i for i in intents if i["id"] == args.intent_id]

    if not intents:
        print("No intents matched filter criteria.")
        return

    mode_label = "MOCK" if use_mock else "REAL"
    print(f"╔{'═' * 78}╗")
    print(f"║  SDXL Translator Smoke Test — {mode_label} RETRIEVER ({len(intents)} intent(s))".ljust(79) + "║")
    print(f"║  Model: {ACTIVE_CONFIG.get('model', '?')}  Profile filter: {args.profile or 'all'}".ljust(79) + "║")
    print(f"╚{'═' * 78}╝")
    print()

    all_diagnostics = []

    for i, intent in enumerate(intents):
        print(f"[{i+1}/{len(intents)}] {intent['id']} ({intent['profile']})")
        print(f"  Intent: {intent['blueprint']['panoramic_narrative']['cn'][:80]}")
        print()

        diag, pos, neg, sr = await run_single_intent(intent, use_mock_retriever=use_mock)

        print(f"  Positive ({len(pos)} chars): {pos[:150]}...")
        print(f"  Negative ({len(neg)} chars): {neg[:120]}...")

        # ── Phase 1.1: unified llm2 status line ──
        llm2_info = diag.get("llm2", {})
        print(f"  llm2: status={llm2_info.get('status','?')} "
              f"fallback={llm2_info.get('fallback_used',False)} "
              f"raw_json_leak={llm2_info.get('raw_json_leak',False)}")

        # ── Phase 1.1: exclude reasons ──
        exclude_reasons = diag.get("prompt_assemble", {}).get("exclude_reasons", [])
        exclude_from_ab = diag.get("prompt_assemble", {}).get("exclude_from_ab_normal_pool", False)
        if exclude_from_ab:
            print(f"  EXCLUDED from A/B pool. Reasons: {exclude_reasons}")

        # ── Phase 1.1: quality_proxy coverage ──
        qp = diag.get("quality_proxy", {})
        if qp.get("coverage_ratio") is not None:
            print(f"  quality_proxy: coverage={qp['coverage_ratio']:.2f} "
                  f"covered={qp.get('covered_key_concepts',[])} "
                  f"missing={qp.get('missing_key_concepts',[])}")
            fp_detected = qp.get("detected_false_positives", [])
            if fp_detected:
                print(f"  ⚠️ false_positives_detected: {fp_detected}")

        if sr:
            cb = sr.get("canonical_blocks", [])
            dr = sr.get("destructive_removed_tokens", [])
            vu = sr.get("verification_unavailable_tokens", [])
            pt = sr.get("protected_noncanonical_tokens", [])
            ex = sr.get("requires_explicit_intent_tokens", [])
            ab = sr.get("exclude_from_ab_normal_pool", False)
            print(f"  canonical_blocks={cb}")
            print(f"  destructive_removed={dr}")
            print(f"  verification_unavailable={vu}")
            print(f"  protected={pt}")
            print(f"  requires_explicit_intent={ex}")
            print(f"  exclude_from_ab={ab}")
            print(f"  profile_selection_mode={sr.get('profile_selection_mode', '?')} "
                  f"profile_selection_warning={sr.get('profile_selection_warning', False)}")
            nt = sr.get("negative_renderer_trace", {})
            if nt:
                print(f"  anti_collapse: baseline={nt.get('baseline_token_count', '?')} "
                      f"llm={nt.get('llm_negative_token_count', '?')} "
                      f"embedding={nt.get('embedding_negative_count', '?')} "
                      f"baseline_trimmed={nt.get('baseline_was_trimmed', '?')} "
                      f"exempt={nt.get('baseline_exempt_from_short_cap', '?')}")
            rt = sr.get("renderer_trace", {})
            if rt.get("profile_structure_block"):
                print(f"  structure_block={rt['profile_structure_block']}")
            comp = sr.get("llm2_input_compaction", {})
            if comp:
                print(f"  llm2_compaction: sent={comp.get('sent_accept_count','?')}/{comp.get('original_accept_count','?')} "
                      f"deferred={comp.get('deferred_accept_count','?')} "
                      f"est_before={comp.get('estimated_prompt_tokens_before','?')} "
                      f"est_after={comp.get('estimated_prompt_tokens_after','?')}")
                print(f"  llm2_miss: sent={comp.get('sent_miss_count','?')}/{comp.get('original_miss_count','?')} "
                      f"deferred={comp.get('deferred_miss_count','?')}")
            fallback_msg = sr.get("message", "")
            if fallback_msg:
                print(f"  safety_msg: {fallback_msg[:150]}")
            print(f"  llm1_status={diag['llm1']['llm1_status']} "
                  f"accept={diag['llm1']['accepted_count']} wrong={diag['llm1']['wrong_count']} "
                  f"unknown={diag['llm1']['unknown_count']} miss={diag['llm1']['miss_count']}")
            print(f"  high_conf={diag['high_confidence_count']} "
                  f"med_conf={diag['medium_confidence_count']} "
                  f"low_conf={diag['low_confidence_count']}")
        else:
            print(f"  !! retriever_status={diag['retriever_status']}")

        all_diagnostics.append(diag)
        print()

    # ── Save individual smoke JSONs ──
    smoke_dir = Path(__file__).parent / "smoke_outputs"
    smoke_dir.mkdir(exist_ok=True)
    for diag in all_diagnostics:
        fname = f"smoke_{diag['intent_id']}.json"
        fpath = smoke_dir / fname
        fpath.write_text(json.dumps(diag, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  saved: {fpath}")

    # ── Generate summary markdown ──
    summary_md = _generate_smoke_summary_md(all_diagnostics)
    summary_path = smoke_dir / "SMOKE_SUMMARY_PHASE1_1.md"
    summary_path.write_text(summary_md, encoding="utf-8")
    print(f"  summary: {summary_path}")

    # ── Console dump ──
    print("=" * 80)
    print("DIAGNOSTIC SUMMARY")
    print("=" * 80)
    print(json.dumps(all_diagnostics, ensure_ascii=False, indent=2))
    print()
    print("Done.")


def _generate_smoke_summary_md(diagnostics: list) -> str:
    """Generate SMOKE_SUMMARY_PHASE1_1.md from diagnostic JSON.

    ALL table data is derived from machine-readable JSON fields — no hand-writing.
    """
    lines = []
    lines.append("# Phase 1.1 Smoke Test Summary")
    lines.append("")
    lines.append(f"> Auto-generated from {len(diagnostics)} smoke diagnostic JSONs")
    lines.append(f"> **Golden rule**: all table cells derived from JSON machine fields, not hand-written")
    lines.append("")

    # ── Overall stats ──
    total = len(diagnostics)
    ok_count = sum(1 for d in diagnostics if d["llm2"]["status"] == "ok")
    fallback_count = sum(1 for d in diagnostics if d["llm2"]["fallback_used"])
    excluded_count = sum(1 for d in diagnostics
                         if d["prompt_assemble"]["exclude_from_ab_normal_pool"])
    raw_leak_count = sum(1 for d in diagnostics if d["llm2"]["raw_json_leak"])

    lines.append("## Overview")
    lines.append("")
    lines.append(f"| Metric | Value |")
    lines.append(f"|---|---|")
    lines.append(f"| Total smokes | {total} |")
    lines.append(f"| LLM-2 OK | {ok_count} |")
    lines.append(f"| LLM-2 fallback | {fallback_count} |")
    lines.append(f"| Excluded from A/B pool | {excluded_count} |")
    lines.append(f"| Raw JSON leak | {raw_leak_count} |")
    lines.append("")

    # ── Per-intent table ──
    lines.append("## Per-Intent Summary")
    lines.append("")
    lines.append("| Intent | Profile | LLM-2 Status | Fallback | Excluded | Exclude Reasons | "
                 "Pos chars | Neg chars | Coverage | FP detected |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")

    for d in diagnostics:
        intent_id = d["intent_id"]
        profile = d["profile"]
        llm2_status = d["llm2"]["status"]
        fallback = "✅" if d["llm2"]["fallback_used"] else "—"
        excluded = "✅" if d["prompt_assemble"]["exclude_from_ab_normal_pool"] else "—"
        reasons = ", ".join(d["prompt_assemble"].get("exclude_reasons", [])) or "—"
        pos_chars = d["final_prompt"]["positive_char_count"]
        neg_chars = d["final_prompt"]["negative_char_count"]
        coverage = d["quality_proxy"]["coverage_ratio"]
        coverage_str = f"{coverage:.2f}" if coverage is not None else "N/A"
        fp_detected = ", ".join(d["quality_proxy"].get("detected_false_positives", [])) or "—"

        lines.append(f"| {intent_id} | {profile} | {llm2_status} | {fallback} | {excluded} | "
                     f"{reasons} | {pos_chars} | {neg_chars} | {coverage_str} | {fp_detected} |")

    lines.append("")

    # ── Detail sections per intent ──
    for d in diagnostics:
        intent_id = d["intent_id"]
        lines.append(f"## {intent_id}")
        lines.append("")

        # Final prompt
        fp = d["final_prompt"]
        lines.append(f"### Final Prompt")
        lines.append("")
        lines.append(f"- **Positive** ({fp['positive_char_count']} chars, ~{fp['positive_token_count']} tokens):")
        lines.append(f"  ```")
        lines.append(f"  {fp['positive'][:500]}")
        lines.append(f"  ```")
        lines.append(f"- **Negative** ({fp['negative_char_count']} chars, ~{fp['negative_token_count']} tokens):")
        lines.append(f"  ```")
        lines.append(f"  {fp['negative'][:500]}")
        lines.append(f"  ```")
        lines.append("")

        # LLM-2 status
        llm2 = d["llm2"]
        lines.append(f"### LLM-2 Status")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"|---|---|")
        lines.append(f"| status | `{llm2['status']}` |")
        lines.append(f"| fallback_used | {llm2['fallback_used']} |")
        lines.append(f"| fallback_reason | {llm2['fallback_reason'] or '—'} |")
        lines.append(f"| raw_json_leak | {llm2['raw_json_leak']} |")
        lines.append("")

        # Exclude reasons
        exclude_from_ab = d["prompt_assemble"]["exclude_from_ab_normal_pool"]
        exclude_reasons = d["prompt_assemble"].get("exclude_reasons", [])
        lines.append(f"### A/B Pool Exclusion")
        lines.append("")
        lines.append(f"- **exclude_from_ab_normal_pool**: {exclude_from_ab}")
        lines.append(f"- **exclude_reasons**: {exclude_reasons if exclude_reasons else '[] (not excluded)'}")
        lines.append("")

        # Anti-collapse negative
        ac = d["anti_collapse_negative"]
        lines.append(f"### Anti-Collapse Negative")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"|---|---|")
        lines.append(f"| baseline_applied | {ac['deterministic_baseline_applied']} |")
        lines.append(f"| baseline_token_count | {ac['baseline_token_count']} |")
        lines.append(f"| llm_negative_token_count | {ac['llm_negative_token_count']} |")
        lines.append(f"| embedding_negative_count | {ac['embedding_negative_count']} |")
        lines.append(f"| baseline_exempt_from_short_cap | {ac['baseline_exempt_from_short_cap']} |")
        lines.append(f"| was_baseline_trimmed | {ac['was_baseline_trimmed']} |")
        lines.append("")

        # Quality proxy
        qp = d["quality_proxy"]
        lines.append(f"### Quality Proxy")
        lines.append("")
        lines.append(f"| Field | Value |")
        lines.append(f"|---|---|")
        lines.append(f"| intent_key_concepts | {qp['intent_key_concepts']} |")
        lines.append(f"| covered_key_concepts | {qp['covered_key_concepts']} |")
        lines.append(f"| missing_key_concepts | {qp['missing_key_concepts']} |")
        lines.append(f"| possible_false_positives | {qp['possible_false_positive_concepts']} |")
        lines.append(f"| detected_false_positives | {qp.get('detected_false_positives', [])} |")
        lines.append(f"| coverage_ratio | {qp['coverage_ratio']} |")
        lines.append("")

        # LLM-1 summary
        llm1 = d["llm1"]
        lines.append(f"### LLM-1")
        lines.append("")
        lines.append(f"- status: `{llm1['llm1_status']}`")
        lines.append(f"- accepted: {llm1['accepted_count']}, wrong: {llm1['wrong_count']}, "
                     f"unknown: {llm1['unknown_count']}, miss: {llm1['miss_count']}")
        lines.append("")

        # Canonical sweep
        pa = d["prompt_assemble"]
        lines.append(f"### Canonical Sweep")
        lines.append("")
        lines.append(f"- checkpoint_profile: `{pa['checkpoint_profile']}`")
        lines.append(f"- profile_selection_mode: `{pa['profile_selection_mode']}`")
        lines.append(f"- profile_selection_warning: {pa['profile_selection_warning']}")
        lines.append(f"- canonical_blocks: {pa['canonical_blocks']}")
        lines.append(f"- destructive_removed: {pa['destructive_removed_tokens']}")
        lines.append(f"- verification_unavailable: {pa['verification_unavailable_tokens']}")
        lines.append(f"- requires_explicit_intent: {pa['requires_explicit_intent_tokens']}")
        lines.append("")

        lines.append("---")
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    asyncio.run(main())
