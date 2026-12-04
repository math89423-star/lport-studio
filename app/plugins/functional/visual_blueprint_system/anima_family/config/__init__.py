"""Anima family config — load YAML config files and provide defaults."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import yaml

_CONFIG_DIR = Path(__file__).parent


def load_yaml(filename: str) -> Dict[str, Any]:
    """Load a YAML config file from the config directory."""
    path = _CONFIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_all_configs() -> Dict[str, Any]:
    """Load all Anima config files and return merged config dict."""
    configs = {}

    for filename in [
        "anima_profile_v0.yaml",
        "anima_negative_baseline_v0.yaml",
        "anima_linter_rules_v0.yaml",
        "anima_generation_defaults_v0.yaml",
    ]:
        try:
            cfg = load_yaml(filename)
            configs[filename.replace(".yaml", "")] = cfg
        except FileNotFoundError:
            continue

    return configs


def get_renderer_config() -> Dict[str, Any]:
    """Get the merged renderer configuration for Node 2."""
    cfg = {}
    try:
        profile = load_yaml("anima_profile_v0.yaml")
        cfg.update(profile)
    except FileNotFoundError:
        pass

    try:
        neg_baseline = load_yaml("anima_negative_baseline_v0.yaml")
        cfg["baseline_quality_negative"] = neg_baseline.get("baseline_quality_negative", [])
        cfg["technical_negative_defaults"] = neg_baseline.get("technical_negative_defaults", [])
    except FileNotFoundError:
        pass

    try:
        gen_defaults = load_yaml("anima_generation_defaults_v0.yaml")
        cfg["generation_defaults"] = gen_defaults
    except FileNotFoundError:
        pass

    try:
        linter_rules = load_yaml("anima_linter_rules_v0.yaml")
        cfg["linter_rules"] = linter_rules.get("rules", [])
    except FileNotFoundError:
        pass

    return cfg


def get_linter_rules() -> list:
    """Get the linter rules list."""
    try:
        rules = load_yaml("anima_linter_rules_v0.yaml")
        return rules.get("rules", [])
    except FileNotFoundError:
        return []
