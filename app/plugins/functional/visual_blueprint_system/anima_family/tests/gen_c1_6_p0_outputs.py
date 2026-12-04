"""
C1.6 — P0 output JSON generator.

Generates tests/outputs/c1_6_resolver_p0_outputs.json with serialized
ResolvedAssetAnchor outputs for all P0 cases.

Run:
  cd app/plugins/functional/visual_blueprint_system
  python anima_family/tests/gen_c1_6_p0_outputs.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from anima_family.external_asset_resolver.schemas import ResolverInput
from anima_family.external_asset_resolver.providers import (
    FixtureProvider,
    EmptyProvider,
)
from anima_family.external_asset_resolver.resolver_config import ResolverConfig
from anima_family.external_asset_resolver.resolver import Resolver


def main() -> None:
    config = ResolverConfig(providers=[FixtureProvider()])
    resolver = Resolver(config)

    p0_cases = [
        ("p0_1_daheita", ResolverInput(
            case_id="p0_1",
            character_mentions=["大黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        )),
        ("p0_2_the_herta", ResolverInput(
            case_id="p0_2",
            character_mentions=["the herta"],
            franchise_hints=["honkai star rail"],
        )),
        ("p0_3_heita", ResolverInput(
            case_id="p0_3",
            character_mentions=["黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        )),
        ("p0_4_herta", ResolverInput(
            case_id="p0_4",
            character_mentions=["herta"],
            franchise_hints=["honkai star rail"],
        )),
        ("p0_5_daheita_typo", ResolverInput(
            case_id="p0_5",
            character_mentions=["达黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        )),
        ("p0_6_series_daheita", ResolverInput(
            case_id="p0_6",
            character_mentions=["大黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        )),
        ("p0_7_series_heita", ResolverInput(
            case_id="p0_7",
            character_mentions=["黑塔"],
            franchise_hints=["崩坏星穹铁道"],
        )),
        ("p0_8_unknown", ResolverInput(
            case_id="p0_8",
            character_mentions=["unknown_character_xyz"],
        )),
        ("p0_9_manual_token", ResolverInput(
            case_id="p0_9",
            character_mentions=["the_herta_(honkai:_star_rail)"],
        )),
        ("p0_12_appearance_miss", ResolverInput(
            case_id="p0_12",
            character_mentions=["三月七"],
        )),
        ("p0_17_empty_provider", ResolverInput(
            case_id="p0_17",
            character_mentions=["大黑塔"],
        )),
        ("p0_18_multi_character", ResolverInput(
            case_id="p0_18",
            character_mentions=["大黑塔", "三月七"],
        )),
        ("p0_19_partial_success", ResolverInput(
            case_id="p0_19",
            character_mentions=["大黑塔", "unknown_xyz"],
        )),
        ("p0_20_safety", ResolverInput(
            case_id="p0_20",
            character_mentions=["大黑塔"],
        )),
    ]

    # Use FixtureProvider for all except p0_17 which uses EmptyProvider
    empty_config = ResolverConfig(providers=[EmptyProvider()])
    empty_resolver = Resolver(empty_config)

    outputs = {}
    for case_id, input_data in p0_cases:
        if case_id == "p0_17_empty_provider":
            output = empty_resolver.resolve(input_data)
        else:
            output = resolver.resolve(input_data)
        outputs[case_id] = {
            "input": input_data.to_dict(),
            "output": output.to_dict(),
        }

    # Write output
    output_dir = os.path.join(os.path.dirname(__file__), "outputs")
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "c1_6_resolver_p0_outputs.json")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(outputs, f, ensure_ascii=False, indent=2, default=str)

    print(f"Generated {len(outputs)} P0 case outputs to {output_path}")


if __name__ == "__main__":
    main()
