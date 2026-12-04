"""
Node R — TagRegionClassifier.

Classifies Danbooru-style tags into identity attributes (hair, eyes, face, body)
and default outfit tags (headwear, upper, lower, legwear, footwear, accessories).

This is a deterministic keyword-based classifier — NO LLM involved.
Tags are classified by suffix/prefix patterns and keyword lists.

AR-2: Appearance classification is NEVER token evidence.
"""

from __future__ import annotations

from typing import List


# ── Identity attribute tag patterns ──────────────────────────────────────────

# Tags ending with _hair or related to hair
_HAIR_PATTERNS = [
    "_hair",  # brown_hair, long_hair, blonde_hair, etc.
    "_ahoge", "_bangs", "_braid", "_braids",
    "_twintails", "_ponytail", "_pigtails",
    "_drill_hair", "_hair_ornament", "_hair_intakes",
    "_hair_bow", "_hair_ribbon", "_hairband", "_hair_flower",
    "hair_between_eyes", "hair_over_one_eye",
]

# Tags ending with _eyes
_EYES_PATTERNS = [
    "_eyes",  # blue_eyes, purple_eyes, etc.
    "_eyebrows", "_eyelashes",
    "heterochromia", "gradient_eyes", "empty_eyes",
]

# Face-related tags
_FACE_PATTERNS = [
    "_face", "facial_hair", "_beard", "_mustache",
    "fang", "glasses", "sunglasses", "eyepatch",
    "blush", "freckles", "mole", "scar",
    "pointed_ears", "elf_ears", "earrings",
]

# Body-related tags
_BODY_PATTERNS = [
    "breasts", "flat_chest", "huge_breasts", "small_breasts",
    "_wings", "_tail", "_tentacles",
    "horns", "_horns",
    "halo", "mechanical_arms", "prosthetic",
    "dark_skin", "pale_skin", "tan", "tanned",
    "muscular", "athletic", "chubby",
    "animal_ears", "cat_ears", "dog_ears", "fox_ears", "bunny_ears",
    "extra_ears", "multi_ear",
    "navel", "collarbone", "thighs",
]

# ── Outfit tag patterns ─────────────────────────────────────────────────────

_HEADWEAR_PATTERNS = [
    "_hat", "hat_", "_headwear", "_headband",
    "beret", "cap", "crown", "tiara",
    "bow", "_bow", "hair_bow", "hat_bow",
    "ribbon", "_ribbon",
    "veil", "hood", "helmet", "visor",
    "mob_cap", "witch_hat", "santa_hat", "cat_ears_hat",
]

_UPPER_PATTERNS = [
    "_dress", "_shirt", "_blouse", "_jacket", "_coat",
    "_uniform", "_kimono", "_yukata", "_hakama",
    "_sweater", "_hoodie", "_vest", "_cardigan",
    "_armor", "_robe", "_cloak", "_cape",
    "sleeveless", "_sleeves", "collared",
    "_scarf", "_necktie", "_collar",
]

_LOWER_PATTERNS = [
    "_skirt", "_pants", "_shorts", "_jeans",
    "_leotard", "_bodysuit", "_apron",
    "pleated_skirt", "miniskirt", "hot_pants",
]

_LEGWEAR_PATTERNS = [
    "_leggings", "_tights", "_socks", "_stockings",
    "pantyhose", "thighhighs", "kneehighs",
    "legwear", "garter", "garter_belt",
]

_FOOTWEAR_PATTERNS = [
    "_shoes", "_boots", "_heels", "_sandals",
    "footwear", "sneakers", "loafers",
    "high_heels", "mary_janes", "tabi",
]

_ACCESSORIES_PATTERNS = [
    "_necklace", "_choker", "_pendant",
    "_bracelet", "_watch",
    "_ring", "_earrings",
    "_belt", "_bag", "_backpack",
    "_lanyard", "_badge", "_pin",
    "_gloves",
]


# ── Classifier ───────────────────────────────────────────────────────────────

def classify_tags(
    tags: List[str],
) -> tuple[dict, dict]:
    """Classify a flat list of Danbooru tags into identity and outfit categories.

    Args:
        tags: List of Danbooru tag strings (e.g. from character_index core_tags).

    Returns:
        (identity_attributes, default_outfit_tags)
        identity_attributes = {hair: [], eyes: [], face: [], body: []}
        default_outfit_tags = {headwear: [], upper: [], lower: [],
                                legwear: [], footwear: [], accessories: []}
    """
    identity = {"hair": [], "eyes": [], "face": [], "body": []}
    outfit = {"headwear": [], "upper": [], "lower": [],
              "legwear": [], "footwear": [], "accessories": []}

    for tag in tags:
        tag = tag.strip().lower()
        if not tag:
            continue

        classified = False

        # Identity: hair
        if _match_any(tag, _HAIR_PATTERNS):
            identity["hair"].append(tag)
            classified = True

        # Identity: eyes
        if _match_any(tag, _EYES_PATTERNS):
            identity["eyes"].append(tag)
            classified = True

        # Identity: face
        if _match_any(tag, _FACE_PATTERNS):
            identity["face"].append(tag)
            classified = True

        # Identity: body
        if _match_any(tag, _BODY_PATTERNS):
            identity["body"].append(tag)
            classified = True

        # Outfit: headwear
        if _match_any(tag, _HEADWEAR_PATTERNS):
            outfit["headwear"].append(tag)
            classified = True

        # Outfit: upper
        if _match_any(tag, _UPPER_PATTERNS):
            outfit["upper"].append(tag)
            classified = True

        # Outfit: lower
        if _match_any(tag, _LOWER_PATTERNS):
            outfit["lower"].append(tag)
            classified = True

        # Outfit: legwear
        if _match_any(tag, _LEGWEAR_PATTERNS):
            outfit["legwear"].append(tag)
            classified = True

        # Outfit: footwear
        if _match_any(tag, _FOOTWEAR_PATTERNS):
            outfit["footwear"].append(tag)
            classified = True

        # Outfit: accessories
        if _match_any(tag, _ACCESSORIES_PATTERNS):
            outfit["accessories"].append(tag)
            classified = True

        # Unclassified tags are silently dropped (not an error)
        # They may be general concepts, backgrounds, etc.

    return identity, outfit


def _match_any(tag: str, patterns: List[str]) -> bool:
    """Check if tag matches any pattern (suffix or substring match).

    For underscore-prefixed patterns like "_hair":
      - Suffix: "brown_hair".endswith("_hair") → True
      - Bare word: "hair" == "hair" → True
    For non-underscore patterns like "hat" or "breasts":
      - Substring: "witch_hat" contains "hat" → True
    """
    for pattern in patterns:
        if pattern.startswith("_"):
            # Suffix match: e.g., "_hair" matches "brown_hair"
            if tag.endswith(pattern):
                return True
            # Also match the bare word: "_dress" → also match "dress"
            word = pattern[1:]  # remove leading _
            if tag == word:
                return True
        else:
            # Substring match: e.g., "breasts" matches "breasts" or "huge_breasts"
            if pattern in tag:
                return True
    return False
