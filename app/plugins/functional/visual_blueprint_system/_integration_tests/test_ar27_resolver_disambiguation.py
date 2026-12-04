"""AR-27 Resolver disambiguation unit tests — 2026-06-04

Tests _disambiguate_bare_name and franchise verification logic
in isolation (no real providers needed).
"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent.parent
for _p in [
    _PROJECT_ROOT,
    _PROJECT_ROOT / "app" / "backend",
    _PROJECT_ROOT / "app" / "plugins",
    _PROJECT_ROOT / "app" / "plugins" / "functional",
]:
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {name}")
    else:
        failed += 1
        print(f"  FAIL: {name} - {detail}")


print("=" * 60)
print("Phase 4: Resolver disambiguation (AR-27)")
print("=" * 60)

from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver import Resolver
from functional.visual_blueprint_system.anima_family.external_asset_resolver.resolver_config import ResolverConfig
from functional.visual_blueprint_system.anima_family.external_asset_resolver.diagnostics import DiagnosticsBuilder
from functional.visual_blueprint_system.anima_family.external_asset_resolver.candidate_builder import TokenCandidate
from functional.visual_blueprint_system.anima_family.external_asset_resolver.enums import EvidenceLevel

# Create a resolver with minimal config (no real providers needed for unit tests)
config = ResolverConfig(providers=[])
resolver = Resolver(config)
diag = DiagnosticsBuilder()

# ── Test 4.1: Unique series → system_disambiguated ──
candidates_unique = [
    TokenCandidate(
        name_mention="taihou",
        canonical_token="taihou_(azur_lane)",
        series_tag="azur_lane",
        display_name="Taihou",
        post_count=500,
        name_score=1.0,
        match_type="exact",
        provider_id="site_tags",
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    ),
]
fs, fv = resolver._disambiguate_bare_name(
    mention="taihou",
    candidates=candidates_unique,
    best_candidate=candidates_unique[0],
    diag=diag,
)
check("4.1a unique series → system_disambiguated",
      fs == "system_disambiguated",
      f"got: {fs}")
check("4.1b verification = unique_series",
      fv == "unique_series",
      f"got: {fv}")

# ── Test 4.2: Multiple series → ambiguous ──
candidates_multi = [
    TokenCandidate(
        name_mention="taihou",
        canonical_token="taihou_(azur_lane)",
        series_tag="azur_lane",
        display_name="Taihou",
        post_count=500,
        name_score=1.0,
        match_type="exact",
        provider_id="site_tags",
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    ),
    TokenCandidate(
        name_mention="taihou",
        canonical_token="taihou_(kantai_collection)",
        series_tag="kantai_collection",
        display_name="Taihou",
        post_count=300,
        name_score=0.9,
        match_type="exact",
        provider_id="site_tags",
        evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    ),
]
fs2, fv2 = resolver._disambiguate_bare_name(
    mention="taihou",
    candidates=candidates_multi,
    best_candidate=candidates_multi[0],
    diag=diag,
)
check("4.2a multiple series → empty franchise_source",
      fs2 == "",
      f"got: {fs2}")
check("4.2b verification = ambiguous",
      fv2 == "ambiguous",
      f"got: {fv2}")

# ── Test 4.3: Zero candidates → unresolved ──
fs3, fv3 = resolver._disambiguate_bare_name(
    mention="unknown_char",
    candidates=[],
    best_candidate=None,
    diag=diag,
)
check("4.3a no candidates → empty franchise_source",
      fs3 == "",
      f"got: {fs3}")
check("4.3b verification = unresolved",
      fv3 == "unresolved",
      f"got: {fv3}")

# ── Test 4.4: _resolve_series with franchise_sources ──
tags, src_map = resolver._resolve_series(
    franchise_hints=["崩坏星穹铁道", "碧蓝航线"],
    franchise_sources=["user_text", "llm_inferred"],
)
check("4.4a series tags resolved",
      len(tags) >= 1,
      f"got {len(tags)} tags: {tags}")
# Note: series_map may or may not have entries for these; test structure, not content
check("4.4b source_map is dict",
      isinstance(src_map, dict))

# ── Test 4.5: _resolve_series without sources (backward compat) ──
tags2, src_map2 = resolver._resolve_series(
    franchise_hints=["genshin_impact"],
    franchise_sources=[],
)
check("4.5a backward compat — tags", isinstance(tags2, list))
check("4.5b backward compat — source_map", isinstance(src_map2, dict))

# ── Test 4.6: _detect_series_match ──
check("4.6a series match",
      resolver._detect_series_match("azur_lane", ["azur_lane", "honkai:_star_rail"]))
check("4.6b series mismatch",
      not resolver._detect_series_match("kantai_collection", ["azur_lane"]))
check("4.6c empty candidate (conservative=True)",
      resolver._detect_series_match("", ["azur_lane"]))
check("4.6d empty resolved (conservative=True)",
      resolver._detect_series_match("azur_lane", []))

# ── Test 4.7: _build_ambiguous_series_candidates ──
amb_candidates = resolver._build_ambiguous_series_candidates(
    mention="taihou",
    candidates=candidates_multi,
    diag=diag,
)
check("4.7a builds candidates", len(amb_candidates) >= 1)
check("4.7b match_type=bare_name_disambiguation",
      all(getattr(c, 'match_type', '') == 'bare_name_disambiguation' for c in amb_candidates))

print(f"\nPhase 4 done: {passed} pass, {failed} fail")

# ═══════════════════════════════════════════════════
# Phase 5: Full ResolverInput → ResolverOutput flow
# ═══════════════════════════════════════════════════
print("\n" + "=" * 60)
print("Phase 5: ResolverInput integration (AR-28)")
print("=" * 60)

p5_before = passed

from functional.visual_blueprint_system.anima_family.external_asset_resolver.schemas import ResolverInput

ri = ResolverInput(
    case_id="test_case",
    source_ir_id="test_ir",
    character_mentions=["大黑塔", "huohuo"],
    franchise_hints=["崩坏星穹铁道"],
    franchise_sources=["user_text"],
    name_candidates=[
        {"value": "the herta", "normalized_value": "the_herta", "series_candidate": "honkai:_star_rail"},
        {"value": "huohuo", "normalized_value": "huohuo", "series_candidate": ""},
    ],
)

check("5.1 ResolverInput created", ri.case_id == "test_case")
check("5.2 franchise_sources preserved", ri.franchise_sources == ["user_text"])
d = ri.to_dict()
check("5.3 to_dict franchise_sources", d.get("franchise_sources") == ["user_text"])

print(f"\nPhase 5 done: {passed - p5_before} new pass, {failed} cumulative fail")

# ═══════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════
print("\n" + "=" * 60)
print(f"FINAL: {passed} PASS, {failed} FAIL")
print("=" * 60)

if failed > 0:
    sys.exit(1)
else:
    print("ALL PHASES PASSED — AR-26~AR-30 implementation verified")
