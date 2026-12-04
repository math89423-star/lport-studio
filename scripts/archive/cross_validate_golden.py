"""
cross_validate_golden.py — 用外部 repo 数据交叉验证黄金集

数据源:
  - Repo B tags_enhanced.csv (~50k 行)
  - Repo B cooccurrence_clean.parquet

交叉验证维度:
  1. en 一致性: golden.en vs pipeline.name
  2. cn_name 对比: golden.zh_gloss vs pipeline.cn_name 第一字段
  3. category 对比: golden.category (11类) vs pipeline.category (0/3/4)
  4. post_count 对比: golden rank vs pipeline.post_count
  5. wiki 存在性: pipeline wiki 字段是否非空
  6. 共现邻居: cooccurrence 中 golden.en 的邻居分布

输出: cross_validation_report.json + 可读摘要
"""

import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "golden_set_1200.jsonl"
REPO_B_DIR = Path("C:/Users/Administrator/Downloads/DanbooruSearchOnline-main/DanbooruSearchOnline-main")
TAGS_CSV = REPO_B_DIR / "origin_database" / "tags_enhanced.csv"
COOC_PARQUET = REPO_B_DIR / "origin_database" / "cooccurrence_clean.parquet"

# Danbooru category → 可读名
CAT_MAP = {"0": "general", "1": "artist", "3": "copyright", "4": "character", "5": "meta"}

def load_golden():
    entries = []
    with open(GOLDEN_PATH, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                entries.append(json.loads(line))
    print(f"Loaded {len(entries)} golden entries")
    return entries

def load_pipeline_tags():
    """加载 tags_enhanced.csv → {name: row}"""
    import csv
    tags = {}
    if not TAGS_CSV.exists():
        print(f"ERROR: tags_enhanced.csv not found at {TAGS_CSV}")
        return tags
    # 多编码尝试 (pipeline 本身的鲁棒读取策略)
    content = None
    for enc in ["utf-8", "gb18030", "gbk", "latin-1"]:
        try:
            with open(TAGS_CSV, "r", encoding=enc) as f:
                content = f.read()
            print(f"  Read CSV with encoding: {enc}")
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    if content is None:
        print(f"ERROR: Cannot decode tags_enhanced.csv with any encoding")
        return tags
    import io
    f = io.StringIO(content)
    reader = csv.DictReader(f)
    for row in reader:
        name = (row.get("name") or "").strip()
        if name:
            tags[name] = {
                "cn_name": (row.get("cn_name") or "").strip(),
                "wiki": (row.get("wiki") or "").strip(),
                "post_count": int(row.get("post_count", 0)),
                "category": (row.get("category") or "").strip(),
                "nsfw": (row.get("nsfw") or "0").strip(),
            }
    print(f"Loaded {len(tags)} pipeline tags from tags_enhanced.csv")
    return tags

def load_cooc_index():
    """加载共现 parquet → {tag: [neighbors]}"""
    try:
        import pandas as pd
    except ImportError:
        print("pandas not available, skipping cooc")
        return {}
    if not COOC_PARQUET.exists():
        print(f"ERROR: cooccurrence_clean.parquet not found at {COOC_PARQUET}")
        return {}
    df = pd.read_parquet(COOC_PARQUET)
    cooc = defaultdict(list)
    for _, row in df.iterrows():
        a, b, cnt = row["tag_a"], row["tag_b"], int(row["count"])
        cooc[a].append((b, cnt))
        cooc[b].append((a, cnt))
    # Sort by count desc
    for tag in cooc:
        cooc[tag].sort(key=lambda x: -x[1])
    print(f"Loaded cooc index: {len(cooc)} tags")
    return dict(cooc)

def compare_zh(golden_entry, pipe_entry):
    """对比 golden.zh_gloss vs pipeline.cn_name"""
    zh_gloss = golden_entry.get("zh_gloss", "").strip()
    pipe_cn = pipe_entry.get("cn_name", "")
    if not pipe_cn:
        return {"match": "no_pipeline_cn", "pipe_cn_first": "", "pipe_cn_full": ""}
    # pipeline cn_name 是逗号拼接: "基础中文名,同义词1,别名2"
    parts = [p.strip() for p in pipe_cn.replace("，", ",").split(",") if p.strip()]
    pipe_first = parts[0] if parts else ""
    pipe_full = pipe_cn

    if not zh_gloss:
        return {"match": "no_golden_zh", "pipe_cn_first": pipe_first, "pipe_cn_full": pipe_full}

    if zh_gloss == pipe_first:
        return {"match": "exact", "pipe_cn_first": pipe_first, "pipe_cn_full": pipe_full}
    elif zh_gloss in pipe_full:
        return {"match": "contained", "pipe_cn_first": pipe_first, "pipe_cn_full": pipe_full}
    else:
        return {"match": "different", "pipe_cn_first": pipe_first, "pipe_cn_full": pipe_full}

def compare_category(golden_entry, pipe_entry):
    """对比 golden.category (11类) vs pipeline.category (0/3/4)"""
    golden_cat = golden_entry.get("category", "")
    pipe_cat_raw = pipe_entry.get("category", "")
    pipe_cat = CAT_MAP.get(pipe_cat_raw, f"unknown({pipe_cat_raw})")

    # pipeline 只有 general(0)/copyright(3)/character(4) 三类进 tags_enhanced
    # L-Port 11类都来自 general(0)
    # 所以 pipeline category=0 对应所有 11 类; =3/4 对应 entity
    if pipe_cat_raw == "0":
        # pipeline 说是 general，L-Port 应该是 11 类之一 (非 entity)
        if golden_cat == "entity" or golden_cat == "other":
            return {"match": "conflict", "pipe_cat": pipe_cat, "golden_cat": golden_cat,
                    "note": "pipeline says general, L-Port says entity/other"}
        return {"match": "consistent", "pipe_cat": pipe_cat, "golden_cat": golden_cat,
                "note": "general → L-Port 11-class"}
    elif pipe_cat_raw in ("3", "4"):
        # pipeline 说是 copyright/character
        if golden_cat == "entity":
            return {"match": "consistent", "pipe_cat": pipe_cat, "golden_cat": golden_cat,
                    "note": "correctly routed to entity"}
        elif golden_cat == "character" and golden_entry.get("subcategory") in ("identity", "franchise"):
            return {"match": "conflict", "pipe_cat": pipe_cat, "golden_cat": golden_cat,
                    "note": "pipeline says copyright/character, L-Port character.identity/franchise — should be entity"}
        else:
            return {"match": "conflict", "pipe_cat": pipe_cat, "golden_cat": golden_cat,
                    "note": "pipeline says copyright/character, but L-Port says visual category"}
    return {"match": "unknown", "pipe_cat": pipe_cat, "golden_cat": golden_cat}

def compare_nsfw(golden_entry, pipe_entry):
    """对比 L-Port safety 判断 vs pipeline nsfw"""
    pipe_nsfw = pipe_entry.get("nsfw", "0")
    golden_route = golden_entry.get("lport_safety_route", "safe")
    golden_allowed = golden_entry.get("renderer_allowed", True)

    results = {"pipe_nsfw": pipe_nsfw, "golden_safety_route": golden_route,
               "golden_renderer_allowed": golden_allowed}

    if pipe_nsfw == "1" and golden_route == "safe":
        results["flag"] = "pipeline_nsfw_but_golden_safe"
    elif pipe_nsfw == "0" and golden_route in ("adult", "sensitive"):
        results["flag"] = "pipeline_safe_but_golden_restricted"
    elif pipe_nsfw == "1" and golden_allowed is True:
        results["flag"] = "pipeline_nsfw_but_golden_renderer_allowed"
    else:
        results["flag"] = "consistent"

    return results

def check_cooc_neighbors(golden_entry, cooc_index):
    """检查 golden.en 的共现邻居"""
    en = golden_entry.get("en", "")
    neighbors = cooc_index.get(en, [])
    top5 = neighbors[:5]
    return {
        "has_cooc": len(neighbors) > 0,
        "neighbor_count": len(neighbors),
        "top5": [{"tag": n, "count": c} for n, c in top5],
    }

def main():
    golden = load_golden()
    pipe_tags = load_pipeline_tags()
    cooc = load_cooc_index()

    # ── Cross-validate ──
    results = []
    stats = {
        "total": len(golden),
        "found_in_pipeline": 0,
        "not_found_in_pipeline": 0,
        "zh_match": Counter(),
        "cat_match": Counter(),
        "nsfw_flags": Counter(),
        "has_cooc": 0,
        "no_cooc": 0,
        "has_wiki": 0,
        "no_wiki": 0,
        "high_risk_items": [],
    }

    for ge in golden:
        en = ge["en"]
        pipe_entry = pipe_tags.get(en)
        item = {
            "en": en,
            "golden_label": ge["golden_label"],
            "golden_zh_gloss": ge["zh_gloss"],
            "golden_category": ge["category"],
            "golden_subcategory": ge["subcategory"],
            "golden_safety_route": ge["lport_safety_route"],
            "golden_renderer_allowed": ge["renderer_allowed"],
        }

        if pipe_entry is None:
            stats["not_found_in_pipeline"] += 1
            item["in_pipeline"] = False
            item["flags"] = ["not_in_pipeline"]
            results.append(item)
            continue

        stats["found_in_pipeline"] += 1
        item["in_pipeline"] = True

        # zh comparison
        zh_result = compare_zh(ge, pipe_entry)
        item["zh_comparison"] = zh_result
        stats["zh_match"][zh_result["match"]] += 1

        # category comparison
        cat_result = compare_category(ge, pipe_entry)
        item["category_comparison"] = cat_result
        stats["cat_match"][cat_result["match"]] += 1

        # nsfw comparison
        nsfw_result = compare_nsfw(ge, pipe_entry)
        item["nsfw_comparison"] = nsfw_result
        stats["nsfw_flags"][nsfw_result.get("flag", "?")] += 1

        # wiki check
        has_wiki = bool(pipe_entry.get("wiki", "").strip())
        item["pipeline_has_wiki"] = has_wiki
        if has_wiki:
            stats["has_wiki"] += 1
        else:
            stats["no_wiki"] += 1

        # cooc check
        cooc_result = check_cooc_neighbors(ge, cooc)
        item["cooc"] = cooc_result
        if cooc_result["has_cooc"]:
            stats["has_cooc"] += 1
        else:
            stats["no_cooc"] += 1

        # post_count
        item["pipeline_post_count"] = pipe_entry.get("post_count", 0)

        # Flags
        flags = []
        if zh_result.get("match") == "different":
            flags.append("zh_differs_from_pipeline")
        if cat_result.get("match") == "conflict":
            flags.append("category_conflict_with_pipeline")
        if nsfw_result.get("flag", "").startswith("pipeline"):
            flags.append(nsfw_result["flag"])
        if not has_wiki:
            flags.append("no_wiki_in_pipeline")
        item["flags"] = flags

        if flags:
            stats["high_risk_items"].append(item)

        results.append(item)

    # ── Write report ──
    report = {
        "data_sources": {
            "pipeline_csv": str(TAGS_CSV),
            "cooc_parquet": str(COOC_PARQUET),
            "pipeline_tags_loaded": len(pipe_tags),
            "cooc_tags_loaded": len(cooc),
        },
        "summary": {
            "total_golden": stats["total"],
            "found_in_pipeline": stats["found_in_pipeline"],
            "not_found_in_pipeline": stats["not_found_in_pipeline"],
            "pipeline_coverage_pct": round(stats["found_in_pipeline"] / max(stats["total"], 1) * 100, 1),
            "zh_match_distribution": dict(stats["zh_match"]),
            "category_match_distribution": dict(stats["cat_match"]),
            "nsfw_flag_distribution": dict(stats["nsfw_flags"]),
            "has_wiki": stats["has_wiki"],
            "no_wiki": stats["no_wiki"],
            "has_cooc": stats["has_cooc"],
            "no_cooc": stats["no_cooc"],
            "items_with_flags": len(stats["high_risk_items"]),
        },
        "high_risk_items": sorted(stats["high_risk_items"],
                                   key=lambda x: len(x.get("flags", [])), reverse=True)[:50],
        "all_results": results,
    }

    out_path = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "cross_validation_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # ── Human-readable summary ──
    s = report["summary"]
    print(f"\n{'='*60}")
    print(f"Cross-Validation Report — Golden Set vs Pipeline Data")
    print(f"{'='*60}")
    print(f"Golden entries: {s['total_golden']}")
    print(f"Found in pipeline: {s['found_in_pipeline']} ({s['pipeline_coverage_pct']}%)")
    print(f"Not in pipeline: {s['not_found_in_pipeline']}")
    print(f"\nZH Gloss comparison:")
    for k, v in s["zh_match_distribution"].items():
        print(f"  {k}: {v}")
    print(f"\nCategory comparison:")
    for k, v in s["category_match_distribution"].items():
        print(f"  {k}: {v}")
    print(f"\nNSFW flags:")
    for k, v in s["nsfw_flag_distribution"].items():
        print(f"  {k}: {v}")
    print(f"\nWiki: {s['has_wiki']} have / {s['no_wiki']} missing")
    print(f"Cooc: {s['has_cooc']} have / {s['no_cooc']} missing")
    print(f"Items with flags: {s['items_with_flags']}")

    # Print top 10 highest risk
    print(f"\nTop risk items:")
    for item in results:
        if item.get("flags"):
            zh_cmp = item.get("zh_comparison", {})
            print(f"  {item['en']}")
            print(f"    golden_zh={item['golden_zh_gloss']}  pipe_cn={zh_cmp.get('pipe_cn_first','')}")
            print(f"    flags={item['flags']}")

    print(f"\nFull report: {out_path}")

if __name__ == "__main__":
    main()
