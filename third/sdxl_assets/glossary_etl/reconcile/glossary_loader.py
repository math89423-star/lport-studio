"""
glossary_loader.py — L-Port curated glossary 加载器

职责:
  - 加载 sdxl_visual_glossary.json (curated 词库)
  - 加载 sdxl_entity_quarantine.json (实体隔离区)
  - 输出标准化 dict 供 diff_engine 消费
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


def load_visual_glossary(path: Optional[Path] = None) -> dict[str, dict]:
    """加载 SDXL visual glossary 并转为 {en: entry} 格式。

    Args:
        path: sdxl_visual_glossary.json 路径。
              默认: sdxl_assets/glossary/data/sdxl_visual_glossary.json

    Returns:
        {en: entry_dict} 映射
    """
    if path is None:
        path = Path(__file__).resolve().parent.parent.parent / "glossary" / "data" / "sdxl_visual_glossary.json"

    with open(path, "r", encoding="utf-8") as f:
        entries = json.load(f)

    result = {}
    for entry in entries:
        en = entry.get("en", "")
        if en:
            result[en] = entry

    print(f"[GlossaryLoader] Loaded {len(result)} curated entries from {path.name}")
    return result


def load_entity_quarantine(path: Optional[Path] = None) -> dict[str, dict]:
    """加载实体隔离区。

    Returns:
        {en: entry_dict} 映射
    """
    if path is None:
        path = Path(__file__).resolve().parent.parent.parent / "glossary" / "data" / "sdxl_entity_quarantine.json"

    with open(path, "r", encoding="utf-8") as f:
        entries = json.load(f)

    result = {}
    for entry in entries:
        en = entry.get("en", "")
        if en:
            result[en] = entry

    print(f"[GlossaryLoader] Loaded {len(result)} quarantined entries from {path.name}")
    return result


def load_taxonomy(path: Optional[Path] = None) -> dict:
    """加载 taxonomy.json"""
    if path is None:
        path = Path(__file__).resolve().parent.parent.parent / "glossary" / "data" / "taxonomy.json"

    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
