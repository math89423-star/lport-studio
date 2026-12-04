#!/usr/bin/env python3
"""
detect_errors.py — Rule-based error scanner for glossary entries.

Detects:
  P0_CATASTROPHIC: Alias completely unrelated to entry (cross-reference check)
  P0_CATEGORY:    Category clearly wrong for the entry
  P0_UNTRANSLATED: zh_gloss is English-only, no Chinese recall
  P1_NO_ALIAS:    Zero Chinese aliases
  P1_EMPTY_SUBCAT: Empty subcategory (non-other)
  P1_OTHER_CAT:   category="other" that could be classified
  P2_SLASH:       "/" in zh_gloss
  P2_GLOSS_IS_EN: zh_gloss same as English name

Output: JSON file with errors grouped by severity, ready for LLM fix pipeline.
"""

import json
import os
import re
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
GLOSSARY_DIR = os.path.dirname(SCRIPT_DIR)
TAGS_PATH = os.path.join(GLOSSARY_DIR, "data", "sdxl_visual_glossary.json")
REVIEW_STATE_PATH = os.path.join(GLOSSARY_DIR, "data", "review_state.json")
TAXONOMY_PATH = os.path.join(GLOSSARY_DIR, "data", "taxonomy.json")
OUTPUT_PATH = os.path.join(GLOSSARY_DIR, "data", "detected_errors.json")

# Valid (category, subcategory) pairs from taxonomy
with open(TAXONOMY_PATH, 'r', encoding='utf-8') as f:
    tax = json.load(f)
VALID_PAIRS = set()
for cat_name, cat_data in tax['categories'].items():
    for sub_name in cat_data.get('subcategories', {}):
        VALID_PAIRS.add((cat_name, sub_name))

# Known meta-tags that legitimately belong to "other"
KNOWN_META_TAGS = {'swd3e2', 'tagme', 'tk8d32', 'toggles', 'you_gonna_get_raped'}

# Common Chinese words that should NOT appear as aliases for specific niche terms
COMMON_GENERIC_WORDS = {
    '东西', '物品', '用品', '物件', '玩意儿',
}

# Category sanity rules: en patterns that can't belong to certain categories
CATEGORY_SANITY = [
    # (en_regex, wrong_category, reason)
    (r'_(series)$', 'character', 'series suffix but category=character (should be franchise)'),
    (r'_(style)$', 'character', 'style suffix but category=character'),
    (r'_(meme)$', 'character', 'meme suffix but category=character'),
    (r'_(object)$', 'character', 'object suffix but category=character'),
    (r'_(automobile)$', 'character', 'automobile suffix but category=character'),
    (r'_(armor)$', 'character', 'armor suffix but category=character'),
    (r'_(emblem)$', 'character', 'emblem suffix but category=character'),
    (r'_(symbol)$', 'character', 'symbol suffix but category=character'),
]

# Common actions that shouldn't be "character/species" or "character/identity"
COMMON_ACTIONS = {
    'horseback_riding', 'playing_guitar', 'holding_', 'grabbing_',
    'walking', 'running', 'jumping', 'sitting', 'standing', 'lying',
    'flying', 'swimming', 'climbing', 'crawling', 'kneeling',
}

# Common objects that shouldn't be "character"
COMMON_OBJECTS = {
    'ink', 'paint', 'water', 'fire', 'ice', 'wood', 'metal', 'stone',
    'paper', 'glass', 'cloth', 'plastic', 'gold', 'silver',
}


def load_data():
    with open(TAGS_PATH, 'r', encoding='utf-8') as f:
        tags = json.load(f)
    with open(REVIEW_STATE_PATH, 'r', encoding='utf-8') as f:
        review = json.load(f)
    return tags, review


def build_cross_ref(tags):
    """Build cross-reference: alias -> list of (entry_en, category) where it appears as zh_gloss."""
    gloss_to_cats = defaultdict(list)  # zh_gloss -> [(en, category)]
    for t in tags:
        g = t.get('zh_gloss', '')
        if g:
            gloss_to_cats[g].append((t['en'], t.get('category', '')))
    return gloss_to_cats


def detect_errors(tags, review, target_reviewer=None):
    """Detect all errors. If target_reviewer is set, only check those entries."""
    gloss_to_cats = build_cross_ref(tags)

    errors = {
        'P0_CATASTROPHIC': [],   # Alias belongs to completely different entry
        'P0_CATEGORY': [],        # Category clearly wrong
        'P0_UNTRANSLATED': [],    # English-only zh_gloss
        'P1_NO_ALIAS': [],        # Zero Chinese aliases
        'P1_EMPTY_SUBCAT': [],    # Empty subcategory
        'P1_OTHER_CAT': [],       # category=other, could reclassify
        'P2_SLASH': [],           # "/" in zh_gloss
        'P2_GLOSS_IS_EN': [],     # zh_gloss = English name
    }

    for t in tags:
        if t.get('tier') != 'common':
            continue

        reviewer = review.get(t['en'], {}).get('reviewed_by', '?')
        if target_reviewer and reviewer != target_reviewer:
            continue

        en = t['en']
        gloss = t.get('zh_gloss', '')
        aliases = t.get('zh_aliases', [])
        cat = t.get('category', '')
        subcat = t.get('subcategory', '')

        # --- P0_CATASTROPHIC: Alias cross-reference check ---
        for alias in aliases:
            if alias in gloss_to_cats:
                refs = gloss_to_cats[alias]
                for ref_en, ref_cat in refs:
                    if ref_en != en and ref_cat != cat:
                        # Alias is the zh_gloss of an entry in a DIFFERENT category
                        errors['P0_CATASTROPHIC'].append({
                            'en': en, 'zh_gloss': gloss, 'alias': alias,
                            'category': f"{cat}/{subcat}",
                            'conflict_with': ref_en,
                            'conflict_category': ref_cat,
                            'reason': f"alias '{alias}' is zh_gloss of '{ref_en}' ({ref_cat}), but this entry is {cat}",
                            'reviewed_by': reviewer,
                        })

        # --- P0_CATASTROPHIC: Generic word alias check ---
        for alias in aliases:
            if alias in COMMON_GENERIC_WORDS:
                errors['P0_CATASTROPHIC'].append({
                    'en': en, 'zh_gloss': gloss, 'alias': alias,
                    'category': f"{cat}/{subcat}",
                    'reason': f"alias '{alias}' is a generic/common word, likely pollution",
                    'reviewed_by': reviewer,
                })

        # --- P0_CATEGORY: Sanity checks ---
        for pattern, wrong_cat, reason in CATEGORY_SANITY:
            if re.search(pattern, en) and cat == wrong_cat:
                errors['P0_CATEGORY'].append({
                    'en': en, 'zh_gloss': gloss,
                    'category': f"{cat}/{subcat}",
                    'reason': reason,
                    'reviewed_by': reviewer,
                })

        # --- P0_CATEGORY: Action as species/identity ---
        if cat == 'character' and subcat in ('species', 'identity'):
            en_lower = en.lower()
            for action in COMMON_ACTIONS:
                if en_lower.startswith(action) or en_lower.endswith(action):
                    errors['P0_CATEGORY'].append({
                        'en': en, 'zh_gloss': gloss,
                        'category': f"{cat}/{subcat}",
                        'reason': f"'{en}' looks like an action, not a character/{subcat}",
                        'reviewed_by': reviewer,
                    })
                    break

        # --- P0_CATEGORY: Common object as character ---
        if cat == 'character' and en in COMMON_OBJECTS:
            errors['P0_CATEGORY'].append({
                'en': en, 'zh_gloss': gloss,
                'category': f"{cat}/{subcat}",
                'reason': f"'{en}' is a common object, not a character",
                'reviewed_by': reviewer,
            })

        # --- P0_UNTRANSLATED: English-only zh_gloss ---
        if gloss and all(ord(c) < 128 for c in gloss if c != ' '):
            # Check if it's a proper noun that legitimately doesn't translate
            # If it has _(source) suffix, it's probably a character name
            is_proper_noun = bool(re.search(r'\(.*\)', gloss) or re.match(r'^[A-Z][a-z]+ [A-Z]', gloss))
            severity = 'P1' if is_proper_noun else 'P0'
            errors['P0_UNTRANSLATED'].append({
                'en': en, 'zh_gloss': gloss,
                'category': f"{cat}/{subcat}",
                'is_proper_noun': is_proper_noun,
                'severity': severity,
                'reviewed_by': reviewer,
            })

        # --- P1_NO_ALIAS ---
        if not aliases:
            errors['P1_NO_ALIAS'].append({
                'en': en, 'zh_gloss': gloss,
                'category': f"{cat}/{subcat}",
                'reviewed_by': reviewer,
            })

        # --- P1_EMPTY_SUBCAT ---
        if subcat == '' and cat != 'other':
            errors['P1_EMPTY_SUBCAT'].append({
                'en': en, 'zh_gloss': gloss,
                'category': cat,
                'reviewed_by': reviewer,
            })

        # --- P1_OTHER_CAT ---
        # NOTE: "other" is a valid category. Do NOT flag as error.
        # Forcing reclassification of uncertain entries causes more harm than good.
        # Only reclassify when there is clear, authoritative evidence (e.g., Danbooru wiki).

        # --- P2_SLASH ---
        if '/' in gloss:
            errors['P2_SLASH'].append({
                'en': en, 'zh_gloss': gloss,
                'reviewed_by': reviewer,
            })

        # --- P2_GLOSS_IS_EN ---
        if gloss.lower().strip() == en.lower().strip():
            errors['P2_GLOSS_IS_EN'].append({
                'en': en, 'zh_gloss': gloss,
                'reviewed_by': reviewer,
            })

    # Deduplicate P0_CATASTROPHIC (same entry+alias may have multiple conflicts)
    seen = set()
    deduped = []
    for e in errors['P0_CATASTROPHIC']:
        key = (e['en'], e['alias'])
        if key not in seen:
            seen.add(key)
            deduped.append(e)
    errors['P0_CATASTROPHIC'] = deduped

    return errors


def print_summary(errors):
    print("\n" + "=" * 60)
    print("ERROR SCAN SUMMARY")
    print("=" * 60)

    total_entries_with_errors = set()
    priority_order = ['P0_CATASTROPHIC', 'P0_CATEGORY', 'P0_UNTRANSLATED',
                      'P1_NO_ALIAS', 'P1_EMPTY_SUBCAT', 'P1_OTHER_CAT',
                      'P2_SLASH', 'P2_GLOSS_IS_EN']

    for category in priority_order:
        items = errors[category]
        for item in items:
            total_entries_with_errors.add(item['en'])
        print(f"\n  {category}: {len(items)} issues")
        if items and len(items) <= 10:
            for item in items[:10]:
                print(f"    {item['en']}: {item.get('reason', item.get('zh_gloss', ''))}")
        elif items:
            for item in items[:5]:
                print(f"    {item['en']}: {item.get('reason', item.get('zh_gloss', ''))}")
            print(f"    ... and {len(items)-5} more")

    print(f"\n  Total unique entries with errors: {len(total_entries_with_errors)}")
    return total_entries_with_errors


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--reviewer', default=None, help='Only scan entries by this reviewer (e.g. "?")')
    ap.add_argument('--output', default=OUTPUT_PATH, help='Output JSON path')
    args = ap.parse_args()

    tags, review = load_data()

    target = args.reviewer
    if target == '?':
        target = '?'

    errors = detect_errors(tags, review, target_reviewer=target)
    total = print_summary(errors)

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(errors, f, ensure_ascii=False, indent=2)

    print(f"\nSaved to: {args.output}")
    print(f"Run with --reviewer '?' to scan only unknown entries")
