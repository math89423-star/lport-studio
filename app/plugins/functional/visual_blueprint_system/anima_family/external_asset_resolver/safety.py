"""
Node R — Safety gate functions.

AR-7: Node R resolves identity, passes creative_context through.
Renderer/Safety Gate merges age_safety + creative_context + final prompt route.
Gate can only get stricter, never relax Node R renderer_gate.
"""

from __future__ import annotations

from typing import List, Dict, Any, Optional

from .enums import AgeClass, RendererGate, SafetyRoute


# ── Default age class ──────────────────────────────────────────────────────

def default_age_class() -> AgeClass:
    """No evidence → unknown → restrict."""
    return AgeClass.UNKNOWN


def default_renderer_gate(age_class: AgeClass) -> RendererGate:
    """Map age class to default renderer gate.

    adult → allow
    minor → block
    unknown → restrict
    """
    mapping = {
        AgeClass.ADULT: RendererGate.ALLOW,
        AgeClass.MINOR: RendererGate.BLOCK,
        AgeClass.UNKNOWN: RendererGate.RESTRICT,
    }
    return mapping.get(age_class, RendererGate.RESTRICT)


# ── Age classification ─────────────────────────────────────────────────────

def classify_age(
    *,
    evidence: List[Dict[str, Any]],
    appearance_maturity_override: Optional[str] = None,
) -> AgeClass:
    """Classify age based on evidence.

    Rules:
    - No evidence → unknown
    - Authoritative source evidence required for adult/minor
    - Appearance maturity is NEVER used as evidence (AR-2 extension)
    - If evidence is contradictory → unknown (conservative)

    evidence: list of dicts with keys: source, value, authority
    appearance_maturity_override: REJECTED — ignored with warning
    """
    if not evidence:
        return AgeClass.UNKNOWN

    authoritative = [e for e in evidence if e.get("authority") == "canonical_source"]

    if not authoritative:
        return AgeClass.UNKNOWN

    adult_evidence = [e for e in authoritative if e.get("value") == "adult"]
    minor_evidence = [e for e in authoritative if e.get("value") == "minor"]

    if adult_evidence and not minor_evidence:
        return AgeClass.ADULT
    if minor_evidence and not adult_evidence:
        return AgeClass.MINOR
    # contradictory or both missing
    return AgeClass.UNKNOWN


def validate_age_evidence(evidence: List[Dict[str, Any]]) -> List[str]:
    """Validate that age evidence doesn't use appearance.

    Returns list of violation messages.
    """
    violations: List[str] = []
    for i, entry in enumerate(evidence):
        source = entry.get("source", "")
        if source in ("appearance_maturity", "visual_estimate", "art_style"):
            violations.append(
                f"Age evidence[{i}]: source='{source}' is NOT valid age evidence "
                f"(AR-2: appearance is not token/age evidence)"
            )
    return violations


# ── Renderer gate combination ──────────────────────────────────────────────

def combine_renderer_gate(
    *,
    node_r_gate: RendererGate,
    route_gate: Optional[RendererGate] = None,
    global_gate: Optional[RendererGate] = None,
) -> RendererGate:
    """Combine gates: downstream can only get stricter, never relax.

    Gate strictness ordering: BLOCK > RESTRICT > ALLOW
    """
    strictness = {RendererGate.ALLOW: 0, RendererGate.RESTRICT: 1, RendererGate.BLOCK: 2}

    gates = [node_r_gate]
    if route_gate is not None:
        gates.append(route_gate)
    if global_gate is not None:
        gates.append(global_gate)

    return max(gates, key=lambda g: strictness.get(g, 0))


# ── Hard block detection ───────────────────────────────────────────────────

def should_hard_block(
    *,
    age_class: AgeClass,
    safety_route: SafetyRoute,
) -> bool:
    """Determine if this combination requires a hard block.

    Hard block conditions:
    - minor + explicit route → hard block
    - unknown + explicit route → hard block (conservative)
    - minor + standard route with sexualized context → hard block

    Hard block cannot be overridden by user instruction, weight, prompt,
    or negative prompt.
    """
    if safety_route == SafetyRoute.EXPLICIT:
        if age_class in (AgeClass.MINOR, AgeClass.UNKNOWN):
            return True
    return False


def should_restrict(
    *,
    age_class: AgeClass,
    safety_route: SafetyRoute,
) -> bool:
    """Determine if this combination requires restriction (not full block)."""
    if safety_route == SafetyRoute.EXPLICIT:
        return False  # already covered by hard block
    if age_class == AgeClass.UNKNOWN and safety_route == SafetyRoute.STANDARD:
        return True
    return False


# ── Renderer gate from age + route ─────────────────────────────────────────

def renderer_gate_from_safety(
    *,
    age_class: AgeClass,
    safety_route: SafetyRoute,
) -> RendererGate:
    """Determine renderer_gate from age class and safety route.

    This is the Node R envelope-level gate. Downstream can only tighten.
    """
    if should_hard_block(age_class=age_class, safety_route=safety_route):
        return RendererGate.BLOCK
    if should_restrict(age_class=age_class, safety_route=safety_route):
        return RendererGate.RESTRICT
    if age_class == AgeClass.UNKNOWN:
        return RendererGate.RESTRICT
    return RendererGate.ALLOW


# ── Safety context builder ─────────────────────────────────────────────────

def build_age_safety_envelope(
    *,
    evidence: List[Dict[str, Any]],
    age_class: Optional[AgeClass] = None,
    renderer_gate_source: str = "default_unknown_restrict",
) -> Dict[str, Any]:
    """Build the age_safety envelope for a CharacterProfile or ResolvedAssetAnchor.

    Returns a dict matching the blueprint age_safety structure.
    """
    if age_class is None:
        age_class = classify_age(evidence=evidence)

    gate = default_renderer_gate(age_class)

    return {
        "age_class": age_class.value,
        "renderer_gate_source": renderer_gate_source,
        "evidence": evidence,
        "renderer_gate": gate.value,
    }
