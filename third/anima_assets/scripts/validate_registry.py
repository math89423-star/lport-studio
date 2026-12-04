"""
Anima Prompt Asset Registry — Validation Script v0.1.1
======================================================
Validates all JSONL files in anima_assets/registry/ against:
1. JSON Schema (anima_asset_registry_schema_v0_1_1.json, fallback to v0.1)
2. Hard constraints from the build plan that cannot be expressed in JSON Schema alone

Usage:
    python anima_assets/scripts/validate_registry.py
    python anima_assets/scripts/validate_registry.py --file artist_anchor.jsonl
    python anima_assets/scripts/validate_registry.py --verbose

Exit code: 0 = all valid, 1 = errors found
"""

import json
import os
import sys
import re
import argparse
from pathlib import Path
from collections import defaultdict

HAS_JSONSCHEMA = False
try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    pass


# --- Paths ---
ROOT = Path(__file__).resolve().parent.parent
REGISTRY_DIR = ROOT / "registry"
SCHEMA_DIR = ROOT / "schemas"
SCHEMA_PATH_V0_1_1 = SCHEMA_DIR / "anima_asset_registry_schema_v0_1_1.json"
SCHEMA_PATH_V0_1 = SCHEMA_DIR / "anima_asset_registry_schema_v0_1.json"
# Prefer v0.1.1, fallback to v0.1
SCHEMA_PATH = SCHEMA_PATH_V0_1_1 if SCHEMA_PATH_V0_1_1.exists() else SCHEMA_PATH_V0_1

# --- Asset type to filename mapping ---
ASSET_TYPE_FILE = {
    "source_registry": "source_registry.jsonl",
    "artist_anchor": "artist_anchor.jsonl",
    "franchise_ip_anchor": "franchise_ip_anchor.jsonl",
    "character_anchor": "character_anchor.jsonl",
    "style_genre_anchor": "style_genre_anchor.jsonl",
    "style_recipe_bundle": "style_recipe_bundle.jsonl",
    "lora_adapter_anchor": "lora_adapter_anchor.jsonl",
    "prompt_test_evidence": "prompt_test_evidence.jsonl",
    "review_audit_log": "review_audit_log.jsonl",
}

# Reverse mapping
FILE_ASSET_TYPE = {v: k for k, v in ASSET_TYPE_FILE.items()}

# ID prefix to asset type
ID_PREFIX_MAP = {
    "source.": "source_registry",
    "artist.": "artist_anchor",
    "ip.": "ip_anchor",  # franchise_ip_anchor
    "char.": "character_anchor",
    "style.": "style_genre_anchor",
    "recipe.": "style_recipe_bundle",
    "lora.": "lora_adapter_anchor",
    "test.": "prompt_test_evidence",
    "audit.": "review_audit_log",
}

# Chinese character detection pattern
CN_PATTERN = re.compile(r"[一-鿿㐀-䶿]")

# Severity levels
SEVERITY_ERROR = "ERROR"
SEVERITY_WARNING = "WARNING"
SEVERITY_INFO = "INFO"

# v0.1.1 optional fields (missing = WARNING, not ERROR)
V0_1_1_OPTIONAL_FIELDS = [
    "recognition_profile",
    "selection_policy",
    "local_behavior_profile",
]


def load_schema():
    """Load the JSON Schema file."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_jsonl_lines(filepath):
    """Load all valid JSON lines from a JSONL file. Returns list of (line_number, dict, raw_line)."""
    results = []
    if not os.path.exists(filepath):
        return results
    with open(filepath, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            try:
                obj = json.loads(stripped)
                results.append((i, obj, stripped))
            except json.JSONDecodeError as e:
                results.append((i, None, stripped))
                results[-1] = (i, {"__parse_error__": str(e)}, stripped)
    return results


def validate_schema_line(obj, schema, schema_validator):
    """Validate a single object against the JSON Schema. Returns list of (severity, message) tuples."""
    errors = []
    if "__parse_error__" in obj:
        errors.append((SEVERITY_ERROR, f"JSON parse error: {obj['__parse_error__']}"))
        return errors
    if not HAS_JSONSCHEMA:
        return errors  # skip schema validation if jsonschema not installed
    try:
        jsonschema.validate(obj, schema, cls=schema_validator)
    except jsonschema.ValidationError as e:
        errors.append((SEVERITY_ERROR, f"Schema violation: {e.message} (at {'/'.join(str(p) for p in e.absolute_path)})"))
    return errors


def validate_hard_constraints(obj, asset_type):
    """Apply hard constraints from the build plan. Returns list of (severity, message) tuples."""
    errors = []
    asset_id = obj.get("asset_id", "?")
    review = obj.get("review", {})
    status = review.get("status", "candidate")
    is_active = status in ("active",)

    # --- Common constraints for active assets ---
    # Skip meta-asset types that are reference data, not prompt assets
    META_ASSET_TYPES = ("source_registry", "review_audit_log")
    if is_active and asset_type not in META_ASSET_TYPES:
        evidence = obj.get("evidence", {})
        source_ids = evidence.get("source_ids", [])
        local_test_ids = evidence.get("local_test_ids", [])

        if not source_ids:
            errors.append((SEVERITY_ERROR, f"[{asset_id}] active asset must have non-empty source_ids"))
        if not local_test_ids:
            errors.append((SEVERITY_ERROR, f"[{asset_id}] active asset must have non-empty local_test_ids"))

    # --- artist_anchor ---
    if asset_type == "artist_anchor":
        pt = obj.get("prompt_tokens", {})
        preferred = pt.get("anima_preferred", "")
        if preferred and not preferred.startswith("@"):
            errors.append((SEVERITY_ERROR, f"[{asset_id}] artist anima_preferred must start with '@', got: {preferred}"))

        # ── v0.1.1 optional field checks ──
        for field in V0_1_1_OPTIONAL_FIELDS:
            if field not in obj:
                errors.append((SEVERITY_WARNING, f"[{asset_id}] missing optional v0.1.1 field: {field}"))

        # ── v0.1.1 selection_policy cross-validations ──
        sp = obj.get("selection_policy")
        risks_obj = obj.get("risks", {})

        if sp and isinstance(sp, dict):
            auto_sel = sp.get("auto_select_allowed")
            user_sel = sp.get("user_select_allowed")
            req_confirm = sp.get("requires_user_confirmation")

            # Rule 2: dead entry — both selection paths blocked
            if auto_sel is False and user_sel is False:
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] selection_policy: auto_select_allowed=false AND user_select_allowed=false — dead entry"))

            # Rule 3: safety violation — living artist without confirmation
            living_sensitive = risks_obj.get("living_artist_sensitive")
            if req_confirm is False and living_sensitive is True:
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] selection_policy: requires_user_confirmation=false but living_artist_sensitive=true — safety violation"))

            # Rule 4: logic contradiction — requiring confirmation but allowing auto-select
            if req_confirm is True and auto_sel is True:
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] selection_policy: requires_user_confirmation=true but auto_select_allowed=true — logic contradiction"))

        # ── v0.1.1 local_behavior_profile cross-validations ──
        lbp = obj.get("local_behavior_profile")
        benchmark = obj.get("benchmark", {})

        if lbp and isinstance(lbp, dict):
            tested = lbp.get("tested")
            sample_count = benchmark.get("sample_count", 0)

            # Rule 5: data inconsistency — tested but no samples
            if tested is True and sample_count == 0:
                errors.append((SEVERITY_INFO,
                    f"[{asset_id}] local_behavior_profile.tested=true but benchmark.sample_count=0 — data inconsistency"))

    # --- character_anchor ---
    if asset_type == "character_anchor":
        if is_active:
            pp = obj.get("prompt_policy", {})
            anchor_tags = pp.get("minimal_anchor_tags", [])
            binding = pp.get("default_binding_sentence", "")
            if len(anchor_tags) < 3:
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] active character must have >=3 minimal_anchor_tags, got {len(anchor_tags)}"
                ))
            if not binding:
                errors.append((SEVERITY_ERROR, f"[{asset_id}] active character must have non-empty default_binding_sentence"))

        # display_zh should not equal anima_preferred
        pt = obj.get("prompt_tokens", {})
        names = obj.get("names", {})
        display_zh = names.get("display_zh", "")
        anima_preferred = pt.get("anima_preferred", "")
        if display_zh and anima_preferred and CN_PATTERN.search(anima_preferred):
            errors.append((SEVERITY_ERROR,
                f"[{asset_id}] anima_preferred should not be Chinese: {anima_preferred}"
            ))

    # --- franchise_ip_anchor ---
    if asset_type == "franchise_ip_anchor":
        pt = obj.get("prompt_tokens", {})
        names = obj.get("names", {})
        display_zh = names.get("display_zh", "")
        anima_preferred = pt.get("anima_preferred", "")
        if display_zh and anima_preferred and CN_PATTERN.search(anima_preferred):
            errors.append((SEVERITY_ERROR,
                f"[{asset_id}] IP anima_preferred should not be Chinese display_zh: {anima_preferred}"
            ))

    # --- style_recipe_bundle ---
    if asset_type == "style_recipe_bundle":
        if is_active:
            artist_anchors = obj.get("artist_anchors", {})
            primary = artist_anchors.get("primary_artist_ids", [])
            secondary = artist_anchors.get("secondary_artist_ids", [])
            no_artist_reason = artist_anchors.get("no_artist_reason", "")
            if not primary and not secondary and not no_artist_reason:
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] active recipe must reference at least one artist_anchor or set no_artist_reason"
                ))

        # prompt_template must not contain Chinese
        prompt_tpl = obj.get("prompt_template", {})
        for key, val in prompt_tpl.items():
            if isinstance(val, str) and CN_PATTERN.search(val):
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] prompt_template.{key} contains Chinese characters"
                ))

        # negative_policy: avoid_negative_tokens must not contain core positive elements
        # (This is a heuristic check — flag if negative tokens look like positive elements)
        neg_policy = obj.get("negative_policy", {})
        avoid_tokens = neg_policy.get("avoid_negative_tokens", [])
        positive_signal_words = [
            "masterpiece", "best quality", "high quality", "detailed",
            "beautiful", "perfect", "amazing",
        ]
        for token in avoid_tokens:
            if any(sw in str(token).lower() for sw in positive_signal_words):
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] negative_policy.avoid_negative_tokens may contain positive element: {token}"
                ))

    # --- style_genre_anchor ---
    if asset_type == "style_genre_anchor":
        pt = obj.get("prompt_tokens", {})
        anima_tags = pt.get("anima_tags", [])
        for tag in anima_tags:
            if isinstance(tag, str) and CN_PATTERN.search(tag):
                errors.append((SEVERITY_ERROR,
                    f"[{asset_id}] style_genre anima_tag should not contain Chinese: {tag}"
                ))

    # --- ID format check ---
    expected_prefix = None
    for prefix, atype in ID_PREFIX_MAP.items():
        if asset_type == atype or (asset_type == "franchise_ip_anchor" and atype == "ip_anchor"):
            expected_prefix = prefix
            break

    if expected_prefix and asset_id != "?" and not asset_id.startswith(expected_prefix):
        errors.append((SEVERITY_ERROR,
            f"[{asset_id}] asset_id should start with '{expected_prefix}' for type {asset_type}"
        ))

    return errors


def validate_all(file_filter=None, verbose=False):
    """Validate all JSONL files. Returns (total_errors, total_lines)."""
    schema = load_schema()
    schema_validator = None
    if HAS_JSONSCHEMA:
        # Use Draft202012Validator to match the schema's $schema
        schema_validator = jsonschema.validators.validator_for(schema)
        # We don't call check_schema here because we trust the frozen schema
    else:
        print("[WARN] jsonschema not installed — skipping schema validation")
        print("      Install with: pip install jsonschema")

    total_errors = 0
    total_warnings = 0
    total_infos = 0
    total_lines = 0
    file_issues = defaultdict(lambda: defaultdict(list))

    files_to_check = []
    if file_filter:
        fpath = REGISTRY_DIR / file_filter
        if fpath.exists():
            files_to_check = [file_filter]
        else:
            print(f"ERROR: file not found: {fpath}")
            sys.exit(1)
    else:
        files_to_check = sorted(ASSET_TYPE_FILE.values())

    for filename in files_to_check:
        filepath = REGISTRY_DIR / filename
        asset_type = FILE_ASSET_TYPE.get(filename)

        if not os.path.exists(filepath):
            if verbose:
                print(f"  [SKIP] {filename} — file does not exist")
            continue

        lines = load_jsonl_lines(filepath)
        file_line_count = len(lines)
        total_lines += file_line_count

        if file_line_count == 0:
            if verbose:
                print(f"  [EMPTY] {filename} — 0 entries")
            continue

        for line_num, obj, _raw in lines:
            entry_issues = []

            # Schema validation
            schema_errs = validate_schema_line(obj, schema, schema_validator)
            entry_issues.extend(schema_errs)

            # Hard constraint validation (only if JSON parsed OK)
            if "__parse_error__" not in obj:
                hard_errs = validate_hard_constraints(obj, asset_type)
                entry_issues.extend(hard_errs)

            if entry_issues:
                for severity, msg in entry_issues:
                    if severity == SEVERITY_ERROR:
                        total_errors += 1
                    elif severity == SEVERITY_WARNING:
                        total_warnings += 1
                    elif severity == SEVERITY_INFO:
                        total_infos += 1
                    file_issues[filename][severity].append(f"  line {line_num}: [{severity}] {msg}")

            if verbose and not entry_issues:
                asset_id = obj.get("asset_id", "?")
                print(f"  [OK] {filename} line {line_num}: {asset_id}")

    # --- Print report ---
    print()
    print("=" * 60)
    print("Anima Prompt Asset Registry — Validation Report")
    print("=" * 60)
    print(f"  Schema: {SCHEMA_PATH}")
    print(f"  Registry: {REGISTRY_DIR}")
    print(f"  Total entries: {total_lines}")
    print(f"  Errors:   {total_errors}")
    print(f"  Warnings: {total_warnings}")
    print(f"  Infos:    {total_infos}")
    print()

    if file_issues:
        for filename in sorted(file_issues.keys()):
            issues_by_sev = file_issues[filename]
            err_count = len(issues_by_sev.get(SEVERITY_ERROR, []))
            warn_count = len(issues_by_sev.get(SEVERITY_WARNING, []))
            info_count = len(issues_by_sev.get(SEVERITY_INFO, []))
            parts = []
            if err_count: parts.append(f"{err_count} error(s)")
            if warn_count: parts.append(f"{warn_count} warning(s)")
            if info_count: parts.append(f"{info_count} info(s)")
            status = "FAIL" if err_count > 0 else "WARN"
            print(f"[{status}] {filename} — {', '.join(parts)}:")
            # Print ERRORs first, then WARNINGs, then INFOs
            for sev in (SEVERITY_ERROR, SEVERITY_WARNING, SEVERITY_INFO):
                for msg in issues_by_sev.get(sev, []):
                    print(msg)
            print()
    else:
        if total_lines > 0:
            if total_errors == 0 and total_warnings == 0:
                print("[PASS] All entries valid.")
            else:
                print("[PASS] No errors (warnings/infos only — see above).")
        else:
            print("[INFO] No entries found. Registry is empty.")

    return total_errors, total_warnings, total_infos, total_lines


def main():
    parser = argparse.ArgumentParser(description="Validate Anima Prompt Asset Registry")
    parser.add_argument("--file", type=str, help="Validate a specific JSONL file only")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show per-entry status")
    args = parser.parse_args()

    errors, warnings, infos, _lines = validate_all(file_filter=args.file, verbose=args.verbose)
    # Exit 1 only on ERRORs; WARNINGs and INFOs don't fail the build
    sys.exit(0 if errors == 0 else 1)


if __name__ == "__main__":
    main()
