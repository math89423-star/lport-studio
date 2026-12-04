"""C0-M: gchar freshness audit — extended character queries.

Tests gchar coverage for Honkai Star Rail, Genshin Impact characters.
Focus: The Herta / 大黑塔 coverage gap verification.
"""

import json, os, sys, time
from datetime import datetime, timezone

try:
    from gchar.games import get_character
    from gchar.resources.sites import get_site_tag
except ImportError as e:
    print(f"FATAL: {e}")
    sys.exit(1)

OUTPUT = os.path.join(os.path.dirname(__file__), "..", "..",
    "third", "external_sources", "character_provider_probe",
    "outputs", "gchar_query_results.json")
os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)

queries = [
    # HSR
    ("三月七", "march 7th", "hsr"),
    ("黑塔", "herta", "hsr"),
    ("大黑塔", "the herta", "hsr"),
    ("藿藿", "huohuo", "hsr"),
    ("流萤", "firefly", "hsr"),
    ("阮梅", "ruan mei", "hsr"),
    # Genshin
    ("宵宫", "yoimiya", "genshin"),
    ("纳西妲", "nahida", "genshin"),
    ("芙宁娜", "furina", "genshin"),
    ("玛薇卡", "mavuika", "genshin"),
    # Arknights
    ("阿米娅", "amiya", "arknights"),
    ("夕", "dusk", "arknights"),
    # FGO
    ("黑贞", "jeanne d'arc alter", "fgo"),
    # BA
    ("星野", "hoshino", "blue_archive"),
]

results = []
for cn, en, game in queries:
    entry = {"query_cn": cn, "query_en": en, "game": game,
             "timestamp": datetime.now(timezone.utc).isoformat()}

    # get_character (try both CN and EN)
    for lang, q in [("cn", cn), ("en", en)]:
        key = f"character_{lang}"
        t0 = time.time()
        try:
            ch = get_character(q)
            if ch:
                attrs = {}
                for a in dir(ch):
                    if a.startswith("_") or callable(getattr(ch, a, None)):
                        continue
                    try:
                        v = getattr(ch, a)
                        attrs[a] = str(v)[:300] if v is not None else None
                    except Exception:
                        attrs[a] = "<error>"
                entry[key] = {"found": True, "repr": repr(ch), "attrs": attrs}
            else:
                entry[key] = {"found": False, "status": "coverage_gap"}
        except Exception as e:
            entry[key] = {"found": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
        entry[f"{key}_latency_ms"] = round((time.time() - t0) * 1000)

    # get_site_tag danbooru
    for lang, q in [("cn_tag", cn), ("en_tag", en)]:
        key = f"danbooru_{lang}"
        t0 = time.time()
        try:
            tag = get_site_tag(q, "danbooru")
            entry[key] = {"tag": str(tag) if tag else None}
        except Exception as e:
            entry[key] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}

        # with_posts
        t0 = time.time()
        try:
            wp = get_site_tag(q, "danbooru", with_posts=True)
            if wp:
                entry[f"{key}_with_posts"] = {"tag": str(wp[0]) if len(wp)>0 else None,
                                              "count": wp[1] if len(wp)>1 else None}
            else:
                entry[f"{key}_with_posts"] = None
        except Exception as e:
            entry[f"{key}_with_posts"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}

    results.append(entry)

with open(OUTPUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# Summary
print(f"Results saved: {OUTPUT} ({len(results)} queries)")
for r in results:
    cn_ch = r.get("character_cn", {}).get("found", False)
    en_ch = r.get("character_en", {}).get("found", False)
    status = "OK" if (cn_ch or en_ch) else "GAP"
    danbooru = r.get("danbooru_cn_tag", {}).get("tag") or r.get("danbooru_en_tag", {}).get("tag") or "?"
    posts_info = ""
    for k in ["danbooru_cn_tag_with_posts", "danbooru_en_tag_with_posts"]:
        wp = r.get(k, {})
        if wp and wp.get("count"):
            posts_info = f"posts={wp['count']}"
            break
    is_herta = "herta" in r["query_en"].lower() or "黑塔" in r["query_cn"]
    note = " <<< COVERAGE GAP" if (is_herta and status == "GAP") else ""
    print(f"  [{status}] {r['query_cn']:8s} / {r['query_en']:25s} → danbooru={str(danbooru):45s} {posts_info}{note}")
