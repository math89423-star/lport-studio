"""
zh_seed_importer.py — 中文种子库导入器

职责:
  - 从已授权中文种子库导入中文候选 (zh_gloss_candidate / zh_aliases_candidate)
  - 来源: 中文种子独立仓库 (如 ffdkj 表, 但仅当 LICENSE 明确允许时)
  - 输出状态: source=csv_seed, _needs_review=true

红线:
  - 法务未放行前不导入任何外部数据
  - 导入的所有条目 _needs_review=true
  - source_trace.translation=csv_seed
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def import_from_csv_seed(
    seed_csv_path: Path,
    target_ens: Optional[set[str]] = None,
) -> dict[str, dict]:
    """从中文种子 CSV 导入候选中文。

    期望 CSV 格式:
      name,cn_name
      mary_janes,玛丽珍鞋,可爱圆头鞋

    Args:
        seed_csv_path: 种子 CSV 路径
        target_ens: 限制只导入这些 en (None=全部)

    Returns:
        {en: {"zh_gloss_candidate": str, "zh_aliases_candidate": [str]}}
    """
    import csv

    results: dict[str, dict] = {}
    if not seed_csv_path.exists():
        print(f"[ZhSeedImporter] Seed file not found: {seed_csv_path}")
        return results

    with open(seed_csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            en = (row.get("name") or "").strip().lower().replace(" ", "_")
            if not en:
                continue
            if target_ens is not None and en not in target_ens:
                continue

            cn_raw = (row.get("cn_name") or "").strip()
            if not cn_raw:
                continue

            # 逗号拆分: 第一个为基础名，其余为别名
            parts = [p.strip() for p in cn_raw.replace("，", ",").split(",") if p.strip()]
            zh_gloss_candidate = parts[0] if parts else ""
            zh_aliases_candidate = parts[1:5] if len(parts) > 1 else []  # 上限 5

            # 过滤单字 alias
            zh_aliases_candidate = [a for a in zh_aliases_candidate if len(a) > 1]

            results[en] = {
                "zh_gloss_candidate": zh_gloss_candidate,
                "zh_aliases_candidate": zh_aliases_candidate,
                "zh_alias_sources": [
                    {"alias": a, "source": "csv_seed"} for a in zh_aliases_candidate
                ],
                "source_trace_translation": "csv_seed",
                "_needs_review": True,
            }

    print(f"[ZhSeedImporter] Imported {len(results)} entries from seed CSV")
    return results
