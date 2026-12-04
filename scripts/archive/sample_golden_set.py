"""
sample_golden_set.py — 从现有 curated 词库分层抽样 1200 条黄金集模板

输出: sdxl_assets/glossary_etl/data/golden_set_1200.jsonl

分层:
  core: 300   — tier=core 中随机抽样
  common: 300 — tier=common 中随机抽样
  longtail: 300 — tier=longtail 中随机抽样
  敏感词: 100  — rating∈{suggestive,explicit} + 特定子类定向选取
  高风险alias: 100 — _audit_note 或 _needs_review 中定向选取
  entity: 100   — entity_quarantine 中抽样 (验证不进 visual glossary)
"""

import json
import random
from pathlib import Path
from collections import Counter

random.seed(42)

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY_PATH = ROOT / "sdxl_assets" / "glossary" / "data" / "sdxl_visual_glossary.json"
QUARANTINE_PATH = ROOT / "sdxl_assets" / "glossary" / "data" / "sdxl_entity_quarantine.json"
DETECTED_ERRORS_PATH = ROOT / "sdxl_assets" / "glossary" / "data" / "detected_errors.json"
OUTPUT_PATH = ROOT / "sdxl_assets" / "glossary_etl" / "data" / "golden_set_1200.jsonl"

SENSITIVE_SUBCATEGORIES = {
    "underwear", "genitalia", "breasts", "sexual_act", "fetish_wear",
    "sex_toy", "ahegao", "body_fluids", "restraint",
}

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def format_entry(e, label, verified_by="sampled"):
    """将词库条目转为黄金集格式，保留人工确认的 7 个字段但标注为待确认"""
    # Map rating → danbooru_rating (L-Port 用 sfw/suggestive/explicit, Danbooru 用 safe/sensitive/questionable/explicit)
    rating_map = {"sfw": "safe", "suggestive": "questionable", "explicit": "explicit"}
    danbooru_rating = rating_map.get(e.get("rating", "sfw"), "safe")

    # Map L-Port safety_route (简单初始映射，待人工确认)
    if e.get("rating") == "explicit":
        safety_route = "adult"
    elif e.get("rating") == "suggestive":
        safety_route = "sensitive"
    else:
        safety_route = "safe"

    # renderer_allowed: explicit → false, suggestive → false (除非白名单子类), sfw → true
    subcat = e.get("subcategory", "")
    renderer_allowed = (
        e.get("rating", "sfw") == "sfw"
        or (e.get("rating") == "suggestive" and subcat in SENSITIVE_SUBCATEGORIES)
    )

    return {
        "en": e.get("en", ""),
        "zh_gloss": e.get("zh_gloss", ""),
        "zh_aliases": e.get("zh_aliases", []),
        "category": e.get("category", ""),
        "subcategory": subcat,
        "tier": e.get("tier", ""),
        "danbooru_rating": danbooru_rating,
        "lport_safety_route": safety_route,
        "renderer_allowed": renderer_allowed,
        "golden_label": label,
        "verified_by": verified_by,
        "verified_at": "",
        "notes": e.get("_audit_note", ""),
        "_source_entry": {
            "rank": e.get("rank", 0),
            "source": e.get("source", ""),
            "rating": e.get("rating", ""),
            "danbooru_safe": e.get("danbooru_safe", False),
        },
    }

def main():
    entries = load_json(GLOSSARY_PATH)
    print(f"Loaded {len(entries)} visual glossary entries")

    quarantine = load_json(QUARANTINE_PATH)
    print(f"Loaded {len(quarantine)} entity quarantine entries")

    # Try to load detected errors for high-risk sampling
    detected_errors = []
    if DETECTED_ERRORS_PATH.exists():
        detected_errors = load_json(DETECTED_ERRORS_PATH)
        print(f"Loaded detected_errors: {len(detected_errors) if isinstance(detected_errors, list) else 'dict'}")

    # ── Build indexes ──
    by_tier = {"core": [], "common": [], "longtail": [], "supplementary": []}
    by_rating = {"sfw": [], "suggestive": [], "explicit": []}
    high_risk = []       # _audit_note or _needs_review
    sensitive_pool = []  # rating suggestive/explicit + sensitive subcategories

    for e in entries:
        tier = e.get("tier", "longtail")
        rating = e.get("rating", "sfw")
        subcat = e.get("subcategory", "")

        if tier in by_tier:
            by_tier[tier].append(e)
        if rating in by_rating:
            by_rating[rating].append(e)

        # High risk: has _audit_note or _needs_review
        if e.get("_audit_note") or e.get("_needs_review"):
            high_risk.append(e)

        # Sensitive pool
        if rating in ("suggestive", "explicit") or subcat in SENSITIVE_SUBCATEGORIES:
            sensitive_pool.append(e)

    print(f"\nPools:")
    print(f"  core: {len(by_tier['core'])}")
    print(f"  common: {len(by_tier['common'])}")
    print(f"  longtail: {len(by_tier['longtail'])}")
    print(f"  high_risk: {len(high_risk)}")
    print(f"  sensitive_pool: {len(sensitive_pool)}")
    print(f"  entity_quarantine: {len(quarantine)}")

    # ── Sample ──
    golden = []
    seen_en = set()

    def sample_from(pool, n, label):
        """从 pool 中采样 n 条，跳过已选"""
        available = [e for e in pool if e["en"] not in seen_en]
        if len(available) < n:
            print(f"  WARNING: {label} pool only has {len(available)} available, sampling all")
            n = len(available)
        sampled = random.sample(available, n) if n <= len(available) else available
        for e in sampled:
            seen_en.add(e["en"])
            golden.append(format_entry(e, label))
        return len(sampled)

    n_core = sample_from(by_tier["core"], 300, "core")
    n_common = sample_from(by_tier["common"], 300, "common")
    n_longtail = sample_from(by_tier["longtail"], 300, "longtail")
    n_sensitive = sample_from(sensitive_pool, 100, "sensitive")

    # 高风险 alias: 优先选有 _audit_note 且 alias 非空的
    high_risk_rich = [e for e in high_risk if e.get("zh_aliases") and e["en"] not in seen_en]
    n_highrisk = sample_from(high_risk_rich if len(high_risk_rich) >= 100 else high_risk, 100, "high_risk_alias")

    # Entity: 从 quarantine 抽样 (各类别均匀)
    entity_pool = [e for e in quarantine if e.get("en") and e["en"] not in seen_en]
    # 按 entity_type 分层抽
    by_entity_type = {}
    for e in entity_pool:
        et = e.get("entity_type", "unknown")
        by_entity_type.setdefault(et, []).append(e)
    n_entity = 0
    per_type = 100 // max(len(by_entity_type), 1)
    for et, pool in by_entity_type.items():
        take = min(per_type, 100 - n_entity)
        n = sample_from(pool, take, f"entity/{et}")
        n_entity += n
    # Fill remaining
    remaining = [e for e in entity_pool if e["en"] not in seen_en]
    if n_entity < 100 and remaining:
        n_entity += sample_from(remaining, 100 - n_entity, "entity/extra")

    # ── Write output ──
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        for item in golden:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    # ── Report ──
    print(f"\nGolden set written: {OUTPUT_PATH}")
    print(f"Total: {len(golden)} entries")

    # Distribution check
    labels = Counter(item["golden_label"] for item in golden)
    print(f"By label:")
    for label, n in sorted(labels.items()):
        print(f"  {label}: {n}")

    cats = Counter(item["category"] for item in golden)
    print(f"By category (top 15):")
    for cat, n in cats.most_common(15):
        print(f"  {cat}: {n}")

    sfx = Counter(item["lport_safety_route"] for item in golden)
    print(f"By safety_route:")
    for s, n in sfx.most_common():
        print(f"  {s}: {n}")

    ra = Counter(str(item["renderer_allowed"]) for item in golden)
    print(f"renderer_allowed: {dict(ra)}")

    print("\nDone. 每条需人工确认 7 个字段: en / zh_gloss / zh_aliases / category+subcategory / safety_route / renderer_allowed")

if __name__ == "__main__":
    main()
