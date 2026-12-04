"""Step-by-step E2E — one node per invocation, one JSON file per node.

Usage:
    # Node 1 creates a new run directory
    python run_stepwise.py 1 "你的中文意图"

    # Nodes 2-7 read previous node's JSON, write their own
    python run_stepwise.py 2 <run_id>
    python run_stepwise.py 3 <run_id>
    ...
    python run_stepwise.py 7 <run_id>

Output structure:
    outputs/
      <run_id>/
        01_intent_blueprint.json
        02_blueprint_sanitizer.json
        03_blueprint_critic.json
        04_tag_retrieve_review.json
        05_prompt_assemble.json
        06_renderer.json
        07_linter.json
"""
import asyncio, json, sys, time, logging, uuid, os
from datetime import datetime
from pathlib import Path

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

LLM_BASE = {"api_key": "not-used", "base_url": "http://192.168.0.103:8080",
            "model": "model-instruct.gguf", "provider": "llama"}
LLM0I_CFG = {**LLM_BASE, "token_budget_cap": 10240}
NODE_CFG = {**LLM_BASE, "token_budget_cap": 16384}

# ── Import node functions from full_chain runner ──
from _e2e_nodes import (
    node1, node2, node3, node4, node5, node6, node7,
    new_rec, _print_node1_output, _print_node4_output, _print_node5_output,
)

# ── Per-node file naming ──
NODE_FILES = {
    1: "01_intent_blueprint.json",
    2: "02_blueprint_sanitizer.json",
    3: "03_blueprint_critic.json",
    4: "04_tag_retrieve_review.json",
    5: "05_prompt_assemble.json",
    6: "06_renderer.json",
    7: "07_linter.json",
}
# Which steps produce a blueprint (for cross-step lookup, e.g., step 5 needs latest blueprint)
_BLUEPRINT_STEPS = [1, 2, 3]


def _get_run_dir(run_id: str) -> Path:
    """Resolve the per-run directory under outputs/."""
    return _OUTPUT_DIR / run_id


def _read_node(run_dir: Path, step: int) -> dict:
    """Read a node's JSON output file. Raises FileNotFoundError if missing."""
    node_file = run_dir / NODE_FILES[step]
    with open(node_file, encoding="utf-8") as f:
        return json.load(f)


def _write_node(run_dir: Path, step: int, rec: dict) -> Path:
    """Write one node record to its own JSON file. Returns the file path."""
    node_file = run_dir / NODE_FILES[step]
    clean = {k: v for k, v in rec.items() if not k.startswith("_")}
    with open(node_file, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2, default=str)
    return node_file


def _load_upstream(run_dir: Path, current_step: int) -> dict:
    """Load the parsed_output from the immediately previous step."""
    prev_step = current_step - 1
    rec = _read_node(run_dir, prev_step)
    return rec.get("parsed_output", {})


def _load_latest_blueprint(run_dir: Path) -> dict:
    """Find the latest blueprint-producing node's parsed_output."""
    for s in reversed(_BLUEPRINT_STEPS):
        node_file = run_dir / NODE_FILES[s]
        if node_file.exists():
            rec = _read_node(run_dir, s)
            return rec.get("parsed_output", {})
    return {}


def _find_record(run_dir: Path, step: int) -> dict | None:
    """Read a specific node's record if it exists."""
    node_file = run_dir / NODE_FILES[step]
    if not node_file.exists():
        return None
    return _read_node(run_dir, step)


# ═══════════════════════════════════════════════════
# Step functions
# ═══════════════════════════════════════════════════

def step1(raw_intent: str, checkpoint_profile: str = "vanilla_sdxl"):
    """Node 1: intent_blueprint (LLM-0I) — creates run directory + 01_intent_blueprint.json."""
    run_id = f"fc_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    run_dir = _get_run_dir(run_id)
    run_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"NODE 1/7: intent_blueprint (LLM-0I)")
    print(f"Run: {run_id}  Profile: {checkpoint_profile}")
    print(f"Intent ({len(raw_intent)} chars)")
    print(f"{'='*60}")

    r1 = asyncio.run(node1(run_id, raw_intent))

    output_file = _write_node(run_dir, 1, r1)

    sv = r1["schema_validation"]
    d = r1["diagnostics"]
    ok = "PASS" if sv["strict_schema_validation_success"] else "FAIL"
    print(f"\n  parse={sv['json_parse_success']} schema={ok}  concepts={d.get('key_concepts_count','?')}  t={r1['elapsed_seconds']:.1f}s")
    if d.get("error"):
        print(f"  ERROR: {d['error'][:200]}")
        return

    blueprint = r1.get("parsed_output", {})
    _print_node1_output(blueprint)

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 2 {run_id}")


def step2(run_id: str):
    """Node 2: blueprint_sanitizer (deterministic) — reads 01, writes 02."""
    run_dir = _get_run_dir(run_id)
    blueprint = _load_upstream(run_dir, 2)

    print(f"\n{'='*60}")
    print(f"NODE 2/7: blueprint_sanitizer")
    print(f"Run: {run_id}")
    print(f"{'='*60}")

    r2 = node2(run_id, blueprint)
    output_file = _write_node(run_dir, 2, r2)

    d = r2["diagnostics"]
    err = d.get("error", "")
    changed = d.get("changed", False)
    rules = d.get("rules_run", [])
    status = "OK" if not err else f"PASSTHROUGH ({err[:60]})"
    print(f"\n  rules={rules} changed={changed}  t={r2['elapsed_seconds']:.3f}s")
    print(f"  status: {status}")
    if d.get("total_actions", 0) > 0:
        for a in d.get("actions", []):
            print(f"    [{a['rule']}] {a['target']}: removed {a['removed']}")
    else:
        print(f"  (no changes)")

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 3 {run_id}")


def step3(run_id: str):
    """Node 3: blueprint_critic (LLM) — v2.0 critique_only, reads 02, writes 03."""
    run_dir = _get_run_dir(run_id)
    blueprint = _load_upstream(run_dir, 3)

    print(f"\n{'='*60}")
    print(f"NODE 3/7: blueprint_critic (LLM) — v2.0 critique_only")
    print(f"Run: {run_id}")
    print(f"{'='*60}")

    r3 = asyncio.run(node3(run_id, blueprint))
    output_file = _write_node(run_dir, 3, r3)

    d = r3["diagnostics"]
    sv = r3["schema_validation"]
    total = d.get("critique_total_issues", 0)
    errors_c = d.get("critique_errors", 0)
    warns = d.get("critique_warnings", 0)
    pass_audit = d.get("critique_pass_audit", False)
    raw_len = d.get("raw_output_len", 0)
    status = "PASS" if sv["strict_schema_validation_success"] else "WARN"
    print(f"\n  critique_valid={d.get('critique_valid','?')}  issues={total} (errors={errors_c}, warns={warns})  pass_audit={pass_audit}")
    print(f"  schema={status}  raw_output={raw_len}chars  t={r3['elapsed_seconds']:.1f}s")
    if d.get("error"):
        print(f"  ERROR: {d['error'][:200]}")
    # Print each critique issue
    for iss in d.get("critique_issues", []):
        sev = "❌" if iss.get("severity") == "error" else "⚠️"
        print(f"  {sev} [{iss.get('type','?')}] {iss.get('concept_id','?')}: {iss.get('description','')[:120]}")
    if d.get("critique_summary"):
        print(f"  ── {d['critique_summary'][:200]}")

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 4 {run_id}")


def step4(run_id: str, checkpoint_profile: str = "vanilla_sdxl"):
    """Node 4: tag_retrieve_review (LLM-1 + retrieval) — reads 03, writes 04."""
    run_dir = _get_run_dir(run_id)
    blueprint = _load_upstream(run_dir, 4)

    print(f"\n{'='*60}")
    print(f"NODE 4/7: tag_retrieve_review (TagReviewIR LLM-1)")
    print(f"Run: {run_id}  Profile: {checkpoint_profile}")
    print(f"{'='*60}")

    r4 = asyncio.run(node4(run_id, blueprint, checkpoint_profile))
    output_file = _write_node(run_dir, 4, r4)

    d = r4["diagnostics"]
    sv = r4["schema_validation"]
    status = "OK" if sv["json_parse_success"] else "FAIL"
    print(f"\n  parse={sv['json_parse_success']}  accepted={d.get('accepted_count','?')}  rejected={d.get('rejected_count','?')}  carryover={d.get('carryover_count','?')}  t={r4['elapsed_seconds']:.1f}s")
    if d.get("error"):
        print(f"  ERROR: {d['error'][:200]}")
        return

    tag_review_data = r4.get("parsed_output", {})
    _print_node4_output(tag_review_data)

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 5 {run_id}")


def step5(run_id: str, checkpoint_profile: str = "vanilla_sdxl"):
    """Node 5: prompt_assemble (Thin LLM) — reads 04 + blueprint, writes 05."""
    run_dir = _get_run_dir(run_id)

    # tag_review_data comes from Node 4
    tag_review_rec = _find_record(run_dir, 4)
    tag_review_data = tag_review_rec.get("parsed_output", {}) if tag_review_rec else {}

    # blueprint comes from the latest blueprint node (1, 2, or 3)
    blueprint = _load_latest_blueprint(run_dir)

    print(f"\n{'='*60}")
    print(f"NODE 5/7: prompt_assemble (Thin LLM)")
    print(f"Run: {run_id}  Profile: {checkpoint_profile}")
    print(f"{'='*60}")

    r5 = asyncio.run(node5(run_id, tag_review_data, blueprint, checkpoint_profile))
    output_file = _write_node(run_dir, 5, r5)

    d = r5["diagnostics"]
    sv = r5["schema_validation"]
    status = "OK" if sv["strict_schema_validation_success"] else "FAIL"
    print(f"\n  parse={sv['json_parse_success']} schema={status}  units={d.get('concept_units_count','?')}  t={r5['elapsed_seconds']:.1f}s")
    if d.get("error"):
        print(f"  ERROR: {d['error'][:200]}")
        return

    concept_ir = r5.get("_concept_assembly_ir")
    if concept_ir:
        _print_node5_output(concept_ir)

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 6 {run_id}")


def step6(run_id: str, checkpoint_profile: str = "vanilla_sdxl"):
    """Node 6: renderer (deterministic) — reads 05, writes 06."""
    run_dir = _get_run_dir(run_id)
    r5_rec = _find_record(run_dir, 5)

    if not r5_rec:
        print("ERROR: Node 5 not found")
        return

    concept_ir_data = r5_rec.get("parsed_output", {})
    if not concept_ir_data or not concept_ir_data.get("concept_units"):
        print("ERROR: Node 5 produced no concept_units")
        return

    from sdxl_assets.glossary.src.prompt_assembly_ir import ConceptAssemblyIR
    concept_ir = ConceptAssemblyIR.model_validate(concept_ir_data)

    print(f"\n{'='*60}")
    print(f"NODE 6/7: renderer")
    print(f"Run: {run_id}  Profile: {checkpoint_profile}")
    print(f"{'='*60}")

    r6 = node6(run_id, concept_ir, checkpoint_profile)
    output_file = _write_node(run_dir, 6, r6)

    d = r6["diagnostics"]
    overflow = "OVERFLOW" if r6.get("core_concept_overflow") else "OK"
    print(f"\n  pos_g={d.get('positive_g_chars','?')}chars  pos_l={d.get('positive_l_chars','?')}chars")
    print(f"  trimmed={d.get('trimmed_units','?')}  core_overflow={overflow}  t={r6['elapsed_seconds']:.3f}s")

    po = r6.get("parsed_output", {})
    print(f"\n  === FINAL PROMPTS ===")
    print(f"  positive_g ({len(po.get('positive_text_g',''))} chars):")
    print(f"    {po.get('positive_text_g','')}")
    print(f"\n  positive_l ({len(po.get('positive_text_l',''))} chars):")
    print(f"    {po.get('positive_text_l','')}")
    print(f"\n  negative_g:")
    print(f"    {po.get('negative_text_g','')[:200]}")

    print(f"\n  >>> Saved: {output_file}")
    print(f"  >>> Next: python run_stepwise.py 7 {run_id}")


def step7(run_id: str):
    """Node 7: linter (deterministic) — reads 06 + 05, writes 07."""
    run_dir = _get_run_dir(run_id)
    r6_rec = _find_record(run_dir, 6)
    r5_rec = _find_record(run_dir, 5)

    if not r6_rec:
        print("ERROR: Node 6 not found")
        return

    # Reconstruct render_output and assembly_input from cross-step snapshots
    from types import SimpleNamespace

    r5_snap = (r5_rec or {}).get("assembly_input_snapshot", {}) if r5_rec else {}
    r6_snap = (r6_rec or {}).get("render_output_snapshot", {})

    render_output = SimpleNamespace(
        positive_text_g=r6_snap.get("positive_text_g", ""),
        positive_text_l=r6_snap.get("positive_text_l", ""),
        negative_text_g=r6_snap.get("negative_text_g", ""),
        negative_text_l=r6_snap.get("negative_text_l", ""),
        renderer_diagnostics=SimpleNamespace(
            blocks=[], trimmed_units=[],
            core_concept_overflow=False,
            overflow_unit_ids=[],
            semantic_under_materialization=False,
        ),
    )

    if r5_snap:
        assembly_input = SimpleNamespace(
            accepted_tags=r5_snap.get("accepted_tags", []),
            creative_carryover=r5_snap.get("creative_carryover", []),
            dropped_inferred_details=r5_snap.get("dropped_inferred_details", []),
            rejected_tags=r5_snap.get("rejected_tags", []),
            miss_tags=r5_snap.get("miss_tags", []),
            checkpoint_profile=r5_snap.get("checkpoint_profile", "vanilla_sdxl"),
            positive_word_budget_max=r5_snap.get("positive_word_budget_max", 300),
            selected_loras=[],
        )
    else:
        print("WARNING: No assembly_input_snapshot from Node 5 — linter will skip")
        assembly_input = None

    print(f"\n{'='*60}")
    print(f"NODE 7/7: linter")
    print(f"Run: {run_id}")
    print(f"{'='*60}")

    r7 = node7(run_id, render_output, assembly_input)
    output_file = _write_node(run_dir, 7, r7)

    d = r7["diagnostics"]
    print(f"\n  passed={d.get('passed','?')}  violations={d.get('violations','?')}  warnings={d.get('warnings','?')}  t={r7['elapsed_seconds']:.3f}s")
    if d.get("skipped"):
        print(f"  SKIPPED: {d.get('reason', '?')}")
        return

    # ── Chain summary ──
    print(f"\n  === CHAIN COMPLETE ===")
    print(f"  Run dir: {run_dir}")
    for step_num in range(1, 8):
        rec = _find_record(run_dir, step_num)
        if rec:
            sv = rec["schema_validation"]
            n = rec["node_id"]
            ok = "OK" if sv["strict_schema_validation_success"] else ("ERR" if rec.get("diagnostics", {}).get("error") else "WARN")
            print(f"    [{ok}] {NODE_FILES[step_num]} -> {n}")
        else:
            print(f"    [ -- ] {NODE_FILES[step_num]} (not run)")

    print(f"\n  >>> Saved: {output_file}")


# ═══════════════════════════════════════════════════
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("step", type=int, choices=[1, 2, 3, 4, 5, 6, 7])
    parser.add_argument("arg", nargs="?", default="")
    parser.add_argument("--profile", default="vanilla_sdxl")
    args = parser.parse_args()

    steps = {1: step1, 2: step2, 3: step3, 4: step4, 5: step5, 6: step6, 7: step7}
    fn = steps[args.step]

    if args.step == 1:
        intent = args.arg or "一个年轻的学生女孩，在女仆咖啡店内，做出标志性的女仆营业动作，俏皮可爱，黑白色女仆装。"
        fn(intent, args.profile)
    elif args.step in (4, 5, 6):
        fn(args.arg, args.profile)
    else:
        fn(args.arg)
