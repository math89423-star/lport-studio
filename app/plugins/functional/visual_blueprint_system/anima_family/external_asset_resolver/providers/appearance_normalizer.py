"""
Node R — AppearanceNormalizer.

Normalizes appearance data from character_index into the standard
IdentityAttributes + DefaultOutfitTags format.

Rules:
  - Deduplication within each category
  - No tag translation / curation
  - No rating / scoring of tags
  - No LLM involvement
  - This is a pure data-shape transform
"""

from __future__ import annotations

from typing import Any, Dict, List

from .tag_region_classifier import classify_tags


def normalize_appearance(
    raw_tags: List[str],
) -> Dict[str, Dict[str, List[str]]]:
    """Convert flat core_tags list into classified identity + outfit dict.

    Args:
        raw_tags: Flat list of Danbooru tag strings from character_index.

    Returns:
        {
            "identity_attributes": {hair: [...], eyes: [...], face: [...], body: [...]},
            "default_outfit_tags": {headwear: [...], upper: [...], lower: [...],
                                     legwear: [...], footwear: [...], accessories: [...]}
        }
    """
    identity, outfit = classify_tags(raw_tags)

    return {
        "identity_attributes": {
            "hair": _dedupe(identity["hair"]),
            "eyes": _dedupe(identity["eyes"]),
            "face": _dedupe(identity["face"]),
            "body": _dedupe(identity["body"]),
        },
        "default_outfit_tags": {
            "headwear": _dedupe(outfit["headwear"]),
            "upper": _dedupe(outfit["upper"]),
            "lower": _dedupe(outfit["lower"]),
            "legwear": _dedupe(outfit["legwear"]),
            "footwear": _dedupe(outfit["footwear"]),
            "accessories": _dedupe(outfit["accessories"]),
        },
    }


def appearance_is_empty(appearance: Dict[str, Any]) -> bool:
    """Check if appearance data is empty (all categories blank)."""
    identity = appearance.get("identity_attributes", {})
    outfit = appearance.get("default_outfit_tags", {})

    for cat in ("hair", "eyes", "face", "body"):
        if identity.get(cat):
            return False
    for cat in ("headwear", "upper", "lower", "legwear", "footwear", "accessories"):
        if outfit.get(cat):
            return False
    return True


def _dedupe(items: List[str]) -> List[str]:
    """Remove duplicates while preserving order."""
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
