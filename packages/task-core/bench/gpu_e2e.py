#!/usr/bin/env python3
"""Run a real L-Port -> ComfyUI end-to-end benchmark.

This script intentionally talks only to the public HTTP surface:

    POST /api/generate/submit
    GET  /api/generate/task/<id>/status

It does not import Flask, touch the database, or require a GPU. The L-Port
stack and ComfyUI must already be running.

Configuration is via environment variables:

    LPORT_BASE_URL       default http://127.0.0.1:8080
    LPORT_TEMPLATE_ID    required; the "基础文生图 · SDXL 无 LoRA" template
    LPORT_GPU_RUNS       default 7
    LPORT_OUTPUT_JSON    default gpu_e2e_results.json
    LPORT_PROMPT         prompt for every run (seeds vary)
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("LPORT_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
TEMPLATE_ID = os.environ.get("LPORT_TEMPLATE_ID", "").strip()
RUNS = int(os.environ.get("LPORT_GPU_RUNS", "7"))
OUT = os.environ.get("LPORT_OUTPUT_JSON", "gpu_e2e_results.json")
PROMPT = os.environ.get(
    "LPORT_PROMPT",
    "masterpiece, best quality, very aesthetic, 1girl, solo, silver hair, "
    "blue eyes, white hoodie, city street at night, cinematic lighting, depth of field",
)
NEGATIVE = (
    "bad quality, worst quality, lowres, watermark, text, "
    "deformed hands, extra digits"
)


def request_json(method: str, path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {path} -> {exc.code}: {body}") from exc


def submit(seed: int) -> dict:
    params = {
        "ckpt_name_1": "Illustrious-XL-v2.0.safetensors",
        "text_2": PROMPT,
        "text_3": NEGATIVE,
        "width_4": 1024,
        "height_4": 1024,
        "batch_size_4": 1,
        "seed_5": seed,
        "steps_5": 28,
        "cfg_5": 6,
        "sampler_name_5": "euler_ancestral",
        "scheduler_5": "normal",
        "denoise_5": 1,
        "filename_prefix_7": "lport_gpu_bench",
    }
    return request_json(
        "POST",
        "/api/generate/submit",
        {
            "template_id": TEMPLATE_ID,
            "task_type": "txt2img",
            "params": params,
            "gpu_id": "auto",
        },
    )


def wait(task_id: str, timeout_s: float = 120) -> tuple[dict, float]:
    start = time.monotonic()
    while True:
        status = request_json("GET", f"/api/generate/task/{task_id}/status")
        if status.get("status") in {"completed", "failed", "cancelled"}:
            return status, round(time.monotonic() - start, 2)
        if time.monotonic() - start > timeout_s:
            raise TimeoutError(f"task {task_id} did not finish in {timeout_s}s")
        time.sleep(0.5)


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * p))))
    return ordered[index]


def main() -> None:
    if not TEMPLATE_ID:
        raise SystemExit("LPORT_TEMPLATE_ID is required")

    rows = []
    started = time.time()
    for index in range(RUNS):
        seed = 20261130 + index
        before = time.monotonic()
        created = submit(seed)
        task_id = created["data"]["task_id"]
        status, _ = wait(task_id)
        elapsed = round(time.monotonic() - before, 2)
        rows.append(
            {
                "run": index + 1,
                "seed": seed,
                "task_id": task_id,
                "elapsed_s": elapsed,
                "status": status.get("status"),
                "image_url": status.get("image_url"),
                "error": status.get("error_message"),
            }
        )
        print(f"{index + 1:02d}/{RUNS} seed={seed} status={status.get('status')} {elapsed}s")

    completed = [row for row in rows if row["status"] == "completed"]
    elapsed_values = [row["elapsed_s"] for row in completed]
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": BASE_URL,
        "template_id": TEMPLATE_ID,
        "prompt": PROMPT,
        "runs": rows,
        "aggregate": {
            "n": len(rows),
            "completed": len(completed),
            "failed": len(rows) - len(completed),
            "min_s": min(elapsed_values) if elapsed_values else None,
            "p50_s": percentile(elapsed_values, 0.50) if elapsed_values else None,
            "p95_s": percentile(elapsed_values, 0.95) if elapsed_values else None,
            "max_s": max(elapsed_values) if elapsed_values else None,
        },
        "wall_clock_s": round(time.time() - started, 2),
        "note": "Only completed rows contribute to the aggregate; elapsed is submit-to-terminal.",
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(payload["aggregate"], ensure_ascii=False))
    print(f"written: {OUT}")


if __name__ == "__main__":
    main()
