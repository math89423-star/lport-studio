"""
End-to-end single-sample test: intent → IR → sanitizer → critic → tags → prompts.

Usage:
  cd app/plugins/functional/visual_blueprint_system/_integration_tests
  python run_single_e2e_test.py
"""

import asyncio
import json
import sys
import time
from pathlib import Path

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
ACTIVE_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 2048,
}

# ── Monkey-patch LLMClient ──
from functional.common.llm.llm_client import LLMClient

_orig_get_config = LLMClient.get_llm_config_from_db
_orig_get_options = LLMClient.get_llm_config_options
_orig_get_default = LLMClient.get_default_llm_config_id

LLMClient.get_llm_config_from_db = lambda self, cid=None: ACTIVE_CONFIG
LLMClient.get_llm_config_options = lambda self: []
LLMClient.get_default_llm_config_id = lambda self: ""


async def run_pipeline(user_intent: str, checkpoint_profile: str = "vanilla_sdxl"):
    """Run the full SDXL v2 pipeline and return all intermediate results."""

    results = {
        "user_intent": user_intent,
        "checkpoint_profile": checkpoint_profile,
        "stages": {},
    }

    t0 = time.time()

    # ── Stage 1: Intent Blueprint (LLM-0I) ──
    print("=" * 72)
    print("[Stage 1/5] Intent Blueprint — generating VisualBlueprintIR...")
    t1 = time.time()
    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    intent_plugin = IntentBlueprintPlugin()
    intent_plugin.llm_client.get_llm_config_from_db = lambda cid=None: ACTIVE_CONFIG
    intent_plugin.llm_client.get_llm_config_options = lambda: []
    intent_plugin.llm_client.get_default_llm_config_id = lambda: ""

    intent_result = await intent_plugin.execute({
        "user_intent_text": user_intent,
        "llm_config_id": "",
        "task_mode": "general",
        "language": "zh",
        "strict_user_lock": True,
    }, {})

    blueprint = intent_result.get("visual_blueprint", {})
    safety_report = intent_result.get("safety_report", {})
    intent_errors = intent_result.get("errors", [])

    results["stages"]["1_intent_blueprint"] = {
        "elapsed_s": round(time.time() - t1, 2),
        "errors": intent_errors,
        "safety_report": safety_report,
        "visual_blueprint_ir": blueprint,
    }

    if intent_errors:
        print(f"  ❌ Intent Blueprint errors: {intent_errors}")
        return results
    print(f"  ✅ IR generated ({len(json.dumps(blueprint, ensure_ascii=False))} chars, {time.time() - t1:.1f}s)")
    pn = blueprint.get("panoramic_narrative", {})
    print(f"     Panoramic Narrative (CN): {pn.get('cn', '')[:200]}...")
    print(f"     Panoramic Narrative (EN): {pn.get('en', '')[:200]}...")

    # ── Stage 2: Sanitizer (0 LLM) ──
    print("\n" + "=" * 72)
    print("[Stage 2/5] Blueprint Sanitizer — rule-based hallucination cleaning...")
    t2 = time.time()
    from app.plugins.functional.visual_blueprint_system.blueprint_sanitizer.plugin import BlueprintSanitizerPlugin

    sanitizer = BlueprintSanitizerPlugin()
    san_result = await sanitizer.execute({
        "visual_blueprint": blueprint,
        "enable_phantom_props": True,
        "enable_anatomy_check": True,
        "enable_entity_count": True,
        "enable_environment_intrusion": True,
        "enable_sdxl_pollution": True,
    }, {})

    blueprint = san_result.get("visual_blueprint", blueprint)
    sanitizer_report = san_result.get("sanitizer_report", {})

    results["stages"]["2_sanitizer"] = {
        "elapsed_s": round(time.time() - t2, 3),
        "sanitizer_report": sanitizer_report,
    }

    changes = sanitizer_report.get("changes", [])
    print(f"  ✅ Sanitizer complete ({time.time() - t2:.3f}s, {len(changes)} changes)")
    for c in changes:
        print(f"     - [{c.get('rule', '?')}] {c.get('removed', '?')}: {c.get('reason', '?')[:120]}")

    # ── Stage 3: Critic (LLM-1) ──
    print("\n" + "=" * 72)
    print("[Stage 3/5] Blueprint Critic — LLM semantic review (4 dimensions)...")
    t3 = time.time()
    from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

    critic = BlueprintCriticPlugin()
    critic.llm_client.get_llm_config_from_db = lambda cid=None: ACTIVE_CONFIG
    critic.llm_client.get_llm_config_options = lambda: []
    critic.llm_client.get_default_llm_config_id = lambda: ""

    crit_result = await critic.execute({
        "visual_blueprint": blueprint,
        "llm_config_id": "",
        "language": "zh",
        "enable_spatial_logic": True,
        "enable_anatomy_check": True,
        "enable_context_consistency": True,
        "enable_vocab_elevation": True,
    }, {})

    blueprint = crit_result.get("visual_blueprint", blueprint)
    critic_report = crit_result.get("critic_report", {})

    # Classify critic status
    critic_errors = critic_report.get("errors", [])
    hard_errors = [e for e in critic_errors if "Pydantic schema" not in str(e)]
    if hard_errors:
        critic_status = "failed"
    elif critic_errors:
        critic_status = "ok_with_schema_warnings"
    else:
        critic_status = "ok"

    results["stages"]["3_critic"] = {
        "elapsed_s": round(time.time() - t3, 2),
        "status": critic_status,
        "critic_report": critic_report,
    }

    summary = critic_report.get("summary", {})
    issues = critic_report.get("issues", [])
    elevations = critic_report.get("vocab_elevations", [])
    print(f"  ✅ Critic complete ({time.time() - t3:.1f}s, status={critic_status})")
    print(f"     Summary: {json.dumps(summary, ensure_ascii=False)}")
    for issue in issues[:5]:
        print(f"     - [{issue.get('dimension', '?')}] {issue.get('description', str(issue)[:150])}")
    if len(issues) > 5:
        print(f"     ... and {len(issues) - 5} more issues")
    if elevations:
        print(f"     Vocab elevations ({len(elevations)}):")
        for ve in elevations[:5]:
            print(f"     - {ve.get('original', '?')} → {ve.get('elevated', '?')}")

    # ── Stage 4: Tag Retrieve + Review (LLM, TagReviewIR) ──
    print("\n" + "=" * 72)
    print("[Stage 4/5] Tag Retrieve + Review — dimension recall + TagReviewIR classification...")
    t4 = time.time()
    from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin

    retriever = TagRetrieveReviewPlugin()
    retriever.llm_client = LLMClient()  # Ensure it has a client for DB config
    # Patch the internal LLMClient reference that _tag_review_ir_classify will create
    # (TagRetrieveReviewPlugin creates a new LLMClient instance in _tag_review_ir_classify)

    retrieve_result = await retriever.execute({
        "visual_blueprint": blueprint,
        "llm_config_id": "",
        "per_dimension_k": 8,
        "vector_threshold": 0.65,
        "panoramic_low_conf_k": 5,
        "enable_llm_review": True,
        "checkpoint_profile": checkpoint_profile,
    }, {})

    tag_review = retrieve_result.get("tag_review", {})

    accept_count = len(tag_review.get("accept_tags", []))
    wrong_count = len(tag_review.get("wrong_tags", []))
    unknown_count = len(tag_review.get("unknown_tags", []))
    miss_count = len(tag_review.get("miss_tags", []))

    results["stages"]["4_tag_retrieve_review"] = {
        "elapsed_s": round(time.time() - t4, 2),
        "tag_review_ir_status": tag_review.get("tag_review_ir_status", "?"),
        "accept_count": accept_count,
        "wrong_count": wrong_count,
        "unknown_count": unknown_count,
        "miss_count": miss_count,
        "tag_review": tag_review,
    }

    print(f"  ✅ Tag Review complete ({time.time() - t4:.1f}s)")
    print(f"     Status: {tag_review.get('tag_review_ir_status', '?')}")
    print(f"     Accept: {accept_count} | Wrong: {wrong_count} | Unknown: {unknown_count} | Miss: {miss_count}")
    print(f"     Accept tags:")
    for t in tag_review.get("accept_tags", [])[:30]:
        print(f"       - [{t.get('category', '?')}/{t.get('subcategory', '?')}] {t.get('tag', '?')} "
              f"(zh: {t.get('zh_gloss', '?')}, dim={t.get('source_dimension', '?')}, "
              f"conf={t.get('confidence', '?')})")
    if accept_count > 30:
        print(f"       ... and {accept_count - 30} more accept tags")

    if tag_review.get("miss_tags"):
        print(f"     Miss tags:")
        for m in tag_review["miss_tags"][:10]:
            print(f"       - {m.get('concept', '?')}: {m.get('suggested_direction', m.get('direction', '?'))}")

    if tag_review.get("wrong_tags"):
        print(f"     Wrong tags:")
        for w in tag_review["wrong_tags"][:5]:
            print(f"       - {w.get('tag', '?')}: {w.get('rejected_reason', '?')}")

    # ── Stage 5: Prompt Assembly (LLM, PromptAssemble) ──
    print("\n" + "=" * 72)
    print("[Stage 5/5] Prompt Assemble — assembling final SDXL prompts...")
    t5 = time.time()
    from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

    assembler = PromptAssemblePlugin()
    assembler.llm_client = LLMClient()
    # Patch the LLMClient used internally
    assembler.llm_client.get_llm_config_from_db = lambda cid=None: ACTIVE_CONFIG
    assembler.llm_client.get_llm_config_options = lambda: []
    assembler.llm_client.get_default_llm_config_id = lambda: ""

    assemble_result = await assembler.execute({
        "tag_review": tag_review,
        "llm_config_id": "",
        "language": "en",
        "checkpoint_profile": checkpoint_profile,
        "enable_post_check": True,
    }, {})

    positive_g = assemble_result.get("positive_text_g", "")
    positive_l = assemble_result.get("positive_text_l", "")
    negative_g = assemble_result.get("negative_text_g", "")
    negative_l = assemble_result.get("negative_text_l", "")
    final_safety = assemble_result.get("safety_report", {})

    results["stages"]["5_prompt_assemble"] = {
        "elapsed_s": round(time.time() - t5, 2),
        "safety_report": final_safety,
        "positive_text_g": positive_g,
        "positive_text_l": positive_l,
        "negative_text_g": negative_g,
        "negative_text_l": negative_l,
    }

    print(f"  ✅ Prompt Assemble complete ({time.time() - t5:.1f}s)")
    print(f"     Status: {final_safety.get('status', '?')}")
    if final_safety.get("message"):
        print(f"     Message: {final_safety['message']}")

    # ── Final summary ──
    total_elapsed = results.get("total_elapsed_s", time.time() - t0)
    results["total_elapsed_s"] = total_elapsed
    results["final_positive_prompt"] = positive_g
    results["final_negative_prompt"] = negative_g

    print("\n" + "=" * 72)
    print("🎨 FINAL OUTPUT")
    print("=" * 72)
    print(f"\n📝 POSITIVE PROMPT ({len(positive_g)} chars):")
    print("-" * 48)
    print(positive_g)
    print(f"\n🚫 NEGATIVE PROMPT ({len(negative_g)} chars):")
    print("-" * 48)
    print(negative_g)
    print(f"\n⏱️  Total elapsed: {total_elapsed:.1f}s")

    return results


async def main():
    user_intent = "画一个二次元风格的女孩，在下雨的街道，打着伞行走。"

    print("=" * 72)
    print("SDXL v2 Full Pipeline — End-to-End Single Sample Test")
    print("=" * 72)
    print(f"Intent: {user_intent}")
    print(f"Pipeline: intent_blueprint → sanitizer → critic → tag_retrieve_review → prompt_assemble")
    print(f"LLM: local llama 8B @ {ACTIVE_CONFIG['base_url']}")
    print(f"Checkpoint: illustrious_noobai (纯后端脚本直接调用，非完整 Flask 项目启动)")
    print()

    results = await run_pipeline(user_intent, checkpoint_profile="illustrious_noobai")

    total_s = results.get("total_elapsed_s", 0)
    final_pos = results.get("final_positive_prompt", "(pipeline failed before assembly)")
    final_neg = results.get("final_negative_prompt", "")

    # Save full results
    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    cp = results.get("checkpoint_profile", "unknown")
    out_file = out_dir / f"e2e_single_test_{cp}_{timestamp}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n📁 Full results saved to: {out_file}")

    # Also save a human-readable summary
    summary_file = out_dir / f"e2e_single_test_{cp}_{timestamp}_summary.txt"
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write(f"SDXL v2 E2E Test — {timestamp}\n")
        f.write(f"Intent: {user_intent}\n")
        f.write(f"Checkpoint: vanilla_sdxl\n")
        f.write(f"Total elapsed: {total_s}s\n\n")

        # Stage 1: IR
        s1 = results["stages"]["1_intent_blueprint"]
        ir = s1["visual_blueprint_ir"]
        f.write("=" * 72 + "\n")
        f.write("STAGE 1: VisualBlueprintIR (intent_blueprint)\n")
        f.write("=" * 72 + "\n")
        f.write(json.dumps(ir, ensure_ascii=False, indent=2))
        f.write("\n\n")

        # Stage 2: Sanitizer
        s2 = results["stages"]["2_sanitizer"]
        f.write("=" * 72 + "\n")
        f.write("STAGE 2: Sanitizer Report\n")
        f.write("=" * 72 + "\n")
        f.write(json.dumps(s2["sanitizer_report"], ensure_ascii=False, indent=2))
        f.write("\n\n")

        # Stage 3: Critic
        s3 = results["stages"]["3_critic"]
        f.write("=" * 72 + "\n")
        f.write(f"STAGE 3: Critic Report (status={s3['status']})\n")
        f.write("=" * 72 + "\n")
        f.write(json.dumps(s3["critic_report"], ensure_ascii=False, indent=2))
        f.write("\n\n")

        # Stage 4: Tag Review
        s4 = results["stages"]["4_tag_retrieve_review"]
        f.write("=" * 72 + "\n")
        f.write(f"STAGE 4: TagReviewIR (status={s4['tag_review_ir_status']}, "
                f"accept={s4['accept_count']}, wrong={s4['wrong_count']}, "
                f"unknown={s4['unknown_count']}, miss={s4['miss_count']})\n")
        f.write("=" * 72 + "\n")
        tr = s4["tag_review"]
        f.write("Accept tags:\n")
        for t in tr.get("accept_tags", []):
            f.write(f"  [{t.get('category', '?')}/{t.get('subcategory', '?')}] "
                    f"{t.get('tag', '?')} (zh: {t.get('zh_gloss', '?')}, "
                    f"dim={t.get('source_dimension', '?')}, conf={t.get('confidence', '?')})\n")
        if tr.get("miss_tags"):
            f.write("\nMiss tags:\n")
            for m in tr["miss_tags"]:
                f.write(f"  {m.get('concept', '?')}: {m.get('suggested_direction', m.get('direction', '?'))}\n")
        if tr.get("wrong_tags"):
            f.write("\nWrong tags:\n")
            for w in tr["wrong_tags"]:
                f.write(f"  {w.get('tag', '?')}: {w.get('rejected_reason', '?')}\n")
        f.write("\n\n")

        # Stage 5: Final Prompts
        s5 = results["stages"]["5_prompt_assemble"]
        f.write("=" * 72 + "\n")
        f.write("STAGE 5: Final Prompts\n")
        f.write("=" * 72 + "\n")
        f.write(f"Safety: {json.dumps(s5['safety_report'], ensure_ascii=False, indent=2)}\n\n")
        f.write(f"POSITIVE PROMPT:\n{s5['positive_text_g']}\n\n")
        f.write(f"NEGATIVE PROMPT:\n{s5['negative_text_g']}\n")

    print(f"📁 Human-readable summary saved to: {summary_file}")


if __name__ == "__main__":
    asyncio.run(main())
