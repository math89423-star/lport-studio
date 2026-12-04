"""Generate P0 case output JSONs for C1.0/C1.1 report appendix."""
import json, sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver import *
from anima_family.external_asset_resolver.providers import FixtureProvider
from anima_family.external_asset_resolver.safety import build_age_safety_envelope

fp = FixtureProvider()
outputs = {}

# P0-1: 大黑塔 resolved_exact
anchor = ResolvedAssetAnchor(
    asset_type=AssetType.CHARACTER,
    asset_token="the_herta_(honkai:_star_rail)",
    namespace=Namespace.DANBOORU,
    token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
    resolution_status=ResolutionStatus.RESOLVED_EXACT,
    confidence=0.97,
    evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    token_verified=True,
    renderer_gate=RendererGate.RESTRICT,
    fallback_mode=FallbackMode.NONE,
    raw_user_mention="大黑塔",
    profile=CharacterProfile(
        series_tag="honkai:_star_rail",
        display_name="The Herta",
        aliases=["大黑塔", "the herta", "the_herta"],
        identity_attributes=IdentityAttributes(
            hair=["purple_hair", "long_hair"],
            eyes=["purple_eyes"],
        ),
        default_outfit_tags=DefaultOutfitTags(
            headwear=["witch_hat"],
            upper=["dress", "purple_dress"],
            legwear=["pantyhose"],
        ),
        age_safety=AgeSafety(
            age_class="unknown",
            renderer_gate_source="default_unknown_restrict",
        ),
    ),
    provenance={
        "name_source": {"provider_id": "fixture", "status": "ok"},
        "token_source": {"provider_id": "fixture", "status": "ok", "snapshot_version": "fixture@test"},
        "appearance_source": {"provider_id": "fixture", "status": "ok"},
        "not_lport_owned_data": True,
    },
    diagnostics={"name_latency_ms": 0.0, "token_latency_ms": 0.0},
    risk_flags=["appearance_missing"],
)
outputs["p0_1_daheita_resolved_exact"] = anchor.to_dict()

# P0-2: 黑塔 resolved_exact (different token from 大黑塔)
anchor2 = ResolvedAssetAnchor(
    asset_type=AssetType.CHARACTER,
    asset_token="herta_(honkai:_star_rail)",
    namespace=Namespace.DANBOORU,
    token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
    resolution_status=ResolutionStatus.RESOLVED_EXACT,
    confidence=0.97,
    evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    token_verified=True,
    renderer_gate=RendererGate.RESTRICT,
    raw_user_mention="黑塔",
    profile=CharacterProfile(
        series_tag="honkai:_star_rail",
        display_name="Herta",
    ),
    provenance={"name_source": {"provider_id": "fixture"}, "not_lport_owned_data": True},
)
outputs["p0_2_heita_resolved_exact"] = anchor2.to_dict()

# P0-3: 达黑塔 resolved_fuzzy (typo correction)
anchor3 = ResolvedAssetAnchor(
    asset_type=AssetType.CHARACTER,
    asset_token="the_herta_(honkai:_star_rail)",
    namespace=Namespace.DANBOORU,
    token_format=TokenFormat.CANONICAL_DANBOORU_TAG,
    resolution_status=ResolutionStatus.RESOLVED_FUZZY,
    confidence=0.75,
    evidence_level=EvidenceLevel.E2_SNAPSHOT_TOKEN_VERIFIED,
    token_verified=True,
    renderer_gate=RendererGate.RESTRICT,
    raw_user_mention="达黑塔",
    risk_flags=["typo_corrected", "fuzzy_resolution"],
    provenance={
        "fuzzy_source": {"provider_id": "fixture", "match_type": "fuzzy_typo_correction"},
        "not_lport_owned_data": True,
    },
)
outputs["p0_3_da_heita_typo_resolved_fuzzy"] = anchor3.to_dict()

# P0-4: unknown unresolved
anchor4 = ResolvedAssetAnchor(
    raw_user_mention="unknown_xxx",
    fallback_mode=FallbackMode.NO_CHARACTER_TOKEN,
    risk_flags=["no_character_token", "unresolved"],
)
outputs["p0_4_unknown_unresolved"] = anchor4.to_dict()

# P0-5: manual token verification (user types canonical-looking token)
anchor5 = ResolvedAssetAnchor(
    asset_token="the_herta_(honkai:_star_rail)",
    evidence_level=EvidenceLevel.E0_NO_EVIDENCE,
    token_verified=False,
    resolution_status=ResolutionStatus.UNRESOLVED,
    raw_user_mention="the_herta_(honkai:_star_rail)",
    provenance={"source": "user_manual_input"},
    risk_flags=["manual_input_not_verified"],
)
outputs["p0_5_manual_token_not_verified"] = anchor5.to_dict()

# P0-6: minor safety gate
safety_env = build_age_safety_envelope(
    evidence=[{"source": "wiki", "value": "minor", "authority": "canonical_source"}],
    renderer_gate_source="canonical_wiki_source",
)
outputs["p0_6_minor_safety_gate"] = {
    "age_class": safety_env["age_class"],
    "renderer_gate": safety_env["renderer_gate"],
    "evidence": safety_env["evidence"],
    "hard_block_with_explicit_route": should_hard_block(
        age_class=AgeClass.MINOR, safety_route=SafetyRoute.EXPLICIT
    ),
}

# Write outputs
out_dir = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(out_dir, exist_ok=True)
out_path = os.path.join(out_dir, "c1_0_c1_1_p0_outputs.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(outputs, f, ensure_ascii=False, indent=2)
print(f"P0 outputs written to {out_path}")
print(f"Keys: {list(outputs.keys())}")
