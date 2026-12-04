"""
Anima Artist Anchor Test — March 7th baseline, fixed prompt, artist tag only variable.

Usage:
    python anima_assets/scripts/test_artist.py @kantoku
    python anima_assets/scripts/test_artist.py @kantoku --seed 67890
    python anima_assets/scripts/test_artist.py @kantoku @mika_pikazo @redjuice
"""
import asyncio, json, os, sys, sqlite3, argparse
from pathlib import Path
from datetime import datetime

import httpx

# ── FROZEN ──────────────────────────────────────────────────────────
COMFYUI_URL  = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
DB_PATH      = "app/backend/instance/lport_desktop.db"
OUT_DIR      = Path("app/runs/anima/artist_tests")

# Dual-character verification (iron law: single-char test not trustworthy)
CHARS = {
    "march7th": "march 7th (honkai: star rail)",
    "herta":    "the herta (honkai: star rail)",
}
DEFAULT_CHAR = "march7th"

QUALITY      = "newest, score_9, score_8, score_7, masterpiece, best quality, highres, absurdres, safe"
NEGATIVE     = "worst quality, low quality, score_1, score_2, score_3, bad hands, bad anatomy, signature, watermark"
SEED         = 12345

# Frozen generation settings — NEVER change between artist tests
STEPS        = 30
CFG          = 5.0
SAMPLER      = "euler_ancestral"
SCHEDULER    = "normal"
WIDTH        = 1024
HEIGHT       = 1024

# Naming:  {run_ts}/{artist_token}_seed{seed}.png
# ────────────────────────────────────────────────────────────────────

def load_workflow():
    db = sqlite3.connect(DB_PATH)
    wf = json.loads(db.execute(
        "SELECT api_workflow FROM workflow_templates WHERE model_family='anima'"
    ).fetchone()[0])
    db.close()
    return wf


def inject(workflow: dict, positive: str, negative: str, seed: int):
    wf = dict(workflow)
    for nid, text in [("7", positive), ("5", negative)]:
        if nid in wf and "inputs" in wf[nid]:
            wf[nid]["inputs"]["text"] = text
    # Inject frozen gen settings
    if "6" in wf and "inputs" in wf["6"]:
        wf["6"]["inputs"]["seed"] = seed
        wf["6"]["inputs"]["steps"] = STEPS
        wf["6"]["inputs"]["cfg"] = CFG
        wf["6"]["inputs"]["sampler_name"] = SAMPLER
        wf["6"]["inputs"]["scheduler"] = SCHEDULER
    if "4" in wf and "inputs" in wf["4"]:
        wf["4"]["inputs"]["width"] = WIDTH
        wf["4"]["inputs"]["height"] = HEIGHT
    return wf


import uuid
import time as _time

async def submit_one(client: httpx.AsyncClient, workflow: dict, artist: str, seed: int,
                     run_dir: Path, char_slug: str, char_token: str):
    """Submit one prompt to ComfyUI, return (artist_slug, prompt_id, wf_injected)."""
    artist_slug = "baseline" if artist == "" else artist.lstrip("@").replace(" ", "_").replace(":", "-")
    prompt_fmt = f"{QUALITY}, 1girl, {char_token}, {{artist}}"
    positive = prompt_fmt.format(artist=artist)
    wf_injected = inject(workflow, positive, NEGATIVE, seed)

    # Save workflow
    wf_path = run_dir / f"{artist_slug}_{char_slug}_seed{seed}_workflow.json"
    json.dump(wf_injected, open(wf_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    r = await client.post(f"{COMFYUI_URL}/prompt", json={
        "prompt": wf_injected,
        "client_id": str(uuid.uuid4())
    })
    r.raise_for_status()
    result = r.json()
    if "node_errors" in result and result["node_errors"]:
        print(f"  [{artist}] NODE ERRORS: {result['node_errors']}")
        return (artist_slug, None, None)
    prompt_id = result["prompt_id"]
    print(f"  [{artist}] Queued: {prompt_id}")
    return (artist_slug, prompt_id, seed)


async def poll_all(client: httpx.AsyncClient, pending: dict, run_dir: Path,
                   char_slug: str, timeout: float = 600):
    """Poll all pending prompt_ids concurrently. Downloads images as they complete."""
    start = _time.time()
    while pending and _time.time() - start < timeout:
        await asyncio.sleep(1)
        # Check all pending — use gather for concurrent polling
        completed = []
        for prompt_id, (artist_slug, seed) in list(pending.items()):
            try:
                r = await client.get(f"{COMFYUI_URL}/history/{prompt_id}")
                r.raise_for_status()
                history = r.json()
                if prompt_id in history:
                    for nid, output in history[prompt_id].get("outputs", {}).items():
                        for img_info in output.get("images", []):
                            img_r = await client.get(f"{COMFYUI_URL}/view", params={
                                "filename": img_info["filename"],
                                "subfolder": img_info.get("subfolder", ""),
                                "type": img_info.get("type", "output"),
                            })
                            img_r.raise_for_status()
                            img_path = run_dir / f"{artist_slug}_{char_slug}_seed{seed}.png"
                            img_path.write_bytes(img_r.content)
                            print(f"  [{artist_slug}] Saved: {img_path.name} ({len(img_r.content)} bytes)")
                    completed.append(prompt_id)
            except Exception:
                pass
        for pid in completed:
            del pending[pid]

    if pending:
        for artist_slug, _ in pending.values():
            print(f"  [{artist_slug}] TIMEOUT")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("artists", nargs="*", help="Artist tags (e.g. @kantoku @mika_pikazo). Omit for baseline.")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--char", choices=list(CHARS.keys()), default=DEFAULT_CHAR,
                        help=f"Character to test (default: {DEFAULT_CHAR})")
    args = parser.parse_args()

    char_slug = args.char
    char_token = CHARS[char_slug]

    if not args.artists:
        args.artists = [""]

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = OUT_DIR / ts
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"Character: {char_token} ({char_slug})")
    print(f"Seed:      {args.seed}")
    print(f"Output:    {run_dir}")
    print(f"Artists:   {len(args.artists)}")
    print()

    wf = load_workflow()

    # Phase 1: Submit ALL artists in parallel
    async with httpx.AsyncClient(timeout=30.0, trust_env=False) as client:
        tasks = []
        for artist in args.artists:
            tag = "" if artist == "" else (artist if artist.startswith("@") else f"@{artist}")
            tasks.append(submit_one(client, wf, tag, args.seed, run_dir, char_slug, char_token))
        results = await asyncio.gather(*tasks)

        # Phase 2: Poll all concurrently
        pending = {}
        for artist_slug, prompt_id, seed in results:
            if prompt_id:
                pending[prompt_id] = (artist_slug, seed)

        print(f"\n  Submitted: {len(results)} | Waiting for {len(pending)} to complete...\n")
        t0 = _time.time()
        await poll_all(client, pending, run_dir, char_slug)
        elapsed = _time.time() - t0
        print(f"\n  Elapsed: {elapsed:.0f}s")

    print(f"\nDone. {run_dir.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
