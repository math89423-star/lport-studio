"""Full-Chain E2E — Step-by-step (one node at a time).

Usage:
    cd <仓库根>
    set PYTHONPATH=app/backend
    python app/plugins/functional/visual_blueprint_system/_integration_tests/run_full_chain_e2e.py "你的中文意图"

Each node is called independently. Output is validated before proceeding.
Every record includes llm_call audit (endpoint/model/skill_file).
"""
import asyncio, json, sys, time, logging, uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
for _p in [
    _PROJECT_ROOT,
    _PROJECT_ROOT / "app" / "backend",
    _PROJECT_ROOT / "app" / "backend" / "src",
    _PROJECT_ROOT / "app" / "plugins",
    _PROJECT_ROOT / "app" / "plugins" / "functional",
]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_OUTPUT_DIR = Path(__file__).parent / "outputs"
_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
_logger = logging.getLogger("e2e_stepwise")

# ── LLM configs ──
LLM_BASE = {"api_key": "not-used", "base_url": "http://192.168.0.103:8080",
            "model": "model-instruct.gguf", "provider": "llama"}
LLM0I_CFG = {**LLM_BASE, "token_budget_cap": 10240,
            "repeat_penalty": 1.15}   # §3: 8B repetition loop guard (decoding-level)
NODE_CFG = {**LLM_BASE, "token_budget_cap": 16384,
            "repeat_penalty": 1.10}   # mild guard for other LLM nodes


# ═══════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════

def parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        lines = t.split("\n")
        t = "\n".join(lines[1:])
        if "```" in t:
            t = t.rsplit("```", 1)[0]
        t = t.strip()
    try:
        decoder = json.JSONDecoder()
        result, _ = decoder.raw_decode(t)
        return {"ok": True, "data": result}
    except (json.JSONDecodeError, ValueError) as e:
        return {"ok": False, "data": None, "error": str(e)}


def new_rec(node_id: str, node_type: str, run_id: str,
            model: str = "", profile: str = "vanilla_sdxl") -> dict:
    return {
        "run_id": run_id, "node_id": node_id, "node_type": node_type,
        "model": model, "checkpoint_profile": profile,
        "input": {}, "raw_output": "", "parsed_output": {},
        "schema_validation": {"json_parse_success": True,
                              "strict_schema_validation_success": True,
                              "schema_errors": []},
        "adaptation_or_repair": {"format_adaptation_actions": [],
                                 "semantic_repair_actions": [],
                                 "bucket_correction_actions": []},
        "diagnostics": {}, "elapsed_seconds": 0.0,
        "llm_call": {"called": False, "endpoint": "", "model": "",
                     "provider": "", "skill_file": "", "skill_name": "",
                     "system_prompt_chars": 0},
        "concept_trace": {"upstream_node": "", "upstream_concepts_in_count": 0,
                          "concepts_in": [], "concepts_out": [],
                          "lost": [], "added": [], "modified": [],
                          "loss_count": 0, "addition_count": 0, "modification_count": 0,
                          "version": "v2", "detailed_traces": []},
        "core_concept_overflow": False,
    }


def mark_llm(rec: dict, cfg: dict, skill_name: str, skill_path: str, sys_chars: int):
    rec["llm_call"] = {
        "called": True,
        "endpoint": cfg.get("base_url", ""),
        "model": cfg.get("model", ""),
        "provider": cfg.get("provider", ""),
        "skill_file": skill_path,
        "skill_name": skill_name,
        "system_prompt_chars": sys_chars,
    }


# ═══════════════════════════════════════════════════════════════
# Token budget helpers — §2 de-bloat (NODE4_TOKEN_BUDGET_COMMAND.md)
# ═══════════════════════════════════════════════════════════════

# Fields TagReviewIR actually needs for accept/reject/miss classification.
# Everything else is retrieval trace / internal stats — redundant for the LLM.
_TAG_ESSENTIAL_FIELDS = ["en", "zh_gloss", "category", "is_canonical", "confidence", "source_dimension"]


def _slim_tag(tag: dict) -> dict:
    """Keep only essential fields for TagReviewIR classification.
    Drops: aliases, synonyms, scores, embedding_text, retrieval trace, _explain, etc.
    Typical: 900 chars → ~150 chars per tag (~83% reduction).
    """
    slim = {}
    for k in _TAG_ESSENTIAL_FIELDS:
        v = tag.get(k)
        if v is not None:
            slim[k] = v
    # zh_gloss may be long; truncate to first sentence or ~80 chars
    gloss = slim.get("zh_gloss", "")
    if isinstance(gloss, str) and len(gloss) > 80:
        slim["zh_gloss"] = gloss[:80] + "…"
    return slim


def _slim_key_concept(kc: dict) -> dict:
    """Trim evidence field to ~60 chars max. Keep all other fields intact."""
    kc = dict(kc)  # shallow copy
    evidence = kc.get("evidence", "")
    if isinstance(evidence, str) and len(evidence) > 60:
        kc["evidence"] = evidence[:60] + "…"
    return kc


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~1 token per 3 chars for mixed CN/EN/JSON."""
    return max(1, len(text) // 3)


# ═══════════════════════════════════════════════════
# Node 1: intent_blueprint (LLM-0I)
# ═══════════════════════════════════════════════════

async def node1(run_id: str, raw_intent: str) -> dict:
    rec = new_rec("intent_blueprint", "llm", run_id, model="model-instruct.gguf")
    t0 = time.time()
    rec["input"] = {"raw_intent": raw_intent, "language": "zh"}

    from functional.common.llm.llm_client import LLMClient
    from visual_blueprint_system.intent_blueprint.core.skill_loader import SkillLoader

    loader = SkillLoader()
    skill_path = loader.resolve_skill_file("intent_core", "zh", tier="lite")
    if not skill_path:
        skill_path = loader.resolve_skill_file("intent_core", "zh")
    system = loader.read_text_cached(skill_path) if skill_path else None
    if not system:
        rec["diagnostics"]["error"] = "skill not found"
        rec["elapsed_seconds"] = time.time() - t0
        return rec

    mark_llm(rec, LLM0I_CFG, "intent_core.zh", str(skill_path.relative_to(loader.skill_root())), len(system))

    llm = LLMClient()
    user = f"请分析以下创作意图，输出 VisualBlueprintIR JSON：\n\n{raw_intent}"
    resp = await llm.chat(system, user, llm_config=LLM0I_CFG, tools=None, tool_executor=None)
    raw = resp.get("content", "") if isinstance(resp, dict) else str(resp)
    rec["raw_output"] = raw

    # ── v1.3: Route through build_ir() (production path) to ensure concept_layer injection ──
    from visual_blueprint_system.intent_blueprint.core.blueprint_builder import build_ir
    try:
        ir = build_ir(raw, task_mode="general", language="zh")
        data = ir.model_dump()
        rec["schema_validation"]["json_parse_success"] = True
        rec["schema_validation"]["strict_schema_validation_success"] = True
    except Exception as e:
        # Fallback: parse raw JSON if build_ir fails
        parsed = parse_json(raw)
        rec["schema_validation"]["json_parse_success"] = parsed["ok"]
        if parsed["ok"]:
            data = parsed["data"]
            # Adapt director_notes: string → dict
            dn = data.get("dimension_narratives", {})
            if isinstance(dn, dict) and isinstance(dn.get("director_notes"), str):
                dn["director_notes"] = {"cn": dn["director_notes"], "en": ""}
            try:
                from visual_blueprint_system.intent_blueprint.schemas import VisualBlueprintIR
                VisualBlueprintIR.model_validate(data)
            except Exception as ve:
                rec["schema_validation"]["strict_schema_validation_success"] = False
                rec["schema_validation"]["schema_errors"].append(str(ve)[:500])
        else:
            rec["schema_validation"]["schema_errors"].append(parsed.get("error", ""))
            rec["schema_validation"]["strict_schema_validation_success"] = False
            data = {}
        rec["schema_validation"]["schema_errors"].append(f"build_ir fallback: {str(e)[:200]}")

    rec["parsed_output"] = data
    kcs = data.get("key_concepts", []) or []
    dn = data.get("dimension_narratives", {})
    rec["diagnostics"] = {"raw_len": len(raw), "key_concepts_count": len(kcs),
                          "has_director_notes": bool(dn.get("director_notes") if isinstance(dn, dict) else False)}
    # Concept trace: origin + detailed per-concept traces
    rec["concept_trace"]["upstream_node"] = "raw_intent"
    rec["concept_trace"]["concepts_out"] = [kc.get("concept_id", f"kc_{i:03d}") for i, kc in enumerate(kcs)]
    rec["concept_trace"]["detailed_traces"] = [
        {
            "concept_id": kc.get("concept_id", f"kc_{i:03d}"),
            "text_cn": kc.get("text_cn", ""),
            "concept_layer": kc.get("concept_layer", "hard_visual"),
            "source": kc.get("source", ""),
            "importance": kc.get("importance", ""),
            "routes": [{"node": "intent_blueprint", "status": "created",
                       "details": {"must_cover": kc.get("must_cover", False)}}],
            "lost_at_node": None,
            "loss_reason": None,
        }
        for i, kc in enumerate(kcs)
    ]

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 2: blueprint_sanitizer (deterministic)
# ═══════════════════════════════════════════════════

def node2(run_id: str, blueprint: dict) -> dict:
    rec = new_rec("blueprint_sanitizer", "deterministic", run_id)
    t0 = time.time()
    kcs = blueprint.get("key_concepts", [])
    rec["input"] = {"blueprint_keys": list(blueprint.keys()) if blueprint else [],
                    "key_concepts_count": len(kcs)}
    rec["concept_trace"]["upstream_node"] = "intent_blueprint"
    rec["concept_trace"]["upstream_concepts_in_count"] = len(kcs)
    rec["concept_trace"]["concepts_in"] = [kc.get("concept_id", "?") for kc in kcs]

    before = json.dumps(blueprint, ensure_ascii=False, default=str)
    try:
        from visual_blueprint_system.blueprint_sanitizer.core.sanitizer import SanitizerEngine
        engine = SanitizerEngine()
        cleaned, report = engine.sanitize(blueprint)
        rec["parsed_output"] = cleaned if isinstance(cleaned, dict) else {}
        after = json.dumps(cleaned, ensure_ascii=False, default=str)
        actions = report.get("actions", [])
        rec["diagnostics"] = {
            "rules_run": report.get("rules_run", []),
            "total_actions": len(actions),
            "changed": before != after,
            "actions": [
                {
                    "rule": a.get("rule", ""),
                    "target": a.get("target", ""),
                    "removed": a.get("removed", []),
                    "reason": a.get("reason", ""),
                }
                for a in actions
            ],
        }
        # Surface sanitizer actions as format_adaptation for audit trace
        rec["adaptation_or_repair"]["format_adaptation_actions"] = [
            f"[{a['rule']}] {a['target']}: removed {a['removed']} — {a['reason']}"
            for a in actions
        ]
        # Pass-through trace
        rec["concept_trace"]["concepts_out"] = [kc.get("concept_id", "?") for kc in kcs]
    except Exception as e:
        rec["parsed_output"] = blueprint
        rec["diagnostics"] = {"error": str(e)[:200], "passthrough": True}
        rec["concept_trace"]["concepts_out"] = [kc.get("concept_id", "?") for kc in kcs]

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 3: blueprint_critic (LLM)
# ═══════════════════════════════════════════════════

async def node3(run_id: str, blueprint: dict) -> dict:
    """Node 3: blueprint_critic (LLM) — v2.0 critique_only.

    Critic outputs a short critique (issue list), NOT a full rewritten blueprint.
    This is REPAIR_V1 critic-B: the critic audits blueprint structure quality
    without the cost of regenerating the entire IR.
    """
    rec = new_rec("blueprint_critic", "llm", run_id, model="model-instruct.gguf")
    t0 = time.time()
    kcs = blueprint.get("key_concepts", [])
    rec["input"] = {"blueprint_keys": list(blueprint.keys()) if blueprint else [],
                    "key_concepts_count": len(kcs)}
    rec["concept_trace"]["upstream_node"] = "blueprint_sanitizer"
    rec["concept_trace"]["upstream_concepts_in_count"] = len(kcs)
    rec["concept_trace"]["concepts_in"] = [kc.get("concept_id", "?") for kc in kcs]

    from functional.common.llm.llm_client import LLMClient
    from visual_blueprint_system.blueprint_critic.core.skill_loader import SkillLoader
    from visual_blueprint_system.blueprint_critic.core.critic_builder import (
        build_critic_output, run_deterministic_pre_scan,
    )

    loader = SkillLoader()
    skill_path = loader.resolve_skill_file("critic_core", "zh")
    system = loader.read_text_cached(skill_path) if skill_path else None
    if not system:
        rec["diagnostics"]["error"] = "critic skill not found — passthrough"
        rec["parsed_output"] = blueprint
        rec["elapsed_seconds"] = round(time.time() - t0, 3)
        return rec

    mark_llm(rec, NODE_CFG, "critic_core.zh", str(skill_path.relative_to(loader.skill_root())), len(system))

    llm = LLMClient()
    # v2.0 critique_only: only send the fields critic actually checks
    # (key_concepts + panoramic_narrative.cn), not the full 13K blueprint.
    _critique_input = {
        "meta": {
            "source_type": blueprint.get("meta", {}).get("source_type", ""),
            "task_mode": blueprint.get("meta", {}).get("task_mode", ""),
        },
        "panoramic_narrative_cn": (
            blueprint.get("panoramic_narrative", {}).get("cn", "") if isinstance(blueprint.get("panoramic_narrative"), dict) else ""
        ),
        "key_concepts": blueprint.get("key_concepts", []),
    }
    user = f"请审查以下 VisualBlueprintIR 的结构质量：\n\n{json.dumps(_critique_input, ensure_ascii=False, indent=2)}"
    resp = await llm.chat(system, user, llm_config=NODE_CFG, tools=None, tool_executor=None)
    raw = resp.get("content", "") if isinstance(resp, dict) else str(resp)
    rec["raw_output"] = raw

    # ── Deterministic pre-scan: catch illegal dims, layer violations ──
    # These are 100% rule-based — no LLM judgment needed.
    # The 8B model often misses them (defaults to "all good"), so we scan first.
    _det_issues = run_deterministic_pre_scan(kcs)
    _det_found = len(_det_issues) > 0
    _logger.info("[node3] Deterministic pre-scan: %d issues found", len(_det_issues))

    # v2.0 critique_only: build_critic_output always returns (original_ir, critique_dict)
    # The critic does NOT modify the blueprint — critique is diagnostic-only.
    try:
        _passthrough_ir, critique = build_critic_output(raw, blueprint)
        rec["parsed_output"] = _passthrough_ir  # always the original blueprint (unchanged)
    except Exception as e:
        critique = {
            "total_issues": 0, "pass_audit": False,
            "pass_audit_reason": "exception",
            "issues": [], "summary": f"critic exception: {str(e)[:200]}",
            "errors": [str(e)[:200]], "_valid": False,
        }
        rec["parsed_output"] = blueprint

    # ── Merge deterministic issues into LLM critique ──
    # Dedup by concept_id + issue_type — deterministic scan is ground truth for rule-based checks.
    _llm_issues = critique.get("issues", [])
    _llm_keys = {(iss.get("concept_id",""), iss.get("type","")) for iss in _llm_issues}
    for _di in _det_issues:
        _di_key = (_di.get("concept_id",""), _di.get("type",""))
        if _di_key not in _llm_keys:
            _llm_issues.append(_di)
    critique["issues"] = _llm_issues
    critique["total_issues"] = len(_llm_issues)
    critique["pass_audit"] = all(
        iss.get("severity") != "error" for iss in _llm_issues
    )
    if _det_found and critique.get("summary"):
        critique["summary"] += f" (含 {len(_det_issues)} 条确定性预扫描发现)"
    rec["diagnostics"]["deterministic_pre_scan_issues"] = len(_det_issues)

    # ── Critique validation (NOT VisualBlueprintIR validation) ──
    critique_valid = critique.get("_valid", False)
    total_issues = critique.get("total_issues", 0)
    pass_audit = critique.get("pass_audit", False)
    errors_count = len(critique.get("issues", []))
    error_count = sum(1 for iss in critique.get("issues", []) if iss.get("severity") == "error")
    warn_count = sum(1 for iss in critique.get("issues", []) if iss.get("severity") == "warn")

    rec["schema_validation"]["json_parse_success"] = critique_valid
    rec["schema_validation"]["strict_schema_validation_success"] = critique_valid
    if not critique_valid:
        for err in critique.get("_validation_errors", []):
            rec["schema_validation"]["schema_errors"].append(str(err)[:500])

    # ── Store critique in diagnostics (audit trail) ──
    rec["diagnostics"] = {
        "critique_version": "v2.0-critique_only",
        "critique_total_issues": total_issues,
        "critique_pass_audit": pass_audit,
        "critique_errors": error_count,
        "critique_warnings": warn_count,
        "critique_valid": critique_valid,
        "critique_summary": critique.get("summary", ""),
        "critique_issues": [
            {
                "concept_id": iss.get("concept_id", "?"),
                "type": iss.get("type", "?"),
                "severity": iss.get("severity", "?"),
                "description": (iss.get("description", "") or "")[:200],
                "suggestion": (iss.get("suggestion", "") or "")[:200],
            }
            for iss in critique.get("issues", [])
        ],
        "raw_output_len": len(raw),
        "error": "",
    }
    if critique.get("errors"):
        rec["diagnostics"]["critique_parse_errors"] = critique["errors"][:5]

    # ── Surface critique into concept_trace for future write-back ──
    # Each issue is recorded as a trace entry keyed by concept_id.
    # This does NOT modify the blueprint — it's audit metadata only.
    rec["concept_trace"]["concepts_out"] = [kc.get("concept_id", "?") for kc in kcs]
    rec["concept_trace"]["detailed_traces"] = [
        {
            "concept_id": iss.get("concept_id", "?"),
            "critique_issue_type": iss.get("type", ""),
            "critique_severity": iss.get("severity", ""),
            "critique_description": (iss.get("description", "") or "")[:200],
            "critique_suggestion": (iss.get("suggestion", "") or "")[:200],
            "current_value": iss.get("current_value", ""),
            "expected_value": iss.get("expected_value", ""),
        }
        for iss in critique.get("issues", [])
    ]

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 4: tag_retrieve_review (LLM-1)
# ═══════════════════════════════════════════════════

async def node4(run_id: str, blueprint: dict, checkpoint_profile: str) -> dict:
    rec = new_rec("tag_retrieve_review", "llm", run_id, model="model-instruct.gguf",
                  profile=checkpoint_profile)
    t0 = time.time()
    kcs = blueprint.get("key_concepts", [])
    pano = blueprint.get("panoramic_narrative", {})
    raw_intent_text = pano.get("cn", "") if isinstance(pano, dict) else ""

    rec["input"] = {"blueprint_keys": list(blueprint.keys()) if blueprint else [],
                    "key_concepts_count": len(kcs),
                    "has_director_notes": bool(blueprint.get("dimension_narratives", {}).get("director_notes")),
                    "checkpoint_profile": checkpoint_profile}
    rec["concept_trace"]["upstream_node"] = "blueprint_critic"
    rec["concept_trace"]["upstream_concepts_in_count"] = len(kcs)

    from functional.common.llm.llm_client import LLMClient

    # Step A: Retrieval
    try:
        from sdxl_assets.glossary.src.retriever import ExactRetriever
        from sdxl_assets.glossary.src.vector_retriever import VectorRetriever
        from sdxl_assets.glossary.src.decomposed_retriever import DecomposedHybridRetriever
        exact = ExactRetriever()
        vector = VectorRetriever()
        retriever = DecomposedHybridRetriever(exact, vector)
        retrieval_result = retriever.search_from_blueprint(blueprint)
        merged = retrieval_result.get("merged", {}) if isinstance(retrieval_result, dict) else {}
        retrieved_tags = (merged.get("high_confidence", [])
                          + merged.get("medium_confidence", [])
                          + merged.get("low_confidence", []))
        rec["diagnostics"]["retrieved_tags_count"] = len(retrieved_tags)
    except Exception as e:
        rec["diagnostics"]["retrieval_error"] = str(e)[:200]
        retrieved_tags = []

    # Step B: TagReviewIR LLM
    from visual_blueprint_system.tag_retrieve_review.core.skill_loader import SkillLoader
    loader = SkillLoader()
    skill_path = loader.resolve_skill_file("tag_review_ir", "en", tier="lite")
    if not skill_path:
        skill_path = loader.resolve_skill_file("tag_review_ir", "en")
    system = loader.read_text_cached(skill_path) if skill_path else None
    if not system:
        rec["diagnostics"]["error"] = "TagReviewIR skill not found"
        rec["elapsed_seconds"] = round(time.time() - t0, 3)
        return rec

    mark_llm(rec, NODE_CFG, "tag_review_ir", str(skill_path.relative_to(loader.skill_root())), len(system))

    # §2 de-bloat: trim redundant metadata (NODE4_TOKEN_BUDGET_COMMAND.md)
    # — slim each retrieved tag to essential fields only
    # — trim key_concept evidence to ~60 chars
    # — keep ALL candidates (no top-N truncation)
    slim_kcs = [_slim_key_concept(kc) for kc in kcs]
    slim_tags = [_slim_tag(t) for t in retrieved_tags]
    raw_tags_json = json.dumps(retrieved_tags[:2], ensure_ascii=False) if retrieved_tags else "[]"
    slim_tags_json = json.dumps(slim_tags[:2], ensure_ascii=False) if slim_tags else "[]"

    user_parts = [
        f"## checkpoint_profile: {checkpoint_profile}",
        f"## Intent\n{raw_intent_text}",
        f"## Blueprint key_concepts ({len(slim_kcs)} concepts)\n{json.dumps(slim_kcs, ensure_ascii=False, indent=2)}",
    ]
    dn = blueprint.get("dimension_narratives", {}).get("director_notes", {})
    if dn:
        user_parts.append(f"## director_notes\n{json.dumps(dn, ensure_ascii=False, indent=2)}")
    user_parts.append(f"## Retrieved Tags ({len(slim_tags)} candidates)\n{json.dumps(slim_tags, ensure_ascii=False, indent=2)}")
    user = "\n\n".join(user_parts)

    llm = LLMClient()

    from sdxl_assets.glossary.src.mcp_tools import get_mcp_tools, MCPToolExecutor
    mcp_executor = MCPToolExecutor()
    mcp_tools = get_mcp_tools()

    # Log token budget diagnostics (after mcp_tools defined)
    sys_est = _estimate_tokens(system)
    user_est = _estimate_tokens(user)
    tools_est = _estimate_tokens(json.dumps(mcp_tools, ensure_ascii=False)) if mcp_tools else 0
    total_est = sys_est + user_est + tools_est
    rec["diagnostics"]["token_estimate"] = {
        "system_tokens": sys_est,
        "user_tokens": user_est,
        "tools_tokens": tools_est,
        "total_estimate": total_est,
        "raw_tag_chars_per_tag": len(raw_tags_json) // max(1, min(2, len(retrieved_tags))),
        "slim_tag_chars_per_tag": len(slim_tags_json) // max(1, min(2, len(slim_tags))),
        "tag_count": len(slim_tags),
        "kc_count": len(slim_kcs),
    }

    resp = await llm.chat(system, user, llm_config=NODE_CFG,
                          tools=mcp_tools,
                          tool_executor=lambda name, args: mcp_executor.dispatch(name, args))
    raw = resp.get("content", "") if isinstance(resp, dict) else str(resp)
    # Capture tool_status from response metadata (may be raw/optimistic)
    _raw_tool_status = resp.get("tool_status", "") if isinstance(resp, dict) else ""

    parsed = parse_json(raw)
    rec["schema_validation"]["json_parse_success"] = parsed["ok"]
    if parsed["ok"]:
        data = parsed["data"]
        rec["parsed_output"] = data
        # Validate and expand
        try:
            from sdxl_assets.glossary.src.tag_review_ir import TagReviewIRV2, TagReviewIRLiteOutput
            try:
                TagReviewIRV2.model_validate(data)
                rec["diagnostics"]["is_lite_format"] = False
            except Exception:
                TagReviewIRLiteOutput.model_validate(data)
                rec["diagnostics"]["is_lite_format"] = True
        except Exception as e:
            rec["schema_validation"]["strict_schema_validation_success"] = False
            rec["schema_validation"]["schema_errors"].append(str(e)[:500])
        rec["diagnostics"]["accepted_count"] = len(data.get("accepted_tags", data.get("accepted_tags_lite", [])))
        rec["diagnostics"]["rejected_count"] = len(data.get("rejected_tags", data.get("rejected_tags_lite", [])))
        rec["diagnostics"]["carryover_count"] = len(data.get("creative_carryover", []))

        # ── Unify tool diagnostics: parsed_output.diagnostics is the source of truth ──
        _parsed_diag = data.get("diagnostics", {})
        if isinstance(_parsed_diag, dict):
            rec["diagnostics"]["tool_calls_count"] = _parsed_diag.get("tool_calls_count", 0)
            rec["diagnostics"]["tool_exhausted"] = _parsed_diag.get("tool_exhausted", False)
            rec["diagnostics"]["tool_trace_consistency"] = _parsed_diag.get("tool_trace_consistency", True)
            rec["diagnostics"]["tool_trace"] = data.get("tool_trace", [])
            # tool_status: use parsed_output if raw was exhausted_fallback but parsed says otherwise
            if _raw_tool_status == "exhausted_fallback" and not _parsed_diag.get("tool_exhausted", False):
                rec["diagnostics"]["tool_status"] = "ok"
                rec["diagnostics"]["tool_status_note"] = (
                    "raw response reported exhausted_fallback, but parsed_output.diagnostics "
                    "shows tool_exhausted=false (source of truth = parsed_output)"
                )
            else:
                rec["diagnostics"]["tool_status"] = _raw_tool_status
        else:
            rec["diagnostics"]["tool_status"] = _raw_tool_status
    else:
        rec["schema_validation"]["schema_errors"].append(parsed.get("error", "parse failed"))

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 5 helpers — carryover split-call (NODE5_CARRYOVER_FIX_COMMAND.md)
# ═══════════════════════════════════════════════════

def _load_carryover_skill(tier: str = "lite") -> Optional[str]:
    """Load the carryover translate system prompt from its formal skill file."""
    from pathlib import Path
    skill_name = "prompt_assemble_carryover_translate"
    filename = f"{skill_name}.lite.en.md" if tier == "lite" else f"{skill_name}.en.md"
    skill_dir = _PROJECT_ROOT / "app" / "plugins" / "functional" / "visual_blueprint_system" / "prompt_assemble" / "skills"
    for path in [skill_dir / filename, skill_dir / f"{skill_name}.en.md"]:
        if path.exists():
            return path.read_text(encoding="utf-8")
    return None


_CARRYOVER_SYSTEM_PROMPT = _load_carryover_skill("lite")


def _strip_carryover_section(user_prompt: str) -> str:
    """Strip the creative_carryover section from the user prompt for Call 1."""
    import re
    marker = "\n## creative_carryover"
    if marker not in user_prompt:
        return user_prompt
    before = user_prompt.split(marker, 1)[0]
    after_marker = user_prompt.split(marker, 1)[1]
    next_section = after_marker.find("\n## ")
    if next_section >= 0:
        after = after_marker[next_section:]
    else:
        after = ""
    return before + after


def _build_carryover_user_prompt(assembly_input) -> str:
    """Build a focused user prompt for Call 2: only creative_carryover items.

    The prompt is deliberately short and single-task so the 8B model
    can complete it without skipping.
    """
    parts = []
    parts.append(f"checkpoint_profile: {assembly_input.checkpoint_profile}")
    parts.append("")
    parts.append(f"Translate these {len(assembly_input.creative_carryover)} "
                 f"creative_carryover items to SDXL-compatible descriptive ConceptUnits:")
    parts.append("")
    for i, cc in enumerate(assembly_input.creative_carryover):
        if not cc.get("allowed_for_prompt_assemble", True):
            continue
        text = cc.get("concept_en") or cc.get("concept_cn", "?")
        ctype = cc.get("carryover_type", "art_direction")
        strength = cc.get("strength", "medium")
        dim = cc.get("dimension", "style")
        cid = cc.get("source_concept_id", "")
        parts.append(f"{i+1}. [{ctype}] {text}  (strength={strength}, dim={dim}, ref={cid})")
    parts.append("")
    parts.append("Output ConceptAssemblyIR JSON only. Every item MUST have at least 1 unit.")
    return "\n".join(parts)


# ═══════════════════════════════════════════════════
# Node 5: prompt_assemble (LLM-2 Thin LLM)
# ═══════════════════════════════════════════════════

async def node5(run_id: str, tag_review_data: dict, blueprint: dict,
                checkpoint_profile: str) -> dict:
    rec = new_rec("prompt_assemble", "llm", run_id, model="model-instruct.gguf",
                  profile=checkpoint_profile)
    t0 = time.time()

    from functional.common.llm.llm_client import LLMClient
    from sdxl_assets.glossary.src.tag_review_ir import (
        TagReviewIRV2, TagReviewIRLiteOutput,
    )
    from sdxl_assets.glossary.src.tagreviewir_to_promptassemble_adapter import (
        TagReviewIRToPromptAssembleAdapter,
    )
    from visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin
    from visual_blueprint_system.prompt_assemble.core.skill_loader import SkillLoader

    # Build TagReviewIRV2 — handle both full and lite formats
    try:
        tag_review_v2 = TagReviewIRV2.model_validate(tag_review_data)
        rec["diagnostics"]["format"] = "full"
    except Exception:
        # Lite format: use LiteToFullAdapter from runtime validator for proper expansion
        from sdxl_assets.glossary.src.tag_review_ir_adapter import LiteToFullAdapter
        adapter_lite = LiteToFullAdapter()
        full_data = adapter_lite.expand(tag_review_data, [], blueprint)
        # Patch carryover_type enum: map LLM-lite values → valid CarryoverType
        _CTYPE_MAP = {
            "composition_camera": "composition_hint",
            "lighting_mood": "lighting_hint",
            "color_script": "art_direction",
            "style_rendering": "style_hint",
            "value_structure": "art_direction",
            "restraint": "art_direction",
            "tension_and_contrast": "art_direction",
            "spatial_staging": "composition_hint",
        }
        for cc in full_data.get("creative_carryover", []):
            ct = cc.get("carryover_type", "")
            if ct in _CTYPE_MAP:
                cc["carryover_type"] = _CTYPE_MAP[ct]
            elif ct not in ("art_direction", "scene_atmosphere", "composition_hint",
                             "lighting_hint", "style_hint", "pose_direction",
                             "expression_direction", "object_hint"):
                cc["carryover_type"] = "art_direction"
        # Patch accepted_tags source: map lite source values → valid TagSource
        _SRC_MAP = {"lookup_tag": "tool_verified", "verify_canonical": "tool_verified"}
        for at in full_data.get("accepted_tags", []):
            src = at.get("source", "")
            if src in _SRC_MAP:
                at["source"] = _SRC_MAP[src]
        # Patch source_alignment_warnings: filter invalid issue enum values
        _VALID_WARNING_ISSUES = {"source_claim_too_strong", "inferred_detail_overweighted",
                                 "defaulted_detail_must_not_override_user"}
        _raw_warnings = full_data.get("source_alignment_warnings", []) or []
        if _raw_warnings:
            full_data["source_alignment_warnings"] = [
                w for w in _raw_warnings
                if w.get("issue") in _VALID_WARNING_ISSUES
            ]
        tag_review_v2 = TagReviewIRV2.model_validate(full_data)
        rec["diagnostics"]["format"] = "lite"
        rec["adaptation_or_repair"]["format_adaptation_actions"].append(
            "lite_to_full_expansion: TagReviewIRLiteOutput → TagReviewIRV2 via LiteToFullAdapter"
        )

    adapter = TagReviewIRToPromptAssembleAdapter()
    pano = blueprint.get("panoramic_narrative", {})
    raw_intent_text = pano.get("cn", "") if isinstance(pano, dict) else ""

    assembly_input = adapter.adapt(tag_review_v2, blueprint=blueprint,
                                   raw_intent=raw_intent_text,
                                   checkpoint_profile=checkpoint_profile)

    # ── Partial-coverage guard: detect must_cover concepts only partially covered ──
    # When an accepted tag covers only ONE aspect of a composite concept
    # (e.g. parted_lips covers lip-state but NOT finger-gesture in "指尖轻抵唇畔"),
    # inject a supplementary descriptive carryover for the uncovered aspect.
    _PARTIAL_COVERAGE_RULES = [
        # (concept_keywords, matched_tag, carryover_en, carryover_cn, carryover_type, dimension)
        # Finger-touching-lips: parted_lips only covers lip state
        (["指", "唇", "抵"], "parted_lips",
         "finger gently touching lips", "指尖轻抵唇畔 — 手势补充",
         "pose_direction", "pose"),
        # Looking-back + finger: looking_back only covers head turn
        (["指", "唇", "抵"], "looking_back",
         "finger gently touching lips", "指尖轻抵唇畔 — 手势补充",
         "pose_direction", "pose"),
    ]
    _injected_carryover = []
    for kc in (blueprint.get("key_concepts", []) or []):
        if not kc.get("must_cover"):
            continue
        kc_text = (kc.get("text_cn", "") + kc.get("text_en", "")).lower()
        kc_cid = kc.get("concept_id", "")
        for keywords, matched_tag, co_en, co_cn, co_type, co_dim in _PARTIAL_COVERAGE_RULES:
            if not all(kw in kc_text for kw in keywords):
                continue
            # Check if the matched tag IS in accepted_tags
            accepted_tag_names = {at.get("tag", "").lower() for at in assembly_input.accepted_tags}
            if matched_tag not in accepted_tag_names:
                continue
            # Check this isn't already a carryover item
            existing_carryover_texts = {
                (cc.get("concept_en", "") + cc.get("concept_cn", "")).lower()
                for cc in assembly_input.creative_carryover
            }
            if co_en.lower() in existing_carryover_texts:
                continue
            # Inject supplementary carryover
            _injected_carryover.append({
                "concept_cn": co_cn,
                "concept_en": co_en,
                "dimension": co_dim,
                "source": "panoramic_narrative",
                "source_concept_id": kc_cid,
                "carryover_type": co_type,
                "canonical_tag_required": False,
                "allowed_for_prompt_assemble": True,
                "strength": "medium",
                "reason": f"PARTIAL_COVERAGE_GUARD: {matched_tag} only partially covers {kc.get('text_cn','')[:40]}. "
                          f"Injected descriptive carryover for uncovered aspect.",
            })
    if _injected_carryover:
        _logger.info("[node5] Partial-coverage guard: injected %d supplementary carryover items",
                     len(_injected_carryover))
        # Extend creative_carryover with injected items
        assembly_input.creative_carryover.extend(_injected_carryover)
        rec["diagnostics"]["partial_coverage_injected"] = len(_injected_carryover)
        rec["adaptation_or_repair"]["format_adaptation_actions"].append(
            f"partial_coverage_guard: injected {len(_injected_carryover)} supplementary carryover(s)"
        )

    rec["input"] = {"accepted_tags_count": len(assembly_input.accepted_tags),
                    "creative_carryover_count": len(assembly_input.creative_carryover),
                    "dropped_count": len(assembly_input.dropped_inferred_details),
                    "rejected_count": len(assembly_input.rejected_tags),
                    "miss_count": len(assembly_input.miss_tags)}

    # Load skill
    loader = SkillLoader()
    skill_path = loader.resolve_skill_file("prompt_assemble", "en", tier="lite")
    if not skill_path:
        skill_path = loader.resolve_skill_file("prompt_assemble", "en")
    system = loader.read_text_cached(skill_path) if skill_path else None
    if not system:
        rec["diagnostics"]["error"] = "Skill not found"
        rec["elapsed_seconds"] = round(time.time() - t0, 3)
        return rec

    mark_llm(rec, NODE_CFG, "prompt_assemble", str(skill_path.relative_to(loader.skill_root())), len(system))

    from sdxl_assets.glossary.src.prompt_assembly_ir import (
        ConceptAssemblyIR, ConceptUnit, ConceptAssemblyDiagnostics,
    )

    plugin = PromptAssemblePlugin()
    user_full = plugin._build_phase3_user_prompt(assembly_input)

    llm = LLMClient()

    # ── CALL 1: accepted_tags → canonical concept_units ──
    # Strip creative_carryover so 8B model focuses on ONE task (NODE5_CARRYOVER_FIX_COMMAND.md §2)
    user_call1 = _strip_carryover_section(user_full)
    _logger.info("[node5] Call 1: accepted_tags (%d) → canonical units",
                 len(assembly_input.accepted_tags))

    resp1 = await llm.chat(system, user_call1, llm_config=NODE_CFG,
                           tools=None, tool_executor=None)
    raw1 = resp1.get("content", "") if isinstance(resp1, dict) else str(resp1)
    rec["raw_output"] = raw1
    rec["diagnostics"]["call1_raw_len"] = len(raw1)

    parsed1 = parse_json(raw1)
    base_ir = None
    carryover_llm_units: list = []       # ConceptUnit from Call 2 LLM
    carryover_fallback_units: list = []   # ConceptUnit from deterministic fallback

    if parsed1["ok"]:
        data1 = parsed1["data"]
        try:
            base_ir = ConceptAssemblyIR.model_validate(data1)
            rec["diagnostics"]["call1_concept_units"] = len(base_ir.concept_units)
            rec["diagnostics"]["call1_carryover_units"] = (
                base_ir.diagnostics.creative_carryover_units if base_ir.diagnostics else 0
            )
        except Exception as e:
            rec["diagnostics"]["call1_validation_error"] = str(e)[:200]
    else:
        rec["schema_validation"]["schema_errors"].append(
            f"Call 1: {parsed1.get('error', 'parse failed')}"
        )

    # ── CALL 2: creative_carryover → descriptive SDXL-tag ConceptUnits ──
    carryover_items = [
        cc for cc in assembly_input.creative_carryover
        if cc.get("allowed_for_prompt_assemble", True)
    ]

    # Enrich carryover items with dimension from blueprint key_concepts
    # (LLM-original carryover items and guard-added items may lack dimension field)
    _kc_dim_lookup = {kc.get("concept_id"): kc.get("dimension", "")
                      for kc in (blueprint.get("key_concepts", []))
                      if kc.get("concept_id")}
    for cc in carryover_items:
        if not cc.get("dimension"):
            cid = cc.get("source_concept_id", "")
            if cid in _kc_dim_lookup and _kc_dim_lookup[cid]:
                cc["dimension"] = _kc_dim_lookup[cid]

    if carryover_items:
        _logger.info("[node5] Call 2: creative_carryover (%d items) → descriptive SDXL units",
                     len(carryover_items))
        t2_start = time.time()

        carryover_user = _build_carryover_user_prompt(assembly_input)

        resp2 = await llm.chat(_CARRYOVER_SYSTEM_PROMPT, carryover_user,
                               llm_config=NODE_CFG, tools=None, tool_executor=None)
        raw2 = resp2.get("content", "") if isinstance(resp2, dict) else str(resp2)
        t2_elapsed = round(time.time() - t2_start, 3)

        rec["diagnostics"]["call2_raw_len"] = len(raw2)
        rec["diagnostics"]["call2_elapsed"] = t2_elapsed
        rec["diagnostics"]["call2_raw_head"] = raw2[:300]

        # Legal dimension values — used in both soft-repair and fallback below
        _LEGAL_DIMS = {"character","body","clothing","pose","expression",
                       "composition","scene","lighting","object","style","quality"}

        parsed2 = parse_json(raw2)
        if parsed2["ok"]:
            data2 = parsed2["data"]
            raw_call2_units = data2.get("concept_units", [])
            # Dimension soft-repair: LLM may output illegal dimension values.
            # Build unified dimension lookup from all available sources.
            _dim_lookup = {}  # concept_id → dimension
            for kc in (blueprint.get("key_concepts", []) or []):
                cid = kc.get("concept_id", "")
                dim = kc.get("dimension", "")
                if cid and dim in _LEGAL_DIMS:
                    _dim_lookup[cid] = dim
            for cc in carryover_items:
                cid = cc.get("source_concept_id", "")
                dim = cc.get("dimension", "")
                if cid and dim in _LEGAL_DIMS:
                    _dim_lookup[cid] = dim

            _dim_repair_count = 0
            for cu_dict in raw_call2_units:
                dim = cu_dict.get("dimension", "")
                if dim not in _LEGAL_DIMS:
                    sref = cu_dict.get("source_ref", "")
                    if sref.startswith("carryover:"):
                        cid = sref[len("carryover:"):]
                        ref_dim = _dim_lookup.get(cid, "")
                        if ref_dim in _LEGAL_DIMS:
                            cu_dict["dimension"] = ref_dim
                            cu_dict["notes"] = (
                                (cu_dict.get("notes", "") or "") +
                                f" [dimension:soft_repaired from={dim} to={ref_dim} via source_ref]"
                            ).strip()
                            _dim_repair_count += 1
                try:
                    carryover_llm_units.append(ConceptUnit.model_validate(cu_dict))
                except Exception as e:
                    rec["diagnostics"].setdefault("call2_validation_errors", []).append(
                        f"{str(e)[:120]} | data={str(cu_dict)[:200]}"
                    )
            if _dim_repair_count:
                rec["diagnostics"]["dimension_soft_repair_count"] = _dim_repair_count
            rec["diagnostics"]["call2_llm_units"] = len(carryover_llm_units)
        else:
            rec["diagnostics"]["call2_parse_error"] = parsed2.get("error", "parse failed")

        # ── Deterministic fallback: inject any carryover item the LLM missed (§4) ──
        # Source_ref matching unified to concept_id (LLM outputs carryover:kc_XXX).
        # Count-based skip REMOVED — it masked source_ref mismatch by skipping fallback
        # when LLM unit count >= item count, even with all units pointing to wrong concepts.
        carried_source_refs = set()
        for cu in carryover_llm_units:
            sref = getattr(cu, "source_ref", "")
            carried_source_refs.add(sref)

        _CARRYOVER_TYPE_TO_UNIT_TYPE = {
            "art_direction": "descriptive_modifier",
            "scene_atmosphere": "scene_phrase",
            "composition_hint": "composition_modifier",
            "lighting_hint": "lighting_modifier",
            "style_hint": "style_modifier",
            "pose_direction": "pose_direction",
            "expression_direction": "expression_direction",
            "object_hint": "object_phrase",
            "descriptive_detail": "descriptive_modifier",
            "hard_visual_detail": "descriptive_modifier",
            "visual_detail": "descriptive_modifier",
        }
        _CARRYOVER_TYPE_TO_BLOCK = {
            "art_direction": "style",
            "scene_atmosphere": "scene",
            "composition_hint": "composition",
            "lighting_hint": "lighting",
            "style_hint": "style",
            "pose_direction": "pose_action",
            "expression_direction": "expression",
            "object_hint": "object_details",
            "descriptive_detail": "appearance",
            "hard_visual_detail": "appearance",
            "visual_detail": "appearance",
        }
        _STRENGTH_SALIENCE = {"strong": 140, "medium": 100, "soft": 60}
        _STRENGTH_IMPORTANCE = {"strong": "important", "medium": "supporting", "soft": "decorative"}

        for cc in carryover_items:
            cc_cid = cc.get("source_concept_id", "")
            cc_cn = cc.get("concept_cn", "")
            cc_en = cc.get("concept_en", "")
            # Primary match: concept_id (LLM convention: carryover:kc_XXX)
            cc_ref_cid = f"carryover:{cc_cid}" if cc_cid else ""
            cc_ref_cn = f"carryover:{cc_cn}" if cc_cn else ""
            cc_ref_en = f"carryover:{cc_en}" if cc_en else ""
            if ((cc_ref_cid and cc_ref_cid in carried_source_refs) or
                (cc_ref_cn and cc_ref_cn in carried_source_refs) or
                (cc_ref_en and cc_ref_en in carried_source_refs)):
                continue
            # Build deterministic fallback unit
            text = cc_en or cc_cn or ""
            ctype = cc.get("carryover_type", "art_direction")
            strength = cc.get("strength", "medium")
            unit_type = _CARRYOVER_TYPE_TO_UNIT_TYPE.get(ctype, "descriptive_modifier")
            block = _CARRYOVER_TYPE_TO_BLOCK.get(ctype, "style")
            dim = cc.get("dimension", "style")
            idx = len(carryover_fallback_units)
            fb_source_ref = f"carryover:{cc_cid}" if cc_cid else (f"carryover:{cc_cn}" if cc_cn else f"carryover:fb_{idx:03d}")
            try:
                fb_unit = ConceptUnit(
                    unit_id=f"cu_fb_{idx:03d}",
                    source="creative_carryover",
                    source_ref=fb_source_ref,
                    text=text if isinstance(text, str) else str(text),
                    unit_type=unit_type,
                    dimension=dim if dim in _LEGAL_DIMS else "style",
                    block=block,
                    importance=_STRENGTH_IMPORTANCE.get(strength, "supporting"),
                    salience=_STRENGTH_SALIENCE.get(strength, 100),
                    canonical=False,
                    allow_text_l=(unit_type in ("pose_direction", "expression_direction", "object_phrase")),
                    allow_text_g=(unit_type not in ("pose_direction", "expression_direction", "object_phrase")),
                    must_keep=False,
                    forbidden_conflicts=[],
                    reason=f"CARRYOVER_FALLBACK_RAW: untranslated carryover — deterministic injection "
                           f"(LLM did not produce this item). strength={strength}, type={ctype}",
                )
                carryover_fallback_units.append(fb_unit)
            except Exception as e:
                rec["diagnostics"].setdefault("fallback_build_errors", []).append(
                    f"{cc_cn or cc_cid or '?'}: {str(e)[:120]}"
                )

        rec["diagnostics"]["carryover_fallback_count"] = len(carryover_fallback_units)
        if carryover_fallback_units:
            _logger.warning("[node5] Deterministic fallback injected %d missed carryover items",
                           len(carryover_fallback_units))

    # ── Merge: base units (Call 1) + carryover LLM units (Call 2) + fallback units ──
    all_units: list = list(base_ir.concept_units) if base_ir else []
    all_units.extend(carryover_llm_units)
    all_units.extend(carryover_fallback_units)

    # Normalise unit IDs for uniqueness across the merge
    for i, u in enumerate(all_units):
        u.unit_id = f"cu_{i+1:03d}"

    cc_llm_count = len(carryover_llm_units)
    cc_fb_count = len(carryover_fallback_units)
    accepted_tag_units = len(base_ir.concept_units) if base_ir else 0

    final_diag = ConceptAssemblyDiagnostics(
        total_concept_units=len(all_units),
        accepted_tag_units=accepted_tag_units,
        creative_carryover_units=cc_llm_count + cc_fb_count,
        miss_fallback_units=base_ir.diagnostics.miss_fallback_units if (base_ir and base_ir.diagnostics) else 0,
        blueprint_units=base_ir.diagnostics.blueprint_units if (base_ir and base_ir.diagnostics) else 0,
        profile_units=base_ir.diagnostics.profile_units if (base_ir and base_ir.diagnostics) else 0,
        unresolved_count=base_ir.diagnostics.unresolved_count if (base_ir and base_ir.diagnostics) else 0,
        warning_count=base_ir.diagnostics.warning_count if (base_ir and base_ir.diagnostics) else 0,
        forbidden_leakage_detected=base_ir.diagnostics.forbidden_leakage_detected if (base_ir and base_ir.diagnostics) else False,
        forbidden_leakage_details=base_ir.diagnostics.forbidden_leakage_details if (base_ir and base_ir.diagnostics) else [],
    )

    final_ir = ConceptAssemblyIR(
        meta={
            "producer_node": "prompt_assemble_thin_llm_split",
            "version": "3.0.0",
            "checkpoint_profile": checkpoint_profile,
            "call1_units": accepted_tag_units,
            "call2_llm_carryover_units": cc_llm_count,
            "call2_fallback_carryover_units": cc_fb_count,
        },
        concept_units=all_units,
        unresolved_concepts=base_ir.unresolved_concepts if base_ir else [],
        assembly_warnings=base_ir.assembly_warnings if base_ir else [],
        diagnostics=final_diag,
    )

    rec["parsed_output"] = final_ir.model_dump()
    rec["schema_validation"]["json_parse_success"] = True
    rec["schema_validation"]["strict_schema_validation_success"] = True
    rec["diagnostics"]["concept_units_count"] = len(all_units)
    rec["diagnostics"]["accepted_tag_units"] = accepted_tag_units
    rec["diagnostics"]["creative_carryover_units"] = cc_llm_count + cc_fb_count
    rec["diagnostics"]["carryover_llm_units"] = cc_llm_count
    rec["diagnostics"]["carryover_fallback_units"] = cc_fb_count
    rec["diagnostics"]["schema_valid"] = True
    rec["_concept_assembly_ir"] = final_ir
    rec["_assembly_input"] = assembly_input  # save for linter
    # Snapshot for cross-step linter (persists through JSON, no _ prefix)
    rec["assembly_input_snapshot"] = {
        "accepted_tags": [dict(t) if hasattr(t, '__dict__') else t for t in getattr(assembly_input, 'accepted_tags', []) or []],
        "creative_carryover": [dict(c) if hasattr(c, '__dict__') else c for c in getattr(assembly_input, 'creative_carryover', []) or []],
        "dropped_inferred_details": [dict(d) if hasattr(d, '__dict__') else d for d in getattr(assembly_input, 'dropped_inferred_details', []) or []],
        "rejected_tags": [dict(r) if hasattr(r, '__dict__') else r for r in getattr(assembly_input, 'rejected_tags', []) or []],
        "miss_tags": [dict(m) if hasattr(m, '__dict__') else m for m in getattr(assembly_input, 'miss_tags', []) or []],
        "checkpoint_profile": getattr(assembly_input, 'checkpoint_profile', 'vanilla_sdxl'),
        "positive_word_budget_max": getattr(assembly_input, 'positive_word_budget_max', 300),
        "selected_loras": [],
    }

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 6: renderer (deterministic)
# ═══════════════════════════════════════════════════

def node6(run_id: str, concept_assembly_ir, checkpoint_profile: str) -> dict:
    rec = new_rec("renderer", "renderer", run_id, profile=checkpoint_profile)
    t0 = time.time()

    from visual_blueprint_system.prompt_assemble.renderer import render_prompts

    render_output = render_prompts(concept_assembly_ir, checkpoint_profile=checkpoint_profile)

    rec["input"] = {"concept_units_count": len(concept_assembly_ir.concept_units),
                    "checkpoint_profile": checkpoint_profile}
    rec["parsed_output"] = {
        "positive_text_g": render_output.positive_text_g,
        "positive_text_l": render_output.positive_text_l,
        "negative_text_g": render_output.negative_text_g,
        "negative_text_l": render_output.negative_text_l,
    }
    diag = render_output.renderer_diagnostics
    rec["diagnostics"] = {
        "positive_g_chars": len(render_output.positive_text_g),
        "positive_l_chars": len(render_output.positive_text_l),
        "negative_g_chars": len(render_output.negative_text_g),
        "renderer_blocks": len(diag.blocks) if diag else 0,
        "trimmed_units": len(diag.trimmed_units) if diag else 0,
        "trimmed_unit_ids": [u.get("unit_id", "?") for u in (diag.trimmed_units if diag else []) or []],
        "core_overflow": diag.core_concept_overflow if diag else False,
        "overflow_unit_ids": list(diag.overflow_unit_ids) if (diag and diag.overflow_unit_ids) else [],
        "semantic_under_materialization": diag.semantic_under_materialization if diag else False,
    }
    # ── EXPLICIT core_concept_overflow flag (user-requested) ──
    rec["core_concept_overflow"] = diag.core_concept_overflow if diag else False
    rec["_render_output"] = render_output
    # Snapshot for cross-step linter (persists through JSON)
    rec["render_output_snapshot"] = {
        "positive_text_g": render_output.positive_text_g,
        "positive_text_l": render_output.positive_text_l,
        "negative_text_g": render_output.negative_text_g,
        "negative_text_l": render_output.negative_text_l,
        "renderer_diagnostics": {
            "blocks": [b.model_dump() if hasattr(b, 'model_dump') else str(b) for b in (diag.blocks if diag else []) or []],
            "trimmed_units": [u.model_dump() if hasattr(u, 'model_dump') else dict(u) for u in (diag.trimmed_units if diag else []) or []],
            "core_concept_overflow": diag.core_concept_overflow if diag else False,
            "overflow_unit_ids": list(diag.overflow_unit_ids) if (diag and diag.overflow_unit_ids) else [],
            "semantic_under_materialization": diag.semantic_under_materialization if diag else False,
        },
    }

    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Node 7: linter (deterministic)
# ═══════════════════════════════════════════════════

def node7(run_id: str, render_output, assembly_input) -> dict:
    rec = new_rec("linter", "linter", run_id)
    t0 = time.time()

    from visual_blueprint_system.prompt_assemble.phase3_linter import lint_render_output

    if assembly_input is None:
        rec["diagnostics"] = {
            "skipped": True,
            "reason": "no assembly_input — pipeline bug",
            "error": True,
        }
        rec["elapsed_seconds"] = 0.0
        return rec  # caller must treat skipped as E2E fail

    lint_report = lint_render_output(render_output, assembly_input)

    rec["input"] = {"positive_g_len": len(render_output.positive_text_g),
                    "positive_l_len": len(render_output.positive_text_l)}
    rec["parsed_output"] = lint_report.to_dict()
    rec["diagnostics"] = {
        "passed": lint_report.passed,
        "violations": len(lint_report.violations),
        "warnings": len(lint_report.warnings),
        "exclude_from_ab": lint_report.exclude_from_ab_normal_pool,
    }
    rec["adaptation_or_repair"]["format_adaptation_actions"] = [
        {"rule": v.rule, "severity": v.severity, "message": v.message[:200]}
        for v in lint_report.violations + lint_report.warnings
    ]
    rec["elapsed_seconds"] = round(time.time() - t0, 3)
    return rec


# ═══════════════════════════════════════════════════
# Main — step by step (v2: independent subprogram orchestration)
# ═══════════════════════════════════════════════════

def _write_rec(f, rec: dict) -> None:
    """Write one record to JSONL, stripping internal fields (prefixed with _)."""
    clean = {k: v for k, v in rec.items() if not k.startswith("_")}
    f.write(json.dumps(clean, ensure_ascii=False, default=str) + "\n")
    f.flush()


def _node_failed(rec: dict) -> bool:
    """Check if a node's record indicates a hard failure that should stop the chain."""
    d = rec.get("diagnostics", {})
    if d.get("error"):
        return True
    # Check for empty parsed output on nodes that must produce data
    if rec["node_id"] in ("intent_blueprint", "tag_retrieve_review", "prompt_assemble"):
        po = rec.get("parsed_output", {})
        if not po or not isinstance(po, dict):
            return True
        if rec["node_id"] == "intent_blueprint" and not po.get("key_concepts"):
            return True
        if rec["node_id"] == "tag_retrieve_review" and not (
            po.get("accepted_tags") or po.get("accepted_tags_lite")
        ):
            return True
        if rec["node_id"] == "prompt_assemble" and not po.get("concept_units"):
            return True
    return False


# ═══════════════════════════════════════════════════
# Node output printers — key data surfaced to console
# ═══════════════════════════════════════════════════

def _print_node1_output(blueprint: dict):
    """Print key_concepts summary from intent_blueprint."""
    kcs = blueprint.get("key_concepts", [])
    if not kcs:
        return
    print(f"  ┌─ key_concepts ({len(kcs)}):")
    for kc in kcs[:12]:
        dim = kc.get("dimension", "?")
        src = kc.get("source", "?")[:1].upper()  # U=user_stated, I=inferred, D=defaulted
        imp = "★" if kc.get("importance") == "core" else "·"
        print(f"  │ {imp} [{dim:12s}] {src} {kc.get('text_cn', '')[:50]}")
    if len(kcs) > 12:
        print(f"  │ ... +{len(kcs) - 12} more")
    # Director notes snippet
    dn = blueprint.get("dimension_narratives", {}).get("director_notes", {})
    if dn:
        dn_cn = dn.get("cn", "") if isinstance(dn, dict) else str(dn)
        if dn_cn:
            print(f"  └─ director_notes: {dn_cn[:100]}...")


def _print_node4_output(tag_review_data: dict):
    """Print TagReviewIR classification results."""
    is_lite = "accepted_tags_lite" in tag_review_data
    accepted = tag_review_data.get("accepted_tags_lite" if is_lite else "accepted_tags", [])
    rejected = tag_review_data.get("rejected_tags_lite" if is_lite else "rejected_tags", [])
    carryover = tag_review_data.get("creative_carryover", [])
    dropped = tag_review_data.get("dropped_inferred_details", [])
    miss = tag_review_data.get("miss_tags", [])

    if accepted:
        print(f"  ┌─ ✅ accepted ({len(accepted)}):")
        for t in accepted[:15]:
            tag = t.get("tag", "?") if isinstance(t, dict) else str(t)
            basis = t.get("source", t.get("basis", "")) if isinstance(t, dict) else ""
            print(f"  │   {tag}" + (f"  [{basis}]" if basis else ""))
        if len(accepted) > 15:
            print(f"  │   ... +{len(accepted) - 15} more")
    if carryover:
        print(f"  ├─ 🔄 creative_carryover ({len(carryover)}):")
        for c in carryover[:8]:
            cn = c.get("concept_cn", "?") if isinstance(c, dict) else str(c)
            ctype = c.get("carryover_type", "") if isinstance(c, dict) else ""
            print(f"  │   {cn[:50]}" + (f"  [{ctype}]" if ctype else ""))
        if len(carryover) > 8:
            print(f"  │   ... +{len(carryover) - 8} more")
    if dropped:
        print(f"  ├─ 🗑 dropped_inferred ({len(dropped)}):")
        for d in dropped[:5]:
            cn = d.get("concept_cn", "?") if isinstance(d, dict) else str(d)
            reason = d.get("reason_type", "") if isinstance(d, dict) else ""
            print(f"  │   {cn[:50]}" + (f"  [{reason}]" if reason else ""))
        if len(dropped) > 5:
            print(f"  │   ... +{len(dropped) - 5} more")
    if rejected:
        print(f"  ├─ ❌ rejected ({len(rejected)}):")
        for r in rejected[:8]:
            tag = r.get("tag", "?") if isinstance(r, dict) else str(r)
            reason = r.get("reason_type", "") if isinstance(r, dict) else ""
            print(f"  │   {tag}" + (f"  [{reason}]" if reason else ""))
        if len(rejected) > 8:
            print(f"  │   ... +{len(rejected) - 8} more")
    if miss:
        print(f"  └─ 🔍 miss_tags ({len(miss)}):")
        for m in miss[:5]:
            cn = m.get("concept_cn", "?") if isinstance(m, dict) else str(m)
            direction = m.get("direction", "") if isinstance(m, dict) else ""
            print(f"      {cn[:50]}" + (f" → {direction[:40]}" if direction else ""))


def _print_node5_output(concept_ir):
    """Print ConceptAssemblyIR unit summary."""
    units = getattr(concept_ir, "concept_units", [])
    unresolved = getattr(concept_ir, "unresolved_concepts", [])
    if not units:
        print("  ⚠️  concept_units: [] (empty)")
        return
    print(f"  ┌─ concept_units ({len(units)}):")
    for u in units[:20]:
        uid = getattr(u, "unit_id", "?")
        text = getattr(u, "text", "")[:45]
        block = getattr(u, "block", "?")
        imp = getattr(u, "importance", "?")
        canonical = "📌" if getattr(u, "canonical", False) else "  "
        print(f"  │ {canonical} {uid} [{block:14s}] {imp[:4]:4s} {text}")
    if len(units) > 20:
        print(f"  │ ... +{len(units) - 20} more")
    if unresolved:
        print(f"  └─ ⚠️ unresolved ({len(unresolved)}):")
        for u in unresolved[:3]:
            cn = getattr(u, "concept_cn", str(u)) if hasattr(u, "concept_cn") else str(u)[:60]
            print(f"      {cn}")
    else:
        print(f"  └─ unresolved: 0")
