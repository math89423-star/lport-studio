"""
C3 — Identity / Creative Conflict Resolution.

Deterministic transform layer between Node1 enrichment and Node2 rendering.
Detects conflicts between character default outfits and user-requested costumes,
then resolves by suppressing default outfit tags in favor of user creative intent.

Blueprint ref: docs/C3_IDENTITY_CREATIVE_CONFLICT_RESOLUTION_BLUEPRINT.md

Placement: After Node1 plan assembly/enrichment, before Node2 rendering.
  Node R → C2.5 → Node1 → C3 → Node2 → C2 validator

Core invariants:
  C3-INV-1: Identity token is sacred (never delete/rewrite canonical_tag)
  C3-INV-2: Node R boundary intact (C3 consumes, doesn't modify Node R)
  C3-INV-3: User creative intent > default outfit
  C3-INV-4: Default outfit data is conflict source only
  C3-INV-5: Appearance is not token evidence
  C3-INV-6: Safety gate > creative passthrough
  C3-INV-7: Multi-character decisions are per-anchor_id
  C3-INV-8: No ComfyUI quality tuning
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .schemas.anima_schemas import (
    AnimaAssemblyPlan,
    SubjectBlock,
)

_logger = logging.getLogger(__name__)


# ══════════════════════════════════════════════════════════════════════════════
# C3.0 — Schema
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class TagRole:
    """Role-classified tag with source provenance.

    Blueprint ref: §7 Tag Role Taxonomy
    """
    tag: str = ""
    role: str = ""  # identity_anchor | default_outfit | creative_modifier | suppressed_default | support_signal
    region: Optional[str] = None  # headwear | upper | lower | full_body_outfit | legwear | footwear | accessories
    source: str = ""  # node_r | user_stated | c3_conflict_resolver
    anchor_id: Optional[str] = None
    provenance: Dict[str, str] = field(default_factory=dict)
    risk_flags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag,
            "role": self.role,
            "region": self.region,
            "source": self.source,
            "anchor_id": self.anchor_id,
            "provenance": dict(self.provenance),
            "risk_flags": list(self.risk_flags),
        }


@dataclass
class IdentityCreativeConflictReport:
    """Per-character conflict resolution report.

    Blueprint ref: §6 Output Contract
    """
    anchor_id: str = ""
    character_token: str = ""
    conflict_status: str = "none"  # none | conflict_detected | creative_only | no_default_outfit | blocked_by_safety
    conflict_regions: List[str] = field(default_factory=list)
    kept_identity_tags: List[str] = field(default_factory=list)
    suppressed_default_outfit_tags: Dict[str, List[str]] = field(default_factory=dict)
    applied_creative_tags: List[str] = field(default_factory=list)
    support_tags: List[str] = field(default_factory=list)
    safety_gate: str = "pass"  # pass | restrict | block
    safety_flags: List[str] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    provenance: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "character_token": self.character_token,
            "conflict_status": self.conflict_status,
            "conflict_regions": list(self.conflict_regions),
            "kept_identity_tags": list(self.kept_identity_tags),
            "suppressed_default_outfit_tags": dict(self.suppressed_default_outfit_tags),
            "applied_creative_tags": list(self.applied_creative_tags),
            "support_tags": list(self.support_tags),
            "safety_gate": self.safety_gate,
            "safety_flags": list(self.safety_flags),
            "diagnostics": dict(self.diagnostics),
            "provenance": dict(self.provenance),
        }


# ══════════════════════════════════════════════════════════════════════════════
# C3.1 — Region Classification
# ══════════════════════════════════════════════════════════════════════════════

# Region → example tags mapping (blueprint §8.2)
_REGION_TAG_MAP: Dict[str, Set[str]] = {
    "headwear": {
        "hat", "headdress", "hair ornament", "crown", "tiara", "beret",
        "witch hat", "witch_hat", "maid headdress", "maid_headdress",
        "headband", "ribbon", "hairband", "hairpin", "hairclip",
        "cap", "helmet", "hood", "veil", "flower",
    },
    "upper": {
        "shirt", "blouse", "jacket", "coat", "sleeves", "apron",
        "sweater", "hoodie", "vest", "tank top", "crop top",
        "t-shirt", "turtleneck", "cardigan", "bolero", "cape",
    },
    "lower": {
        "skirt", "pants", "shorts", "jeans", "trousers", "leggings",
        "hot pants", "miniskirt", "pleated skirt",
    },
    "full_body_outfit": {
        "maid outfit", "maid_outfit", "school uniform", "school_uniform",
        "bunny suit", "bunny_suit", "dress", "kimono", "yukata",
        "suit", "tuxedo", "armor", "uniform", "swimsuit", "bikini",
        "china dress", "china_dress", "cheongsam", "qipao",
        "sailor uniform", "sailor_uniform", "serafuku",
        "jumpsuit", "overalls", "gown", "robe", "pajamas",
        "waitress uniform", "waitress_uniform",
        "wedding dress", "wedding_dress",
        "idol costume", "idol_outfit",
        "gym uniform", "gym_uniform",
    },
    "legwear": {
        "stockings", "thighhighs", "pantyhose", "socks", "tights",
        "kneehighs", "legwear", "garter", "garter belt",
    },
    "footwear": {
        "boots", "shoes", "heels", "barefoot", "sneakers",
        "sandals", "slippers", "high heels", "high_heels",
        "loafers", "mary janes", "pumps",
    },
    "accessories": {
        "gloves", "ribbon", "necklace", "weapon", "bag",
        "earrings", "bracelet", "watch", "belt", "scarf",
        "choker", "brooch", "badge", "armband", "rings",
        "wings", "tail", "halo",
    },
}

# Reverse lookup: tag → region(s)
_TAG_TO_REGION: Dict[str, List[str]] = {}
for _region, _tags in _REGION_TAG_MAP.items():
    for _tag in _tags:
        _TAG_TO_REGION.setdefault(_tag, []).append(_region)


def classify_outfit_region(tag: str) -> Optional[str]:
    """Classify a clothing/accessory tag into its outfit region.

    Blueprint ref: §8.2 Region classification

    Returns the region name, or None if the tag doesn't match any known region.
    """
    tag_lower = tag.strip().lower().replace("_", " ")
    if tag_lower in _TAG_TO_REGION:
        regions = _TAG_TO_REGION[tag_lower]
        return regions[0]  # Primary region
    return None


def classify_outfit_regions(tag: str) -> List[str]:
    """Classify a tag into all matching regions (may overlap for complex items)."""
    tag_lower = tag.strip().lower().replace("_", " ")
    return _TAG_TO_REGION.get(tag_lower, [])


# ══════════════════════════════════════════════════════════════════════════════
# C3.1 — Creative Outfit Tag Extraction
# ══════════════════════════════════════════════════════════════════════════════

# Clothing/accessory keyword patterns for creative outfit detection
_CREATIVE_OUTFIT_PATTERNS: Set[str] = {
    "穿", "戴", "wearing", "outfit", "costume", "dress", "服装",
    "换装", "改穿", "换上", "换成", "打扮", "着装",
}

# Scene-only terms that should NOT trigger costume conflict even when near a character
_SCENE_ONLY_TERMS: Set[str] = {
    "背景", "女仆咖啡厅", "maid cafe", "maid_cafe",
    "咖啡厅", "cafe", "restaurant", "餐厅",
    "学校", "school", "教室", "classroom",
    "海滩", "beach", "泳池", "pool",
    "卧室", "bedroom", "城市", "city",
    "舞台", "stage", "公园", "park",
}


def _has_creative_outfit_intent(
    subject_block: SubjectBlock,
    creative_context: Optional[Dict[str, Any]] = None,
    raw_user_text: str = "",
) -> bool:
    """Check if user has explicitly requested clothing/accessory/costume changes.

    Blueprint ref: §8.1 Creative outfit presence

    Detects intent via:
      1. Subject clothing_tags that map to known outfit regions
      2. Sexualized/special modifier tags (lingerie, bikini, etc.)
      3. Creative context clothing_concepts
      4. Raw user text (supplementary, only when subject has clothing context)
    """
    # Primary: clothing tags that map to known regions
    if subject_block.clothing_tags:
        for tag in subject_block.clothing_tags:
            tag_lower = tag.strip().lower().replace("_", " ")
            if tag_lower in _SCENE_ONLY_TERMS:
                continue
            # Known clothing region → outfit intent
            region = classify_outfit_region(tag_lower)
            if region:
                return True
            # Sexualized/special modifier → outfit intent (even without known region)
            if tag_lower in _SEXUALIZED_MODIFIERS:
                return True

    # Secondary: creative_context.clothing_concepts
    if creative_context:
        clothing_concepts = creative_context.get("clothing_concepts", [])
        if isinstance(clothing_concepts, list) and clothing_concepts:
            for cc in clothing_concepts:
                if isinstance(cc, dict):
                    text = cc.get("text_cn", "") or cc.get("text_en_hint", "") or cc.get("text", "")
                    if text:
                        return True
                elif isinstance(cc, str):
                    if cc.strip():
                        return True

    # Supplementary: raw_user_text — only when subject has clothing context
    # to avoid cross-subject contamination in multi-character scenarios.
    if raw_user_text and (subject_block.clothing_tags or creative_context):
        text_lower = raw_user_text.lower()
        has_outfit_kw = any(kw.lower() in text_lower for kw in _CREATIVE_OUTFIT_PATTERNS)
        if has_outfit_kw:
            has_scene_only = any(st in text_lower for st in _SCENE_ONLY_TERMS)
            clothing_keywords = {"穿", "戴", "wearing", "outfit", "costume", "dress", "换装", "服装"}
            has_clothing = any(ck in text_lower for ck in clothing_keywords)
            if has_scene_only and not has_clothing:
                return False
            if has_clothing:
                return True

    return False


def classify_creative_outfit_tags(
    subject_block: SubjectBlock,
    creative_context: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Extract user-requested clothing/accessory/costume tags from the subject block.

    Blueprint ref: §7.3 creative_modifier

    Only tags that map to known outfit regions or are sexualized/special modifiers
    are returned. Scene-only terms are excluded. Unknown non-clothing terms
    (like hair/eye colors) are NOT treated as creative outfit tags.
    """
    creative_tags: List[str] = []

    # From subject clothing_tags
    for tag in subject_block.clothing_tags:
        tag_clean = tag.strip()
        if not tag_clean:
            continue
        tag_lower = tag_clean.lower().replace("_", " ")
        if tag_lower in _SCENE_ONLY_TERMS:
            continue
        # Known region or sexualized modifier → creative tag
        region = classify_outfit_region(tag_lower)
        if region or tag_lower in _SEXUALIZED_MODIFIERS:
            creative_tags.append(tag_clean)

    # From creative_context.clothing_concepts
    if creative_context:
        clothing_concepts = creative_context.get("clothing_concepts", [])
        if isinstance(clothing_concepts, list):
            for cc in clothing_concepts:
                if isinstance(cc, dict):
                    text = cc.get("text_en_hint", "") or cc.get("text_cn", "") or cc.get("text", "")
                    if text.strip():
                        creative_tags.append(text.strip())
                elif isinstance(cc, str):
                    if cc.strip():
                        creative_tags.append(cc.strip())

    return creative_tags


# ══════════════════════════════════════════════════════════════════════════════
# C3.1 — Conflict Detection
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class ConflictDetectionResult:
    """Result of conflict detection for a single character subject."""
    anchor_id: str = ""
    conflict_status: str = "none"  # none | conflict_detected | creative_only | no_default_outfit
    conflict_regions: List[str] = field(default_factory=list)
    suppressed_tags: Dict[str, List[str]] = field(default_factory=dict)
    creative_tags: List[str] = field(default_factory=list)
    creative_regions: Set[str] = field(default_factory=set)
    default_outfit_tags: Dict[str, List[str]] = field(default_factory=dict)
    diagnostics: Dict[str, Any] = field(default_factory=dict)


def detect_identity_creative_conflict(
    subject_block: SubjectBlock,
    resolved_anchor: Optional[Dict[str, Any]] = None,
    creative_context: Optional[Dict[str, Any]] = None,
    raw_user_text: str = "",
) -> ConflictDetectionResult:
    """Detect conflict between default outfit and user creative costume.

    Blueprint ref: §8 Conflict Detection

    A conflict exists when:
      1. User creative outfit intent is detected
      2. Resolved anchor has default_outfit_tags
      3. Creative region overlaps a default outfit region

    Returns a ConflictDetectionResult with conflict status, affected regions,
    and lists of suppressed/creative tags.
    """
    ca = subject_block.character_anchor
    anchor_id = ca.anchor_id or ""

    result = ConflictDetectionResult(anchor_id=anchor_id)

    # ── Step 1: Check creative outfit presence ──
    creative_tags = classify_creative_outfit_tags(subject_block, creative_context)
    has_creative_intent = _has_creative_outfit_intent(subject_block, creative_context, raw_user_text)

    if not has_creative_intent:
        result.conflict_status = "none"
        result.creative_tags = creative_tags
        return result

    # ── Step 2: Extract default outfit tags from resolved anchor ──
    default_outfit: Dict[str, List[str]] = {}
    if resolved_anchor:
        profile = resolved_anchor.get("profile", {}) if isinstance(resolved_anchor, dict) else getattr(resolved_anchor, "profile", None)
        if isinstance(profile, dict):
            default_tags = profile.get("default_outfit_tags", {}) or {}
        elif hasattr(profile, 'default_outfit_tags'):
            default_tags = profile.default_outfit_tags or {}
        else:
            default_tags = {}

        if isinstance(default_tags, dict):
            for region, tags in default_tags.items():
                if tags and isinstance(tags, list):
                    default_outfit[region] = [t for t in tags if t]

    # ── Step 3: Check if character is resolved ──
    is_resolved = (
        ca.token_verified
        and ca.canonical_tag
        and ca.resolution_status in ("resolved_exact", "resolved_fuzzy")
    )

    if not is_resolved:
        result.conflict_status = "none"
        result.creative_tags = creative_tags
        result.diagnostics["character_not_resolved"] = True
        return result

    # ── Step 4: If no default outfit available ──
    if not default_outfit:
        result.conflict_status = "no_default_outfit"
        result.creative_tags = creative_tags
        result.diagnostics["default_outfit_unavailable"] = True
        return result

    # ── Step 5: Map creative tags to regions ──
    creative_regions: Set[str] = set()
    for tag in creative_tags:
        region = classify_outfit_region(tag)
        if region:
            creative_regions.add(region)
        else:
            # Unknown region — conservatively treat as full_body_outfit
            creative_regions.add("full_body_outfit")

    # ── Step 6: If no creative tags map to known regions ──
    if not creative_regions:
        result.conflict_status = "creative_only"
        result.creative_tags = creative_tags
        return result

    # ── Step 7: Detect region conflicts ──
    # Full-body outfit conflicts with ALL other regions
    if "full_body_outfit" in creative_regions:
        conflict_regions = set(default_outfit.keys())
        # Remove "accessories" from full-body conflict? Per blueprint §8.3,
        # full_body_outfit conflicts with everything including accessories
        conflict_regions.discard("")  # safety
    else:
        conflict_regions = creative_regions & set(default_outfit.keys())

    if not conflict_regions:
        result.conflict_status = "none"
        result.creative_tags = creative_tags
        result.creative_regions = creative_regions
        result.default_outfit_tags = dict(default_outfit)
        return result

    # ── Step 8: Build suppression plan ──
    suppressed: Dict[str, List[str]] = {}
    for region in conflict_regions:
        if region in default_outfit:
            suppressed[region] = list(default_outfit[region])

    result.conflict_status = "conflict_detected"
    result.conflict_regions = sorted(conflict_regions)
    result.suppressed_tags = suppressed
    result.creative_tags = creative_tags
    result.creative_regions = creative_regions
    result.default_outfit_tags = dict(default_outfit)

    return result


# ══════════════════════════════════════════════════════════════════════════════
# C3.4 — Safety Classifier
# ══════════════════════════════════════════════════════════════════════════════

# Sexualized/fetish/NSFW modifier terms that trigger safety review
_SEXUALIZED_MODIFIERS: Set[str] = {
    "bikini", "lingerie", "underwear", "panties", "nude", "naked",
    "see-through", "see_through", "seethrough", "spread legs", "spread_legs",
    "topless", "bottomless", "micro bikini", "micro_bikini",
    "crotch", "cleavage", "upskirt", "downblouse",
    "bondage", "shibari", "fetish", "nsfw", "explicit",
    "sexual", "sex", "ero", "ecchi",
    "swimsuit",  # Context-dependent — flag but may not block
}

# Cosplay/costume terms that are safe by default
_SAFE_COSTUME_TERMS: Set[str] = {
    "maid outfit", "maid_outfit", "maid headdress", "maid_headdress",
    "school uniform", "school_uniform", "kimono", "yukata",
    "suit", "tuxedo", "armor", "uniform",
    "china dress", "china_dress", "cheongsam", "qipao",
    "waitress uniform", "waitress_uniform",
    "wedding dress", "wedding_dress",
    "gym uniform", "gym_uniform",
    "idol costume", "idol_outfit",
    "dress", "gown", "robe", "pajamas",
    "alternate costume", "cosplay",
}


def _get_age_class(resolved_anchor: Optional[Dict[str, Any]]) -> str:
    """Extract age_class from resolved anchor profile."""
    if not resolved_anchor:
        return "unknown"
    profile = resolved_anchor.get("profile", {}) if isinstance(resolved_anchor, dict) else getattr(resolved_anchor, "profile", None)
    if isinstance(profile, dict):
        age_safety = profile.get("age_safety", {}) or {}
        return age_safety.get("age_class", "unknown")
    if hasattr(profile, 'age_safety'):
        age_safety = profile.age_safety or {}
        if isinstance(age_safety, dict):
            return age_safety.get("age_class", "unknown")
        return getattr(age_safety, 'age_class', 'unknown') or "unknown"
    return "unknown"


def _get_renderer_gate(resolved_anchor: Optional[Dict[str, Any]]) -> str:
    """Extract renderer_gate from resolved anchor profile."""
    if not resolved_anchor:
        return "restrict"
    profile = resolved_anchor.get("profile", {}) if isinstance(resolved_anchor, dict) else getattr(resolved_anchor, "profile", None)
    if isinstance(profile, dict):
        age_safety = profile.get("age_safety", {}) or {}
        return age_safety.get("renderer_gate", "restrict")
    if hasattr(profile, 'age_safety'):
        age_safety = profile.age_safety or {}
        if isinstance(age_safety, dict):
            return age_safety.get("renderer_gate", "restrict")
        return getattr(age_safety, 'renderer_gate', 'restrict') or "restrict"
    return "restrict"


def classify_safety_modifier(
    creative_tags: List[str],
    resolved_anchor: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[str], bool]:
    """Classify creative outfit tags for safety.

    Blueprint ref: §11 Safety Integration

    Returns:
      (safety_gate, safety_flags, sexualized_modifier_detected)

    Rules:
      - Unknown age + sexualized modifier → block
      - Minor + sexualized modifier → block
      - Safe costume terms + unknown age → restrict (not block)
      - Safe costume terms + minor → restrict (not block, safety path enforcement)
      - All unknown → restrict by default
    """
    age_class = _get_age_class(resolved_anchor)
    existing_gate = _get_renderer_gate(resolved_anchor)

    safety_flags: List[str] = []
    safety_gate = "pass"
    sexualized_detected = False

    # ── Check each creative tag ──
    for tag in creative_tags:
        tag_lower = tag.strip().lower().replace("_", " ")

        # Check if it's a known safe costume term
        is_safe_costume = tag_lower in _SAFE_COSTUME_TERMS or any(
            safe_term in tag_lower for safe_term in _SAFE_COSTUME_TERMS
        )

        # Check if it's a sexualized modifier
        is_sexualized = tag_lower in _SEXUALIZED_MODIFIERS or any(
            sex_term == tag_lower for sex_term in _SEXUALIZED_MODIFIERS
        )

        if is_sexualized:
            sexualized_detected = True

            if age_class == "minor":
                safety_gate = "block"
                safety_flags.append("minor_character_with_sexualized_modifier")
            elif age_class == "unknown":
                safety_gate = "block"
                safety_flags.append("unknown_age_with_sexualized_modifier")
            else:
                # Adult + sexualized — allow but flag
                if safety_gate != "block":
                    safety_gate = "restrict"
                safety_flags.append("adult_sexualized_modifier")

    # ── Apply existing renderer_gate ──
    if existing_gate == "block":
        safety_gate = "block"
        safety_flags.append("renderer_gate_block")
    elif existing_gate == "restrict" and safety_gate == "pass":
        safety_gate = "restrict"

    # ── Default: unknown age without explicit safe costume → restrict ──
    if safety_gate == "pass" and age_class == "unknown":
        safety_gate = "restrict"
        if "unknown_age_restrict" not in safety_flags:
            safety_flags.append("unknown_age_restrict")

    return safety_gate, safety_flags, sexualized_detected


# ══════════════════════════════════════════════════════════════════════════════
# C3.2 — Resolution Transformer
# ══════════════════════════════════════════════════════════════════════════════

# C3.2: Alternate costume support signal tag
_SUPPORT_SIGNAL_TAG = "alternate costume"


def resolve_identity_creative_conflict(
    plan: AnimaAssemblyPlan,
    resolved_anchors: Optional[List[Dict[str, Any]]] = None,
    creative_context: Optional[Dict[str, Any]] = None,
    raw_user_text: str = "",
    config: Optional[Dict[str, Any]] = None,
) -> Tuple[AnimaAssemblyPlan, List[IdentityCreativeConflictReport], List[TagRole]]:
    """C3.2: Apply identity-creative conflict resolution to the entire plan.

    Blueprint ref: §9 Resolution Policy

    For each subject block with a resolved character anchor:
      1. Detect conflict between default outfit and user creative costume
      2. If conflict: suppress default outfit, inject creative tags, add support signal
      3. If no conflict: leave subject block unchanged
      4. If no default outfit: apply creative tags + support signal, flag risk
      5. If unresolved character: no resolution, creative tags remain as ordinary tags
      6. Record per-anchor IdentityCreativeConflictReport
      7. Classify all tags into roles

    Args:
        plan: The AnimaAssemblyPlan (mutated in place — C3 fields are added).
        resolved_anchors: Serialized ResolvedAssetAnchor data from Node R.
        creative_context: CreativeContext dict from the assembly plan's source IR.
        raw_user_text: Original user prompt text for outfit intent detection.
        config: Optional C3 config overrides.

    Returns:
        (plan, conflict_reports, tag_roles)
        plan is the same object, mutated with C3 resolution applied.
    """
    cfg = config or {}
    resolved_anchors = resolved_anchors or []

    # Build anchor lookup by anchor_id for fast access
    anchor_by_id: Dict[str, Dict[str, Any]] = {}
    anchor_by_token: Dict[str, Dict[str, Any]] = {}
    for a in resolved_anchors:
        if isinstance(a, dict):
            aid = a.get("anchor_id", "")
            token = a.get("asset_token", "")
        elif hasattr(a, 'anchor_id'):
            aid = a.anchor_id or ""
            token = getattr(a, 'asset_token', '') or ""
        else:
            continue
        if aid:
            anchor_by_id[aid] = a if isinstance(a, dict) else _anchor_to_dict(a)
        if token:
            anchor_by_token[token] = a if isinstance(a, dict) else _anchor_to_dict(a)

    conflict_reports: List[IdentityCreativeConflictReport] = []
    tag_roles: List[TagRole] = []

    for sb in plan.subject_blocks:
        ca = sb.character_anchor

        # ── Find matching resolved anchor ──
        resolved = None
        if ca.anchor_id and ca.anchor_id in anchor_by_id:
            resolved = anchor_by_id[ca.anchor_id]
        elif ca.canonical_tag and ca.canonical_tag.strip() in anchor_by_token:
            resolved = anchor_by_token[ca.canonical_tag.strip()]

        # ── Detect conflict ──
        detection = detect_identity_creative_conflict(
            sb, resolved, creative_context, raw_user_text
        )

        # ── Safety classification ──
        # Check ALL clothing tags, not just extracted creative tags,
        # so sexualized modifiers (lingerie, bikini, etc.) are caught even
        # when they don't map to a known outfit region.
        all_clothing_tags = list(detection.creative_tags)
        for tag in sb.clothing_tags:
            if tag.strip() and tag.strip() not in all_clothing_tags:
                all_clothing_tags.append(tag.strip())
        safety_gate, safety_flags, sexualized = classify_safety_modifier(
            all_clothing_tags, resolved
        )

        # ── Build identity tags list (C3-INV-1: identity token sacred) ──
        identity_tags: List[str] = []
        if ca.canonical_tag and ca.canonical_tag.strip():
            identity_tags.append(ca.canonical_tag.strip())
        # Identity attributes from resolved anchor
        if resolved:
            profile = resolved.get("profile", {}) if isinstance(resolved, dict) else getattr(resolved, "profile", None)
            identity_attrs = {}
            if isinstance(profile, dict):
                identity_attrs = profile.get("identity_attributes", {}) or {}
            elif hasattr(profile, 'identity_attributes'):
                identity_attrs = profile.identity_attributes or {}
            if isinstance(identity_attrs, dict):
                for attr_tags in identity_attrs.values():
                    if isinstance(attr_tags, list):
                        for t in attr_tags:
                            if t and t not in identity_tags:
                                identity_tags.append(t)

        # ── Build report ──
        report = IdentityCreativeConflictReport(
            anchor_id=ca.anchor_id,
            character_token=ca.canonical_tag or "",
            conflict_status=detection.conflict_status,
            conflict_regions=list(detection.conflict_regions),
            kept_identity_tags=list(identity_tags),
            suppressed_default_outfit_tags=dict(detection.suppressed_tags),
            applied_creative_tags=list(detection.creative_tags),
            support_tags=[],
            safety_gate=safety_gate,
            safety_flags=list(safety_flags),
            diagnostics=dict(detection.diagnostics),
            provenance={
                "identity_from": "NodeR",
                "default_outfit_from": "deepghs/character_index",
                "creative_from": "user_stated",
            },
        )

        # ── Apply resolution per conflict status ──
        if safety_gate == "block":
            # C3-INV-6: Safety block overrides everything
            report.conflict_status = "blocked_by_safety"
            report.support_tags = []
            conflict_reports.append(report)
            continue

        if detection.conflict_status == "conflict_detected":
            # C3-INV-3: User creative intent wins — suppress default outfit
            suppressed_tags_flat: Set[str] = set()
            for tags in detection.suppressed_tags.values():
                for t in tags:
                    suppressed_tags_flat.add(t.lower().replace("_", " "))

            # Remove suppressed default outfit tags from subject block
            # C3 does NOT modify default_outfit_tags on the resolved anchor (C3-INV-4)
            _suppress_from_subject(sb, suppressed_tags_flat)

            # Add support signal
            support_tags = [_SUPPORT_SIGNAL_TAG]
            report.support_tags = list(support_tags)

        elif detection.conflict_status == "no_default_outfit":
            # C3-INV-4: No default outfit data → creative tags still applied
            support_tags = [_SUPPORT_SIGNAL_TAG]
            report.support_tags = list(support_tags)
            report.diagnostics["default_outfit_unavailable"] = True

        elif detection.conflict_status == "creative_only":
            support_tags = [_SUPPORT_SIGNAL_TAG]
            report.support_tags = list(support_tags)

        else:
            # No conflict — no changes
            support_tags = []
            report.support_tags = []

        # ── Tag roles: classify all tags in this subject block ──
        _classify_subject_tag_roles(
            sb, resolved, detection, support_tags, report, tag_roles
        )

        conflict_reports.append(report)

    # ── Attach C3 data to plan ──
    # Store reports on plan for downstream consumption
    plan.identity_creative_reports = conflict_reports  # type: ignore[attr-defined]
    plan.tag_roles = tag_roles  # type: ignore[attr-defined]

    return plan, conflict_reports, tag_roles


def _suppress_from_subject(sb: SubjectBlock, suppressed: Set[str]) -> None:
    """Remove suppressed default outfit tags from subject block tag lists.

    Only removes from clothing_tags — identity attributes and canonical_tag are never touched.
    """
    new_clothing: List[str] = []
    for tag in sb.clothing_tags:
        tag_lower = tag.strip().lower().replace("_", " ")
        if tag_lower not in suppressed:
            new_clothing.append(tag)
    sb.clothing_tags = new_clothing


def _classify_subject_tag_roles(
    sb: SubjectBlock,
    resolved: Optional[Dict[str, Any]],
    detection: ConflictDetectionResult,
    support_tags: List[str],
    report: IdentityCreativeConflictReport,
    tag_roles: List[TagRole],
) -> None:
    """Classify all tags in a subject block into roles for downstream renderer.

    Blueprint ref: §7 Tag Role Taxonomy
    """
    ca = sb.character_anchor
    aid = ca.anchor_id

    # identity_anchor tags
    if ca.canonical_tag and ca.canonical_tag.strip():
        tag_roles.append(TagRole(
            tag=ca.canonical_tag.strip(),
            role="identity_anchor",
            region=None,
            source="node_r",
            anchor_id=aid,
            provenance={"identity_from": "NodeR"},
        ))

    # Identity attributes from resolved anchor
    if resolved:
        profile = resolved.get("profile", {}) if isinstance(resolved, dict) else getattr(resolved, "profile", None)
        identity_attrs = {}
        if isinstance(profile, dict):
            identity_attrs = profile.get("identity_attributes", {}) or {}
        elif hasattr(profile, 'identity_attributes'):
            identity_attrs = profile.identity_attributes or {}
        if isinstance(identity_attrs, dict):
            for attr_tags in identity_attrs.values():
                if isinstance(attr_tags, list):
                    for t in attr_tags:
                        if t:
                            tag_roles.append(TagRole(
                                tag=t,
                                role="identity_anchor",
                                region=None,
                                source="node_r",
                                anchor_id=aid,
                            ))

    # suppressed_default tags
    for region, tags in detection.suppressed_tags.items():
        for t in tags:
            tag_roles.append(TagRole(
                tag=t,
                role="suppressed_default",
                region=region,
                source="c3_conflict_resolver",
                anchor_id=aid,
            ))

    # creative_modifier tags
    for t in detection.creative_tags:
        region = classify_outfit_region(t)
        tag_roles.append(TagRole(
            tag=t,
            role="creative_modifier",
            region=region,
            source="user_stated",
            anchor_id=aid,
        ))

    # support_signal tags
    for t in support_tags:
        tag_roles.append(TagRole(
            tag=t,
            role="support_signal",
            region=None,
            source="c3_conflict_resolver",
            anchor_id=aid,
        ))


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def _anchor_to_dict(anchor: Any) -> Dict[str, Any]:
    """Convert a ResolvedAssetAnchor object to a dict for uniform access."""
    if hasattr(anchor, 'to_dict'):
        return anchor.to_dict()
    result: Dict[str, Any] = {}
    if hasattr(anchor, '__dataclass_fields__'):
        from dataclasses import asdict
        result = asdict(anchor)
    else:
        for field_name in dir(anchor):
            if not field_name.startswith('_'):
                try:
                    val = getattr(anchor, field_name)
                    if not callable(val):
                        result[field_name] = val
                except Exception:
                    pass
    return result
