"""
单点测试：intent_blueprint key_concepts 覆盖契约验证 (v2.0)

只测试：
  raw Chinese intent → intent_blueprint → VisualBlueprintIR (含 key_concepts)

不测试：
  sanitizer / critic / TagReviewIR / PromptAssemble / ComfyUI

Usage:
  cd <仓库根>
  python app/plugins/functional/visual_blueprint_system/_integration_tests/test_intent_blueprint_key_concepts.py
"""

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# ── Path setup (mirrors conftest.py) ──
_this_file = Path(__file__).resolve()
_vbs_root = _this_file.parent.parent  # visual_blueprint_system/
_functional_root = _vbs_root.parent   # app/plugins/functional/
_plugins_root = _functional_root.parent  # app/plugins/
_backend_root = _plugins_root.parent / "backend"  # app/backend/
_project_root = _plugins_root.parent.parent  # project root

for p in (str(_project_root), str(_plugins_root), str(_functional_root), str(_backend_root)):
    if p not in sys.path:
        sys.path.insert(0, p)

# ── Active LLM config (local llama 8B) ──
# key_concepts 输出较大，需要更高的 token_budget_cap
ACTIVE_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 8192,
}

# ── Monkey-patch LLMClient ──
from functional.common.llm.llm_client import LLMClient

LLMClient.get_llm_config_from_db = lambda self, cid=None: ACTIVE_CONFIG
LLMClient.get_llm_config_options = lambda self: []
LLMClient.get_default_llm_config_id = lambda self: ""


# ═══════════════════════════════════════════════════════════════════
# Test Samples
# ═══════════════════════════════════════════════════════════════════

TEST_SAMPLES = [
    {
        "id": "rainy_umbrella_girl",
        "user_intent": "画一个二次元风格的女孩，在下雨的街道，打着伞行走。",
        "expected_checks": {
            "min_key_concepts": 5,
            "must_have_text_cn": [
                # 5 user-stated core concepts
                "女孩",       # core / user_stated / main_subject
                "雨",         # core / user_stated / scene_weather (或 "下雨")
                "街道",       # core / user_stated / scene_weather
                "伞",         # core / user_stated / pose_action (或 "打伞")
                "行走",       # core / user_stated / pose_action
            ],
            "must_have_source": {
                "user_stated": 5,  # at minimum: 女孩, 雨, 街道, 打伞, 行走
            },
            "must_have_negative": 0,
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                # Only clear Danbooru tag tokens / checkpoint dialect tokens.
                # Common English words (rain, umbrella) are allowed in natural phrases.
                "1girl", "masterpiece", "best quality",
                "score_9", "score_8_up", "very aesthetic",
            ],
        },
    },
    {
        "id": "cyberpunk_rooftop_duel",
        "user_intent": "两个女孩在赛博朋克城市的霓虹屋顶上对峙，一个穿白色机甲一个穿黑色风衣，雨刚停，远处有飞行汽车，电影级别光影，仰视构图，横版。",
        "expected_checks": {
            "min_key_concepts": 10,
            "must_have_text_cn": [
                # 10 user-stated core concepts
                "两个",       # (或 "两个女孩") — 数量
                "女孩",       # 主体
                "赛博朋克",   # 场景类型
                "霓虹",       # 场景特征 (或 "霓虹灯")
                "屋顶",       # 场景位置
                "对峙",       # 核心动作
                "白色机甲",   # 主体 1 外观 (或 "机甲")
                "黑色风衣",   # 主体 2 外观 (或 "风衣")
                "飞行汽车",   # 道具/场景元素 (或 "飞行")
                "仰视",       # 构图 (或 "仰视构图")
                "横版",       # 画幅方向
            ],
            "must_have_source": {
                "user_stated": 8,  # at minimum 8 user-stated concepts
            },
            "must_have_negative": 0,
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                "1girl", "2girls", "masterpiece", "best quality",
                "score_9", "score_8_up", "source_anime",
            ],
        },
    },
    {
        "id": "minimalist_white_gallery",
        "user_intent": "只画一个银发少年，站在空旷白色展厅中央，画面极简，不要复杂背景，冷淡疏离的氛围，正面半身构图。",
        "expected_checks": {
            "min_key_concepts": 7,
            "must_have_text_cn": [
                # 7 user-stated core concepts
                "少年",       # 主体
                "银发",       # 外观 (或 "银色")
                "白色展厅",   # 场景 (或 "展厅")
                "极简",       # 风格约束 (或 "简约")
                "不要复杂背景",  # 否定约束 (或 "复杂背景" — 捕获)
                "冷淡",       # 氛围 (或 "冷淡疏离")
                "正面",       # 构图 (或 "正面半身" 或 "半身")
            ],
            "must_have_source": {
                "user_stated": 7,
            },
            "must_have_negative": 1,  # "不要复杂背景" must be captured as negative_constraint
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                "1boy", "masterpiece", "best quality",
                "score_9", "score_8_up",
            ],
        },
    },
]


# ═══════════════════════════════════════════════════════════════════
# Validation Logic
# ═══════════════════════════════════════════════════════════════════

def check_coverage(
    key_concepts: List[Dict],
    must_have_text_cn: List[str],
) -> Dict[str, Any]:
    """Check if all must-have concepts appear in key_concepts."""
    all_cn = " ".join(kc.get("text_cn", "") for kc in key_concepts)
    all_en = " ".join(kc.get("text_en", "") for kc in key_concepts)
    all_text = all_cn + " " + all_en

    found = []
    missing = []
    for concept in must_have_text_cn:
        if concept in all_text:
            found.append(concept)
        else:
            missing.append(concept)

    return {
        "found": found,
        "missing": missing,
        "coverage_pct": round(len(found) / len(must_have_text_cn) * 100, 1) if must_have_text_cn else 100.0,
    }


def check_source_counts(key_concepts: List[Dict], expected: Dict[str, int]) -> Dict[str, Any]:
    """Check minimum source counts."""
    actual = {}
    for kc in key_concepts:
        src = kc.get("source", "unknown")
        actual[src] = actual.get(src, 0) + 1

    results = {}
    for src, min_count in expected.items():
        results[src] = {
            "expected_min": min_count,
            "actual": actual.get(src, 0),
            "pass": actual.get(src, 0) >= min_count,
        }
    return results


def check_negative_constraints(key_concepts: List[Dict], min_count: int) -> Dict[str, Any]:
    """Count concepts with prompt_role=negative_constraint."""
    neg_concepts = [kc for kc in key_concepts if kc.get("prompt_role") == "negative_constraint"]
    return {
        "expected_min": min_count,
        "actual": len(neg_concepts),
        "pass": len(neg_concepts) >= min_count,
        "concepts": [kc.get("text_cn", "") for kc in neg_concepts],
    }


def check_forbidden_tokens(key_concepts: List[Dict], forbidden: List[str]) -> Dict[str, Any]:
    """Check no forbidden tag/dialect tokens leak into text_en.

    Single-word tokens use word-boundary matching (e.g. "1girl" shouldn't match "1girls"? no...
    actually we want exact word match for single tokens).
    Multi-word tokens use substring matching.
    Natural English phrases containing common words like "rain", "umbrella" are NOT flagged.
    """
    import re
    leaks = []
    for kc in key_concepts:
        text_en = kc.get("text_en", "")
        for token in forbidden:
            # Multi-word tokens: exact substring match
            if " " in token:
                if token.lower() in text_en.lower():
                    leaks.append({"concept_id": kc.get("concept_id"), "token": token, "text_en": text_en})
            else:
                # Single-word tokens: word-boundary match to avoid false positives
                # e.g. "rain" should not match "rainy"
                pattern = r'\b' + re.escape(token.lower()) + r'\b'
                if re.search(pattern, text_en.lower()):
                    leaks.append({"concept_id": kc.get("concept_id"), "token": token, "text_en": text_en})
    return {
        "pass": len(leaks) == 0,
        "leaks": leaks,
    }


def check_core_must_cover(key_concepts: List[Dict]) -> Dict[str, Any]:
    """Verify all core concepts have must_cover=True."""
    violations = []
    for kc in key_concepts:
        if kc.get("importance") == "core" and not kc.get("must_cover"):
            violations.append(kc.get("concept_id"))
    return {
        "pass": len(violations) == 0,
        "violations": violations,
    }


def check_decorative_not_must_cover(key_concepts: List[Dict]) -> Dict[str, Any]:
    """Verify decorative concepts don't have must_cover=True."""
    violations = []
    for kc in key_concepts:
        if kc.get("importance") == "decorative" and kc.get("must_cover"):
            violations.append(kc.get("concept_id"))
    return {
        "pass": len(violations) == 0,
        "violations": violations,
    }


# ═══════════════════════════════════════════════════════════════════
# Main Test Runner
# ═══════════════════════════════════════════════════════════════════

async def run_one_sample(sample: Dict[str, Any]) -> Dict[str, Any]:
    """Run intent_blueprint on one sample and validate."""
    sample_id = sample["id"]
    user_intent = sample["user_intent"]
    checks = sample["expected_checks"]

    print(f"\n{'─' * 60}")
    print(f"  Sample: {sample_id}")
    print(f"  Intent: {user_intent[:100]}...")
    print(f"{'─' * 60}")

    result = {
        "sample_id": sample_id,
        "user_intent": user_intent,
        "pass": True,
        "errors": [],
        "checks": {},
    }

    t0 = time.time()

    # Call intent_blueprint
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    try:
        plugin = IntentBlueprintPlugin()
        plugin.llm_client.get_llm_config_from_db = lambda cid=None: ACTIVE_CONFIG
        plugin.llm_client.get_llm_config_options = lambda: []
        plugin.llm_client.get_default_llm_config_id = lambda: ""

        execute_result = await plugin.execute({
            "user_intent_text": user_intent,
            "llm_config_id": "",
            "task_mode": "general",
            "language": "zh",
            "strict_user_lock": True,
        }, {})

        elapsed = round(time.time() - t0, 1)

        errors = execute_result.get("errors", [])
        if errors:
            result["errors"] = errors
            result["pass"] = False
            print(f"  ❌ Plugin errors: {errors}")
            return result

        blueprint = execute_result.get("visual_blueprint", {})
        safety = execute_result.get("safety_report", {})
        key_concepts = blueprint.get("key_concepts", [])

        result["elapsed_s"] = elapsed
        result["key_concepts_count"] = len(key_concepts)
        result["key_concepts"] = key_concepts  # Save for audit
        result["safety_report"] = safety

        print(f"  ⏱  Elapsed: {elapsed}s")
        print(f"  📋 key_concepts count: {len(key_concepts)}")
        for kc in key_concepts[:5]:
            print(f"     {kc.get('concept_id', '?')}: [{kc.get('importance', '?')}] {kc.get('text_cn', '?')[:50]}  (source={kc.get('source', '?')}, role={kc.get('prompt_role', '?')})")
        if len(key_concepts) > 5:
            print(f"     ... and {len(key_concepts) - 5} more")

        # ── Check 1: min_key_concepts ──
        min_kc = checks.get("min_key_concepts", 0)
        check1 = {"name": "min_key_concepts", "expected": min_kc, "actual": len(key_concepts)}
        check1["pass"] = len(key_concepts) >= min_kc
        result["checks"]["min_key_concepts"] = check1
        if not check1["pass"]:
            result["pass"] = False
            print(f"  ❌ min_key_concepts: {len(key_concepts)} < {min_kc}")

        # ── Check 2: must_have_text_cn coverage ──
        must_have = checks.get("must_have_text_cn", [])
        cov = check_coverage(key_concepts, must_have)
        check2 = {"name": "coverage", **cov}
        check2["pass"] = len(cov["missing"]) == 0
        result["checks"]["coverage"] = check2
        if cov["missing"]:
            result["pass"] = False
            print(f"  ❌ Missing concepts: {cov['missing']}")
        else:
            print(f"  ✅ All {len(must_have)} must-have concepts covered ({cov['coverage_pct']}%)")

        # ── Check 3: source counts ──
        src_expected = checks.get("must_have_source", {})
        src_results = check_source_counts(key_concepts, src_expected)
        check3 = {"name": "source_counts", **src_results}
        check3["pass"] = all(v["pass"] for v in src_results.values())
        result["checks"]["source_counts"] = check3
        for src, info in src_results.items():
            if not info["pass"]:
                result["pass"] = False
                print(f"  ❌ source '{src}': {info['actual']} < {info['expected_min']}")

        # ── Check 4: negative constraints ──
        min_neg = checks.get("must_have_negative", 0)
        neg_check = check_negative_constraints(key_concepts, min_neg)
        check4 = {"name": "negative_constraints", **neg_check}
        result["checks"]["negative_constraints"] = check4
        if not neg_check["pass"]:
            result["pass"] = False
            print(f"  ❌ negative_constraints: {neg_check['actual']} < {min_neg}")

        # ── Check 5: fact_card null ──
        fact_card = blueprint.get("fact_card")
        check5 = {"name": "fact_card_null", "pass": fact_card is None, "actual": str(fact_card)[:100]}
        result["checks"]["fact_card_null"] = check5
        if not check5["pass"]:
            result["pass"] = False
            print(f"  ❌ fact_card is not null: {fact_card}")

        # ── Check 6: forbidden tokens ──
        forbidden = checks.get("forbidden_in_text_en", [])
        forbidden_check = check_forbidden_tokens(key_concepts, forbidden)
        check6 = {"name": "forbidden_tokens", **forbidden_check}
        result["checks"]["forbidden_tokens"] = check6
        if not forbidden_check["pass"]:
            result["pass"] = False
            print(f"  ❌ Forbidden tokens leaked: {forbidden_check['leaks']}")

        # ── Check 7: core must_cover consistency ──
        core_check = check_core_must_cover(key_concepts)
        check7 = {"name": "core_must_cover", **core_check}
        result["checks"]["core_must_cover"] = check7
        if not core_check["pass"]:
            result["pass"] = False
            print(f"  ❌ Core concepts without must_cover: {core_check['violations']}")

        # ── Check 8: decorative not must_cover ──
        deco_check = check_decorative_not_must_cover(key_concepts)
        check8 = {"name": "decorative_not_must_cover", **deco_check}
        result["checks"]["decorative_not_must_cover"] = check8
        if not deco_check["pass"]:
            result["pass"] = False
            print(f"  ❌ Decorative concepts with must_cover=True: {deco_check['violations']}")

        # ── Summary ──
        if result["pass"]:
            print(f"  ✅ ALL CHECKS PASSED")
        else:
            print(f"  ❌ SOME CHECKS FAILED")

        # Print full key_concepts for audit
        print(f"\n  Full key_concepts:")
        print(json.dumps(key_concepts, ensure_ascii=False, indent=2))

    except Exception as e:
        result["pass"] = False
        result["errors"].append(str(e))
        print(f"  ❌ Exception: {e}")
        import traceback
        traceback.print_exc()

    return result


async def main():
    print("=" * 72)
    print("LLM-0I Intent Blueprint — key_concepts Coverage Test")
    print("=" * 72)
    print(f"Model: {ACTIVE_CONFIG['base_url']} ({ACTIVE_CONFIG['provider']})")
    print(f"Samples: {len(TEST_SAMPLES)}")
    print()

    results = []
    for sample in TEST_SAMPLES:
        result = await run_one_sample(sample)
        results.append(result)

    # ── Summary Table ──
    print("\n")
    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)
    print(f"{'Sample':<30} {'Pass':<8} {'Concepts':<10} {'Coverage':<12} {'FactCard':<10} {'TagLeak':<10}")
    print("-" * 72)

    all_pass = True
    for r in results:
        sample_id = r["sample_id"]
        passed = "✅" if r["pass"] else "❌"
        kc_count = r.get("key_concepts_count", 0)
        cov_check = r.get("checks", {}).get("coverage", {})
        cov_pct = f"{cov_check.get('coverage_pct', 0)}%"
        fc_ok = "✅" if r.get("checks", {}).get("fact_card_null", {}).get("pass", False) else "❌"
        leak_ok = "✅" if r.get("checks", {}).get("forbidden_tokens", {}).get("pass", False) else "❌"

        print(f"{sample_id:<30} {passed:<8} {kc_count:<10} {cov_pct:<12} {fc_ok:<10} {leak_ok:<10}")

        if not r["pass"]:
            all_pass = False
            # Print failures
            for check_name, check_data in r.get("checks", {}).items():
                if not check_data.get("pass", True):
                    print(f"  ↳ {check_name}: FAILED — {json.dumps(check_data, ensure_ascii=False)[:200]}")

    print("-" * 72)
    print(f"Overall: {'✅ ALL PASSED' if all_pass else '❌ SOME FAILED'}")

    # ── Save results ──
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"intent_blueprint_key_concepts_test_{timestamp}.json"

    output_data = {
        "test_type": "intent_blueprint_key_concepts_coverage",
        "timestamp": timestamp,
        "model": ACTIVE_CONFIG,
        "prompt_version": "intent_core.zh.md v2.0 (coverage-first encoder, initial draft)",
        "schema_version": "VisualBlueprintIR v1.2",
        "overall_pass": all_pass,
        "results": results,
    }

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\nFull results saved to: {output_file}")

    return 0 if all_pass else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
