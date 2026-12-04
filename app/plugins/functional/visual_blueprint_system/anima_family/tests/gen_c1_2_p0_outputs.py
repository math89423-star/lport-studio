"""Generate P0 case output JSONs for C1.2 site_tags provider report appendix."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "fixtures"))

from anima_family.external_asset_resolver.providers.site_tags_provider import (
    SiteTagsSnapshotProvider,
)
from anima_family.external_asset_resolver.schemas import TokenLookupRequest
from site_tags_minimal import SITE_TAGS_FIXTURE, SITE_TAGS_ALIASES_FIXTURE

provider = SiteTagsSnapshotProvider(snapshot_version="site_tags@2026-06-03-test-fixture")
provider.initialize_with_dicts(
    tags=SITE_TAGS_FIXTURE,
    aliases=SITE_TAGS_ALIASES_FIXTURE,
)

outputs = {}

# P0-1: the_herta exact check → E2 verified
r = provider.token_lookup_with_series(
    "the_herta_(honkai:_star_rail)",
    expected_series="honkai:_star_rail",
)
outputs["p0_1_the_herta_exact_e2"] = r.to_dict()

# P0-2: herta exact check → E2 verified (distinct from the_herta)
r = provider.token_lookup_with_series(
    "herta_(honkai:_star_rail)",
    expected_series="honkai:_star_rail",
)
outputs["p0_2_herta_exact_e2"] = r.to_dict()

# P0-3: stale alias → resolved to canonical
r = provider.token_lookup(
    TokenLookupRequest(token="herta_(unknowable_domain)_(honkai:_star_rail)")
)
outputs["p0_3_stale_alias_resolved"] = r.to_dict()

# P0-4: snapshot miss
r = provider.token_lookup(
    TokenLookupRequest(token="unknown_character_abc")
)
outputs["p0_4_snapshot_miss"] = r.to_dict()

# P0-5: category mismatch (non-character)
r = provider.token_lookup(
    TokenLookupRequest(token="wada_arco")  # category 1 = artist
)
outputs["p0_5_category_mismatch"] = r.to_dict()

# P0-6: series mismatch
r = provider.token_lookup_with_series(
    "hakurei_reimu_(touhou)",
    expected_series="genshin_impact",
)
outputs["p0_6_series_mismatch"] = r.to_dict()

# Write
out_dir = os.path.join(os.path.dirname(__file__), "outputs")
os.makedirs(out_dir, exist_ok=True)
out_path = os.path.join(out_dir, "c1_2_site_tags_p0_outputs.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(outputs, f, ensure_ascii=False, indent=2)
print(f"C1.2 P0 outputs written to {out_path}")
print(f"Keys: {list(outputs.keys())}")
