"""
Minimal site_tags fixture data for C1.2 testing.

This data mimics the deepghs/site_tags tags.json format but contains
only P0 test data. NO real third-party data is included.

Tags follow Danbooru naming convention: character_name_(series_name).
"""

# ── Tags fixture ─────────────────────────────────────────────────────────────
# Format: {token_name: {category, post_count, is_deprecated}}

SITE_TAGS_FIXTURE = {
    # P0: 大黑塔 / The Herta
    "the_herta_(honkai:_star_rail)": {
        "category": 4,  # character
        "post_count": 2289,
        "is_deprecated": False,
    },
    # P0: 黑塔 / Herta (4-star puppet)
    "herta_(honkai:_star_rail)": {
        "category": 4,  # character
        "post_count": 3364,
        "is_deprecated": False,
    },
    # P0: Herta puppet variant
    "herta_(puppet)_(honkai:_star_rail)": {
        "category": 4,
        "post_count": 1277,
        "is_deprecated": False,
    },
    # P0: 三月七 / March 7th
    "march_7th_(honkai:_star_rail)": {
        "category": 4,
        "post_count": 2100,
        "is_deprecated": False,
    },
    # Honkai series tag (copyright)
    "honkai:_star_rail": {
        "category": 3,  # copyright/series
        "post_count": 93588,
        "is_deprecated": False,
    },
    # Non-character tag for category_mismatch testing
    "purple_hair": {
        "category": 0,  # general
        "post_count": 500000,
        "is_deprecated": False,
    },
    # Artist tag (category 1)
    "wada_arco": {
        "category": 1,  # artist
        "post_count": 15000,
        "is_deprecated": False,
    },
    # Deprecated tag
    "deprecated_character_(old_series)": {
        "category": 4,
        "post_count": 10,
        "is_deprecated": True,
    },
    # Character from a different series (Touhou)
    "hakurei_reimu_(touhou)": {
        "category": 4,
        "post_count": 74288,
        "is_deprecated": False,
    },
    "kirisame_marisa_(touhou)": {
        "category": 4,
        "post_count": 67450,
        "is_deprecated": False,
    },
    # Genshin character for series_mismatch testing
    "nahida_(genshin_impact)": {
        "category": 4,
        "post_count": 5200,
        "is_deprecated": False,
    },
    # Meta tag (category 5)
    "highres": {
        "category": 5,
        "post_count": 900000,
        "is_deprecated": False,
    },
    # Characters without explicit series suffix (edge cases)
    "hatsune_miku": {
        "category": 4,
        "post_count": 90398,
        "is_deprecated": False,
    },
}

# ── Aliases fixture ──────────────────────────────────────────────────────────
# Format: {alias_name: canonical_tag}

SITE_TAGS_ALIASES_FIXTURE = {
    # Old alias → canonical
    "herta_(unknowable_domain)_(honkai:_star_rail)": "the_herta_(honkai:_star_rail)",
    "herta_(unknowable_domain_highlights_page)_(honkai:_star_rail)": "the_herta_(honkai:_star_rail)",
    # Deprecated alias chain: A → B → C (C is canonical)
    "old_herta_alias": "herta_(honkai:_star_rail)",
    # Alias for the puppet variant
    "herta_puppet": "herta_(puppet)_(honkai:_star_rail)",
}

# ── Expected validation results ──────────────────────────────────────────────

# Each P0 test case's expected provider output
EXPECTED_VALIDATIONS = {
    "the_herta_(honkai:_star_rail)": {
        "exists": True,
        "category": 4,
        "series": "honkai:_star_rail",
        "is_character": True,
        "post_count": 2289,
    },
    "herta_(honkai:_star_rail)": {
        "exists": True,
        "category": 4,
        "series": "honkai:_star_rail",
        "is_character": True,
        "post_count": 3364,
    },
    "herta_(puppet)_(honkai:_star_rail)": {
        "exists": True,
        "category": 4,
        "series": "honkai:_star_rail",
        "is_character": True,
        "post_count": 1277,
    },
    "march_7th_(honkai:_star_rail)": {
        "exists": True,
        "category": 4,
        "series": "honkai:_star_rail",
        "is_character": True,
        "post_count": 2100,
    },
}
