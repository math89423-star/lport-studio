"""
Full E2E: raw intent -> LLM-0I IR -> Node 0->1->2 -> ComfyUI
Tests the complete pipeline with real intent blueprint integration.
"""
import asyncio, json, os, sys, time, random, sqlite3, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import httpx
from anima_family.nodes import validate_ir_readiness, assemble_plan, render_package
from anima_family.config import get_renderer_config
from common.skill_loader import SkillLoader

LLM_URL = "http://192.168.0.103:8080/v1/chat/completions"
COMFY_URL = "http://127.0.0.1:8188"
OUT_DIR = "app/runs/anima/full_e2e_v02"  # relative to repo root
os.makedirs(OUT_DIR, exist_ok=True)
DB_PATH = "app/backend/instance/lport_desktop.db"  # relative to repo root
db = sqlite3.connect(DB_PATH)
BASE_WF = json.loads(db.execute(
    "SELECT api_workflow FROM workflow_templates WHERE model_family='anima'"
).fetchone()[0])
db.close()

# Load intent_blueprint skill
loader = SkillLoader()
intent_sp = loader.load_skill("intent_core", "zh", tier="lite")
if not intent_sp:
    skill_path = "app/plugins/functional/visual_blueprint_system/intent_blueprint/skills/intent_core.zh.md"
    with open(skill_path, encoding="utf-8") as f:
        intent_sp = f.read()

async def llm_call(sp, up):
    async with httpx.AsyncClient(timeout=300) as c:
        r = await c.post(LLM_URL, json={
            "model": "model-instruct.gguf",
            "messages": [{"role": "system", "content": sp}, {"role": "user", "content": up}],
            "temperature": 0.3, "max_tokens": 4096,
        })
        return r.json()["choices"][0]["message"]["content"]

async def call_llm_01(raw_intent):
    """LLM-0I: intent -> VisualBlueprintIR"""
    up = f"## 用户创作意图\n\n{raw_intent}\n\n请将以上意图转换为 VisualBlueprintIR JSON。task_mode=general, language=zh"
    raw = await llm_call(intent_sp, up)
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines)
    return json.loads(cleaned)

async def run_full(raw_intent, case_name):
    t0 = time.time()
    trace = {"case": case_name, "raw_intent": raw_intent[:120]}

    # Step 1: LLM-0I -> IR
    print(f"\n{'='*50}")
    print(f"[{case_name}] Step 1: LLM-0I -> IR")
    t1 = time.time()
    ir = await call_llm_01(raw_intent)
    trace["ir_time"] = round(time.time() - t1, 1)
    trace["ir_concepts"] = len(ir.get("key_concepts", []))
    pn = ir.get("panoramic_narrative", {})
    print(f"  IR: {trace['ir_concepts']} concepts ({trace['ir_time']}s)")
    print(f"  CN: {pn.get('cn', '')[:120]}")

    # Step 2: Node 0
    print(f"[{case_name}] Step 2: Node 0 readiness")
    report = validate_ir_readiness(ir, raw_user_intent=raw_intent, case_id=case_name)
    trace["node0"] = report.status
    print(f"  Node 0: {report.status}")
    if report.required_ir_patches:
        for p in report.required_ir_patches[:3]:
            print(f"    [{p.severity}] {p.ir_field}: {p.reason[:80]}")

    # Step 3: Node 1
    print(f"[{case_name}] Step 3: Node 1 assembly (Llama)")
    t3 = time.time()
    plan = await assemble_plan(ir, raw_user_intent=raw_intent, case_id=case_name, llm_call=llm_call)
    trace["node1_time"] = round(time.time() - t3, 1)
    trace["node1_subjects"] = len(plan.subject_blocks)
    trace["node1_omissions"] = len(plan.omissions)
    print(f"  Node 1: {plan.assembly_mode}, {trace['node1_subjects']} subjects, {trace['node1_omissions']} omissions ({trace['node1_time']}s)")

    # Step 4: Node 2
    print(f"[{case_name}] Step 4: Node 2 render")
    cfg = get_renderer_config()
    pkg = render_package(plan, case_id=case_name, config=cfg,
                         workflow_binding={"template_id": "anima_standard_t2i_v0",
                                           "positive_prompt_node_id": "7",
                                           "negative_prompt_node_id": "5"})
    trace["lint"] = pkg.lint_report.status
    trace["pos_chars"] = len(pkg.positive_prompt)
    trace["neg_chars"] = len(pkg.negative_prompt)
    print(f"  Node 2: lint={pkg.lint_report.status}, pos={trace['pos_chars']}ch, neg={trace['neg_chars']}ch")
    print(f"  POS: {pkg.positive_prompt[:200]}")
    for e in pkg.lint_report.errors:
        print(f"    E [{e.rule_id}] {e.message[:100]}")

    # Save artifacts
    case_dir = os.path.join(OUT_DIR, case_name)
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, "ir.json"), "w", encoding="utf-8") as f:
        json.dump(ir, f, ensure_ascii=False, indent=2)
    with open(os.path.join(case_dir, "assembly_plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan.to_dict(), f, ensure_ascii=False, indent=2)
    with open(os.path.join(case_dir, "render_package.json"), "w", encoding="utf-8") as f:
        json.dump(pkg.to_dict(), f, ensure_ascii=False, indent=2)

    if pkg.lint_report.status == "FAIL":
        trace["status"] = "BLOCKED_BY_LINT"
        trace["total_time"] = round(time.time() - t0, 1)
        return trace

    # Step 5: ComfyUI
    print(f"[{case_name}] Step 5: ComfyUI")
    wf = dict(BASE_WF)
    wf["7"]["inputs"]["text"] = pkg.positive_prompt
    wf["5"]["inputs"]["text"] = pkg.negative_prompt
    wf["6"]["inputs"]["seed"] = random.randint(10**14, 10**15 - 1)

    payload = json.dumps({"prompt": wf}).encode("utf-8")
    req = urllib.request.Request(f"{COMFY_URL}/prompt", data=payload,
                                  headers={"Content-Type": "application/json"})
    resp = json.loads(urllib.request.urlopen(req, timeout=10).read())
    pid = resp.get("prompt_id")
    print(f"  pid={pid}")

    start = time.time()
    while time.time() - start < 300:
        await asyncio.sleep(3)
        try:
            hr = urllib.request.urlopen(
                urllib.request.Request(f"{COMFY_URL}/history/{pid}"), timeout=10)
            history = json.loads(hr.read())
        except Exception:
            continue
        if pid not in history:
            continue
        for nid, out in history[pid].get("outputs", {}).items():
            if "images" in out:
                for info in out["images"]:
                    img_url = (f"{COMFY_URL}/view?filename={info['filename']}"
                               f"&subfolder={info.get('subfolder', '')}"
                               f"&type={info.get('type', 'output')}")
                    img_data = urllib.request.urlopen(
                        urllib.request.Request(img_url), timeout=30).read()
                    path = os.path.join(case_dir, "output.png")
                    with open(path, "wb") as f:
                        f.write(img_data)
                    trace["image_size"] = len(img_data)
                    print(f"  SAVED {path} ({len(img_data)}B)")
        break

    trace["total_time"] = round(time.time() - t0, 1)
    trace["status"] = "SUCCESS"
    return trace


async def main():
    cases = [
        ("夜晚樱花树下的和服少女，周围漂浮着发光的萤火虫，远处有神社鸟居", "FULL_E01"),
        ("赛博朋克屋顶上的独行侠客，霓虹灯逆光剪影，俯瞰未来城市，下雨", "FULL_E02"),
    ]

    results = []
    for raw, name in cases:
        r = await run_full(raw, name)
        results.append(r)

    # Summary
    print(f"\n{'='*60}")
    print("Full E2E Summary")
    print(f"{'='*60}")
    for r in results:
        print(f"  {r['case']}: {r['status']} ({r['total_time']}s) "
              f"IR={r.get('ir_concepts','?')}c Node0={r.get('node0','?')} "
              f"subjects={r.get('node1_subjects','?')} pos={r.get('pos_chars','?')}ch")

    manifest_path = os.path.join(OUT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"full_e2e_cases": results}, f, ensure_ascii=False, indent=2)
    print(f"\nManifest: {manifest_path}")


if __name__ == "__main__":
    asyncio.run(main())
