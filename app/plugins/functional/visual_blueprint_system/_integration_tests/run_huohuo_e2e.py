"""
Huohuo Full E2E Pipeline Test — AR-26~AR-30 Verification
================================================================
Intent: "画一张质量极高的二次元赛璐璐风的插画，画一个藿藿，穿女仆装，@kantoku 风格"

Pipeline: intent_blueprint → external_asset_resolver → Node0 → Node1 → Node2 → ComfyUI
Each node output is saved to docs/huohuo_e2e_<timestamp>/

Usage:
    cd <仓库根>
    export PYTHONPATH="app/backend;app/plugins;app/plugins/functional"
    python app/plugins/functional/visual_blueprint_system/_integration_tests/run_huohuo_e2e.py
"""

import asyncio
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
for _p in [
    _PROJECT_ROOT,
    _PROJECT_ROOT / "app" / "backend",
    _PROJECT_ROOT / "app" / "plugins",
    _PROJECT_ROOT / "app" / "plugins" / "functional",
]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
_logger = logging.getLogger("huohuo_e2e")

# ═══════════════════════════════════════════════════
# Config
# ═══════════════════════════════════════════════════
USER_INTENT = "画一张质量极高的二次元赛璐璐风的插画，画一个藿藿，穿女仆装，@kantoku 风格"

# LLM: DeepSeek cloud
LLM_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-v4-pro",
    "provider": "deepseek",
    "token_budget_cap": 10240,
}

# ComfyUI cpolar public instance
COMFYUI_URL = "http://40a3a0eb.r7.cpolar.top"

# Output directory
OUTPUT_BASE = _PROJECT_ROOT / "docs" / "huohuo_e2e"

# ═══════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════


def make_output_dir() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = OUTPUT_BASE / ts
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_json(out_dir: Path, filename: str, data: Any):
    path = out_dir / filename
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    _logger.info(f"  Saved: {path}")
    return path


def save_text(out_dir: Path, filename: str, text: str):
    path = out_dir / filename
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    _logger.info(f"  Saved: {path}")
    return path


def ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ═══════════════════════════════════════════════════
# Stage 1: intent_blueprint — LLM → VisualBlueprintIR
# ═══════════════════════════════════════════════════


async def stage1_intent_blueprint(out_dir: Path) -> dict:
    """Run intent_blueprint node via LLM, produce VisualBlueprintIR."""
    print("\n" + "=" * 70)
    print("STAGE 1: intent_blueprint (LLM → VisualBlueprintIR)")
    print("=" * 70)

    from functional.common.llm.llm_client import LLMClient
    from functional.visual_blueprint_system.intent_blueprint.core.skill_loader import load_skill
    from functional.visual_blueprint_system.intent_blueprint.core.blueprint_builder import (
        build_ir, build_asset_mentions, _extract_json,
    )
    from functional.visual_blueprint_system.intent_blueprint.core.rule_engine import run_all_guards

    client = LLMClient()

    # Load skill (uses intent_blueprint/skills/ directory)
    skill_name = "LPORT_NARRATIVE_TO_IR_STRUCTURER_DEV_v2.0"
    skill_content = load_skill(skill_name)
    if not skill_content:
        skill_name = "LPORT_NARRATIVE_TO_IR_STRUCTURER_LITE_v2.0"
        skill_content = load_skill(skill_name)

    system_prompt = skill_content.replace("{task_mode}", "general").replace("{language}", "zh")
    system_prompt += (
        "\n\n## 硬锁指令\n"
        "用户明确指定的元素（颜色、数量、位置、构图关系）必须原样保留，不得改变。"
        "在 user_stated 数组中列出所有用户明确说出的字段路径。"
    )

    user_prompt = f"用户文字意图：\n\n{USER_INTENT}\n\n请按 skill 要求输出完整 JSON（必须是纯 json 格式，不要 markdown 代码块）。"

    print(f"  Skill: {skill_name}")
    print(f"  System prompt: {len(system_prompt)} chars")
    print(f"  User prompt: {len(user_prompt)} chars")
    print(f"  Calling LLM...")

    t0 = time.time()
    raw_response, truncation_info, _ = await client.call_api(
        llm_config=LLM_CONFIG,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        requested_max_tokens=10240,
    )
    elapsed = time.time() - t0
    print(f"  LLM response: {len(raw_response)} chars in {elapsed:.1f}s")

    save_text(out_dir, "01_llm_raw_response.txt", raw_response)

    # Build IR
    ir = build_ir(raw_response, "general", "zh")
    ir_dict = ir.model_dump()

    # AR-26 Layer 2: Extract and validate asset_mentions
    raw_json = _extract_json(raw_response)
    asset_data = build_asset_mentions(raw_json, USER_INTENT)
    ir_dict["character_anchors"] = asset_data.get("character_anchors", [])
    ir_dict["franchise_hints"] = asset_data.get("franchise_hints", [])
    ir_dict["franchise_sources"] = asset_data.get("franchise_sources", [])

    # Safety
    safety = run_all_guards(ir)
    ir.safety = safety

    stage1_output = {
        "stage": "intent_blueprint",
        "timestamp": ts(),
        "skill_name": skill_name,
        "llm_elapsed_s": round(elapsed, 2),
        "llm_response_chars": len(raw_response),
        "visual_blueprint": ir_dict,
        "safety_report": safety.model_dump(),
        "asset_data": asset_data,
        "truncation_info": truncation_info,
    }

    save_json(out_dir, "01_intent_blueprint.json", stage1_output)

    # Print key findings
    print(f"\n  --- Stage 1 Summary ---")
    print(f"  key_concepts: {len(ir.key_concepts)}")
    print(f"  character_anchors: {len(asset_data.get('character_anchors', []))}")
    for ca in asset_data.get("character_anchors", []):
        print(f"    name={ca.get('name')}, series={ca.get('series')}, franchise_source={ca.get('franchise_source')}")
    print(f"  franchise_hints: {asset_data.get('franchise_hints', [])}")
    print(f"  franchise_sources: {asset_data.get('franchise_sources', [])}")
    print(f"  warnings: {len(asset_data.get('warnings', []))}")
    for w in asset_data.get("warnings", []):
        print(f"    [{w.get('severity')}] {w.get('reason')}: {w.get('raw_text')} franchise_hint='{w.get('franchise_hint')}'")

    return stage1_output


# ═══════════════════════════════════════════════════
# Stage 2: external_asset_resolver (Node R)
# ═══════════════════════════════════════════════════


async def stage2_external_asset_resolver(
    out_dir: Path, stage1: dict
) -> dict:
    """Run external_asset_resolver to resolve character/artist tokens."""
    print("\n" + "=" * 70)
    print("STAGE 2: external_asset_resolver (Node R)")
    print("=" * 70)

    from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver import Resolver
    from functional.visual_blueprint_system.anima_family.external_asset_resolver.schemas import ResolverInput
    from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver_config import ResolverConfig
    from functional.visual_blueprint_system.anima_family.external_asset_resolver.provider_factory import (
        build_real_providers, generate_provider_manifest,
    )
    from functional.visual_blueprint_system.anima_family.external_asset_resolver.name_candidate import (
        extract_name_candidates,
    )

    vb = stage1["visual_blueprint"]
    asset_data = stage1.get("asset_data", {})

    # Build character mentions
    character_mentions = []
    for ca in asset_data.get("character_anchors", []):
        name = ca.get("name", "")
        if name and name not in character_mentions:
            character_mentions.append(name)
    # Also from key_concepts (fallback)
    for kc in vb.get("key_concepts", []):
        if kc.get("dimension") == "character" and kc.get("source") == "user_stated":
            text = kc.get("text_cn", "")
            if text and text not in character_mentions:
                character_mentions.append(text)

    franchise_hints = asset_data.get("franchise_hints", [])
    franchise_sources = asset_data.get("franchise_sources", [])

    print(f"  character_mentions: {character_mentions}")
    print(f"  franchise_hints: {franchise_hints}")
    print(f"  franchise_sources: {franchise_sources}")

    # Build real providers
    print(f"  Building providers...")
    providers = build_real_providers(
        enable_live_danbooru=True,
        live_danbooru_mode="hybrid",
        enable_gchar=True,
    )
    manifest = generate_provider_manifest(providers)
    print(f"  Providers: {[p.id for p in providers]}")
    for e in manifest.entries:
        print(f"    {e.provider_id}: health={e.health_status}")

    config = ResolverConfig(providers=providers)
    resolver = Resolver(config)

    # Extract name candidates from IR text_en
    name_candidates = extract_name_candidates(vb)
    name_candidates_dicts = [nc.to_dict() for nc in name_candidates]
    print(f"  Name candidates from text_en: {[(nc.value, nc.series_candidate) for nc in name_candidates]}")

    resolver_input = ResolverInput(
        case_id=f"huohuo_e2e_{uuid.uuid4().hex[:8]}",
        source_ir_id=vb.get("meta", {}).get("version", "unknown"),
        character_mentions=character_mentions,
        franchise_hints=franchise_hints,
        franchise_sources=franchise_sources,
        name_candidates=name_candidates_dicts,
    )

    print(f"  Resolving...")
    t0 = time.time()
    resolver_output = await asyncio.to_thread(resolver.resolve, resolver_input)
    elapsed = time.time() - t0
    print(f"  Resolution completed in {elapsed:.1f}s")

    resolved_anchors = [a.to_dict() for a in resolver_output.resolved_anchors]

    stage2_output = {
        "stage": "external_asset_resolver",
        "timestamp": ts(),
        "elapsed_s": round(elapsed, 2),
        "resolved_anchors": resolved_anchors,
        "series_tags": resolver_output.series_tags,
        "unresolved_mentions": resolver_output.unresolved_mentions,
        "diagnostics": resolver_output.diagnostics,
    }

    save_json(out_dir, "02_external_asset_resolver.json", stage2_output)

    print(f"\n  --- Stage 2 Summary ---")
    for i, a in enumerate(resolved_anchors):
        print(f"  Anchor[{i}]: token={a.get('asset_token')}, "
              f"status={a.get('resolution_status')}, "
              f"verified={a.get('token_verified')}, "
              f"franchise_source={a.get('franchise_source')}, "
              f"franchise_verification={a.get('franchise_verification')}, "
              f"risk_flags={a.get('risk_flags')}")
    print(f"  unresolved: {resolver_output.unresolved_mentions}")

    return stage2_output


# ═══════════════════════════════════════════════════
# Stage 3: Anima Pipeline (Node0 → Node1 → Node2 + ComfyUI)
# ═══════════════════════════════════════════════════


async def stage3_anima_pipeline(
    out_dir: Path, stage1: dict, stage2: dict
) -> dict:
    """Run the Anima pipeline: Node0 → Node1 → Node2 → (optional) ComfyUI."""
    print("\n" + "=" * 70)
    print("STAGE 3: Anima Pipeline (Node0 → Node1 → Node2)")
    print("=" * 70)

    from functional.visual_blueprint_system.anima_family.anima_pipeline import (
        run_anima_pipeline,
    )
    from functional.common.llm.llm_client import LLMClient

    vb = stage1["visual_blueprint"]
    resolved_anchors = stage2.get("resolved_anchors", [])

    # LLM callable for Node 1 (assembler)
    client = LLMClient()

    async def llm_call(system_prompt: str, user_prompt: str) -> str:
        raw, _, _ = await client.call_api(
            llm_config=LLM_CONFIG,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            requested_max_tokens=16384,
        )
        return raw

    # Artist override
    artist_tags = ["@kantoku"]

    print(f"  Running Anima pipeline...")
    print(f"  ComfyUI: {COMFYUI_URL}")
    print(f"  Artist override: {artist_tags}")

    t0 = time.time()

    try:
        results = await run_anima_pipeline(
            visual_blueprint_ir=vb,
            raw_user_intent=USER_INTENT,
            case_id=f"huohuo_e2e",
            llm_call=llm_call,
            comfyui_url=COMFYUI_URL,
            resolved_anchors=resolved_anchors,
            artist_tags_override=artist_tags,
            skip_comfyui=False,
            run_dir=str(out_dir / "anima_run"),
            config={
                "comfyui_url": COMFYUI_URL,
                "comfyui_timeout": 300,
            },
        )
        elapsed = time.time() - t0
        print(f"  Pipeline completed in {elapsed:.1f}s")
    except Exception as e:
        elapsed = time.time() - t0
        print(f"  Pipeline FAILED in {elapsed:.1f}s: {e}")
        import traceback
        traceback.print_exc()
        results = {
            "pipeline_status": "FAILED",
            "error": str(e),
            "elapsed_s": round(elapsed, 2),
        }

    stage3_output = {
        "stage": "anima_pipeline",
        "timestamp": ts(),
        **results,
    }

    save_json(out_dir, "03_anima_pipeline.json", stage3_output)

    # Save individual node outputs
    for key in ["node0_readiness", "node1_assembly_plan", "node2_render_package"]:
        if key in results:
            save_json(out_dir, f"03_{key}.json", results[key])

    # Save prompts as plain text
    render_pkg = results.get("node2_render_package", {})
    if isinstance(render_pkg, dict):
        pos = render_pkg.get("positive_prompt", "")
        neg = render_pkg.get("negative_prompt", "")
        if pos:
            save_text(out_dir, "03_positive_prompt.txt", pos)
        if neg:
            save_text(out_dir, "03_negative_prompt.txt", neg)

    print(f"\n  --- Stage 3 Summary ---")
    print(f"  Pipeline status: {results.get('pipeline_status', 'UNKNOWN')}")
    node0 = results.get("node0_readiness", {})
    if isinstance(node0, dict):
        print(f"  Node0 readiness: {node0.get('status', '?')}")
    render_pkg = results.get("node2_render_package", {})
    if isinstance(render_pkg, dict):
        pos = render_pkg.get("positive_prompt", "")
        neg = render_pkg.get("negative_prompt", "")
        print(f"  Positive prompt: {len(pos)} chars")
        print(f"  Negative prompt: {len(neg)} chars")
        print(f"  Positive (first 200): {pos[:200]}...")
    run_manifest = results.get("run_manifest")
    if run_manifest and isinstance(run_manifest, dict):
        imgs = run_manifest.get("output_images", [])
        print(f"  ComfyUI images: {len(imgs)}")
        for img in imgs:
            print(f"    {img.get('path', '?')} ({img.get('width', '?')}x{img.get('height', '?')})")

    # Patrol
    if "patrol_report" in results:
        pr = results["patrol_report"]
        if isinstance(pr, dict):
            print(f"  Patrol: {pr.get('patrol_status', '?')}")
            for iss in pr.get("issues", []):
                print(f"    [{iss.get('severity')}] {iss.get('issue_type')}: {iss.get('blame_layer')}")

    return stage3_output


# ═══════════════════════════════════════════════════
# Stage 4: Patrol & Diagnostics
# ═══════════════════════════════════════════════════


def stage4_patrol(out_dir: Path, stage1: dict, stage2: dict, stage3: dict):
    """Generate comprehensive patrol and diagnostic report."""
    print("\n" + "=" * 70)
    print("STAGE 4: Patrol & Diagnostics Report")
    print("=" * 70)

    from functional.visual_blueprint_system.anima_family.patrol.collector import collect_patrol

    # Collect patrol from resolved anchors
    resolved_anchors = stage2.get("resolved_anchors", [])
    report = collect_patrol(resolved_anchors)

    patrol_output = {
        "stage": "patrol_diagnostics",
        "timestamp": ts(),
        "patrol_report": report.to_dict(),
        "summary": {
            "intent": USER_INTENT,
            "character_mentions": [],
            "franchise_hints": stage1.get("asset_data", {}).get("franchise_hints", []),
            "franchise_sources": stage1.get("asset_data", {}).get("franchise_sources", []),
            "builder_warnings": stage1.get("asset_data", {}).get("warnings", []),
        },
    }

    # Collect character mentions
    for ca in stage1.get("asset_data", {}).get("character_anchors", []):
        patrol_output["summary"]["character_mentions"].append({
            "name": ca.get("name"),
            "series": ca.get("series"),
            "franchise_source": ca.get("franchise_source"),
        })

    save_json(out_dir, "04_patrol_report.json", patrol_output)

    print(f"  Patrol status: {report.patrol_status}")
    print(f"  Issues: {len(report.issues)}")
    for iss in report.issues:
        print(f"    [{iss.severity}] {iss.issue_type} | blame={iss.blame_layer} | action={iss.recommended_human_action}")
    print(f"  Asset summaries: {len(report.asset_summaries)}")
    for s in report.asset_summaries:
        print(f"    {s.asset_type}: token={s.asset_token}, status={s.resolution_status}, verified={s.token_verified}")

    # AR-26/AR-27 specific checks
    ar26_issues = [i for i in report.issues if i.issue_type.startswith("franchise") or i.issue_type.startswith("bare_name") or i.issue_type.startswith("llm_inferred") or i.issue_type.startswith("system_disambiguated")]
    print(f"\n  AR-26/AR-27 franchise issues: {len(ar26_issues)}")
    for iss in ar26_issues:
        print(f"    [{iss.severity}] {iss.issue_type} | {iss.evidence}")

    return patrol_output


# ═══════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════


async def main():
    print("=" * 70)
    print("HUOHUO FULL E2E PIPELINE TEST")
    print(f"Intent: {USER_INTENT}")
    print(f"ComfyUI: {COMFYUI_URL}")
    print("=" * 70)

    out_dir = make_output_dir()
    print(f"\nOutput directory: {out_dir}")

    # Save intent
    save_text(out_dir, "00_user_intent.txt", USER_INTENT)

    all_results = {
        "test_name": "huohuo_full_e2e",
        "timestamp": ts(),
        "user_intent": USER_INTENT,
        "comfyui_url": COMFYUI_URL,
        "output_dir": str(out_dir),
    }

    # Stage 1: intent_blueprint
    try:
        s1 = await stage1_intent_blueprint(out_dir)
        all_results["stage1"] = {"status": "OK", "skill": s1.get("skill_name")}
    except Exception as e:
        _logger.error(f"Stage 1 FAILED: {e}")
        import traceback
        traceback.print_exc()
        all_results["stage1"] = {"status": "FAILED", "error": str(e)}
        save_json(out_dir, "99_ERRORS.json", all_results)
        return

    # Stage 2: external_asset_resolver
    try:
        s2 = await stage2_external_asset_resolver(out_dir, s1)
        all_results["stage2"] = {
            "status": "OK",
            "resolved_count": len(s2.get("resolved_anchors", [])),
            "unresolved": s2.get("unresolved_mentions", []),
        }
    except Exception as e:
        _logger.error(f"Stage 2 FAILED: {e}")
        import traceback
        traceback.print_exc()
        all_results["stage2"] = {"status": "FAILED", "error": str(e)}
        save_json(out_dir, "99_ERRORS.json", all_results)
        return

    # Stage 3: Anima pipeline + ComfyUI
    try:
        s3 = await stage3_anima_pipeline(out_dir, s1, s2)
        all_results["stage3"] = {
            "status": s3.get("pipeline_status", "UNKNOWN"),
        }
    except Exception as e:
        _logger.error(f"Stage 3 FAILED: {e}")
        import traceback
        traceback.print_exc()
        all_results["stage3"] = {"status": "FAILED", "error": str(e)}
        save_json(out_dir, "99_ERRORS.json", all_results)
        return

    # Stage 4: Patrol
    try:
        s4 = stage4_patrol(out_dir, s1, s2, s3)
        all_results["stage4"] = {
            "status": "OK",
            "patrol_status": s4.get("patrol_report", {}).get("patrol_status", "?"),
        }
    except Exception as e:
        _logger.error(f"Stage 4 FAILED: {e}")
        import traceback
        traceback.print_exc()
        all_results["stage4"] = {"status": "FAILED", "error": str(e)}

    # Final manifest
    all_results["status"] = "COMPLETE"
    save_json(out_dir, "00_MANIFEST.json", all_results)

    print("\n" + "=" * 70)
    print(f"E2E PIPELINE COMPLETE")
    print(f"Output: {out_dir}")
    print(f"Status: {all_results['status']}")
    print("=" * 70)

    # Print final prompt for review
    print("\n--- FINAL POSITIVE PROMPT ---")
    render_pkg = s3.get("node2_render_package", {})
    if isinstance(render_pkg, dict):
        print(render_pkg.get("positive_prompt", "(empty)")[:500])
    print("\n--- FINAL NEGATIVE PROMPT ---")
    if isinstance(render_pkg, dict):
        print(render_pkg.get("negative_prompt", "(empty)")[:500])


if __name__ == "__main__":
    asyncio.run(main())
