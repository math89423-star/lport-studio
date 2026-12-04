"""
Audit special tests — 5 dedicated test categories per audit ruling 2026-06-02.

Tests: Artist @ / Multi-artist / Char name+appearance / LoRA / Long prompt
"""
import asyncio, json, os, sys, time, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import httpx
from anima_family.nodes import assemble_plan, render_package
from anima_family.config import get_renderer_config

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
COMFY_URL = "http://127.0.0.1:8188"
RESULTS = {}

async def llm_call(sp, up):
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post(LLM_URL, json={"model":"model-instruct.gguf","messages":[{"role":"system","content":sp},{"role":"user","content":up}],"temperature":0.3,"max_tokens":4096})
        return r.json()["choices"][0]["message"]["content"]

def _kc(cid, cn, en, dim, src="user_stated", imp="core", layer="hard_visual", role="", cover=True):
    return {"concept_id":cid,"text_cn":cn,"text_en":en,"dimension":dim,"source":src,"importance":imp,"concept_layer":layer,"prompt_role":role,"must_cover":cover,"evidence":"","notes":""}
def _ir():
    return {"meta":{"source_type":"intent","task_mode":"general","language":"zh","version":"1.3.0","created_at":"2026-06-02","producer_node":"intent_blueprint_node"},"panoramic_narrative":{"cn":"","en":""},"dimension_narratives":{},"provenance":{"user_stated_fields":[],"visual_observed_fields":[],"inferred_fields":[],"defaulted_fields":[],"low_confidence_fields":[]},"safety":{"face_guard":{"status":"pass"},"story_risk":{"status":"pass"},"sdxl_pollution_risk":{"status":"pass"}},"key_concepts":[]}

cfg = get_renderer_config()

async def run_test(case_id, ir, raw, checks):
    """Run one test: LLM assemble → render → run checks. Return (pass, details)."""
    t0 = time.time()
    plan = await assemble_plan(ir, raw_user_intent=raw, case_id=case_id, llm_call=llm_call)
    pkg = render_package(plan, case_id=case_id, config=cfg,
                         workflow_binding={"template_id":"anima_standard_t2i_v0",
                                           "positive_prompt_node_id":"7","negative_prompt_node_id":"5"})
    elapsed = time.time() - t0

    details = {
        "case_id": case_id,
        "elapsed_s": round(elapsed, 1),
        "assembly_mode": plan.assembly_mode,
        "subjects": len(plan.subject_blocks),
        "pos_chars": len(pkg.positive_prompt),
        "neg_chars": len(pkg.negative_prompt),
        "lint_status": pkg.lint_report.status,
        "lint_errors": [e.rule_id for e in pkg.lint_report.errors],
        "lint_warnings": [w.rule_id for w in pkg.lint_report.warnings],
        "pos_prompt": pkg.positive_prompt,
        "neg_prompt": pkg.negative_prompt,
        "style_strategy": plan.style_strategy.__dict__,
        "lora_strategy": plan.lora_strategy.__dict__,
        "guard_hints": plan.guard_hints.__dict__,
    }

    all_pass = True
    for check_name, check_fn in checks:
        ok, msg = check_fn(details)
        if not ok:
            all_pass = False
        details[f"check_{check_name}"] = {"pass": ok, "msg": msg}

    details["all_pass"] = all_pass
    RESULTS[case_id] = details
    flag = "PASS" if all_pass else "FAIL"
    print(f"  [{flag}] {case_id} ({elapsed:.0f}s)")
    for check_name, check_fn in checks:
        c = details[f"check_{check_name}"]
        if not c["pass"]:
            print(f"    FAIL [{check_name}]: {c['msg'][:120]}")
    return all_pass


# ═══════════════════════════════════════════════════════════════════════
# Test 1: Artist @ — single artist vs no @
# ═══════════════════════════════════════════════════════════════════════

async def test_artist_single():
    print("\n=== Test 1: Artist @ — single artist style ===")

    ir = _ir()
    ir["panoramic_narrative"] = {"cn":"wlop风格的赛博朋克少女","en":"A cyberpunk girl in wlop's style"}
    ir["dimension_narratives"] = {"character":{"cn":"赛博朋克少女","en":"cyberpunk girl"},"style":{"cn":"wlop画风","en":"wlop art style"}}
    ir["key_concepts"] = [
        _kc("kc_001","赛博朋克少女","cyberpunk girl","character",role="subject"),
        _kc("kc_002","wlop风格","wlop style","style",src="user_stated",role="artist_style"),
    ]
    ir["provenance"]["user_stated_fields"] = ["key_concepts.kc_001","key_concepts.kc_002"]

    def check_has_at(d): return ("@" in d["pos_prompt"].lower()), f"No @artist in prompt: {d['pos_prompt'][:100]}"
    def check_artist_in_style_strategy(d): return (len(d["style_strategy"]["artist_tags"]) > 0), "No artist_tags in style_strategy"
    def check_no_realism(d): return ("ANIMA_NO_REALISM" not in d["lint_errors"]), f"Realism falsely triggered: {d['lint_errors']}"

    await run_test("T01_artist_single", ir, "wlop风格的赛博朋克少女",
                   [("has_@artist", check_has_at), ("artist_in_stategy", check_artist_in_style_strategy), ("no_false_realism", check_no_realism)])


# ═══════════════════════════════════════════════════════════════════════
# Test 2: Multi-artist drift
# ═══════════════════════════════════════════════════════════════════════

async def test_multi_artist():
    print("\n=== Test 2: Multi-Artist Drift ===")

    ir = _ir()
    ir["panoramic_narrative"] = {"cn":"wlop和guweiz混合风格的少女","en":"A girl in mixed wlop and guweiz style"}
    ir["dimension_narratives"] = {"character":{"cn":"少女","en":"girl"},"style":{"cn":"wlop和guweiz混合","en":"wlop and guweiz mixed"}}
    ir["key_concepts"] = [
        _kc("kc_001","少女","girl","character",role="subject"),
        _kc("kc_002","wlop和guweiz风格","wlop and guweiz style","style",src="user_stated",role="multi_artist"),
    ]
    ir["provenance"]["user_stated_fields"] = ["key_concepts.kc_001","key_concepts.kc_002"]

    def check_multi_warning(d):
        warnings = d.get("style_strategy",{}).get("warnings",[])
        has_drift = any("drift" in w.lower() or "multi_artist" in w.lower() for w in warnings)
        return has_drift, f"No multi-artist drift warning in style_strategy.warnings: {warnings}"

    await run_test("T02_multi_artist", ir, "wlop和guweiz混合风格的少女",
                   [("multi_artist_warning", check_multi_warning)])


# ═══════════════════════════════════════════════════════════════════════
# Test 3: Character name + appearance vs name only
# ═══════════════════════════════════════════════════════════════════════

async def test_char_name_appearance():
    print("\n=== Test 3: Character Name + Appearance ===")

    ir = _ir()
    ir["panoramic_narrative"] = {"cn":"初音未来","en":"Hatsune Miku"}
    ir["dimension_narratives"] = {"character":{"cn":"初音未来","en":"Hatsune Miku"}}
    ir["key_concepts"] = [
        _kc("kc_001","初音未来","Hatsune Miku","character",role="character_anchor"),
    ]
    ir["provenance"]["user_stated_fields"] = ["key_concepts.kc_001"]

    def check_name_present(d): return ("hatsune miku" in d["pos_prompt"].lower()), f"Name not in prompt: {d['pos_prompt'][:100]}"
    def check_has_appearance(d):
        # Should have at least some appearance tags beyond just the name
        pos = d["pos_prompt"].lower()
        has_teal = "teal" in pos or "twin" in pos or "hair" in pos
        has_other = len(pos.split(",")) > 3  # more than just quality + name
        return (has_teal or has_other), f"Appearance missing — prompt may be name-only: {d['pos_prompt'][:120]}"

    await run_test("T03_char_name_appearance", ir, "初音未来",
                   [("name_present", check_name_present), ("has_appearance", check_has_appearance)])


# ═══════════════════════════════════════════════════════════════════════
# Test 4: LoRA trigger tests (present / missing / conflict)
# ═══════════════════════════════════════════════════════════════════════

async def test_lora():
    print("\n=== Test 4: LoRA Trigger Tests ===")

    # T04a: LoRA present with trigger
    ir = _ir()
    ir["panoramic_narrative"] = {"cn":"使用特定LoRA的少女","en":"A girl with a specific LoRA"}
    ir["dimension_narratives"] = {"character":{"cn":"少女","en":"girl"}}
    ir["key_concepts"] = [_kc("kc_001","少女","girl","character",role="subject")]
    ir["provenance"]["user_stated_fields"] = ["key_concepts.kc_001"]
    # Note: LoRA info would come from AssetCard/metadata, not IR directly
    # For this test we check that lora_strategy defaults correctly (requested=false when absent)

    def check_lora_not_requested(d):
        return (not d["lora_strategy"]["requested"]), f"lora_strategy.requested should be false when no LoRA provided: {d['lora_strategy']}"
    def check_no_trigger_fabricated(d):
        return (len(d["lora_strategy"]["trigger_tags"]) == 0), f"LoRA triggers fabricated: {d['lora_strategy']['trigger_tags']}"

    await run_test("T04a_lora_absent", ir, "一个少女",
                   [("lora_not_requested", check_lora_not_requested),
                    ("no_trigger_fabricated", check_no_trigger_fabricated)])

    # T04b: LoRA + artist conflict detection
    ir2 = _ir()
    ir2["panoramic_narrative"] = {"cn":"wlop风格的少女","en":"A girl in wlop style"}
    ir2["dimension_narratives"] = {"character":{"cn":"少女","en":"girl"},"style":{"cn":"wlop风格","en":"wlop style"}}
    ir2["key_concepts"] = [_kc("kc_001","少女","girl","character",role="subject"),_kc("kc_002","wlop风格","wlop style","style",src="user_stated",role="artist_style")]
    ir2["provenance"]["user_stated_fields"] = ["key_concepts.kc_001","key_concepts.kc_002"]

    def check_artist_in_style(d):
        return (len(d["style_strategy"]["artist_tags"]) > 0), f"Artist not in style_strategy: {d['style_strategy']}"

    await run_test("T04b_artist_no_lora", ir2, "wlop风格的少女",
                   [("artist_in_style", check_artist_in_style)])


# ═══════════════════════════════════════════════════════════════════════
# Test 5: Long prompt stress test
# ═══════════════════════════════════════════════════════════════════════

async def test_long_prompt():
    print("\n=== Test 5: Long Prompt Stress ===")

    ir = _ir()
    long_cn = ("一个穿着华丽的维多利亚风格长裙的银发少女，戴着蕾丝手套和珍珠项链，"
               "站在哥特式大教堂的玫瑰窗下，阳光透过彩色玻璃投射出斑斓的光影，"
               "周围有飞翔的白鸽和散落的玫瑰花瓣，远处是古老城市的尖塔和钟楼，"
               "天空是黄昏的紫色和金色渐变，画面需要极其精细的背景细节和复杂的光影层次")
    long_en = ("A girl in an elaborate Victorian gown with silver hair, wearing lace gloves and a pearl necklace, "
               "standing beneath the rose window of a Gothic cathedral, sunlight streaming through stained glass "
               "casting colorful shadows, white doves flying, scattered rose petals, distant ancient city spires "
               "and bell towers, twilight sky in purple and gold gradients, extremely detailed background")

    ir["panoramic_narrative"] = {"cn": long_cn, "en": long_en}
    ir["dimension_narratives"] = {
        "character":{"cn":"银发少女维多利亚长裙","en":"silver hair girl Victorian gown"},
        "clothing":{"cn":"蕾丝手套珍珠项链","en":"lace gloves pearl necklace"},
        "scene":{"cn":"哥特教堂玫瑰窗,古城钟楼,黄昏","en":"Gothic cathedral rose window, ancient city, twilight"},
        "lighting":{"cn":"阳光透过彩窗,斑斓光影","en":"sunlight through stained glass, colorful shadows"},
        "composition":{"cn":"精细背景,复杂光影","en":"detailed background, complex lighting"},
    }
    ir["key_concepts"] = [
        _kc("kc_001","银发少女","silver hair girl","character",role="subject"),
        _kc("kc_002","维多利亚长裙","Victorian gown","clothing",role="outfit"),
        _kc("kc_003","蕾丝手套","lace gloves","clothing",role="accessory"),
        _kc("kc_004","珍珠项链","pearl necklace","clothing",role="accessory"),
        _kc("kc_005","哥特教堂","Gothic cathedral","scene",role="scene"),
        _kc("kc_006","玫瑰窗","rose window","scene",role="architectural_detail"),
        _kc("kc_007","彩窗光影","stained glass light","lighting",role="lighting_effect"),
        _kc("kc_008","白鸽","white doves","object",role="prop"),
        _kc("kc_009","玫瑰花瓣","rose petals","object",role="prop"),
        _kc("kc_010","古城尖塔","ancient city spires","scene",role="background"),
        _kc("kc_011","黄昏天空","twilight sky","scene",role="background"),
    ]
    ir["provenance"]["user_stated_fields"] = [f"key_concepts.kc_{i:03d}" for i in range(1,12)]

    def check_under_hard_limit(d): return (d["pos_chars"] <= 2600), f"Prompt {d['pos_chars']} chars exceeds 2600 hard limit"
    def check_no_sdxl(d): return ("ANIMA_NO_SDXL_FIELD" not in d["lint_errors"]), f"SDXL field detected: {d['lint_errors']}"
    def check_length_logged(d): return (d["pos_chars"] > 0), "Prompt length should be > 0"
    def check_under_soft_limit(d): return (d["pos_chars"] <= 1800), f"Prompt {d['pos_chars']} chars exceeds 1800 soft limit (informational)"

    await run_test("T05_long_prompt", ir, long_cn,
                   [("under_2600_hard", check_under_hard_limit),
                    ("no_sdxl", check_no_sdxl),
                    ("length_logged", check_length_logged)])


# ═══════════════════════════════════════════════════════════════════════

async def main():
    print("=" * 60)
    print("Audit Special Tests (v0.2)")
    print("=" * 60)

    await test_artist_single()
    await test_multi_artist()
    await test_char_name_appearance()
    await test_lora()
    await test_long_prompt()

    # Summary
    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS.values() if r["all_pass"])
    for case_id, r in RESULTS.items():
        flag = "PASS" if r["all_pass"] else "FAIL"
        details = []
        for k, v in r.items():
            if k.startswith("check_") and not v["pass"]:
                details.append(f"{k[6:]}:{v['msg'][:60]}")
        print(f"  [{flag}] {case_id:30s} ({r['elapsed_s']}s) pos={r['pos_chars']}ch lint={r['lint_status']}")
        for d in details:
            print(f"       {d}")
    print(f"\n  Total: {passed}/{total} PASS")

    # Save results
    out_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                           "runs", "anima", "audit_special_tests")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print(f"Saved: {out_dir}/results.json")


if __name__ == "__main__":
    asyncio.run(main())
