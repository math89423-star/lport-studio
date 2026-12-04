"""
Minimal C0 character test — character token only, no artist, no LLM.

Usage:
    cd D:\L-Port-Comfy
    python anima_assets\scripts\test_char_c0.py
"""
import asyncio, json, os, sys, sqlite3
from pathlib import Path
from datetime import datetime

import httpx

# ── Config ──────────────────────────────────────────────────────────
COMFYUI_URL = "http://127.0.0.1:8188"
DB_PATH = "app/backend/instance/lport_desktop.db"
OUT_DIR = Path("app/runs/anima/char_c0_test")

# Minimal Anima quality prefix
QUALITY = "newest, score_9, score_8, score_7, masterpiece, best quality, highres, absurdres, safe"

# C0 + A1 + Style tests
# S0=no style, S1=anime screenshot, S2=visual novel cg, S3=modern anime key visual
NO_ARTIST = ""
ARTIST_KANTOKU = ", @kantoku"

STYLE_PHRASES = {
    "S0": "",
    "S1": ", a clean anime screenshot-like frame",
    "S2": ", a polished visual novel event CG, a character-focused visual novel style illustration with cinematic lighting",
    "S3": ", a polished modern anime key visual, a commercial anime poster-like composition with strong visual hierarchy",
}

CHAR = "march 7th (honkai: star rail)"

TEST_CASES = [
    # ── Style alone ──
    {"case_id": "C0A0S1_anime_screenshot",        "positive": f"{QUALITY}, 1girl, {CHAR}{STYLE_PHRASES['S1']}"},
    {"case_id": "C0A0S2_visual_novel_cg",         "positive": f"{QUALITY}, 1girl, {CHAR}{STYLE_PHRASES['S2']}"},
    {"case_id": "C0A0S3_modern_key_visual",       "positive": f"{QUALITY}, 1girl, {CHAR}{STYLE_PHRASES['S3']}"},
    # ── Artist + Style ──
    {"case_id": "C0A1S1_kantoku_anime_sc",        "positive": f"{QUALITY}, 1girl, {CHAR}{ARTIST_KANTOKU}{STYLE_PHRASES['S1']}"},
    {"case_id": "C0A1S2_kantoku_vn_cg",           "positive": f"{QUALITY}, 1girl, {CHAR}{ARTIST_KANTOKU}{STYLE_PHRASES['S2']}"},
    {"case_id": "C0A1S3_kantoku_key_visual",      "positive": f"{QUALITY}, 1girl, {CHAR}{ARTIST_KANTOKU}{STYLE_PHRASES['S3']}"},
]

NEGATIVE = "worst quality, low quality, score_1, score_2, score_3, bad hands, bad anatomy, signature, watermark"
SEED = 12345  # fixed seed for reproducibility

# ── Helpers ─────────────────────────────────────────────────────────
def load_workflow():
    db = sqlite3.connect(DB_PATH)
    wf = json.loads(db.execute(
        "SELECT api_workflow FROM workflow_templates WHERE model_family='anima'"
    ).fetchone()[0])
    db.close()
    return wf


def inject_prompts(workflow, positive: str, negative: str, seed: int, pos_id="7", neg_id="5", sampler_id="6", latent_id="4"):
    wf = dict(workflow)
    for nid, text in [(pos_id, positive), (neg_id, negative)]:
        if nid in wf and "inputs" in wf[nid]:
            wf[nid]["inputs"]["text"] = text
    if sampler_id in wf and "inputs" in wf[sampler_id]:
        wf[sampler_id]["inputs"]["seed"] = seed
    return wf


async def run(workflow: dict, out_dir: Path, case_id: str):
    out_dir.mkdir(parents=True, exist_ok=True)
    wf_path = out_dir / f"{case_id}_workflow.json"
    json.dump(workflow, open(wf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"[{case_id}] Workflow saved: {wf_path}")

    async with httpx.AsyncClient(timeout=30.0) as c:
        r = await c.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow})
        r.raise_for_status()
        result = r.json()
        if "node_errors" in result and result["node_errors"]:
            print(f"[{case_id}] NODE ERRORS: {result['node_errors']}")
            return
        prompt_id = result["prompt_id"]
        print(f"[{case_id}] Queued: {prompt_id}")

    # Poll
    import time as _t
    start = _t.time()
    async with httpx.AsyncClient(timeout=30.0) as c:
        while _t.time() - start < 300:
            await asyncio.sleep(2)
            try:
                r = await c.get(f"{COMFYUI_URL}/history/{prompt_id}")
                r.raise_for_status()
                history = r.json()
                if prompt_id in history:
                    for nid, output in history[prompt_id].get("outputs", {}).items():
                        for img_info in output.get("images", []):
                            img_r = await c.get(f"{COMFYUI_URL}/view", params={
                                "filename": img_info["filename"],
                                "subfolder": img_info.get("subfolder", ""),
                                "type": img_info.get("type", "output"),
                            })
                            img_r.raise_for_status()
                            img_path = out_dir / f"{case_id}_seed{SEED}.png"
                            img_path.write_bytes(img_r.content)
                            print(f"[{case_id}] Saved: {img_path}")
                    return
            except Exception as e:
                print(f"[{case_id}] Poll error: {e}")
        print(f"[{case_id}] TIMEOUT")


async def main():
    print("Loading workflow from DB...")
    wf = load_workflow()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = OUT_DIR / ts

    print(f"\n--- C0 Character Test ---")
    print(f"Positive: {TEST_CASES[0]['positive'][:120]}...")
    print(f"Seed: {SEED}")
    print(f"Output: {out}\n")

    for tc in TEST_CASES:
        wf_injected = inject_prompts(wf, tc["positive"], NEGATIVE, SEED)
        await run(wf_injected, out, tc["case_id"])

    print("\n--- Done ---")
    print(f"Output dir: {out.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
