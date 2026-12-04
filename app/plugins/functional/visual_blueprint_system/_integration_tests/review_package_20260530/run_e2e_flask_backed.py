"""
Flask-backed end-to-end test: intent → IR → sanitizer → critic → tags → prompts.
Unlike the pure-script version, this uses Flask app context so DB is available
and TagReviewIR tool-calling should work.

Usage:
  cd app/backend
  python -m src   # start the Flask server first

  # Then in another terminal:
  cd app/plugins/functional/visual_blueprint_system/_integration_tests
  python run_e2e_flask_backed.py
"""

import asyncio
import json
import sys
import time
from pathlib import Path

# ── Path setup ──
_this_file = Path(__file__).resolve()
_vbs_root = _this_file.parent.parent  # visual_blueprint_system/
_functional_root = _vbs_root.parent   # app/plugins/functional/
_plugins_root = _functional_root.parent  # app/plugins/
_backend_root = _plugins_root.parent / "backend"  # app/backend/
_project_root = _plugins_root.parent.parent  # project root

for p in (str(_project_root), str(_plugins_root), str(_functional_root), str(_backend_root)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Add backend/src for flask app
sys.path.insert(0, str(_backend_root / "src"))


async def run_pipeline(user_intent: str, checkpoint_profile: str = "illustrious_noobai"):
    """Run the full SDXL v2 pipeline using Flask app context for DB access."""

    from src import create_app
    app = create_app()

    results = {
        "user_intent": user_intent,
        "checkpoint_profile": checkpoint_profile,
        "test_mode": "flask_backed",
        "stages": {},
    }

    t0 = time.time()

    with app.app_context():
        # ── Stage 1: Intent Blueprint (LLM-0I) ──
        print("=" * 72)
        print("[Stage 1/5] Intent Blueprint — generating VisualBlueprintIR (Flask-backed)...")
        t1 = time.time()
        from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

        intent_plugin = IntentBlueprintPlugin()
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
        print(f"     CN: {pn.get('cn', '')[:150]}...")

        # ── Stage 2: Sanitizer (0 LLM) ──
        print("\n" + "=" * 72)
        print("[Stage 2/5] Blueprint Sanitizer...")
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
        print(f"  ✅ Sanitizer complete ({time.time() - t2:.3f}s, {sanitizer_report.get('total_actions', 0)} actions)")

        # ── Stage 3: Critic (1 LLM) ──
        print("\n" + "=" * 72)
        print("[Stage 3/5] Blueprint Critic — LLM semantic review...")
        t3 = time.time()
        from app.plugins.functional.visual_blueprint_system.blueprint_critic.plugin import BlueprintCriticPlugin

        critic = BlueprintCriticPlugin()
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

        critic_errors = critic_report.get("errors", [])
        hard_errors = [e for e in critic_errors if "Pydantic schema" not in str(e)]
        critic_status = "failed" if hard_errors else ("ok_with_schema_warnings" if critic_errors else "ok")

        results["stages"]["3_critic"] = {
            "elapsed_s": round(time.time() - t3, 2),
            "status": critic_status,
            "critic_report": critic_report,
        }
        summary = critic_report.get("summary", {})
        print(f"  ✅ Critic complete ({time.time() - t3:.1f}s, status={critic_status})")
        print(f"     issues={summary.get('total_issues', 0)}, elevations={len(critic_report.get('vocab_elevations', []))}")

        # ── Stage 4: Tag Retrieve + Review (LLM with tools!) ──
        print("\n" + "=" * 72)
        print("[Stage 4/5] Tag Retrieve + Review — with TagReviewIR tool-calling! 🔧")
        t4 = time.time()
        from app.plugins.functional.visual_blueprint_system.tag_retrieve_review.plugin import TagRetrieveReviewPlugin

        retriever = TagRetrieveReviewPlugin()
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

        if tag_review.get("wrong_tags"):
            print(f"     ❌ Wrong tags (LLM rejected):")
            for w in tag_review["wrong_tags"][:10]:
                print(f"       - {w.get('tag', '?')}: {w.get('rejected_reason', '?')[:100]}")

        if tag_review.get("miss_tags"):
            print(f"     🔍 Miss tags (LLM identified missing concepts):")
            for m in tag_review["miss_tags"][:10]:
                print(f"       - {m.get('concept', '?')} → {m.get('suggested_direction', m.get('direction', '?'))[:120]}")

        print(f"     ✅ Accept tags:")
        for t in tag_review.get("accept_tags", [])[:25]:
            conf = t.get('confidence', '?')
            conf_mark = {'high': '🟢', 'medium': '🟡', 'low': '🔴', 'raw': '⚪'}.get(conf, '❓')
            print(f"       {conf_mark} [{t.get('category', '?')}] {t.get('tag', '?')} "
                  f"(zh: {t.get('zh_gloss', '?')}, conf={conf})")

        # ── Stage 5: Prompt Assembly (LLM with tools) ──
        print("\n" + "=" * 72)
        print("[Stage 5/5] Prompt Assemble — with tool-calling! 🔧")
        t5 = time.time()
        from app.plugins.functional.visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin

        assembler = PromptAssemblePlugin()
        assemble_result = await assembler.execute({
            "tag_review": tag_review,
            "llm_config_id": "",
            "language": "en",
            "checkpoint_profile": checkpoint_profile,
            "enable_post_check": True,
        }, {})

        positive_g = assemble_result.get("positive_text_g", "")
        negative_g = assemble_result.get("negative_text_g", "")
        final_safety = assemble_result.get("safety_report", {})

        results["stages"]["5_prompt_assemble"] = {
            "elapsed_s": round(time.time() - t5, 2),
            "safety_report": final_safety,
            "positive_text_g": positive_g,
            "negative_text_g": negative_g,
        }

        print(f"  ✅ Prompt Assemble complete ({time.time() - t5:.1f}s)")
        print(f"     Status: {final_safety.get('status', '?')}")
        if final_safety.get("message"):
            print(f"     Message: {final_safety['message'][:200]}")
        if final_safety.get("canonical_blocks"):
            print(f"     Canonical blocks: {final_safety['canonical_blocks']}")

    # ── Final summary ──
    total_elapsed = time.time() - t0
    results["total_elapsed_s"] = round(total_elapsed, 2)
    results["final_positive_prompt"] = positive_g
    results["final_negative_prompt"] = negative_g

    print("\n" + "=" * 72)
    print("🎨 FINAL OUTPUT (Flask-backed)")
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
    print("SDXL v2 Full Pipeline — Flask-Backed E2E Test")
    print("=" * 72)
    print(f"Intent: {user_intent}")
    print(f"Pipeline: intent_blueprint → sanitizer → critic → tag_retrieve_review → prompt_assemble")
    print(f"Checkpoint: illustrious_noobai")
    print(f"Mode: Flask app context (DB available, tool-calling enabled)")
    print()

    results = await run_pipeline(user_intent, checkpoint_profile="illustrious_noobai")

    # Save results
    out_dir = Path(__file__).parent / "outputs"
    out_dir.mkdir(exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    cp = results.get("checkpoint_profile", "unknown")
    mode = results.get("test_mode", "unknown")
    out_file = out_dir / f"e2e_{mode}_{cp}_{timestamp}.json"

    # Convert any non-serializable objects
    def safe_serialize(obj):
        if hasattr(obj, '__dict__'):
            return str(obj)
        return obj

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=safe_serialize)
    print(f"\n📁 Full results saved to: {out_file}")

    # Save summary
    summary_file = out_dir / f"e2e_{mode}_{cp}_{timestamp}_summary.txt"
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write(f"SDXL v2 Flask-Backed E2E Test — {timestamp}\n")
        f.write(f"Intent: {user_intent}\n")
        f.write(f"Checkpoint: {cp}\n")
        f.write(f"Total elapsed: {results['total_elapsed_s']}s\n\n")
        for stage_name, stage_data in results.get("stages", {}).items():
            f.write(f"\n{'='*72}\n{stage_name}\n{'='*72}\n")
            # Only write key fields, skip full IR
            for k, v in stage_data.items():
                if k in ("visual_blueprint_ir", "tag_review"):
                    f.write(f"{k}: <see JSON for full content, {len(json.dumps(v, ensure_ascii=False))} chars>\n")
                elif k in ("positive_text_g", "negative_text_g", "final_positive_prompt", "final_negative_prompt"):
                    pass  # printed at end
                else:
                    f.write(f"{k}: {json.dumps(v, ensure_ascii=False, indent=2)[:500]}\n")
        f.write(f"\n{'='*72}\nFINAL PROMPTS\n{'='*72}\n")
        f.write(f"POSITIVE:\n{results.get('final_positive_prompt', 'N/A')}\n\n")
        f.write(f"NEGATIVE:\n{results.get('final_negative_prompt', 'N/A')}\n")
    print(f"📁 Summary saved to: {summary_file}")


if __name__ == "__main__":
    asyncio.run(main())
