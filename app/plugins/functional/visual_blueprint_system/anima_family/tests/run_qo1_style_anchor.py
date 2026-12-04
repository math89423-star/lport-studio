"""
QO-1: Artist Style Anchor Experiments
Blueprint ref: ANIMA_QUALITY_OFFENSIVE_EXECUTION_BLUEPRINT_V0_1 §3

Runs A0/A1/A2/A3 variants for each fixed test case:
  A0 — no artist tag, current Anima baseline
  A1 — single primary artist tag from preset
  A2 — primary + 1 secondary artist from preset
  A3 — no artist, only general style tags from preset

Each variant runs 3 seeds through the full pipeline:
  IR → Node 0 → Node 1 (LLM) → [inject style anchor] → Node 2 → ComfyUI

Uses proven infrastructure: assemble_plan, render_package, run_workflow.
"""
import asyncio, json, os, sqlite3, sys, time
from pathlib import Path
from copy import deepcopy

_THIS_DIR = Path(__file__).parent
_ANIMA_DIR = _THIS_DIR.parent
sys.path.insert(0, str(_ANIMA_DIR.parent))

import httpx
import yaml

from anima_family.nodes.anima_intent_assembler import assemble_plan, _dict_to_plan
from anima_family.nodes.anima_renderer_linter import render_package
from anima_family.nodes.comfy_workflow_injector_runner import run_workflow
from anima_family.config import get_renderer_config

# ── Config ──────────────────────────────────────────────────────────
LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
COMFYUI_URL = "http://127.0.0.1:8188"
STYLE_MAP_PATH = _ANIMA_DIR / "assets" / "style_anchor_map.yaml"
IR_INPUTS_DIR = Path("docs/anima_quality_offensive/ANIMA_QO_AUDIT_20260602_1859/01_inputs")
OUT_DIR = Path("docs/anima_quality_offensive/ANIMA_QO_AUDIT_20260602_1859/04_style_anchor")
DB_PATH = "app/backend/instance/lport_desktop.db"  # relative to repo root

# Load workflow from DB (flat dict format — the only format ComfyUI /prompt accepts)
_WF_TEMP_DIR = OUT_DIR / "_workflows"
_WF_TEMP_DIR.mkdir(parents=True, exist_ok=True)
_db = sqlite3.connect(DB_PATH)
_WF_FLAT = json.loads(_db.execute(
    "SELECT api_workflow FROM workflow_templates WHERE model_family='anima'"
).fetchone()[0])
_db.close()
WORKFLOW_TEMPLATE = str(_WF_TEMP_DIR / "anima_flat_wf.json")
with open(WORKFLOW_TEMPLATE, "w", encoding="utf-8") as _f:
    json.dump(_WF_FLAT, _f)
print(f"[setup] Loaded DB workflow: {len(_WF_FLAT)} nodes (flat dict format)", flush=True)
del _WF_FLAT, _db, _WF_TEMP_DIR

CASES = ["T03", "FULL_E01", "FULL_E02"]
VARIANTS = ["A0", "A1", "A2", "A3"]
SEEDS = [12345, 67890, 24680]


# ── LLM ─────────────────────────────────────────────────────────────
async def llm_call(sp: str, up: str) -> str:
    async with httpx.AsyncClient(timeout=180, trust_env=False) as c:
        r = await c.post(LLM_URL, json={
            "model": "model-instruct.gguf",
            "messages": [
                {"role": "system", "content": sp},
                {"role": "user", "content": up},
            ],
            "temperature": 0.3, "max_tokens": 4096,
        })
        return r.json()["choices"][0]["message"]["content"]


# ── Style anchor injection ──────────────────────────────────────────
def load_style_map():
    with open(STYLE_MAP_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_preset(case_id: str, style_map: dict) -> dict:
    mapping = {
        "T03": "hatsune_miku_character",
        "FULL_E01": "dreamy_sakura_night",
        "FULL_E02": "cyberpunk_rooftop",
    }
    preset_id = mapping.get(case_id)
    for entry in style_map.get("entries", []):
        if entry["preset_id"] == preset_id:
            return entry
    return None


def inject_style_anchor(plan_dict: dict, variant: str, preset: dict) -> dict:
    """Inject artist/style tags into assembly plan dict per variant."""
    plan = deepcopy(plan_dict)
    ss = plan.get("style_strategy", {})
    if not isinstance(ss, dict):
        ss = {}
        plan["style_strategy"] = ss
    ss.setdefault("artist_tags", [])
    ss.setdefault("style_tags", [])
    ss.setdefault("series_tags", [])
    ss.setdefault("warnings", [])

    if variant == "A0":
        ss["artist_tags"] = []
        ss["warnings"].append("A0_baseline_no_artist_injection")
    elif variant == "A1":
        ss["artist_tags"] = list(preset["artist_tags"]["primary"])
        ss["warnings"].append(f"A1_primary_artist:{preset['artist_tags']['primary']}")
    elif variant == "A2":
        artists = list(preset["artist_tags"]["primary"])
        secondary = preset["artist_tags"].get("secondary_candidates", [])
        if secondary:
            artists.append(secondary[0])
        ss["artist_tags"] = artists[:preset["artist_tags"]["max_artist_tags"]]
        ss["warnings"].append(f"A2_multi_artist:{ss['artist_tags']}")
    elif variant == "A3":
        ss["artist_tags"] = []
        ss["style_tags"] = list(preset.get("general_style_tags", []))
        ss["warnings"].append("A3_style_tags_only_no_artist")

    return plan


# ── Main experiment ─────────────────────────────────────────────────
async def run_one(case_id: str, variant: str, seed: int, preset: dict) -> dict:
    label = f"{case_id}/{variant}/seed{seed}"
    print(f"  [{label}] Starting...")
    t0 = time.time()
    result = {"case_id": case_id, "variant": variant, "seed": seed, "label": label}

    try:
        # 1. Load IR and raw intent
        ir_path = IR_INPUTS_DIR / case_id / "visual_blueprint_ir.json"
        with open(ir_path, encoding="utf-8") as f:
            ir = json.load(f)
        intent_path = IR_INPUTS_DIR / case_id / "raw_user_intent_zh.txt"
        raw_intent = ""
        if intent_path.exists():
            with open(intent_path, encoding="utf-8") as f:
                raw_intent = f.read().strip()

        # 2. Node 1: assemble plan via LLM
        plan = await assemble_plan(ir, raw_user_intent=raw_intent, case_id=case_id,
                                    llm_call=llm_call)
        plan_dict_base = plan.to_dict()
        result["assembly_mode"] = plan.assembly_mode

        # 3. Inject style anchor
        plan_dict = inject_style_anchor(plan_dict_base, variant, preset)
        result["injected_artist_tags"] = plan_dict["style_strategy"].get("artist_tags", [])
        result["injected_style_tags"] = plan_dict["style_strategy"].get("style_tags", [])

        # 4. Node 2: render
        plan_obj = _dict_to_plan(plan_dict)
        plan_obj.case_id = case_id
        plan_obj.source_ir_id = plan.source_ir_id

        renderer_cfg = get_renderer_config()
        renderer_cfg["generation_defaults"]["seed"] = seed
        render_pkg = render_package(plan_obj, case_id=case_id, config=renderer_cfg)

        result["lint_status"] = render_pkg.lint_report.status
        result["pos_prompt_len"] = len(render_pkg.positive_prompt)
        result["pos_prompt"] = render_pkg.positive_prompt[:500]
        result["neg_prompt"] = render_pkg.negative_prompt[:300]

        if render_pkg.lint_report.status == "FAIL":
            result["status"] = "LINT_FAIL"
            result["lint_errors"] = [e.to_dict() for e in render_pkg.lint_report.errors]
            print(f"    [{label}] LINT FAIL: {len(render_pkg.lint_report.errors)} errors")
            return result

        # 5. Submit to ComfyUI via proven injector
        run_dir = str(OUT_DIR / case_id / "comfy_runs" / f"{variant}_seed{seed}")
        manifest = await run_workflow(
            render_pkg,
            workflow_template_path=WORKFLOW_TEMPLATE,
            comfyui_api_url=COMFYUI_URL,
            case_id=f"{case_id}_{variant}_seed{seed}",
            run_dir=run_dir,
            timeout_seconds=300,
        )

        elapsed = time.time() - t0
        if manifest.status == "SUCCESS":
            result["status"] = "SUCCESS"
            result["images"] = [img.path for img in manifest.output_images]
            result["seed_used"] = manifest.seed
            print(f"    [{label}] SUCCESS: {len(manifest.output_images)} images in {elapsed:.0f}s")
        else:
            result["status"] = "COMFYUI_FAIL"
            result["failure"] = manifest.failure.to_dict() if manifest.failure else "unknown"
            print(f"    [{label}] COMFYUI_FAIL after {elapsed:.0f}s")

    except Exception as e:
        result["status"] = "ERROR"
        result["error"] = str(e)
        print(f"    [{label}] ERROR: {e}")

    return result


async def main():
    print("=" * 60)
    print("QO-1: Artist Style Anchor Experiments")
    total = len(CASES) * len(VARIANTS) * len(SEEDS)
    print(f"Cases: {CASES}  Variants: {VARIANTS}  Seeds: {len(SEEDS)}  Total: {total}")
    print(f"LLM: {LLM_URL}  ComfyUI: {COMFYUI_URL}")
    print("=" * 60)

    style_map = load_style_map()
    print(f"Style map: {len(style_map.get('entries', []))} presets loaded\n")

    all_results = {}

    for case_id in CASES:
        preset = get_preset(case_id, style_map)
        if not preset:
            print(f"[{case_id}] NO PRESET — skipping")
            continue

        print(f"[{case_id}] preset={preset['preset_id']} primary={preset['artist_tags']['primary']}")
        case_results = []

        for variant in VARIANTS:
            for seed in SEEDS:
                r = await run_one(case_id, variant, seed, preset)
                case_results.append(r)

        all_results[case_id] = case_results

        # Save per-case intermediate
        result_path = OUT_DIR / case_id / "style_anchor_result.json"
        result_path.parent.mkdir(parents=True, exist_ok=True)
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump({"case_id": case_id, "preset_id": preset["preset_id"],
                        "variants": case_results}, f, ensure_ascii=False, indent=2)

    # ── Summary ──
    print("\n" + "=" * 60)
    print("QO-1 SUMMARY")
    print("=" * 60)
    for case_id in CASES:
        results = all_results.get(case_id, [])
        success = [r for r in results if r["status"] == "SUCCESS"]
        failed = [r for r in results if r["status"] != "SUCCESS"]
        print(f"\n{case_id}: {len(success)}/{len(results)} SUCCESS")
        for v in VARIANTS:
            v_results = [r for r in results if r["variant"] == v]
            v_ok = len([r for r in v_results if r["status"] == "SUCCESS"])
            print(f"  {v}: {v_ok}/{len(v_results)}")
        for f in failed:
            print(f"  FAIL: {f['label']} [{f.get('status')}] {f.get('error', f.get('failure', ''))}")

    summary_path = OUT_DIR / "qo1_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\nResults: {summary_path}")


if __name__ == "__main__":
    asyncio.run(main())
