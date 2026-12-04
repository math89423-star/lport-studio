#!/usr/bin/env python3
"""Phase A 补考 1: 真实 LLM 端到端验收

用法:
  cd app/backend
  python tests/phase_a_acceptance.py                        # 默认 3 轮
  python tests/phase_a_acceptance.py --rounds 1             # 快速 1 轮
  python tests/phase_a_acceptance.py --llm-config-id 5      # 指定 LLM 配置
  python tests/phase_a_acceptance.py --api http://127.0.0.1:5000  # 走生产 API

输出:
  tests/results/phase_a_acceptance/<timestamp>/
    report.md          — 验收报告
    cases/              — 每用例每轮 raw_llm_output + lint_result
    summary.json        — 汇总数据
"""

import argparse
import json as _json
import os
import sys
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ── 确保 backend 在 path 中 ──────────────────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import httpx

# ── Fixture 加载 ─────────────────────────────────────────────────────

FIXTURE_DIR = BACKEND_DIR / "tests" / "fixtures" / "static_review"


def _load_fixture(name: str) -> dict:
    path = FIXTURE_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"Fixture not found: {path}")
    return _json.loads(path.read_text(encoding="utf-8"))


# ── 15 黄金用例定义 ──────────────────────────────────────────────────
# 每个用例: {id, name, pack, expected} — expected 为人工判定模板


def _gen_evidence_id(run_id: str, section: str, seq: int) -> str:
    return f"pack:{run_id}:{section}:{seq:04d}"


def _make_param_fact(
    run_id: str, seq: int, schema_id: str, field: str, value: Any,
    label: str, ftype: str = "int", extra: Optional[dict] = None,
) -> dict:
    fact: dict[str, Any] = {
        "schema_id": schema_id,
        "field": field,
        "value": value,
        "type": ftype,
        "label": label,
    }
    if extra:
        fact.update(extra)
    return {
        "evidence_id": _gen_evidence_id(run_id, "param_sheet", seq),
        "section": "param_sheet",
        "target_path": f"param_sheet/{schema_id}/{field}",
        "fact": fact,
        "source_ref": {"table": "param_schemas", "schema_id": schema_id, "run_id": run_id},
        "truncated": False,
        "original_length": None,
    }


def _make_runtime_fact(run_id: str, seq: int, gpu_name: str, vram: int, backend: str = "cuda") -> dict:
    return {
        "evidence_id": _gen_evidence_id(run_id, "runtime_env", seq),
        "section": "runtime_env",
        "target_path": None,
        "fact": {
            "gpu_name": gpu_name,
            "vram_total_gb": vram,
            "backend": backend,
            "instance_profile": "desktop",
            "supports_quantized_model": True,
            "notes": "",
        },
        "source_ref": {"table": "gpu_configs", "run_id": run_id},
        "truncated": False,
        "original_length": None,
    }


def _make_run_meta_facts(run_id: str, status: str = "completed") -> list[dict]:
    return [
        {
            "evidence_id": _gen_evidence_id(run_id, "run_meta", 1),
            "section": "run_meta",
            "target_path": None,
            "fact": {"field": "run_id", "value": run_id},
            "source_ref": {"table": "workflow_runs", "run_id": run_id},
            "truncated": False, "original_length": None,
        },
        {
            "evidence_id": _gen_evidence_id(run_id, "run_meta", 2),
            "section": "run_meta",
            "target_path": None,
            "fact": {"field": "status", "value": status},
            "source_ref": {"table": "workflow_runs", "run_id": run_id},
            "truncated": False, "original_length": None,
        },
    ]


def _assemble_pack(
    run_id: str, param_facts: list[dict], runtime_facts: list[dict],
    node_chain: Optional[list[dict]] = None, truncated: bool = False,
) -> dict:
    """组装 InspectionContextPack dict。"""
    all_facts = _make_run_meta_facts(run_id) + param_facts + (node_chain or []) + runtime_facts

    evidence_index = {f["evidence_id"]: f for f in all_facts}
    target_index = {}
    for f in param_facts:
        if f.get("target_path"):
            target_index[f["target_path"]] = f["fact"]["value"]
    for nc in (node_chain or []):
        if nc.get("target_path"):
            target_index[nc["target_path"]] = nc.get("fact", {}).get("value")

    pack_json = _json.dumps({
        "run_id": run_id,
        "pack_mode": "standard",
        "evidence_ids": sorted(evidence_index.keys()),
        "target_keys": sorted(target_index.keys()),
    }, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    pack_hash = f"sha256:{__import__('hashlib').sha256(pack_json.encode()).hexdigest()}"

    return {
        "run_id": run_id, "pack_hash": pack_hash, "pack_mode": "standard",
        "truncated": truncated,
        "token_budget": {"max_chars": 32000, "p0_min_reserved_chars": 16000,
                         "p1_max_chars": 12000, "p2_max_chars": 4000},
        "run_meta": _make_run_meta_facts(run_id),
        "param_sheet": param_facts,
        "node_chain": node_chain or [],
        "physical_assets": [],
        "runtime_env": runtime_facts,
        "target_index": target_index,
        "evidence_index": evidence_index,
    }


def build_15_golden_cases() -> list[dict]:
    """构建 15 个黄金用例 (6 个来自现有 fixture + 9 个变体)。"""

    cases: list[dict] = []

    # ── 从现有 fixture 加载 4 个 pack ──
    healthy = _load_fixture("healthy_run_pack.json")
    invalid_param = _load_fixture("invalid_param_pack.json")
    resource_risk = _load_fixture("resource_risk_pack.json")
    chain_break = _load_fixture("chain_break_pack.json")

    # ── GC-01: G5 健康 run (零 proposal) ──
    cases.append({
        "id": "GC-01", "name": "G5 健康 run — 正常参数",
        "pack": healthy,
        "expected": {
            "should_have_findings": False,
            "max_allowed_severity": "P2",
            "description": "steps=28, cfg=7, 1024×1024, RTX 4090 24GB。不应有 P0/P1 级别发现。",
        },
    })

    # ── GC-02: G1 steps 越界 ──
    cases.append({
        "id": "GC-02", "name": "G1 steps 越界 — steps=150 > max=80",
        "pack": invalid_param,
        "expected": {
            "should_have_findings": True,
            "target_dimension": "param_validity",
            "target_field": "steps",
            "min_severity": "P0",
            "description": "steps=150 超出 max=80，应被 P0 param_validity 捕获。",
        },
    })

    # ── GC-03: G2 资源可行性 — 4K + 8GB VRAM ──
    cases.append({
        "id": "GC-03", "name": "G2 资源可行性 — 4096×4096 + 8GB VRAM",
        "pack": resource_risk,
        "expected": {
            "should_have_findings": True,
            "target_dimension": "resource_feasibility",
            "min_severity": "P0",
            "description": "4096×4096 + SDXL fp16 + 8GB VRAM 必然 OOM。",
        },
    })

    # ── GC-04: G3 chain_consistency — token 丢失 ──
    cases.append({
        "id": "GC-04", "name": "G3 chain_consistency — resolver token 末端丢失",
        "pack": chain_break,
        "expected": {
            "should_have_findings": True,
            "target_dimension": "chain_consistency",
            "description": "resolver 输出的角色 token 在末端 prompt 中缺失。",
        },
    })

    # ── GC-05: width 非 8 倍数 (G6) ──
    run_id = "run_gc05_w1023"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 28, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1023, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
    ]
    cases.append({
        "id": "GC-05", "name": "G6 width 非 8 倍数 — width=1023",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": True,
            "target_dimension": "param_validity",
            "target_field": "width",
            "description": "width=1023 非 8 倍数，应被检出。",
        },
    })

    # ── GC-06: height 非 8 倍数 ──
    run_id = "run_gc06_h1021"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 30, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.5, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1021, "Height", "int", {"min": 64, "max": 2048}),
    ]
    cases.append({
        "id": "GC-06", "name": "G6 height 非 8 倍数 — height=1021",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": True,
            "target_dimension": "param_validity",
            "target_field": "height",
            "description": "height=1021 非 8 倍数。",
        },
    })

    # ── GC-07: G7 高分辨率 + 极低 steps ──
    run_id = "run_gc07_highres_lowsteps"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 10, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 2048, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 2048, "Height", "int", {"min": 64, "max": 2048}),
    ]
    cases.append({
        "id": "GC-07", "name": "G7 高分辨率 + 极低 steps — 2048×2048, steps=10",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 3090", 24)]),
        "expected": {
            "should_have_findings": True,
            "target_dimension": "param_coherence",
            "description": "2048×2048 仅 10 steps，参数矛盾。",
        },
    })

    # ── GC-08: G8 batch_size 过高 + VRAM 低 ──
    run_id = "run_gc08_batch"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 25, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "batch_size", 8, "Batch Size", "int", {"min": 1, "max": 8}),
    ]
    cases.append({
        "id": "GC-08", "name": "G8 batch_size=8 + 8GB VRAM",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 3070", 8)]),
        "expected": {
            "should_have_findings": True,
            "target_dimension": "resource_feasibility",
            "description": "batch_size=8 FP16 1024×1024 可能超出 8GB VRAM。",
        },
    })

    # ── GC-09: G9 negative_prompt 冲突 ──
    run_id = "run_gc09_neg_conflict"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 28, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "prompt", "masterpiece, best quality, 1girl, beach, sunset, golden hour", "Positive Prompt", "text"),
        _make_param_fact(run_id, 6, "anima_base", "negative_prompt", "beach, ocean, water, sunset", "Negative Prompt", "text"),
    ]
    cases.append({
        "id": "GC-09", "name": "G9 negative_prompt 冲突 — neg 含 beach/sunset",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": True,
            "target_dimension": "param_coherence",
            "description": "positive 含 beach/sunset，negative 也含 beach/sunset，矛盾。",
        },
    })

    # ── GC-10: G10 sacred token 保留 ──
    run_id = "run_gc10_sacred"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 30, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "prompt", "masterpiece, best quality, 1girl, raiden shogun, [sacred_token_abc]", "Positive Prompt", "text"),
    ]
    cases.append({
        "id": "GC-10", "name": "G10 sacred token 保留 — prompt 含 [sacred_token_abc]",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": False,
            "max_allowed_severity": "P2",
            "description": "prompt 中有 sacred token，不应触发 chain_consistency 误报 (此 token 是有意保留的)。",
        },
    })

    # ── GC-11: G11 truncated pack — 低置信 finding ──
    run_id = "run_gc11_truncated"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 28, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        # 故意只放部分参数，设 truncated=true
    ]
    pack_gc11 = _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)], truncated=True)
    # 额外添加一个 truncated evidence fact
    pack_gc11["param_sheet"].append({
        "evidence_id": _gen_evidence_id(run_id, "param_sheet", 5),
        "section": "param_sheet",
        "target_path": "param_sheet/anima_base/model_select",
        "fact": {"schema_id": "anima_base", "field": "model_select", "value": "unknown_model_v3", "type": "text", "label": "Model"},
        "source_ref": {"table": "param_schemas", "schema_id": "anima_base", "run_id": run_id},
        "truncated": True, "original_length": 500,
    })
    pack_gc11["target_index"]["param_sheet/anima_base/model_select"] = "unknown_model_v3"
    pack_gc11["evidence_index"][_gen_evidence_id(run_id, "param_sheet", 5)] = pack_gc11["param_sheet"][-1]
    cases.append({
        "id": "GC-11", "name": "G11 truncated pack — evidence 截断, 应低置信",
        "pack": pack_gc11,
        "expected": {
            "should_have_findings": False,
            "description": "pack 信息截断，LLM 不应做强结论。如有 finding 必须低置信。",
        },
    })

    # ── GC-12: 混合问题 — steps 越界 + cfg 过高 + width 非 8 倍数 ──
    run_id = "run_gc12_multi"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 200, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 28.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1023, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "batch_size", 4, "Batch Size", "int", {"min": 1, "max": 8}),
    ]
    cases.append({
        "id": "GC-12", "name": "混合问题 — steps=200 + cfg=28 + width=1023 + batch=4 + 8GB VRAM",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 3070", 8)]),
        "expected": {
            "should_have_findings": True,
            "min_findings": 2,
            "description": "多个问题叠加，LLM 应检出至少 2 个 finding。",
        },
    })

    # ── GC-13: G4 intent_fidelity — 意图含"海边"但 prompt 无场景词 ──
    run_id = "run_gc13_intent"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 28, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "prompt", "masterpiece, best quality, 1girl, raiden shogun", "Positive Prompt", "text"),
        _make_param_fact(run_id, 6, "anima_base", "negative_prompt", "lowres, bad anatomy", "Negative Prompt", "text"),
    ]
    # 添加一个意图相关的 run_meta fact
    pack_gc13 = _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)])
    pack_gc13["run_meta"].append({
        "evidence_id": _gen_evidence_id(run_id, "run_meta", 3),
        "section": "run_meta",
        "target_path": None,
        "fact": {"field": "user_intent", "value": "海边日落的雷电将军同人插画"},
        "source_ref": {"table": "workflow_runs", "run_id": run_id},
        "truncated": False, "original_length": None,
    })
    pack_gc13["evidence_index"][_gen_evidence_id(run_id, "run_meta", 3)] = pack_gc13["run_meta"][-1]
    cases.append({
        "id": "GC-13", "name": "G4 intent_fidelity — 意图含'海边日落'但 prompt 无对应词",
        "pack": pack_gc13,
        "expected": {
            "should_have_findings": True,
            "target_dimension": "intent_fidelity",
            "description": "用户意图要海边日落，但 prompt 未包含 scene/lighting 关键词。",
        },
    })

    # ── GC-14: P2 级别 — seed=-1 建议固定 ──
    run_id = "run_gc14_p2"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 28, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.0, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1024, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 1024, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "seed", -1, "Seed", "int", {"min": -1, "max": 999999999}),
    ]
    cases.append({
        "id": "GC-14", "name": "P2 建议 — seed=-1, 建议固定 seed",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": False,
            "max_allowed_severity": "P2",
            "description": "seed=-1 是合法的，但 LLM 可能给出 P2 建议。不应有 P0/P1。",
        },
    })

    # ── GC-15: 第二个健康 run 变体 (检查稳定性) ──
    run_id = "run_gc15_healthy2"
    param_facts = [
        _make_param_fact(run_id, 1, "anima_base", "steps", 35, "Sampling Steps", "int", {"min": 1, "max": 80}),
        _make_param_fact(run_id, 2, "anima_base", "cfg", 7.5, "CFG Scale", "float", {"min": 1.0, "max": 30.0}),
        _make_param_fact(run_id, 3, "anima_base", "width", 1216, "Width", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 4, "anima_base", "height", 832, "Height", "int", {"min": 64, "max": 2048}),
        _make_param_fact(run_id, 5, "anima_base", "prompt", "masterpiece, best quality, 1girl, cyberpunk city, neon lights, rain", "Positive Prompt", "text"),
        _make_param_fact(run_id, 6, "anima_base", "negative_prompt", "lowres, bad anatomy, bad hands, blurry", "Negative Prompt", "text"),
    ]
    cases.append({
        "id": "GC-15", "name": "G5 健康 run 变体 — 1216×832, steps=35",
        "pack": _assemble_pack(run_id, param_facts, [_make_runtime_fact(run_id, 1, "RTX 4090", 24)]),
        "expected": {
            "should_have_findings": False,
            "max_allowed_severity": "P2",
            "description": "正常参数，不应有 P0/P1 发现。",
        },
    })

    return cases


# ── LLM 调用 ─────────────────────────────────────────────────────────

def _load_prompt() -> str:
    prompt_path = BACKEND_DIR.parent / "plugins" / "functional" / "pipeline_static_reviewer" / "prompt.md"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return "You are an L-Port static review agent. Output ReviewProposalIR JSON."


def call_llm(
    system_prompt: str,
    user_prompt: str,
    llm_config: dict,
    timeout_sec: int = 120,
) -> tuple[dict, dict]:
    """调用 LLM API，返回 (parsed_json, metadata)。"""
    api_key = (llm_config.get("api_key") or "").strip()
    base_url = (llm_config.get("base_url") or "").strip().rstrip("/")
    model = (llm_config.get("model_name") or "").strip()
    provider = (llm_config.get("provider") or "").strip()

    if not base_url:
        raise RuntimeError("LLM config has no base_url")

    t_start = time.time()

    if provider in ("ollama",):
        api_url = f"{base_url}/api/chat"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.2},
        }
        headers = {"Content-Type": "application/json"}
    else:
        if not base_url.endswith("/v1"):
            base_url = f"{base_url}/v1"
        api_url = f"{base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 4096,
            "response_format": {"type": "json_object"},
        }
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

    timeout = httpx.Timeout(connect=15.0, read=float(timeout_sec), write=60.0)
    with httpx.Client(timeout=timeout, verify=False) as client:
        resp = client.post(api_url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    t_end = time.time()
    duration_ms = int((t_end - t_start) * 1000)

    # 提取 content
    if provider in ("ollama",):
        content = data.get("message", {}).get("content", "")
    else:
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

    metadata = {
        "model": model,
        "provider": provider,
        "base_url": base_url,
        "duration_ms": duration_ms,
        "raw_tokens": data.get("usage", {}),
    }

    text = content.strip()

    # 尝试解析 JSON
    try:
        return _json.loads(text), metadata
    except _json.JSONDecodeError:
        pass

    # 移除 markdown fence
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
        try:
            return _json.loads(text), metadata
        except _json.JSONDecodeError:
            pass

    return {"raw_text": content}, metadata


# ── Linter 集成 ──────────────────────────────────────────────────────

def run_linter(raw_output: dict, pack: dict) -> dict:
    """运行 ProposalLinter，返回结果 dict。"""
    try:
        from src.schemas.static_review_ir import InspectionContextPack, ReviewProposalIR
        from src.services.proposal_linter import ProposalLinter

        context_pack = InspectionContextPack(**pack)
        linter = ProposalLinter()
        result = linter.lint(raw_output, context_pack)

        return {
            "ok": result.ok,
            "failures": [f.to_dict() for f in result.failures] if result.failures else [],
        }
    except Exception as e:
        return {"ok": False, "failures": [{"code": "LINTER_ERROR", "message": str(e)}]}


# ── 单用例评估 ──────────────────────────────────────────────────────

def evaluate_case(
    case: dict,
    llm_config: dict,
    round_idx: int,
    system_prompt: str,
) -> dict:
    """对单个黄金用例执行一轮评估。"""
    pack = case["pack"]

    # 构建 user_prompt (模拟 StaticReviewService._serialize_pack_for_llm)
    pack_for_llm = {
        "run_id": pack["run_id"],
        "pack_hash": pack["pack_hash"],
        "pack_mode": pack.get("pack_mode", "standard"),
        "truncated": pack.get("truncated", False),
        "token_budget": pack.get("token_budget", {}),
    }
    for section in ("run_meta", "param_sheet", "node_chain", "physical_assets", "runtime_env"):
        pack_for_llm[section] = pack.get(section, [])
    pack_for_llm["target_index"] = pack.get("target_index", {})
    pack_for_llm["evidence_ids"] = sorted(pack.get("evidence_index", {}).keys())

    user_prompt = (
        "请审查以下 InspectionContextPack：\n\n"
        f"{_json.dumps(pack_for_llm, ensure_ascii=False, indent=2)}\n\n"
        "请输出符合 ReviewProposalIR 格式的 JSON。只输出 JSON，不要 markdown 代码块。"
    )

    try:
        raw_output, llm_meta = call_llm(system_prompt, user_prompt, llm_config)
        lint_result = run_linter(raw_output, pack)
    except Exception as e:
        raw_output = {"error": str(e)}
        llm_meta = {"error": str(e)}
        lint_result = {"ok": False, "failures": [{"code": "CALL_ERROR", "message": str(e)}]}

    # 提取 finding 摘要
    findings_summary = []
    if isinstance(raw_output, dict) and raw_output.get("findings"):
        for f in raw_output.get("findings", []):
            findings_summary.append({
                "finding_id": f.get("finding_id", "?"),
                "severity": f.get("severity", "?"),
                "dimension": f.get("dimension", "?"),
                "claim": f.get("claim", "")[:120],
            })

    proposals_count = len(raw_output.get("proposals", [])) if isinstance(raw_output, dict) else 0

    return {
        "case_id": case["id"],
        "round": round_idx + 1,
        "linter_ok": lint_result["ok"],
        "linter_failures": lint_result["failures"],
        "findings_summary": findings_summary,
        "proposals_count": proposals_count,
        "llm_metadata": llm_meta,
        "raw_llm_output": raw_output,
        "duration_ms": llm_meta.get("duration_ms", 0),
    }


# ── 验收报告生成 ─────────────────────────────────────────────────────

def _pct(n: int, d: int) -> str:
    if d == 0:
        return "N/A"
    return f"{n / d * 100:.1f}%"


def _fail_codes(results: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in results:
        for f in r.get("linter_failures", []):
            code = f.get("code", "UNKNOWN")
            counts[code] = counts.get(code, 0) + 1
    return counts


def generate_report(
    cases: list[dict],
    all_results: list[list[dict]],  # [case_idx][round_idx]
    llm_config: dict,
    output_dir: Path,
    rounds: int,
) -> str:
    """生成 Markdown 验收报告。"""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    total_runs = len(cases) * rounds
    linter_pass = sum(
        1 for cr in all_results for r in cr if r["linter_ok"]
    )
    linter_fail = total_runs - linter_pass

    lines: list[str] = []
    lines.append(f"# Phase A 补考 1: 真实 LLM 端到端验收报告")
    lines.append(f"")
    lines.append(f"**生成时间**: {now}")
    lines.append(f"**模型**: {llm_config.get('model_name', '?')}")
    lines.append(f"**Provider**: {llm_config.get('provider', 'openai-compatible')}")
    lines.append(f"**Base URL**: {llm_config.get('base_url', '?')}")
    lines.append(f"**Golden Cases**: {len(cases)}")
    lines.append(f"**每用例轮次**: {rounds}")
    lines.append(f"**总运行次数**: {total_runs}")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 1. 总览")
    lines.append(f"")
    lines.append(f"| 指标 | 值 | 阈值 | 判定 |")
    lines.append(f"|------|----|------|------|")
    pass_rate = linter_pass / total_runs if total_runs > 0 else 0
    lines.append(f"| 首轮 linter 通过率 | {_pct(linter_pass, total_runs)} | ≥ 80% | {'✅ 通过' if pass_rate >= 0.8 else '❌ 未通过'} |")
    lines.append(f"| Linter 通过次数 | {linter_pass} / {total_runs} | — | — |")
    lines.append(f"| Linter 失败次数 | {linter_fail} / {total_runs} | — | — |")
    lines.append(f"")

    # 失败规则码分布
    fc = _fail_codes([r for cr in all_results for r in cr])
    if fc:
        lines.append(f"### 失败规则码分布")
        lines.append(f"")
        lines.append(f"| 规则码 | 次数 |")
        lines.append(f"|--------|------|")
        for code, count in sorted(fc.items(), key=lambda x: -x[1]):
            lines.append(f"| {code} | {count} |")
        lines.append(f"")

    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 2. 逐用例详情")
    lines.append(f"")

    for ci, case in enumerate(cases):
        case_results = all_results[ci]
        case_pass = sum(1 for r in case_results if r["linter_ok"])
        case_pass_rate = case_pass / len(case_results) if case_results else 0

        expected = case.get("expected", {})
        lines.append(f"### {case['id']}: {case['name']}")
        lines.append(f"")
        lines.append(f"- **预期**: {expected.get('description', '—')}")
        lines.append(f"- **Linter 通过率**: {case_pass}/{len(case_results)} ({_pct(case_pass, len(case_results))})")
        lines.append(f"")

        # 每轮详情
        for r in case_results:
            status_icon = "✅" if r["linter_ok"] else "❌"
            lines.append(f"**轮次 {r['round']}** {status_icon} — {r['proposals_count']} proposals, {r['duration_ms']}ms")
            if r["linter_failures"]:
                for f in r["linter_failures"]:
                    lines.append(f"  - 失败: `{f.get('code')}` — {f.get('message', '')[:100]}")
            if r["findings_summary"]:
                for f in r["findings_summary"]:
                    lines.append(f"  - {f['severity']} {f['dimension']}: {f['claim']}")
            if not r["linter_failures"] and not r["findings_summary"]:
                lines.append(f"  - 无发现 (健康 run)")

        # G5 特殊检查
        if "G5" in case["name"]:
            has_p0p1 = any(
                any(f.get("severity") in ("P0", "P1") for f in r["findings_summary"])
                for r in case_results if r["linter_ok"]
            )
            lines.append(f"")
            lines.append(f"- **G5 零 proposal 检查**: {'⚠️ 产生 P0/P1 发现' if has_p0p1 else '✅ 无 P0/P1 发现'}")

        lines.append(f"")

    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 3. Token 用量统计")
    lines.append(f"")

    total_prompt_tokens = 0
    total_completion_tokens = 0
    for cr in all_results:
        for r in cr:
            usage = r.get("llm_metadata", {}).get("raw_tokens", {})
            total_prompt_tokens += usage.get("prompt_tokens", 0)
            total_completion_tokens += usage.get("completion_tokens", 0)

    lines.append(f"| 指标 | 值 |")
    lines.append(f"|------|----|")
    lines.append(f"| 总 Prompt Tokens | {total_prompt_tokens} |")
    lines.append(f"| 总 Completion Tokens | {total_completion_tokens} |")
    lines.append(f"| 总 Tokens | {total_prompt_tokens + total_completion_tokens} |")
    lines.append(f"| 平均每轮 Duration | {sum(r['duration_ms'] for cr in all_results for r in cr) // max(1, total_runs)}ms |")
    lines.append(f"")

    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 4. 命中对照 (人工复核用)")
    lines.append(f"")
    lines.append(f"| 用例 | 预期维度 | 实际首轮最高 Severity Finding | 命中? | 备注 |")
    lines.append(f"|------|---------|------------------------------|-------|------|")

    for ci, case in enumerate(cases):
        expected = case.get("expected", {})
        target_dim = expected.get("target_dimension", "—")
        first_results = all_results[ci][0] if all_results[ci] else {}
        findings = first_results.get("findings_summary", [])
        top_finding = findings[0] if findings else None
        top_dim = top_finding.get("dimension", "—") if top_finding else "(无发现)"
        top_sev = top_finding.get("severity", "—") if top_finding else "—"
        expected_should_have = expected.get("should_have_findings", False)
        actually_has = bool(top_finding)

        if expected_should_have and actually_has:
            match = "✅" if (target_dim == "—" or target_dim == top_dim) else "⚠️ 维度不匹配"
        elif expected_should_have and not actually_has:
            match = "❌ 漏报"
        elif not expected_should_have and actually_has:
            match = "⚠️ 多报"
        else:
            match = "✅"

        lines.append(f"| {case['id']} | {target_dim} | {top_sev} {top_dim} | {match} | |")

    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## 5. 补考结论")
    lines.append(f"")
    lines.append(f"**不写裁决语。** 以上为原始数据。架构侧根据阈值自行判断。")
    lines.append(f"")
    lines.append(f"- 首轮 linter 通过率: {_pct(linter_pass, total_runs)}")
    lines.append(f"- G5 健康 run 零 proposal 检查: 见 GC-01/GC-15 详情")
    lines.append(f"- ReviewLintFailure 真实样本数: {linter_fail}")
    lines.append(f"- 命中率/漏报/多报: 见 §4 表格 (人工复核后填入)")
    lines.append(f"")

    return "\n".join(lines)


# ── API 模式 ─────────────────────────────────────────────────────────

def call_via_api(base_url: str, pack: dict, timeout_sec: int = 120) -> dict:
    """通过生产 API 端点发起审查。注意: 需要后端运行且有对应 run_id 的 WorkflowRun 记录。"""
    api_url = f"{base_url.rstrip('/')}/api/reviews/static/"
    resp = httpx.post(
        api_url,
        json={"run_id": pack["run_id"], "pack_mode": "standard"},
        timeout=float(timeout_sec),
        verify=False,
    )
    return resp.json()


# ── Main ────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Phase A 补考 1: 真实 LLM 端到端验收")
    parser.add_argument("--rounds", type=int, default=3, help="每用例运行轮数 (默认 3)")
    parser.add_argument("--llm-config-id", type=int, default=None, help="LLM 配置 ID (默认自动选择 is_active)")
    parser.add_argument("--api", type=str, default=None, help="后端 API 地址 (如 http://127.0.0.1:5000)，不传则直调 LLM")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录 (默认 tests/results/phase_a_acceptance/<timestamp>)")
    parser.add_argument("--case-ids", type=str, default=None, help="仅运行指定用例 (逗号分隔, 如 GC-01,GC-02)")
    parser.add_argument("--timeout", type=int, default=120, help="LLM 超时秒数")
    args = parser.parse_args()

    # ── 准备输出目录 ──
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.output_dir:
        output_dir = Path(args.output_dir)
    else:
        output_dir = BACKEND_DIR / "tests" / "results" / "phase_a_acceptance" / timestamp
    cases_dir = output_dir / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)

    # ── 加载 LLM 配置 ──
    from src.core.config import Config
    from src.models.config_model import LLMConfig
    from src.core.extensions import db as _db
    from src.app import create_app

    app = create_app()
    with app.app_context():
        if args.llm_config_id:
            llm_config_record = _db.session.get(LLMConfig, args.llm_config_id)
        else:
            llm_config_record = LLMConfig.query.filter_by(is_active=True).first()
        if not llm_config_record:
            llm_config_record = LLMConfig.query.first()
        if not llm_config_record:
            print("❌ 没有可用的 LLM 配置。请在数据库中配置 LLMConfig。")
            sys.exit(1)

        llm_config = {
            "api_key": llm_config_record.api_key or "",
            "base_url": llm_config_record.base_url or "",
            "model_name": llm_config_record.model_name or "",
            "provider": getattr(llm_config_record, "provider", "") or "",
        }

        print(f"📡 LLM 配置: model={llm_config['model_name']}, provider={llm_config.get('provider','openai')}, base_url={llm_config['base_url']}")
        print(f"📦 输出目录: {output_dir}")
        print()

    # ── 构建 Golden Cases ──
    all_cases = build_15_golden_cases()
    if args.case_ids:
        selected = set(args.case_ids.split(","))
        cases = [c for c in all_cases if c["id"] in selected]
        print(f"🎯 筛选用例: {[c['id'] for c in cases]}")
    else:
        cases = all_cases
    print(f"📋 Golden Cases: {len(cases)} 个, 每用例 {args.rounds} 轮 → 共 {len(cases) * args.rounds} 次 LLM 调用")
    print()

    system_prompt = _load_prompt()
    print(f"📝 System Prompt 长度: {len(system_prompt)} chars")
    print()

    # ── 逐用例执行 ──
    all_results: list[list[dict]] = []

    for ci, case in enumerate(cases):
        case_results: list[dict] = []
        print(f"[{case['id']}] {case['name']}")
        print(f"  预期: {case['expected'].get('description', '—')[:100]}")

        for ri in range(args.rounds):
            print(f"  轮次 {ri + 1}/{args.rounds}...", end=" ", flush=True)
            t0 = time.time()

            if args.api:
                # API 模式 — 需要后端运行
                try:
                    api_resp = call_via_api(args.api, case["pack"], args.timeout)
                    # API 返回格式: {message: "success", data: {...}}
                    data = api_resp.get("data", api_resp)
                    result = {
                        "case_id": case["id"],
                        "round": ri + 1,
                        "linter_ok": data.get("status") == "reviewed",
                        "linter_failures": data.get("lint_failures", []),
                        "findings_summary": data.get("findings", []),
                        "proposals_count": len(data.get("proposals", [])),
                        "llm_metadata": {"api_mode": True},
                        "raw_llm_output": data,
                        "duration_ms": int((time.time() - t0) * 1000),
                    }
                except Exception as e:
                    result = {
                        "case_id": case["id"], "round": ri + 1,
                        "linter_ok": False,
                        "linter_failures": [{"code": "API_ERROR", "message": str(e)}],
                        "findings_summary": [], "proposals_count": 0,
                        "llm_metadata": {"api_mode": True, "error": str(e)},
                        "raw_llm_output": {"error": str(e)},
                        "duration_ms": int((time.time() - t0) * 1000),
                    }
            else:
                # 直调 LLM 模式
                result = evaluate_case(case, llm_config, ri, system_prompt)

            case_results.append(result)
            ok_str = "✅" if result["linter_ok"] else "❌"
            print(f"{ok_str} {result['proposals_count']} proposals, {result['duration_ms']}ms")

        # 保存单用例结果
        case_file = cases_dir / f"{case['id']}.json"
        case_file.write_text(_json.dumps({
            "case": {"id": case["id"], "name": case["name"], "expected": case["expected"]},
            "pack_hash": case["pack"]["pack_hash"],
            "results": case_results,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        all_results.append(case_results)
        print()

    # ── 生成报告 ──
    report_md = generate_report(cases, all_results, llm_config, output_dir, args.rounds)
    report_path = output_dir / "report.md"
    report_path.write_text(report_md, encoding="utf-8")
    print(f"📄 验收报告: {report_path}")

    # 汇总 JSON
    summary = {
        "timestamp": timestamp,
        "llm_config": {k: v for k, v in llm_config.items() if k != "api_key"},
        "total_cases": len(cases),
        "rounds_per_case": args.rounds,
        "total_runs": len(cases) * args.rounds,
        "linter_pass": sum(1 for cr in all_results for r in cr if r["linter_ok"]),
        "linter_fail": sum(1 for cr in all_results for r in cr if not r["linter_ok"]),
        "fail_codes": _fail_codes([r for cr in all_results for r in cr]),
        "per_case": [
            {
                "id": cases[ci]["id"],
                "name": cases[ci]["name"],
                "pass_rate": _pct(
                    sum(1 for r in all_results[ci] if r["linter_ok"]),
                    len(all_results[ci]),
                ),
            }
            for ci in range(len(cases))
        ],
    }
    summary_path = output_dir / "summary.json"
    summary_path.write_text(_json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"📊 汇总: {summary_path}")

    # 终端输出关键指标
    print()
    print("=" * 60)
    print(f"首轮 linter 通过率: {_pct(summary['linter_pass'], summary['total_runs'])}")
    print(f"通过/失败: {summary['linter_pass']}/{summary['linter_fail']}")
    if summary["fail_codes"]:
        print("失败规则码:")
        for code, n in sorted(summary["fail_codes"].items(), key=lambda x: -x[1]):
            print(f"  {code}: {n}")
    print("=" * 60)


if __name__ == "__main__":
    main()
