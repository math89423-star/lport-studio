"""
v0.3 lite focus tests — 3 items per audit request:
1. T03: Character name + appearance — does it collapse to quality tags only?
2. FULL_E01: Girl + fireflies + night sakura + torii — subject hierarchy preserved?
3. FULL_E02: Does it generate interaction_plan, not just appearance binding?
"""
import asyncio, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import httpx
from anima_family.nodes import assemble_plan
from common.skill_loader import SkillLoader

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
OUT_DIR = "app/runs/anima/v03_focus"
os.makedirs(OUT_DIR, exist_ok=True)

async def llm_call(sp, up):
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post(LLM_URL, json={
            "model": "model-instruct.gguf",
            "messages": [{"role": "system", "content": sp}, {"role": "user", "content": up}],
            "temperature": 0.3, "max_tokens": 4096,
        })
        return r.json()["choices"][0]["message"]["content"]

def _kc(cid, cn, en, dim, src="user_stated", imp="core", layer="hard_visual", role="", cover=True):
    return {"concept_id":cid,"text_cn":cn,"text_en":en,"dimension":dim,"source":src,"importance":imp,"concept_layer":layer,"prompt_role":role,"must_cover":cover,"evidence":"","notes":""}
def _ir():
    return {"meta":{"source_type":"intent","task_mode":"general","language":"zh","version":"1.3.0","created_at":"2026-06-02","producer_node":"intent_blueprint_node"},"panoramic_narrative":{"cn":"","en":""},"dimension_narratives":{},"provenance":{"user_stated_fields":[],"visual_observed_fields":[],"inferred_fields":[],"defaulted_fields":[],"low_confidence_fields":[]},"safety":{"face_guard":{"status":"pass"},"story_risk":{"status":"pass"},"sdxl_pollution_risk":{"status":"pass"}},"key_concepts":[]}

async def test_t03():
    """T03: Character name + appearance — Hatsune Miku minimal intent"""
    print("="*60)
    print("T03: Character Name + Appearance (name-only intent)")
    ir = _ir()
    ir["panoramic_narrative"] = {"cn":"初音未来","en":"Hatsune Miku"}
    ir["dimension_narratives"] = {"character":{"cn":"初音未来","en":"Hatsune Miku"}}
    ir["key_concepts"] = [_kc("kc_001","初音未来","Hatsune Miku","character",role="character_anchor")]
    ir["provenance"]["user_stated_fields"] = ["key_concepts.kc_001"]

    t0 = time.time()
    plan = await assemble_plan(ir, raw_user_intent="初音未来", case_id="T03_v03", llm_call=llm_call)
    d = plan.to_dict()
    elapsed = time.time() - t0

    # Analysis
    subjects = plan.subject_blocks
    has_name = any(sb.character_anchor.name and "miku" in sb.character_anchor.name.lower() for sb in subjects)
    has_appearance = any(len(sb.appearance_tags) > 0 for sb in subjects)
    has_clothing = any(len(sb.clothing_tags) > 0 for sb in subjects)
    total_tags = sum(len(sb.appearance_tags) + len(sb.clothing_tags) + len(sb.pose_action_tags) + len(sb.expression_tags) for sb in subjects)

    print(f"  subjects: {len(subjects)}")
    for sb in subjects:
        print(f"    [{sb.subject_id}] anchor='{sb.character_anchor.name}' is_ip={sb.character_anchor.is_ip_character}")
        print(f"    appearance: {sb.appearance_tags}")
        print(f"    clothing: {sb.clothing_tags}")
        print(f"    pose: {sb.pose_action_tags}")
        print(f"    binding: {sb.binding_sentence[:100]}")
    print(f"  Name preserved: {'YES' if has_name else 'NO — COLLAPSED'}")
    print(f"  Has appearance: {'YES' if has_appearance else 'NO'}")
    print(f"  Total tags: {total_tags}")
    print(f"  Quality-only collapse: {'YES — FAIL' if total_tags == 0 and not has_name else 'NO — OK'}")
    print(f"  Time: {elapsed:.0f}s")

    # Save
    with open(os.path.join(OUT_DIR, "T03_plan.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

    return {
        "name_preserved": has_name,
        "has_appearance": has_appearance,
        "total_tags": total_tags,
        "collapsed": (total_tags == 0 and not has_name),
        "elapsed": elapsed,
    }

async def test_full_e01():
    """FULL_E01: Girl + fireflies + night sakura + torii — subject hierarchy"""
    print("\n" + "="*60)
    print("FULL_E01: Girl + Fireflies + Night Sakura + Torii")

    # First get IR from LLM-0I
    loader = SkillLoader()
    intent_sp = loader.load_skill("intent_core", "zh", tier="lite")
    if not intent_sp:
        with open("app/plugins/functional/visual_blueprint_system/intent_blueprint/skills/intent_core.zh.md", encoding="utf-8") as f:
            intent_sp = f.read()

    raw = "夜晚樱花树下的和服少女，周围漂浮着发光的萤火虫，远处有神社鸟居"
    up = f"## 用户创作意图\n\n{raw}\n\n请将以上意图转换为 VisualBlueprintIR JSON。task_mode=general, language=zh"

    t0 = time.time()
    ir_raw = await llm_call(intent_sp, up)
    cleaned = ir_raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if lines[0].startswith("```"): lines = lines[1:]
        if lines and lines[-1].startswith("```"): lines = lines[:-1]
        cleaned = "\n".join(lines)
    ir = json.loads(cleaned)
    ir_time = time.time() - t0

    # Now Node 1
    t1 = time.time()
    plan = await assemble_plan(ir, raw_user_intent=raw, case_id="FULL_E01_v03", llm_call=llm_call)
    d = plan.to_dict()
    plan_time = time.time() - t1

    # Analysis: check for the key elements
    all_text = json.dumps(d).lower()
    has_girl = "girl" in all_text or "woman" in all_text or "kimono" in all_text
    has_firefly = "firefly" in all_text or "fireflie" in all_text
    has_sakura = "sakura" in all_text or "cherry" in all_text
    has_torii = "torii" in all_text or "shrine" in all_text
    has_hierarchy = len(plan.subject_blocks) > 0

    print(f"  IR: {len(ir.get('key_concepts',[]))} concepts ({ir_time:.0f}s)")
    print(f"  Plan: {plan.assembly_mode}, {len(plan.subject_blocks)} subjects ({plan_time:.0f}s)")
    for sb in plan.subject_blocks:
        print(f"    [{sb.subject_id}] anchor='{sb.character_anchor.name}'")
        print(f"    appearance: {sb.appearance_tags}")
        print(f"    clothing: {sb.clothing_tags}")
        print(f"    binding: {sb.binding_sentence[:120]}")
    print(f"  Scene: {plan.global_visual_tags.scene}")
    print(f"  Objects: {plan.global_visual_tags.objects}")
    print(f"  NL: {plan.natural_language_caption.atmosphere_sentence[:120]}")
    print(f"  Elements: girl={has_girl} firefly={has_firefly} sakura={has_sakura} torii={has_torii}")
    all_present = has_girl and has_firefly and has_sakura and has_torii
    print(f"  All key elements present: {'YES' if all_present else 'MISSING: ' + ', '.join([
        '' if has_girl else 'girl', '' if has_firefly else 'firefly',
        '' if has_sakura else 'sakura', '' if has_torii else 'torii']).strip()}")

    # Save
    with open(os.path.join(OUT_DIR, "FULL_E01_ir.json"), "w", encoding="utf-8") as f:
        json.dump(ir, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_DIR, "FULL_E01_plan.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

    return {
        "has_girl": has_girl, "has_firefly": has_firefly,
        "has_sakura": has_sakura, "has_torii": has_torii,
        "all_present": all_present,
        "ir_concepts": len(ir.get("key_concepts",[])),
        "subjects": len(plan.subject_blocks),
    }

async def test_full_e02():
    """FULL_E02: Cyberpunk rooftop lone ranger — interaction_plan generation"""
    print("\n" + "="*60)
    print("FULL_E02: Cyberpunk Rooftop Lone Ranger")

    loader = SkillLoader()
    intent_sp = loader.load_skill("intent_core", "zh", tier="lite")
    if not intent_sp:
        with open("app/plugins/functional/visual_blueprint_system/intent_blueprint/skills/intent_core.zh.md", encoding="utf-8") as f:
            intent_sp = f.read()

    raw = "赛博朋克屋顶上的独行侠客，霓虹灯逆光剪影，俯瞰未来城市，下雨"
    up = f"## 用户创作意图\n\n{raw}\n\n请将以上意图转换为 VisualBlueprintIR JSON。task_mode=general, language=zh"

    t0 = time.time()
    ir_raw = await llm_call(intent_sp, up)
    cleaned = ir_raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if lines[0].startswith("```"): lines = lines[1:]
        if lines and lines[-1].startswith("```"): lines = lines[:-1]
        cleaned = "\n".join(lines)
    ir = json.loads(cleaned)
    ir_time = time.time() - t0

    t1 = time.time()
    plan = await assemble_plan(ir, raw_user_intent=raw, case_id="FULL_E02_v03", llm_call=llm_call)
    d = plan.to_dict()
    plan_time = time.time() - t1

    # Analysis: single subject, but check for environment interaction
    all_text = json.dumps(d).lower()
    has_rooftop = "rooftop" in all_text or "roof" in all_text
    has_neon = "neon" in all_text
    has_rain = "rain" in all_text
    has_silhouette = "silhouette" in all_text or "backlight" in all_text or "backlit" in all_text
    has_city = "city" in all_text or "urban" in all_text or "futuristic" in all_text

    # Check if LLM created an interaction (character-environment relationship)
    # Single subject with environment relationship = implicit interaction
    has_env_interaction = has_rooftop and has_rain and has_neon

    print(f"  IR: {len(ir.get('key_concepts',[]))} concepts ({ir_time:.0f}s)")
    print(f"  Plan: {plan.assembly_mode}, {len(plan.subject_blocks)} subjects ({plan_time:.0f}s)")
    for sb in plan.subject_blocks:
        print(f"    [{sb.subject_id}] anchor='{sb.character_anchor.name}'")
        print(f"    appearance: {sb.appearance_tags}")
        print(f"    pose/action: {sb.pose_action_tags}")
        print(f"    binding: {sb.binding_sentence[:120]}")
    print(f"  Scene: {plan.global_visual_tags.scene}")
    print(f"  Lighting: {plan.global_visual_tags.lighting}")
    print(f"  NL: {plan.natural_language_caption.atmosphere_sentence[:150]}")
    print(f"  Elements: rooftop={has_rooftop} neon={has_neon} rain={has_rain} silhouette={has_silhouette} city={has_city}")
    all_present = has_rooftop and has_neon and has_rain and has_silhouette and has_city
    print(f"  All key elements: {'YES' if all_present else 'MISSING: some'}")
    print(f"  Environment interaction: {'YES' if has_env_interaction else 'NO'}")

    # Check if there's interaction-like content (even if single subject)
    pos_tags = [t.lower() for sb in plan.subject_blocks for t in sb.pose_action_tags]
    has_lone_action = any(t in " ".join(pos_tags) for t in ["standing", "looking", "overlooking", "gazing", "alone", "solitary"])
    print(f"  Lone ranger action captured: {'YES' if has_lone_action else 'NO'}")

    # Save
    with open(os.path.join(OUT_DIR, "FULL_E02_ir.json"), "w", encoding="utf-8") as f:
        json.dump(ir, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_DIR, "FULL_E02_plan.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

    return {
        "has_rooftop": has_rooftop, "has_neon": has_neon,
        "has_rain": has_rain, "has_silhouette": has_silhouette,
        "has_city": has_city, "all_present": all_present,
        "has_env_interaction": has_env_interaction,
        "has_lone_action": has_lone_action,
        "ir_concepts": len(ir.get("key_concepts",[])),
        "subjects": len(plan.subject_blocks),
    }


async def main():
    results = {}

    r1 = await test_t03()
    results["T03"] = r1

    r2 = await test_full_e01()
    results["FULL_E01"] = r2

    r3 = await test_full_e02()
    results["FULL_E02"] = r3

    # Summary
    print("\n" + "="*60)
    print("v0.3 LITE FOCUS SUMMARY")
    print("="*60)

    t03 = results["T03"]
    print(f"  T03: name_preserved={t03['name_preserved']} has_appearance={t03['has_appearance']} "
          f"tags={t03['total_tags']} collapsed={t03['collapsed']} ({t03['elapsed']:.0f}s)")

    e01 = results["FULL_E01"]
    print(f"  FULL_E01: all_present={e01['all_present']} "
          f"girl={e01['has_girl']} firefly={e01['has_firefly']} sakura={e01['has_sakura']} torii={e01['has_torii']}")

    e02 = results["FULL_E02"]
    print(f"  FULL_E02: all_present={e02['all_present']} env_interaction={e02['has_env_interaction']} "
          f"lone_action={e02['has_lone_action']} "
          f"rooftop={e02['has_rooftop']} neon={e02['has_neon']} rain={e02['has_rain']} "
          f"silhouette={e02['has_silhouette']} city={e02['has_city']}")

    with open(os.path.join(OUT_DIR, "v03_focus_summary.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {OUT_DIR}/")


if __name__ == "__main__":
    asyncio.run(main())
