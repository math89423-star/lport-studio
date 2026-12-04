#!/usr/bin/env python3
"""Taxonomy legality validator — pure mechanical check.

Verifies every reviewed core tag has valid category/subcategory
against taxonomy.json. Must be run after every audit batch.

Usage:
  python scripts/taxonomy_validator.py           # check all reviewed core tags
  python scripts/taxonomy_validator.py --all     # check ALL core visible tags
  python scripts/taxonomy_validator.py --tags tag1,tag2,...  # check specific tags
"""

import json, os, sys

GLOSSARY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAGS_PATH = os.path.join(GLOSSARY, "data", "sdxl_visual_glossary.json")
TAXONOMY_PATH = os.path.join(GLOSSARY, "data", "taxonomy.json")
REVIEW_STATE_PATH = os.path.join(GLOSSARY, "data", "review_state.json")


def load_taxonomy():
    with open(TAXONOMY_PATH, "r", encoding="utf-8") as f:
        tax = json.load(f)
    valid = {}
    for cat, info in tax.get("categories", {}).items():
        valid[cat] = set(info.get("subcategories", {}).keys())
    return valid, set(valid.keys())


def validate_tags(tags, taxonomy_valid):
    valid_subs, valid_cats = taxonomy_valid
    invalid = []

    for t in tags:
        en = t["en"]
        cat = t.get("category", "other")
        sub = t.get("subcategory", "")

        errors = []

        # Category must be a valid category (or "other")
        if cat != "other" and cat not in valid_cats:
            errors.append(f"INVALID_CATEGORY:{cat}")

        # If category is valid and not "other", subcategory must be valid
        if cat in valid_cats:
            if not sub:
                errors.append("MISSING_SUBCAT")
            elif sub not in valid_subs.get(cat, set()):
                errors.append(f"INVALID_SUBCAT:{sub} (valid for {cat}: {sorted(valid_subs[cat])})")

        if errors:
            invalid.append({
                "en": en,
                "category": cat,
                "subcategory": sub,
                "zh_gloss": t.get("zh_gloss", ""),
                "tier": t.get("tier", ""),
                "errors": errors,
            })

    return invalid


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Check all core visible (not just reviewed)")
    parser.add_argument("--tags", type=str, default="", help="Comma-separated tag list to check")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of text")
    args = parser.parse_args()

    taxonomy_valid = load_taxonomy()
    valid_subs, valid_cats = taxonomy_valid

    with open(TAGS_PATH, "r", encoding="utf-8") as f:
        all_tags = json.load(f)

    if args.tags:
        tag_set = set(args.tags.split(","))
        candidates = [t for t in all_tags if t["en"] in tag_set]
        scope = f"{len(tag_set)} specified tags"
    elif args.all:
        candidates = [t for t in all_tags if t.get("tier") == "core" and "_deprecated_note" not in t]
        scope = "all core visible"
    else:
        # Default: reviewed core visible
        with open(REVIEW_STATE_PATH, "r", encoding="utf-8") as f:
            reviewed = set(json.load(f).keys())
        candidates = [t for t in all_tags if t["en"] in reviewed
                      and t.get("tier") == "core"
                      and "_deprecated_note" not in t]
        scope = "reviewed core visible"

    invalid = validate_tags(candidates, taxonomy_valid)
    other_unreviewed = [t for t in candidates
                        if t.get("category") == "other" and t.get("subcategory") == ""]

    if args.json:
        output = {
            "scope": scope,
            "total_checked": len(candidates),
            "invalid_count": len(invalid),
            "other_count": len(other_unreviewed),
            "invalid": invalid,
            "other_tags": [{"en": t["en"], "zh_gloss": t.get("zh_gloss", ""), "tier": t.get("tier", "")}
                          for t in other_unreviewed],
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"Taxonomy Validator — {len(candidates)} tags ({scope})")
        print(f"  Valid categories: {len(valid_cats)} | Valid subcategories: {sum(len(v) for v in valid_subs.values())}")
        print()

        if invalid:
            print(f"  INVALID ({len(invalid)}):")
            for item in invalid:
                print(f"    {item['en']:40s} | {item['category']:15s}/{item['subcategory']:20s} | {'; '.join(item['errors'])}")
        else:
            print(f"  All {len(candidates)} tags pass taxonomy validation.")

        if other_unreviewed:
            print(f"\n  UNCLASSIFIED (other/''): {len(other_unreviewed)} tags — needs manual review")
        else:
            print(f"\n  No unclassified tags.")

        if invalid:
            print(f"\n  RESULT: FAIL — fix {len(invalid)} invalid entries before proceeding.")
        else:
            print(f"\n  RESULT: PASS")

    return len(invalid)


if __name__ == "__main__":
    sys.exit(main())
