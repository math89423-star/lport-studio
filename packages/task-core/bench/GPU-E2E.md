# GPU end-to-end: real ComfyUI on a local RTX 4070 Ti

This is the second benchmark layer. `queue_bench.py` isolates the queue; this
run puts the **same L-Port API and persistent queue in front of a real
ComfyUI**, then measures the task from HTTP submit to image persistence.

It is deliberately small and serial: one task at a time, one worker, one GPU.
It is not a concurrency or production-SLA benchmark.

## Environment

| Item | Value |
|---|---|
| Date | 2026-11-30 |
| GPU | NVIDIA GeForce RTX 4070 Ti, 12,282 MiB |
| Observed resident VRAM after warm runs | 8,983 MiB |
| Host | Windows 11 + WSL2 (Linux 6.18) |
| Runtime | Docker Compose: L-Port backend + queue worker + MySQL + Redis |
| ComfyUI | 0.46.0, PyTorch 2.11.0+cu130 |
| Checkpoint | `Illustrious-XL-v2.0.safetensors` |
| Template | 基础文生图 · SDXL 无 LoRA |
| Image | 1024 × 1024, batch 1 |
| Sampler | `euler_ancestral`, 28 steps, CFG 6, denoise 1.0 |
| Queue | L-Port persistent queue, single worker, serial execution |

## Method

1. Start ComfyUI and let the checkpoint load with one cold run.
2. Submit 7 tasks with 3 prompt sets and 7 unique seeds through
   `POST /api/generate/submit` using `gpu_id=auto`.
3. Poll `GET /api/generate/task/<id>/status` every 500 ms until terminal.
4. Read `execution_time_ms` from `task_logs` for the execution segment.
5. Report **end-to-end** (submit + queue + ComfyUI + save) separately from
   **execution** (ComfyUI + save, as recorded by L-Port).

One extra run reused the cold-run prompt/seed and hit a cache; its 3.17 s
result is recorded but **excluded from the warm sample** so it does not
flatter the percentile.

## Results

### Cold start

| Metric | Value |
|---|---:|
| End-to-end | 16.39 s |
| Execution | 14.715 s |
| Note | includes checkpoint load / first-run warmup |

### Warm runs

| # | Seed | Submit | Execution | End-to-end | Status |
|---|---|---:|---:|---:|---|
| 01 | 20261131 | 24 ms | 8.695 s | 9.67 s | completed |
| 02 | 20261132 | 26 ms | 8.017 s | 9.17 s | completed |
| 03 | 20261133 | 26 ms | 8.315 s | 9.19 s | completed |
| 04 | 20261134 | 29 ms | 8.839 s | 9.64 s | completed |
| 05 | 20261135 | 118 ms | 7.892 s | 9.77 s | completed |
| 06 | 20261136 | 28 ms | 8.585 s | 9.15 s | completed |
| 07 | 20261137 | 26 ms | 8.274 s | 9.17 s | completed |

**7 / 7 completed. 0 failures.**

| Aggregate | End-to-end | Execution |
|---|---:|---:|
| min | 9.15 s | 7.892 s |
| P50 | **9.19 s** | **8.315 s** |
| P95 | **9.77 s** | **8.839 s** |
| max | 9.77 s | 8.839 s |

Raw rows: [`GPU-E2E.json`](GPU-E2E.json). Reproduce with
[`gpu_e2e.py`](gpu_e2e.py) after the L-Port stack and ComfyUI are running.

## Cost model

This is a **cost formula from measured GPU time**, not a cloud vendor quote.
One worker, one image at a time, no batching.

| Measure | Value |
|---|---:|
| GPU execution per image (P50) | 8.315 s |
| End-to-end per image (P50) | 9.19 s |
| Serial ceiling, images/hour (3600 / 9.19) | **391.7** |
| GPU-seconds per image (execution only) | 8.315 |

| Rented GPU price | Cost per image (excludes storage / network / idle) |
|---|---:|
| ¥2 / GPU-hour | **¥0.0051** |
| ¥5 / GPU-hour | **¥0.0128** |
| ¥10 / GPU-hour | **¥0.0255** |

Formula: `cost_per_image = GPU_hour_price / 391.7`. A lower price or a larger
batch changes the number; neither changes the measured GPU-seconds. This table
does not claim a cloud API price, and it does not include retries, cold starts,
model download, or idle time.

Raw cost fields: [`GPU-E2E.json`](GPU-E2E.json#L1).

## What this does and does not prove

**Proves**

- The public queue contract works in front of a real model, not only a no-op
  handler.
- A real 1024×1024 SDXL task completes through the HTTP API and persistent
  queue with an end-to-end latency around 9.2 s on this GPU.
- The result is auditable: task id, seed, image URL, execution timestamp and
  raw JSON are kept.

**Does not prove**

- Concurrency: one worker and one GPU, serial by design.
- Production SLA: a laptop/desktop run is not a p95 under load.
- Model quality: the checkpoint and prompt are fixed; the image is evidence
  that the chain ran, not a quality claim.
- Scale: 7 warm tasks are a smoke benchmark, not a load test.

## Reproduction

```bash
# L-Port stack must already be running; ComfyUI must be reachable by it.
export LPORT_BASE_URL=http://127.0.0.1:8080
export LPORT_TEMPLATE_ID=<the "基础文生图 · SDXL 无 LoRA" template id>
python bench/gpu_e2e.py
```

The script uses only the standard library and writes a JSON file next to the
current directory by default. Set `LPORT_GPU_RUNS` and `LPORT_OUTPUT_JSON` to
change sample size or output path.
