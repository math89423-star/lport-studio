"""PROMPTASSEMBLE_PHASE3_REAL_LLM_CONTRACT_SMOKE

Run real Thin LLM (local 8B lite) against 5 D0/D1/D2 normal pool samples.
Fallback deterministic path is comparison only — pass/fail decided by real LLM output.

Usage:
    cd <仓库根>
    set PYTHONPATH=app/backend
    python app/plugins/functional/visual_blueprint_system/_integration_tests/run_promptassemble_real_llm_smoke.py

Output:
    _integration_tests/outputs/promptassemble_real_llm_smoke_<timestamp>.jsonl
"""

import asyncio
import json
import sys
import time
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# ── Path setup ──
_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
_BACKEND = _PROJECT_ROOT / "app" / "backend"
_SRC = _BACKEND / "src"
_PLUGINS = _PROJECT_ROOT / "app" / "plugins"
_PLUGINS_FUNC = _PLUGINS / "functional"

for _p in [_PROJECT_ROOT, _BACKEND, _SRC, _PLUGINS, _PLUGINS_FUNC]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_OUTPUT_DIR = Path(__file__).parent / "outputs"
_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
_logger = logging.getLogger("promptassemble_real_llm_smoke")

# ── Constants ──
RETEST_JSONL = (
    _PROJECT_ROOT / "docs" / "PROMPT_REPAIR_SPRINT_TAGREVIEWIR_DRAFT"
    / "TAGREVIEWIR_D0_D1_D2_RETEST_RESULTS.jsonl"
)
LOCAL_LLM_CONFIG_ID = "local-llama-8b"  # adjust to match your DB


def load_samples() -> List[dict]:
    """Load 5 normal pool + 1 excluded sample from D0/D1/D2 retest JSONL."""
    samples = []
    with open(RETEST_JSONL, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            samples.append(d)
    _logger.info("Loaded %d samples from retest JSONL", len(samples))
    return samples


def build_tagreviewir_v2_dict(sample: dict) -> dict:
    """Extract TagReviewIRV2 dict from a retest sample record.

    Uses parsed_after_semantic_repair as the authoritative v2 output.
    Also merges top-level creative_carryover / dropped_inferred_details if present.
    """
    parsed = sample.get("parsed_after_semantic_repair", {})
    if not parsed:
        _logger.warning("Sample %s has no parsed_after_semantic_repair", sample.get("scenario_id"))
        return {}

    # Build a dict that looks like TagReviewIRV2
    result = {
        "meta": parsed.get("meta", {"version": "2.2.0"}),
        "accepted_tags": parsed.get("accepted_tags", []),
        "rejected_tags": parsed.get("rejected_tags", []),
        "miss_tags": parsed.get("miss_tags", []),
        "creative_carryover": parsed.get("creative_carryover", []),
        "dropped_inferred_details": parsed.get("dropped_inferred_details", []),
        "uncertain_tags": parsed.get("uncertain_tags", []),
        "coverage_audit": parsed.get("coverage_audit", []),
        "source_alignment_warnings": parsed.get("source_alignment_warnings", []),
        "tool_trace": parsed.get("tool_trace", []),
        "diagnostics": parsed.get("diagnostics", {}),
        "schema_version": parsed.get("meta", {}).get("version", "2.2.0"),
        "passthrough": sample.get("raw_input", {}).get("passthrough", {}),
        "raw_tag_fallback": "",
    }

    # Merge top-level creative_carryover / dropped_inferred_details if they exist at top level
    # (some retest records have them at both levels)
    top_cc = sample.get("creative_carryover", [])
    if top_cc and not result["creative_carryover"]:
        result["creative_carryover"] = top_cc
    top_dd = sample.get("dropped_inferred_details", [])
    if top_dd and not result["dropped_inferred_details"]:
        result["dropped_inferred_details"] = top_dd

    return result


def build_raw_blueprint(sample: dict) -> dict:
    """Extract blueprint context from the sample's raw_input."""
    raw_input = sample.get("raw_input", {})
    # raw_input might be the full TagReviewIR input dict
    # Try to find blueprint-level data
    blueprint = {
        "passthrough": raw_input.get("passthrough", {}),
        "dimension_narratives": raw_input.get("dimension_narratives", {}),
        "key_concepts": raw_input.get("key_concepts", []),
    }
    return blueprint


async def run_thin_llm(
    llm_client,
    system_prompt: str,
    user_prompt: str,
    llm_config: dict,
) -> dict:
    """Call real LLM and return raw response."""
    try:
        response = await llm_client.chat(
            system_prompt, user_prompt,
            llm_config=llm_config,
            tools=None,
            tool_executor=None,
        )
        content = response.get("content", "") if isinstance(response, dict) else str(response)
        return {
            "success": True,
            "raw_content": content,
            "response_meta": {
                k: v for k, v in (response.items() if isinstance(response, dict) else [])
                if k not in ("content",)
            },
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "raw_content": "",
        }


def parse_concept_assembly_ir(raw_text: str) -> dict:
    """Parse ConceptAssemblyIR from LLM output text."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove opening fence
        text = "\n".join(lines[1:])
        # Remove closing fence
        if "```" in text:
            text = text.rsplit("```", 1)[0]
        text = text.strip()

    try:
        decoder = json.JSONDecoder()
        result, _ = decoder.raw_decode(text)
        return {
            "parse_success": True,
            "parsed": result,
            "error": None,
        }
    except (json.JSONDecodeError, ValueError) as e:
        return {
            "parse_success": False,
            "parsed": None,
            "error": str(e),
        }


def validate_concept_assembly_ir(parsed: dict) -> dict:
    """Validate parsed dict against ConceptAssemblyIR schema."""
    try:
        from sdxl_assets.glossary.src.prompt_assembly_ir import (
            ConceptAssemblyIR,
        )
        ir = ConceptAssemblyIR.model_validate(parsed)
        return {
            "schema_valid": True,
            "validated": ir.model_dump(),
            "error": None,
        }
    except Exception as e:
        return {
            "schema_valid": False,
            "validated": None,
            "error": str(e),
        }


async def run_single_sample(
    llm_client,
    llm_config: dict,
    sample: dict,
    skill_loader,
    tier: str = "lite",
) -> dict:
    """Run full Phase 3 pipeline on one sample: adapter → thin LLM → renderer → linter."""
    scenario_id = sample.get("scenario_id", "unknown")
    _logger.info("=== Running: %s (tier=%s) ===", scenario_id, tier)

    result = {
        "scenario_id": scenario_id,
        "tier": tier,
        "timestamp": datetime.now().isoformat(),
    }

    try:
        # ── Step 1: Build TagReviewIRV2 dict ──
        tag_review_dict = build_tagreviewir_v2_dict(sample)
        blueprint = build_raw_blueprint(sample)
        raw_intent_text = sample.get("raw_input", {}).get("raw_intent", "")
        result["tag_review_v2_keys"] = list(tag_review_dict.keys())
        result["accepted_count"] = len(tag_review_dict.get("accepted_tags", []))
        result["rejected_count"] = len(tag_review_dict.get("rejected_tags", []))
        result["carryover_count"] = len(tag_review_dict.get("creative_carryover", []))
        result["dropped_count"] = len(tag_review_dict.get("dropped_inferred_details", []))
        result["miss_count"] = len(tag_review_dict.get("miss_tags", []))

        # ── Step 2: Run adapter ──
        from sdxl_assets.glossary.src.tagreviewir_to_promptassemble_adapter import (
            TagReviewIRToPromptAssembleAdapter,
        )
        from sdxl_assets.glossary.src.tag_review_ir import TagReviewIRV2

        try:
            tag_review_v2 = TagReviewIRV2.model_validate(tag_review_dict)
        except Exception as e:
            _logger.warning("TagReviewIRV2 validation: %s — using dict passthrough", e)
            tag_review_v2 = TagReviewIRV2(
                accepted_tags=tag_review_dict.get("accepted_tags", []),
                rejected_tags=tag_review_dict.get("rejected_tags", []),
                miss_tags=tag_review_dict.get("miss_tags", []),
                creative_carryover=tag_review_dict.get("creative_carryover", []),
                dropped_inferred_details=tag_review_dict.get("dropped_inferred_details", []),
                uncertain_tags=tag_review_dict.get("uncertain_tags", []),
                coverage_audit=tag_review_dict.get("coverage_audit", []),
            )

        adapter = TagReviewIRToPromptAssembleAdapter()
        checkpoint_profile = tag_review_dict.get("meta", {}).get("checkpoint_profile", "vanilla_sdxl")
        assembly_input = adapter.adapt(
            tag_review_v2,
            blueprint=blueprint,
            raw_intent=raw_intent_text,
            checkpoint_profile=checkpoint_profile,
        )
        result["prompt_assemble_input"] = {
            "checkpoint_profile": assembly_input.checkpoint_profile,
            "accepted_tags_count": len(assembly_input.accepted_tags),
            "creative_carryover_count": len(assembly_input.creative_carryover),
            "dropped_count": len(assembly_input.dropped_inferred_details),
            "rejected_count": len(assembly_input.rejected_tags),
            "miss_count": len(assembly_input.miss_tags),
        }

        # ── Step 3: Load system prompt ──
        system = skill_loader.load_skill("prompt_assemble", "en", tier=tier)
        if not system:
            _logger.error("Skill not found for tier=%s", tier)
            result["error"] = f"Skill not found for tier={tier}"
            return result

        result["system_prompt_name"] = f"prompt_assemble.{tier}.en.md"
        result["system_prompt_len"] = len(system)

        # ── Step 4: Build user prompt ──
        from visual_blueprint_system.prompt_assemble.plugin import PromptAssemblePlugin
        plugin = PromptAssemblePlugin()
        user_prompt = plugin._build_phase3_user_prompt(assembly_input)
        result["user_prompt_len"] = len(user_prompt)

        # ── Step 5: Call real LLM ──
        llm_result = await run_thin_llm(llm_client, system, user_prompt, llm_config)
        result["raw_thin_llm_output"] = llm_result.get("raw_content", "")[:3000]  # truncate for JSONL
        result["raw_thin_llm_output_len"] = len(llm_result.get("raw_content", ""))
        result["llm_call_success"] = llm_result["success"]
        if not llm_result["success"]:
            result["llm_error"] = llm_result.get("error", "unknown")

        # ── Step 6: Parse ConceptAssemblyIR ──
        parse_result = parse_concept_assembly_ir(llm_result.get("raw_content", ""))
        result["json_parse_success"] = parse_result["parse_success"]
        result["json_parse_error"] = parse_result.get("error")

        if parse_result["parse_success"]:
            # ── Step 7: Schema validate ──
            schema_result = validate_concept_assembly_ir(parse_result["parsed"])
            result["schema_validation_success"] = schema_result["schema_valid"]
            result["schema_validation_error"] = schema_result.get("error")

            if schema_result["schema_valid"]:
                concept_ir_dict = schema_result["validated"]
                result["concept_assembly_ir"] = {
                    "total_units": len(concept_ir_dict.get("concept_units", [])),
                    "unresolved_count": len(concept_ir_dict.get("unresolved_concepts", [])),
                    "warning_count": len(concept_ir_dict.get("assembly_warnings", [])),
                }
                result["fallback_used"] = False
                result["fallback_reason"] = None

                # ── Step 8: Render ──
                from sdxl_assets.glossary.src.prompt_assembly_ir import (
                    ConceptAssemblyIR,
                )
                from visual_blueprint_system.prompt_assemble.renderer import render_prompts

                assembly_ir = ConceptAssemblyIR.model_validate(concept_ir_dict)
                render_output = render_prompts(
                    assembly_ir,
                    checkpoint_profile=checkpoint_profile,
                )
                result["positive_g"] = render_output.positive_text_g
                result["positive_l"] = render_output.positive_text_l
                result["negative_g"] = render_output.negative_text_g
                result["negative_l"] = render_output.negative_text_l
                result["positive_g_len"] = len(render_output.positive_text_g)
                result["positive_l_len"] = len(render_output.positive_text_l)

                # ── Step 9: Linter ──
                from visual_blueprint_system.prompt_assemble.phase3_linter import (
                    lint_render_output,
                )
                lint_report = lint_render_output(render_output, assembly_input)
                result["linter_report"] = lint_report.to_dict()

                # ── Step 10: Safety & provenance ──
                result["safety_report"] = render_output.safety_report.model_dump() if render_output.safety_report else {}
                result["provenance"] = {
                    "entries_count": len(render_output.provenance_trace.entries) if render_output.provenance_trace else 0,
                }
                result["renderer_diagnostics"] = render_output.renderer_diagnostics.model_dump() if render_output.renderer_diagnostics else {}

                # ── Step 11: Gate metrics ──
                result["gate_metrics"] = {
                    "json_parse_ok": result["json_parse_success"],
                    "schema_validate_ok": result["schema_validation_success"],
                    "positive_g_non_empty": len(render_output.positive_text_g) > 0,
                    "positive_l_non_empty": len(render_output.positive_text_l) > 0,
                    "negative_g_non_empty": len(render_output.negative_text_g) > 0,
                    "linter_passed": lint_report.passed,
                    "no_forbidden_leakage": not lint_report.exclude_from_ab_normal_pool,
                    "accepted_tags_consumed": result["concept_assembly_ir"].get("total_units", 0) > 0,
                }
            else:
                # Schema validation failed → deterministic fallback
                result["fallback_used"] = True
                result["fallback_reason"] = f"schema_validation_failed: {schema_result.get('error')}"
                _run_deterministic_fallback(result, assembly_input, checkpoint_profile)
        else:
            # JSON parse failed → deterministic fallback
            result["fallback_used"] = True
            result["fallback_reason"] = f"json_parse_failed: {parse_result.get('error')}"
            _run_deterministic_fallback(result, assembly_input, checkpoint_profile)

    except Exception as e:
        _logger.error("Sample %s failed: %s", scenario_id, e, exc_info=True)
        result["error"] = str(e)

    return result


def _run_deterministic_fallback(result: dict, assembly_input, checkpoint_profile: str):
    """Run deterministic fallback and record as comparison (NOT primary pass)."""
    from sdxl_assets.glossary.src.prompt_assembly_ir import (
        ConceptAssemblyIR, ConceptUnit, ConceptAssemblyDiagnostics,
    )
    from visual_blueprint_system.prompt_assemble.renderer import render_prompts
    from visual_blueprint_system.prompt_assemble.phase3_linter import lint_render_output

    # Build minimal concept IR
    units = []
    for i, tag in enumerate(assembly_input.accepted_tags):
        tag_name = tag.get("tag", "")
        if not tag_name:
            continue
        dim = tag.get("dimension", "character")
        block = _dim_to_block(dim)
        units.append(ConceptUnit(
            unit_id=f"cu_fb_{i:03d}",
            source="accepted_tag",
            source_ref=f"tag:{tag_name}",
            text=tag_name,
            unit_type="canonical_tag",
            dimension=dim,
            block=block,
            importance="supporting",
            salience=100,
            canonical=True,
            must_keep=False,
            reason="DETERMINISTIC FALLBACK — LLM output was unparseable",
        ).model_dump())

    concept_ir = ConceptAssemblyIR(
        meta={"producer_node": "deterministic_fallback", "version": "3.0.0-fallback"},
        concept_units=units,
        diagnostics=ConceptAssemblyDiagnostics(
            total_concept_units=len(units),
            accepted_tag_units=len(units),
        ),
    )

    render_output = render_prompts(concept_ir, checkpoint_profile=checkpoint_profile)
    lint_report = lint_render_output(render_output, assembly_input)

    result["concept_assembly_ir"] = {"total_units": len(units), "FALLBACK": True}
    result["positive_g"] = render_output.positive_text_g
    result["positive_l"] = render_output.positive_text_l
    result["negative_g"] = render_output.negative_text_g
    result["negative_l"] = render_output.negative_text_l
    result["linter_report"] = lint_report.to_dict()
    result["safety_report"] = render_output.safety_report.model_dump() if render_output.safety_report else {}
    result["gate_metrics"] = {
        "json_parse_ok": False,
        "FALLBACK_PATH": True,
        "positive_g_non_empty": len(render_output.positive_text_g) > 0,
    }


def _dim_to_block(dimension: str) -> str:
    _MAP = {
        "character": "subject", "body": "appearance", "clothing": "clothing",
        "pose": "pose_action", "expression": "expression",
        "composition": "composition", "scene": "scene",
        "lighting": "lighting", "object": "object_details",
        "style": "style", "quality": "quality",
    }
    return _MAP.get((dimension or "").lower(), "misc")


async def main():
    """Run the real LLM smoke on 5 normal pool samples."""
    # ── Load samples ──
    samples = load_samples()
    normal_pool = [s for s in samples if s.get("pool") == "normal"]
    excluded_pool = [s for s in samples if s.get("pool") != "normal"]
    _logger.info("Normal pool: %d, Excluded: %d", len(normal_pool), len(excluded_pool))

    # ── Setup LLM client ──
    from functional.common.llm.llm_client import LLMClient

    # Use hardcoded local config (DB has no configs in this env)
    LOCAL_8B_CONFIG = {
        "api_key": "not-used",
        "base_url": "http://192.168.0.102:8080",
        "model": "model-instruct.gguf",
        "provider": "llama",
        "token_budget_cap": 16384,
    }
    local_config = LOCAL_8B_CONFIG

    llm_client = LLMClient()

    # ── Load skill loader ──
    from visual_blueprint_system.prompt_assemble.core.skill_loader import SkillLoader
    skill_loader = SkillLoader()

    # ── Run on 5 normal pool samples with lite tier (local 8B) ──
    results = []

    _logger.info("Will run 1 tier: lite (local 8B)")

    for sample in normal_pool[:5]:
        sid = sample.get("scenario_id", "?")
        _logger.info(">>> Sample: %s, Tier: lite", sid)
        row = await run_single_sample(
            llm_client, local_config, sample, skill_loader, tier="lite",
        )
        results.append(row)
        _logger.info("<<< %s/lite: parse=%s schema=%s fallback=%s",
                     sid,
                     row.get("json_parse_success"),
                     row.get("schema_validation_success"),
                     row.get("fallback_used"))

    # ── Also run excluded sample as diagnostic ──
    for sample in excluded_pool:
        sid = sample.get("scenario_id", "?")
        _logger.info(">>> DIAGNOSTIC: %s, Tier: lite", sid)
        row = await run_single_sample(
            llm_client, local_config, sample, skill_loader, tier="lite",
        )
        row["diagnostic_sample"] = True
        results.append(row)

    # ── Write output ──
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = _OUTPUT_DIR / f"promptassemble_real_llm_smoke_{ts}.jsonl"
    with open(output_path, "w", encoding="utf-8") as f:
        for row in results:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    _logger.info("Results written to: %s", output_path)

    # ── Print summary ──
    print("\n" + "=" * 70)
    print("REAL LLM SMOKE RESULTS SUMMARY")
    print("=" * 70)
    for row in results:
        sid = row.get("scenario_id", "?")
        tier = row.get("tier", "?")
        parse = row.get("json_parse_success", False)
        schema = row.get("schema_validation_success", False)
        fallback = row.get("fallback_used", True)
        pos_g = len(row.get("positive_g", ""))
        linter = row.get("linter_report", {}).get("passed", False) if row.get("linter_report") else False
        gate = row.get("gate_metrics", {})
        status = "✅ PASS" if (parse and schema and not fallback and linter) else "❌ FAIL"
        diag = " [DIAGNOSTIC]" if row.get("diagnostic_sample") else ""
        print(f"{status}{diag} {sid}/{tier}: parse={parse} schema={schema} fallback={fallback} pos_g={pos_g}chars linter={linter}")
        if not parse:
            print(f"       parse_error: {row.get('json_parse_error', '')[:120]}")
        if not schema:
            print(f"       schema_error: {row.get('schema_validation_error', '')[:120]}")
        if fallback:
            print(f"       fallback_reason: {row.get('fallback_reason', '')[:120]}")

    # Print a sample of the actual LLM output for inspection
    print("\n" + "=" * 70)
    print("SAMPLE RAW LLM OUTPUT (first 500 chars of first normal sample)")
    print("=" * 70)
    for row in results:
        if not row.get("diagnostic_sample") and row.get("raw_thin_llm_output"):
            print(f"\n--- {row.get('scenario_id')}/{row.get('tier')} ---")
            print(row["raw_thin_llm_output"][:500])
            break

    # Print final prompt examples
    print("\n" + "=" * 70)
    print("SAMPLE FINAL PROMPTS (first normal sample that passed)")
    print("=" * 70)
    for row in results:
        if not row.get("diagnostic_sample") and not row.get("fallback_used"):
            print(f"\n--- {row.get('scenario_id')}/{row.get('tier')} ---")
            print(f"positive_g ({row.get('positive_g_len', 0)} chars):")
            print(row.get("positive_g", "")[:400])
            print(f"\npositive_l ({row.get('positive_l_len', 0)} chars):")
            print(row.get("positive_l", "")[:400])
            print(f"\nnegative_g:")
            print(row.get("negative_g", "")[:300])
            break

    return results


if __name__ == "__main__":
    asyncio.run(main())
