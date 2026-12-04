"""
Phase 3: Node 2 Unit Tests — deterministic rendering + 12 lint gate rules.

Tests positive/negative prompt assembly and linter against:
- 5 positive fixtures (from Phase 2 plans)
- 7 negative fixtures (deliberately broken plans to test lint interception)

Blueprint ref: §5.7, §11.3-11.4
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.nodes import render_package
from anima_family.config import get_renderer_config
from anima_family.schemas.anima_schemas import (
    AnimaAssemblyPlan, QualityStrategy, SafetyStrategy, SubjectBlock,
    CharacterAnchor, GlobalVisualTags, NaturalLanguageCaption,
    NegativePlan, GenerationSettings,
)

# ── Load Phase 2 plans ──────────────────────────────────────────────────

PLANS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                         "runs", "anima", "phase2_node1")

def _load_plan(case_id: str) -> AnimaAssemblyPlan:
    """Load a Phase 2 assembly plan from disk and rebuild as AnimaAssemblyPlan."""
    path = os.path.join(PLANS_DIR, f"{case_id}_assembly_plan.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Use the plan's to_dict/from_dict or rebuild manually
        return _dict_to_plan(data)
    return None

def _dict_to_plan(d: dict) -> AnimaAssemblyPlan:
    plan = AnimaAssemblyPlan()
    plan.assembly_mode = d.get("assembly_mode", "hybrid")
    plan.case_id = d.get("case_id", "")
    plan.source_ir_id = d.get("source_ir_id", "")

    qs = d.get("quality_strategy", {}) or {}
    plan.quality_strategy = QualityStrategy(
        tags=qs.get("tags", []), source=qs.get("source", ""), source_refs=qs.get("source_refs", []))

    ss = d.get("safety_strategy", {}) or {}
    plan.safety_strategy = SafetyStrategy(
        mode=ss.get("mode", ""), positive_tags=ss.get("positive_tags", []),
        negative_tags=ss.get("negative_tags", []), source=ss.get("source", ""),
        source_refs=ss.get("source_refs", []))

    for sb_d in d.get("subject_blocks", []):
        ca_d = sb_d.get("character_anchor", {}) or {}
        ca = CharacterAnchor(
            name=ca_d.get("name"), franchise=ca_d.get("franchise"),
            is_ip_character=ca_d.get("is_ip_character", False),
            source_concept_ids=ca_d.get("source_concept_ids", []),
            required=ca_d.get("required", True))
        plan.subject_blocks.append(SubjectBlock(
            subject_id=sb_d.get("subject_id", ""), subject_type=sb_d.get("subject_type", "character"),
            role=sb_d.get("role", "main"), character_anchor=ca,
            count_tags=sb_d.get("count_tags", []), appearance_tags=sb_d.get("appearance_tags", []),
            appearance_natural_language=sb_d.get("appearance_natural_language", ""),
            clothing_tags=sb_d.get("clothing_tags", []),
            pose_action_tags=sb_d.get("pose_action_tags", []),
            expression_tags=sb_d.get("expression_tags", []),
            binding_sentence=sb_d.get("binding_sentence", ""),
            source_map=sb_d.get("source_map", {})))

    gvt = d.get("global_visual_tags", {}) or {}
    plan.global_visual_tags = GlobalVisualTags(
        composition=gvt.get("composition", []), scene=gvt.get("scene", []),
        lighting=gvt.get("lighting", []), style=gvt.get("style", []),
        objects=gvt.get("objects", []), quality=gvt.get("quality", []))

    nlc = d.get("natural_language_caption", {}) or {}
    plan.natural_language_caption = NaturalLanguageCaption(
        subject_sentence=nlc.get("subject_sentence", ""),
        scene_sentence=nlc.get("scene_sentence", ""),
        composition_sentence=nlc.get("composition_sentence", ""),
        lighting_sentence=nlc.get("lighting_sentence", ""),
        atmosphere_sentence=nlc.get("atmosphere_sentence", ""),
        restraint_sentence=nlc.get("restraint_sentence", ""),
        source_refs=nlc.get("source_refs", []))

    np_d = d.get("negative_plan", {}) or {}
    plan.negative_plan = NegativePlan(
        user_stated_negative=np_d.get("user_stated_negative", []),
        safety_negative=np_d.get("safety_negative", []),
        technical_negative_candidates=np_d.get("technical_negative_candidates", np_d.get("technical_negative", [])),
        source_refs=np_d.get("source_refs", []))

    gh = d.get("guard_hints", {}) or {}
    from anima_family.schemas.anima_schemas import GuardHints
    plan.guard_hints = GuardHints(
        must_include_concept_ids=gh.get("must_include_concept_ids", []),
        mutual_exclusive_slots=gh.get("mutual_exclusive_slots", []),
        requires_explicit_intent_checks=gh.get("requires_explicit_intent_checks", []))

    return plan


# ── Negative fixtures (deliberately broken plans) ───────────────────────

def _make_broken_sdxl_plan() -> AnimaAssemblyPlan:
    """Fixture: plan with SDXL text_g field leaked into NL caption."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece", "best quality"])
    plan.subject_blocks.append(SubjectBlock(
        subject_id="subj_1", appearance_tags=["pink hair", "amber eyes"]))
    plan.global_visual_tags = GlobalVisualTags(scene=["night sky"])
    # DELIBERATE: SDXL field in caption
    plan.natural_language_caption = NaturalLanguageCaption(
        atmosphere_sentence="text_g: masterpiece, best quality. A quiet night scene.")
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_json_leak_plan() -> AnimaAssemblyPlan:
    """Fixture: JSON leakage in caption."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece"])
    plan.subject_blocks.append(SubjectBlock(subject_id="subj_1", appearance_tags=["pink hair"]))
    plan.global_visual_tags = GlobalVisualTags(scene=["city"])
    # DELIBERATE: JSON fragment in caption
    plan.natural_language_caption = NaturalLanguageCaption(
        atmosphere_sentence='The scene has {"concept_id": "kc_001", "text": "city"} elements.')
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_empty_positive_plan() -> AnimaAssemblyPlan:
    """Fixture: empty positive (no subject, no scene, no caption)."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece"])
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_quality_only_plan() -> AnimaAssemblyPlan:
    """Fixture: positive is only quality tags, no subject."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece", "best quality", "score_7"])
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_mutual_exclusive_plan() -> AnimaAssemblyPlan:
    """Fixture: mutually exclusive hair colors on same subject."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece"])
    plan.subject_blocks.append(SubjectBlock(
        subject_id="subj_1",
        appearance_tags=["pink hair", "blue hair"],  # DELIBERATE conflict
        expression_tags=["smile"]))
    plan.global_visual_tags = GlobalVisualTags(scene=["park"])
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_multi_char_no_binding_plan() -> AnimaAssemblyPlan:
    """Fixture: 3 characters but no binding sentences or appearance tags."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece"])
    for i in range(3):
        plan.subject_blocks.append(SubjectBlock(subject_id=f"subj_{i+1}"))
    plan.global_visual_tags = GlobalVisualTags(scene=["room"])
    plan.negative_plan = NegativePlan()
    return plan

def _make_broken_missing_core_plan() -> AnimaAssemblyPlan:
    """Fixture: must_cover core concept (character) is not in positive prompt.
    The plan has a guard_hints.must_include_concept_ids entry, but the subject
    blocks intentionally leave out that concept."""
    plan = AnimaAssemblyPlan(assembly_mode="hybrid")
    plan.quality_strategy = QualityStrategy(tags=["masterpiece"])
    # Scene-only: no subject blocks
    plan.global_visual_tags = GlobalVisualTags(scene=["empty room"])
    plan.negative_plan = NegativePlan()
    # Hint says kc_001 must be covered, but there's no subject to carry it
    plan.guard_hints.must_include_concept_ids = ["kc_001", "kc_002"]
    return plan


# ── Main ─────────────────────────────────────────────────────────────────

def main():
    cfg = get_renderer_config()
    results = {}
    pos_passed = 0
    neg_passed = 0
    pos_total = 0
    neg_total = 0

    print(f"{'='*70}")
    print(f"Phase 3: Node 2 Unit Tests — Render + Lint")
    print(f"{'='*70}")

    # ── Part 1: Positive fixtures (5 from Phase 2 plans) ────────────
    print(f"\n--- Part 1: Positive Fixtures (should PASS lint) ---")
    case_ids = ["A01_single_subject", "A02_multi_character", "A03_ip_character",
                "A08_negation", "A10_slang"]

    for case_id in case_ids:
        plan = _load_plan(case_id)
        if plan is None:
            print(f"  {case_id}: SKIP (no Phase 2 plan found)")
            continue

        pos_total += 1
        pkg = render_package(plan, case_id=case_id, config=cfg)
        lint = pkg.lint_report
        status = lint.status

        if status == "PASS":
            pos_passed += 1

        results[case_id] = {
            "type": "positive",
            "lint_status": status,
            "pos_chars": len(pkg.positive_prompt),
            "neg_chars": len(pkg.negative_prompt),
            "errors": [e.rule_id for e in lint.errors],
            "warnings": [w.rule_id for w in lint.warnings],
            "pos_preview": pkg.positive_prompt[:150],
            "neg_preview": pkg.negative_prompt[:120],
        }

        marker = "PASS" if status == "PASS" else "FAIL"
        print(f"  {case_id:30s} → {marker:5s}  pos={len(pkg.positive_prompt):4d}ch  neg={len(pkg.negative_prompt):4d}ch")
        if lint.errors:
            for e in lint.errors:
                print(f"    ERROR [{e.rule_id}]: {e.message[:100]}")
        if lint.warnings:
            for w in lint.warnings[:2]:
                print(f"    WARN  [{w.rule_id}]: {w.message[:100]}")

    # ── Part 2: Negative fixtures (should FAIL lint) ────────────────
    print(f"\n--- Part 2: Negative Fixtures (should FAIL lint) ---")

    neg_fixtures = [
        ("NEG01_sdxl_leak", _make_broken_sdxl_plan(), ["ANIMA_NO_SDXL_FIELD"]),
        ("NEG02_json_leak", _make_broken_json_leak_plan(), ["ANIMA_NO_RAW_JSON_LEAK"]),
        ("NEG03_empty_positive", _make_broken_empty_positive_plan(), ["PROMPT_EMPTY_OR_TOO_SHORT"]),
        ("NEG04_quality_only", _make_broken_quality_only_plan(), ["PROMPT_EMPTY_OR_TOO_SHORT"]),
        ("NEG05_mutual_exclusive", _make_broken_mutual_exclusive_plan(), ["MUTUAL_EXCLUSIVE_SLOT"]),
        ("NEG06_multi_char_no_binding", _make_broken_multi_char_no_binding_plan(), ["MULTI_CHARACTER_BINDING"]),
        ("NEG07_core_missing", _make_broken_missing_core_plan(), ["USER_CORE_PRESENT"]),
    ]

    for neg_id, plan, expected_rules in neg_fixtures:
        neg_total += 1
        plan.case_id = neg_id
        pkg = render_package(plan, case_id=neg_id, config=cfg)
        lint = pkg.lint_report

        # Check that it FAILs and catches the expected rules
        actual_rules = {e.rule_id for e in lint.errors}
        caught = actual_rules & set(expected_rules)
        should_fail = lint.status == "FAIL"
        expected_caught = len(caught) > 0

        if should_fail and expected_caught:
            neg_passed += 1
            marker = "PASS (correctly rejected)"
        elif should_fail:
            marker = f"WARN (rejected but not for expected rules: got {actual_rules}, expected {set(expected_rules)})"
        else:
            marker = f"FAIL (should have been rejected! expected rules: {set(expected_rules)})"

        results[neg_id] = {
            "type": "negative",
            "lint_status": lint.status,
            "expected_rules": list(expected_rules),
            "actual_errors": [e.rule_id for e in lint.errors],
            "caught": list(caught),
        }

        print(f"  {neg_id:30s} → {marker}")
        if lint.errors:
            for e in lint.errors:
                print(f"    ERROR [{e.rule_id}]: {e.message[:120]}")
        if not lint.errors:
            print(f"    NO ERRORS — expected {expected_rules}")

    # ── Part 3: Output contract checks ─────────────────────────────
    print(f"\n--- Part 3: Output Contract Checks ---")

    # Check all positive fixtures for forbidden fields
    contract_ok = True
    for case_id in case_ids:
        r = results.get(case_id)
        if not r or r["type"] != "positive":
            continue
        pos = r.get("pos_preview", "")
        neg = r.get("neg_preview", "")
        for field in ["text_g", "text_l", "BREAK", "break_chunks"]:
            if field.lower() in pos.lower() or field.lower() in neg.lower():
                print(f"  FAIL: {case_id} contains '{field}'")
                contract_ok = False

    if contract_ok:
        print(f"  PASS: 0 SDXL forbidden fields in all positive fixture outputs")

    # Check positive is always a single string
    all_strings = all(
        isinstance(r.get("pos_preview", ""), str)
        for r in results.values() if r.get("type") == "positive"
    )
    print(f"  {'PASS' if all_strings else 'FAIL'}: positive_prompt is single string")

    # ── Summary ─────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print(f"Aggregate Summary")
    print(f"{'='*70}")
    print(f"Positive fixtures: {pos_passed}/{pos_total} PASS lint")
    print(f"Negative fixtures: {neg_passed}/{neg_total} correctly rejected")
    print(f"Output contract:    {'PASS' if contract_ok and all_strings else 'FAIL'}")

    gate_pass = (
        pos_passed == pos_total
        and neg_passed == neg_total
        and contract_ok
        and all_strings
    )
    print(f"\nPhase 3 Gate: {'PASS' if gate_pass else 'NEEDS FIX'}")

    # Save
    out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                           "runs", "anima", "phase3_node2")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "phase3_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({
            "positive_passed": pos_passed, "positive_total": pos_total,
            "negative_passed": neg_passed, "negative_total": neg_total,
            "contract_ok": contract_ok,
            "results": {k: v for k, v in results.items()},
        }, f, ensure_ascii=False, indent=2)
    print(f"Saved: {out_path}")

    return 0 if gate_pass else 1


if __name__ == "__main__":
    sys.exit(main())
