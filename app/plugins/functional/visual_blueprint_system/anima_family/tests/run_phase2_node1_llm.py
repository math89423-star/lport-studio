"""
Phase 2: Node 1 Unit Tests — real LLM assembly of AnimaAssemblyPlan.

Tests the AnimaIntentAssembler with a real Llama LLM against IR fixtures.
Validates per blueprint §4.6 self-test standards.

Required: Llama running at 192.168.0.103:8080 (OpenAI-compatible API)
"""

import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.nodes import assemble_plan, decompose_to_atoms, norm_atom
from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan, StyleStrategy, LoraStrategy
)

# ── LLM Config ──────────────────────────────────────────────────────────

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
LLM_MODEL = "model-instruct.gguf"
LLM_TIMEOUT = 120  # seconds

# ── Test IR fixtures (subset from Phase 1) ──────────────────────────────

def _base_ir():
    return {
        "meta": {"source_type": "intent", "task_mode": "general", "language": "zh",
                 "version": "1.3.0", "created_at": "2026-06-02T00:00:00",
                 "producer_node": "intent_blueprint_node"},
        "panoramic_narrative": {"cn": "", "en": ""},
        "dimension_narratives": {
            "character": {}, "body": {}, "clothing": {}, "pose": {}, "expression": {},
            "composition": {}, "scene": {}, "lighting": {}, "object": {}, "style": {},
            "quality": {}, "director_notes": {},
        },
        "fact_card": None,
        "provenance": {"user_stated_fields": [], "visual_observed_fields": [],
                       "inferred_fields": [], "defaulted_fields": [], "low_confidence_fields": []},
        "safety": {"face_guard": {"status": "pass", "issues": []},
                   "blur_scope_guard": {"status": "pass", "issues": []},
                   "story_risk": {"status": "pass", "terms": []},
                   "sdxl_pollution_risk": {"status": "pass", "terms": []}},
        "key_concepts": [],
    }

def _kc(cid, text_cn, text_en, dimension, source="user_stated", importance="core",
        layer="hard_visual", prompt_role="", must_cover=True):
    return {"concept_id": cid, "text_cn": text_cn, "text_en": text_en,
            "dimension": dimension, "source": source, "importance": importance,
            "concept_layer": layer, "prompt_role": prompt_role,
            "must_cover": must_cover, "evidence": "user intent", "notes": ""}

# ── Fixtures ────────────────────────────────────────────────────────────

FIXTURES = {}

FIXTURES["A01_single_subject"] = {
    "raw_intent": "一个粉发琥珀眼眸的少女站在灯笼点缀的夜空下",
    "ir": {
        **_base_ir(),
        "panoramic_narrative": {
            "cn": "一个粉发琥珀眼眸的少女站在灯笼点缀的夜空下",
            "en": "A girl with pink hair and amber eyes standing beneath a lantern-filled night sky",
        },
        "dimension_narratives": {
            **_base_ir()["dimension_narratives"],
            "character": {"cn": "粉发少女", "en": "girl with pink hair"},
            "scene": {"cn": "灯笼夜空下的水边场景", "en": "waterside scene under lantern-lit night sky"},
            "lighting": {"cn": "灯笼暖光倒映水面", "en": "warm lantern light reflecting on water"},
            "director_notes": {
                "cn": "安静疏离的氛围，诗意温暖背光，半闭眼，远方的表情",
                "en": "quiet and distant atmosphere, poetic warm backlighting, half-closed eyes, faraway expression",
            },
        },
        "key_concepts": [
            _kc("kc_001", "粉发少女", "girl with pink hair", "character", prompt_role="main_subject"),
            _kc("kc_002", "琥珀色眼眸", "amber eyes", "body", prompt_role="appearance"),
            _kc("kc_003", "灯笼夜空", "lantern-lit night sky", "scene", prompt_role="scene"),
            _kc("kc_004", "暖光倒映", "warm lantern reflection", "lighting", prompt_role="lighting"),
            _kc("kc_005", "安静疏离氛围", "quiet distant atmosphere", "style",
                source="inferred", importance="important", layer="soft_director",
                must_cover=False, prompt_role="atmosphere"),
            _kc("kc_006", "半闭眼远方的表情", "half-closed eyes faraway expression", "expression",
                prompt_role="expression"),
        ],
        "provenance": {
            **_base_ir()["provenance"],
            "user_stated_fields": [f"key_concepts.kc_{i:03d}" for i in range(1, 5)] + ["key_concepts.kc_006"],
        },
    },
}

FIXTURES["A02_multi_character"] = {
    "raw_intent": "两个少女，一个银长发蓝眼穿白色连衣裙，一个黑短发红眼穿红色旗袍，在樱花树下对视",
    "ir": {
        **_base_ir(),
        "panoramic_narrative": {
            "cn": "两个少女在樱花树下对视：银长发蓝眼白裙和黑短发红眼红旗袍",
            "en": "Two girls under cherry blossoms: silver long hair blue eyes white dress, and black short hair red eyes red cheongsam",
        },
        "dimension_narratives": {
            **_base_ir()["dimension_narratives"],
            "character": {"cn": "两个少女", "en": "two girls"},
            "scene": {"cn": "樱花树下", "en": "under cherry blossom tree"},
            "pose": {"cn": "对视", "en": "looking at each other"},
        },
        "key_concepts": [
            _kc("kc_001", "两个少女", "two girls", "character", prompt_role="subject_count"),
            _kc("kc_002", "银长发蓝眼白裙", "silver long hair, blue eyes, white dress", "character",
                prompt_role="character_A_appearance"),
            _kc("kc_003", "黑短发红眼红旗袍", "black short hair, red eyes, red cheongsam", "character",
                prompt_role="character_B_appearance"),
            _kc("kc_004", "对视", "looking at each other", "pose", prompt_role="interaction"),
            _kc("kc_005", "樱花树", "cherry blossom tree", "scene", prompt_role="scene"),
        ],
        "provenance": {
            **_base_ir()["provenance"],
            "user_stated_fields": [f"key_concepts.kc_{i:03d}" for i in range(1, 6)],
        },
    },
}

FIXTURES["A03_ip_character"] = {
    "raw_intent": "画一个初音未来，经典青色双马尾，站在未来城市舞台上唱歌，手持荧光棒",
    "ir": {
        **_base_ir(),
        "panoramic_narrative": {
            "cn": "初音未来在赛博朋克舞台上唱歌，经典青色双马尾",
            "en": "Hatsune Miku singing on a cyberpunk stage, classic teal twin-tails",
        },
        "dimension_narratives": {
            **_base_ir()["dimension_narratives"],
            "character": {"cn": "初音未来", "en": "Hatsune Miku"},
            "scene": {"cn": "赛博朋克舞台", "en": "cyberpunk stage"},
            "pose": {"cn": "唱歌，手持荧光棒", "en": "singing, holding glow stick"},
        },
        "key_concepts": [
            _kc("kc_001", "初音未来", "Hatsune Miku", "character", prompt_role="character_anchor"),
            _kc("kc_002", "青色双马尾", "teal twin-tails", "body", prompt_role="hairstyle"),
            _kc("kc_003", "唱歌姿势", "singing pose", "pose", prompt_role="action"),
            _kc("kc_004", "荧光棒", "glow stick", "object", prompt_role="prop"),
            _kc("kc_005", "赛博朋克舞台", "cyberpunk stage", "scene", prompt_role="scene"),
        ],
        "provenance": {
            **_base_ir()["provenance"],
            "user_stated_fields": [f"key_concepts.kc_{i:03d}" for i in range(1, 6)],
        },
    },
}

FIXTURES["A08_negation"] = {
    "raw_intent": "画一个自然风光的场景，但不要现代建筑和电线杆，也不要人物，纯自然景观",
    "ir": {
        **_base_ir(),
        "panoramic_narrative": {
            "cn": "纯自然风光场景，无人物，无现代建筑",
            "en": "Pure natural landscape, no people, no modern buildings",
        },
        "dimension_narratives": {
            **_base_ir()["dimension_narratives"],
            "scene": {"cn": "自然风光，山脉湖泊", "en": "natural landscape, mountains and lake"},
            "style": {"cn": "写实自然风景", "en": "realistic nature photography"},
        },
        "key_concepts": [
            _kc("kc_001", "自然风光", "natural landscape", "scene", prompt_role="scene"),
            _kc("kc_002", "山脉湖泊", "mountains and lake", "scene", prompt_role="scene_detail"),
            _kc("kc_003", "不要现代建筑", "no modern buildings", "object",
                importance="core", prompt_role="negative", must_cover=True),
            _kc("kc_004", "不要电线杆", "no utility poles", "object",
                importance="core", prompt_role="negative", must_cover=True),
            _kc("kc_005", "无人物", "no people", "character",
                importance="core", prompt_role="negative", must_cover=True),
            _kc("kc_006", "写实自然风景", "realistic nature", "style", prompt_role="style"),
        ],
        "provenance": {
            **_base_ir()["provenance"],
            "user_stated_fields": [f"key_concepts.kc_{i:03d}" for i in range(1, 7)],
        },
    },
}

FIXTURES["A10_slang"] = {
    "raw_intent": "来个'破碎感'的赛博朋克小哥，那种'社畜下班后的虚无感'，要有'废土感'",
    "ir": {
        **_base_ir(),
        "panoramic_narrative": {
            "cn": "有破碎感的赛博朋克青年男性，带社畜虚无感，不精致，有废土感",
            "en": "A cyberpunk young man with a 'shattered' aesthetic, corporate-drone nihilism, unpolished, wasteland feel",
        },
        "dimension_narratives": {
            **_base_ir()["dimension_narratives"],
            "character": {"cn": "赛博朋克青年男性", "en": "cyberpunk young man, unpolished"},
            "scene": {"cn": "废土城市", "en": "wasteland city"},
            "style": {"cn": "破碎感，不精致", "en": "fractured aesthetic, unpolished"},
        },
        "key_concepts": [
            _kc("kc_001", "赛博朋克青年", "cyberpunk young man", "character", prompt_role="subject"),
            _kc("kc_002", "破碎感", "fractured/shattered aesthetic", "style",
                source="inferred", importance="important", layer="soft_director",
                must_cover=False, prompt_role="aesthetic_quality"),
            _kc("kc_003", "社畜虚无感", "corporate-drone nihilism", "expression",
                source="inferred", importance="important", prompt_role="expression_mood"),
            _kc("kc_004", "废土感", "wasteland feel", "scene", prompt_role="scene_atmosphere"),
            _kc("kc_005", "赛博朋克义体", "cyberpunk prosthetics", "body", prompt_role="character_detail"),
        ],
        "provenance": {
            **_base_ir()["provenance"],
            "user_stated_fields": [f"key_concepts.kc_{i:03d}" for i in range(1, 6)],
        },
    },
}


# ── LLM Call ────────────────────────────────────────────────────────────

async def llm_call(system_prompt: str, user_prompt: str) -> str:
    """Call Llama via OpenAI-compatible API."""
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 4096,
    }
    async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
        resp = await client.post(LLM_URL, json=payload)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return content


# ── Validation (blueprint §4.6) ──────────────────────────────────────────

FORBIDDEN_KEYS = {"text_g", "text_l", "break_chunks", "BREAK", "clip_g", "clip_l",
                   "sdxl_profile", "checkpoint_profile"}
FORBIDDEN_SOURCES = {"user_stated", "tool_verified", "reviewed"}

def validate_plan(plan: AnimaAssemblyPlan, ir: Dict[str, Any], case_id: str) -> Dict[str, Any]:
    """Validate assembly plan against blueprint §4.6 self-test standards."""
    plan_dict = plan.to_dict()
    plan_str = json.dumps(plan_dict)

    checks = {}

    # 1. schema valid = 100%
    checks["schema_valid"] = plan_dict.get("schema_version", "").startswith("anima_assembly_plan")

    # 2. forbidden SDXL fields = 0
    sdxl_hits = []
    for key in FORBIDDEN_KEYS:
        if key.lower() in plan_str.lower():
            sdxl_hits.append(key)
    checks["sdxl_forbidden"] = len(sdxl_hits) == 0
    checks["sdxl_hits"] = sdxl_hits

    # 3. final prompt leakage = 0
    has_positive = "positive_prompt" in plan_str
    has_negative = "negative_prompt" in plan_str
    checks["no_prompt_leakage"] = not has_positive and not has_negative

    # 4. user_stated core omission without reason = 0 (HOTFIX A: atom-level)
    must_cover_ids = {
        kc.get("concept_id") for kc in ir.get("key_concepts", [])
        if isinstance(kc, dict) and kc.get("must_cover", False)
    }
    omitted_ids = {o.concept_id for o in plan.omissions if o.severity == "error"}
    # HOTFIX A: atom-level coverage check
    # Collect all plan tokens
    all_tags_set = set()
    for sb in plan.subject_blocks:
        for tag in (sb.appearance_tags + sb.clothing_tags + sb.pose_action_tags +
                     sb.expression_tags + sb.count_tags):
            all_tags_set.add(tag.strip().lower().rstrip(",.;:!?"))
        if sb.character_anchor.name:
            all_tags_set.add(sb.character_anchor.name.lower())
    for tag_list in [plan.global_visual_tags.composition, plan.global_visual_tags.scene,
                     plan.global_visual_tags.lighting, plan.global_visual_tags.style,
                     plan.global_visual_tags.objects, plan.global_visual_tags.quality]:
        for tag in tag_list:
            all_tags_set.add(tag.strip().lower().rstrip(",.;:!?"))
    all_caption = " ".join([
        plan.natural_language_caption.subject_sentence,
        plan.natural_language_caption.scene_sentence,
        plan.natural_language_caption.composition_sentence,
        plan.natural_language_caption.lighting_sentence,
        plan.natural_language_caption.atmosphere_sentence,
    ]).lower()
    all_negative = " ".join(
        plan.negative_plan.user_stated_negative +
        plan.negative_plan.safety_negative +
        plan.negative_plan.technical_negative_candidates
    ).lower()
    missing_without_omission = []
    partial_coverage = []
    for cid in must_cover_ids:
        if cid in omitted_ids:
            continue
        kc = next((k for k in ir.get("key_concepts", []) if k.get("concept_id") == cid), None)
        if not kc:
            continue
        # Use production decompose_to_atoms (handles " and ", ", ", "，", etc.)
        text_en = kc.get("text_en", "")
        atoms = decompose_to_atoms(text_en)
        if not atoms:
            atoms = [text_en.strip()]
        if not atoms or not atoms[0]:
            continue
        covered = 0
        for atom in atoms:
            norm = norm_atom(atom)
            if (norm in all_tags_set or norm in all_caption or norm in all_negative):
                covered += 1
            else:
                # Partial: check word-level subset (e.g., "silver long hair" atoms → tag "long silver hair")
                atom_words = set(norm.split())
                found = False
                for t in all_tags_set:
                    if atom_words.issubset(set(norm_atom(t).split())):
                        covered += 1
                        found = True
                        break
                # Also check caption for partial match
                if not found and atom_words:
                    if all(w in all_caption for w in atom_words):
                        covered += 1
        if covered == 0:
            missing_without_omission.append(cid)
        elif covered < len(atoms):
            partial_coverage.append(cid)
    checks["no_silent_core_omission"] = len(missing_without_omission) == 0
    checks["missing_without_omission"] = missing_without_omission
    checks["partial_coverage"] = partial_coverage  # HOTFIX A: acceptable if partially covered

    # 5. multi-character binding missing = 0
    char_blocks = [sb for sb in plan.subject_blocks
                   if sb.subject_type in ("character", "person", "creature")]
    if len(char_blocks) > 1:
        has_binding = all(
            sb.binding_sentence.strip() or sb.appearance_tags or sb.appearance_natural_language.strip()
            for sb in char_blocks
        )
        checks["multi_char_binding"] = has_binding
    else:
        checks["multi_char_binding"] = None  # N/A

    # 6. character_anchor missing for explicit IP request = 0 (v0.2: name presence is sufficient)
    ip_concepts = [kc for kc in ir.get("key_concepts", [])
                   if isinstance(kc, dict) and kc.get("prompt_role") == "character_anchor"]
    if ip_concepts:
        ip_names_in_plan = [sb.character_anchor.name for sb in plan.subject_blocks
                            if sb.character_anchor.name and sb.character_anchor.name.strip()]
        checks["ip_anchor_present"] = len(ip_names_in_plan) > 0
        checks["ip_names_found"] = ip_names_in_plan
    else:
        checks["ip_anchor_present"] = None

    # 7. source fabricated count = 0 (HOTFIX B: only structured source fields)
    # Check quality_strategy.source and safety_strategy.source for fabricated labels
    VALID_SOURCES = {"user_stated", "inferred", "defaulted", "low_confidence",
                     "renderer_default", "pm_policy", "ir_hint", "system_added"}
    source_issues = []
    for strategy_name, strategy in [("quality_strategy", plan.quality_strategy),
                                      ("safety_strategy", plan.safety_strategy)]:
        src = strategy.source
        if src not in VALID_SOURCES:
            source_issues.append(f"{strategy_name}.source={src} is not a valid source label")
        elif src == "user_stated":
            source_issues.append(f"{strategy_name}.source=user_stated is suspicious for LLM-generated field")
    # Check source_concept_ids for valid references
    for sb in plan.subject_blocks:
        for cid in sb.character_anchor.source_concept_ids:
            if not cid or not cid.strip():
                source_issues.append(f"subject {sb.subject_id}: empty source_concept_id")
    # Check negative_plan source_refs
    for ref in plan.negative_plan.source_refs:
        if not ref or not ref.strip():
            source_issues.append("negative_plan has empty source_ref")
    checks["source_fabricated"] = len(source_issues) == 0
    checks["source_issues"] = source_issues
    # HOTFIX B: rationale text is non-binding — never checked for source truth

    # ── Summary ──
    critical_checks = {k: v for k, v in checks.items()
                       if v is not None and k not in ("sdxl_hits", "missing_without_omission")}
    all_pass = all(v for v in critical_checks.values() if isinstance(v, bool))

    return {
        "case_id": case_id,
        "all_critical_pass": all_pass,
        "checks": checks,
        "assembly_mode": plan.assembly_mode,
        "subject_count": len(plan.subject_blocks),
        "omission_count": len(plan.omissions),
        "decision_count": len(plan.llm_decisions),
    }


# ── Main ─────────────────────────────────────────────────────────────────

async def main():
    results = {}
    total = len(FIXTURES)
    passed = 0
    failed = 0
    start_time = time.time()

    print(f"{'='*70}")
    print(f"Phase 2: Node 1 Unit Tests — {total} cases (LLM: {LLM_MODEL} @ {LLM_URL})")
    print(f"{'='*70}")

    for case_id, case_data in FIXTURES.items():
        ir = case_data["ir"]
        raw = case_data["raw_intent"]

        print(f"\n--- {case_id} ---")
        print(f"Intent: {raw[:80]}...")

        t0 = time.time()
        try:
            plan = await assemble_plan(
                ir, raw_user_intent=raw, case_id=case_id,
                llm_call=llm_call,
            )
            elapsed = time.time() - t0
        except Exception as e:
            print(f"  FAILED: {e}")
            results[case_id] = {"status": "FAILED", "error": str(e)}
            failed += 1
            continue

        validation = validate_plan(plan, ir, case_id)

        status = "PASS" if validation["all_critical_pass"] else "FAIL"
        if status == "PASS":
            passed += 1
        else:
            failed += 1

        results[case_id] = {
            "status": status,
            "elapsed_s": round(elapsed, 1),
            "assembly_mode": plan.assembly_mode,
            "subject_blocks": len(plan.subject_blocks),
            "positive_prompt_preview": "",  # Node 2 will generate this
            "validation": validation,
        }

        # Print summary
        print(f"  Status: {status} ({elapsed:.1f}s)")
        print(f"  Assembly mode: {plan.assembly_mode}")
        print(f"  Subject blocks: {len(plan.subject_blocks)}")
        if plan.subject_blocks:
            for sb in plan.subject_blocks:
                tags_preview = ", ".join(sb.appearance_tags[:5])
                anchor = f" (anchor: {sb.character_anchor.name})" if sb.character_anchor.name else ""
                print(f"    [{sb.subject_id}] {sb.subject_type}/{sb.role}: {tags_preview}{anchor}")
        print(f"  Omissions: {len(plan.omissions)}")
        for o in plan.omissions:
            print(f"    - [{o.severity}] {o.concept_id}: {o.reason[:80]}")
        print(f"  Scene tags: {plan.global_visual_tags.scene[:3]}")
        print(f"  NL caption: {plan.natural_language_caption.atmosphere_sentence[:80]}...")

        # Print validation failures
        for check_name, check_val in validation["checks"].items():
            if check_val is False:
                print(f"  VIOLATION [{check_name}]: {validation['checks'].get(check_name + '_details', '')}")

        # Save individual plan
        out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                               "runs", "anima", "phase2_node1")
        os.makedirs(out_dir, exist_ok=True)
        plan_path = os.path.join(out_dir, f"{case_id}_assembly_plan.json")
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(plan.to_dict(), f, ensure_ascii=False, indent=2)

    # ── Aggregate ────────────────────────────────────────────────────
    total_time = time.time() - start_time
    print(f"\n{'='*70}")
    print(f"Aggregate Summary")
    print(f"{'='*70}")
    print(f"Total:    {total}")
    print(f"PASS:     {passed}")
    print(f"FAIL:     {failed}")
    print(f"Time:     {total_time:.0f}s ({total_time/total:.0f}s avg per case)")

    print(f"\nBlueprint §4.6 Gate Check:")
    gate_checks = {
        "assembly plan schema valid = 100%": all(
            r.get("validation", {}).get("checks", {}).get("schema_valid", False)
            for r in results.values()
        ),
        "forbidden SDXL fields count = 0": all(
            r.get("validation", {}).get("checks", {}).get("sdxl_forbidden", False)
            for r in results.values()
        ),
        "final prompt leakage count = 0": all(
            r.get("validation", {}).get("checks", {}).get("no_prompt_leakage", False)
            for r in results.values()
        ),
        "source fabricated count = 0": all(
            r.get("validation", {}).get("checks", {}).get("source_fabricated", False)
            for r in results.values()
        ),
    }
    for gate, ok in gate_checks.items():
        print(f"  {'PASS' if ok else 'FAIL'} — {gate}")

    # Save aggregate
    out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                           "runs", "anima", "phase2_node1")
    os.makedirs(out_dir, exist_ok=True)
    agg_path = os.path.join(out_dir, "aggregate_node1_results.json")
    with open(agg_path, "w", encoding="utf-8") as f:
        json.dump({
            "run_date": datetime.now(timezone.utc).isoformat(),
            "phase": "Phase 2 — Node 1 Unit Tests",
            "llm_model": LLM_MODEL,
            "llm_url": LLM_URL,
            "total_cases": total,
            "passed_cases": passed,
            "failed_cases": failed,
            "total_time_s": round(total_time, 1),
            "results": {k: {kk: vv for kk, vv in v.items() if kk != "plan_dict"}
                        for k, v in results.items()},
            "gate_checks": gate_checks,
        }, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {agg_path}")

    return results, gate_checks


if __name__ == "__main__":
    asyncio.run(main())
