"""
Phase 6: ComfyUI E2E — Full pipeline Llama → Node 2 → ComfyUI @ 127.0.0.1:8188
Uses flat dict format (DB api_workflow) for ComfyUI compatibility.
"""
import asyncio, json, os, sys, time, hashlib, random, sqlite3, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import httpx
from anima_family.nodes import assemble_plan, render_package
from anima_family.config import get_renderer_config

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
COMFY_URL = "http://127.0.0.1:8188"
OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..",
                       "runs", "anima", "phase6_e2e")
os.makedirs(OUT_DIR, exist_ok=True)

# Load workflow from DB (flat format — the format ComfyUI accepts)
DB_PATH = "app/backend/instance/lport_desktop.db"  # relative to repo root
db = sqlite3.connect(DB_PATH)
BASE_WF = json.loads(db.execute(
    "SELECT api_workflow FROM workflow_templates WHERE model_family='anima'"
).fetchone()[0])
db.close()

async def llm_call(sp, up):
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post(LLM_URL, json={
            "model": "model-instruct.gguf",
            "messages": [{"role": "system", "content": sp}, {"role": "user", "content": up}],
            "temperature": 0.3, "max_tokens": 4096,
        })
        return r.json()["choices"][0]["message"]["content"]

def _kc(cid, cn, en, dim, src="user_stated", imp="core", layer="hard_visual", role="", cover=True):
    return {"concept_id": cid, "text_cn": cn, "text_en": en, "dimension": dim,
            "source": src, "importance": imp, "concept_layer": layer,
            "prompt_role": role, "must_cover": cover, "evidence": "", "notes": ""}

def _ir():
    return {
        "meta": {"source_type": "intent", "task_mode": "general", "language": "zh",
                 "version": "1.3.0", "created_at": "2026-06-02T00:00:00",
                 "producer_node": "intent_blueprint_node"},
        "panoramic_narrative": {"cn": "", "en": ""}, "dimension_narratives": {},
        "provenance": {"user_stated_fields": [], "visual_observed_fields": [],
                       "inferred_fields": [], "defaulted_fields": [], "low_confidence_fields": []},
        "safety": {"face_guard": {"status": "pass", "issues": []},
                   "blur_scope_guard": {"status": "pass", "issues": []},
                   "story_risk": {"status": "pass", "terms": []},
                   "sdxl_pollution_risk": {"status": "pass", "terms": []}},
        "key_concepts": [],
    }

# 3 E2E cases
cases = {}

# E01: Single subject atmosphere
ir1 = _ir()
ir1["panoramic_narrative"] = {"cn": "粉发琥珀眼眸的少女站在灯笼夜空下",
                               "en": "A girl with pink hair and amber eyes beneath a lantern-lit night sky"}
ir1["dimension_narratives"] = {
    "character": {"cn": "粉发少女", "en": "girl with pink hair"},
    "scene": {"cn": "灯笼夜空", "en": "lantern-lit night sky"},
    "lighting": {"cn": "暖光倒映", "en": "warm lantern reflection"},
    "director_notes": {"cn": "安静疏离的氛围", "en": "quiet and distant atmosphere"},
}
ir1["key_concepts"] = [
    _kc("kc_001", "粉发少女", "girl with pink hair", "character", role="main_subject"),
    _kc("kc_002", "琥珀眼眸", "amber eyes", "body", role="appearance"),
    _kc("kc_003", "灯笼夜空", "lantern-lit night sky", "scene", role="scene"),
]
ir1["provenance"]["user_stated_fields"] = ["key_concepts.kc_001", "key_concepts.kc_002", "key_concepts.kc_003"]
cases["E01_single_subject"] = {"raw": "粉发琥珀眼眸的少女站在灯笼夜空下", "ir": ir1}

# E02: Multi-character
ir2 = _ir()
ir2["panoramic_narrative"] = {"cn": "两个少女在樱花树下对视：银长发蓝眼白裙和黑短发红眼红旗袍",
                               "en": "Two girls under cherry blossoms: silver long hair blue eyes white dress, and black short hair red eyes red cheongsam"}
ir2["dimension_narratives"] = {
    "character": {"cn": "两个少女", "en": "two girls"},
    "scene": {"cn": "樱花树下", "en": "under cherry blossom tree"},
    "pose": {"cn": "对视", "en": "looking at each other"},
}
ir2["key_concepts"] = [
    _kc("kc_001", "两个少女", "two girls", "character", role="subject_count"),
    _kc("kc_002", "银长发蓝眼白裙", "silver long hair, blue eyes, white dress", "character", role="char_A"),
    _kc("kc_003", "黑短发红眼红旗袍", "black short hair, red eyes, red cheongsam", "character", role="char_B"),
    _kc("kc_004", "对视", "looking at each other", "pose", role="interaction"),
    _kc("kc_005", "樱花树", "cherry blossom tree", "scene", role="scene"),
]
ir2["provenance"]["user_stated_fields"] = [f"key_concepts.kc_{i:03d}" for i in range(1, 6)]
cases["E02_multi_character"] = {"raw": "两个少女在樱花树下对视：银长发蓝眼白裙和黑短发红眼红旗袍", "ir": ir2}

# E03: Scene-only (no people)
ir3 = _ir()
ir3["panoramic_narrative"] = {"cn": "纯自然风光，山脉湖泊，无人物",
                               "en": "Pure natural landscape, mountains and lake, no people"}
ir3["dimension_narratives"] = {
    "scene": {"cn": "山脉湖泊自然风光", "en": "mountain lake natural landscape"},
    "style": {"cn": "写实自然风景", "en": "realistic nature photography"},
}
ir3["key_concepts"] = [
    _kc("kc_001", "自然风光", "natural landscape", "scene", role="scene"),
    _kc("kc_002", "山脉湖泊", "mountains and lake", "scene", role="scene_detail"),
    _kc("kc_003", "无人物", "no people", "character", imp="core", role="negative", cover=True),
]
ir3["provenance"]["user_stated_fields"] = ["key_concepts.kc_001", "key_concepts.kc_002", "key_concepts.kc_003"]
cases["E03_scene_only"] = {"raw": "纯自然风光，不要人物和建筑，山脉湖泊", "ir": ir3}


async def run_case(case_id, case_data):
    cfg = get_renderer_config()
    t0 = time.time()
    ir = case_data["ir"]
    raw = case_data["raw"]

    # Node 1
    plan = await assemble_plan(ir, raw_user_intent=raw, case_id=case_id, llm_call=llm_call)

    # Node 2
    pkg = render_package(plan, case_id=case_id, config=cfg,
                         workflow_binding={"template_id": "anima_standard_t2i_v0",
                                           "positive_prompt_node_id": "7",
                                           "negative_prompt_node_id": "5"})
    if pkg.lint_report.status == "FAIL":
        return {"status": "BLOCKED_BY_LINTER", "errors": [e.rule_id for e in pkg.lint_report.errors]}

    # Inject into flat format
    wf = dict(BASE_WF)
    wf["7"]["inputs"]["text"] = pkg.positive_prompt
    wf["5"]["inputs"]["text"] = pkg.negative_prompt
    seed = random.randint(10**14, 10**15 - 1)
    wf["6"]["inputs"]["seed"] = seed

    # Save intermediates
    case_dir = os.path.join(OUT_DIR, case_id)
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, "assembly_plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan.to_dict(), f, ensure_ascii=False, indent=2)
    with open(os.path.join(case_dir, "render_package.json"), "w", encoding="utf-8") as f:
        json.dump(pkg.to_dict(), f, ensure_ascii=False, indent=2)
    with open(os.path.join(case_dir, "injected_workflow.json"), "w", encoding="utf-8") as f:
        json.dump(wf, f, ensure_ascii=False, indent=2)

    # Queue
    payload = json.dumps({"prompt": wf}).encode("utf-8")
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=payload,
                                  headers={"Content-Type": "application/json"})
    resp = json.loads(urllib.request.urlopen(req, timeout=10).read())
    prompt_id = resp.get("prompt_id")
    if not prompt_id:
        return {"status": "COMFYUI_QUEUE_FAILED", "response": resp}

    # Poll
    images = []
    poll_start = time.time()
    while time.time() - poll_start < 300:
        await asyncio.sleep(3)
        try:
            hr = urllib.request.urlopen(
                urllib.request.Request(f"{COMFY_URL}/history/{prompt_id}"), timeout=10)
            history = json.loads(hr.read())
        except Exception:
            continue
        if prompt_id not in history:
            continue
        entry = history[prompt_id]
        outputs = entry.get("outputs", {})
        for nid, out in outputs.items():
            if "images" in out:
                for info in out["images"]:
                    img_url = (f"{COMFY_URL}/view?filename={info['filename']}"
                               f"&subfolder={info.get('subfolder', '')}"
                               f"&type={info.get('type', 'output')}")
                    img_data = urllib.request.urlopen(
                        urllib.request.Request(img_url), timeout=30).read()
                    idx = len(images)
                    img_path = os.path.join(case_dir, f"{idx:03d}.png")
                    with open(img_path, "wb") as f:
                        f.write(img_data)
                    images.append({
                        "path": img_path,
                        "size": len(img_data),
                        "sha256": hashlib.sha256(img_data).hexdigest()[:16],
                    })
        if images:
            break
        status = entry.get("status", {})
        if isinstance(status, dict) and "error" in status.get("status_str", "").lower():
            return {"status": "COMFYUI_ERROR", "status_msg": str(status)}

    elapsed = time.time() - t0
    return {
        "status": "SUCCESS" if images else "TIMEOUT",
        "elapsed_s": round(elapsed, 1),
        "seed": seed, "prompt_id": prompt_id,
        "pos_chars": len(pkg.positive_prompt),
        "neg_chars": len(pkg.negative_prompt),
        "assembly_mode": plan.assembly_mode,
        "subject_blocks": len(plan.subject_blocks),
        "images": images,
    }


async def main():
    manifest = {"e2e_cases": [], "run_date": "2026-06-02"}

    for case_id, case_data in cases.items():
        print(f"\n{'='*60}")
        print(f"E2E: {case_id}")
        print(f"Intent: {case_data['raw'][:80]}")

        result = await run_case(case_id, case_data)
        result["case_id"] = case_id
        manifest["e2e_cases"].append(result)

        flag = result["status"]
        imgs = len(result.get("images", []))
        elapsed = result.get("elapsed_s", "?")
        print(f"  -> {flag}  ({elapsed}s, {imgs} images)")

    # Summary
    print(f"\n{'='*60}")
    success = sum(1 for r in manifest["e2e_cases"] if r["status"] == "SUCCESS")
    print(f"Phase 6 E2E: {success}/{len(cases)} SUCCESS")
    for r in manifest["e2e_cases"]:
        print(f"  {r['case_id']:30s} -> {r['status']:20s}  ({r.get('elapsed_s','?')}s)")

    manifest_path = os.path.join(OUT_DIR, "e2e_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"\nManifest: {manifest_path}")


if __name__ == "__main__":
    asyncio.run(main())
