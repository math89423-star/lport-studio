"""C0-M: Live Danbooru API tag probe.

Queries Danbooru for canonical tags and post counts.
Uses public API only — no authentication, no image download.
"""

import json, os, sys, time
from datetime import datetime, timezone

try:
    import httpx
except ImportError as e:
    print(f"FATAL: {e}")
    sys.exit(1)

OUTPUT = os.path.join(os.path.dirname(__file__), "..", "..",
    "third", "external_sources", "character_provider_probe",
    "outputs", "live_booru_tag_results.json")
os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)

API_BASE = "https://danbooru.donmai.us"
TIMEOUT = 15.0
RATE_LIMIT = 1.0  # 1 req/sec for unauthenticated

tags_to_query = [
    # HSR
    "the_herta_(honkai:_star_rail)",
    "herta_(honkai:_star_rail)",
    "herta_(puppet)_(honkai:_star_rail)",
    "march_7th_(honkai:_star_rail)",
    "huohuo_(honkai:_star_rail)",
    "firefly_(honkai:_star_rail)",
    "ruan_mei_(honkai:_star_rail)",
    # Genshin
    "nahida_(genshin_impact)",
    "furina_(genshin_impact)",
    "mavuika_(genshin_impact)",
    # Arknights
    "amiya_(arknights)",
    "dusk_(arknights)",
    # FGO
    "jeanne_d'arc_alter_(fate)",
    # BA
    "hoshino_(blue_archive)",
]

results = []
client = httpx.Client(timeout=TIMEOUT, headers={"User-Agent": "L-Port-probe/0.1"})

for tag in tags_to_query:
    entry = {"query_tag": tag, "timestamp": datetime.now(timezone.utc).isoformat()}
    t0 = time.time()

    try:
        # Danbooru tag API: GET /tags.json?search[name]=<tag>
        resp = client.get(f"{API_BASE}/tags.json",
                         params={"search[name]": tag, "limit": 5})
        entry["http_status"] = resp.status_code
        entry["latency_ms"] = round((time.time() - t0) * 1000)

        if resp.status_code == 200:
            data = resp.json()
            if data:
                best = data[0]
                entry["found"] = True
                entry["canonical_name"] = best.get("name")
                entry["post_count"] = best.get("post_count")
                entry["category"] = best.get("category")
                entry["is_deprecated"] = best.get("is_deprecated", False)
                # Show all matches for ambiguous queries
                entry["all_matches"] = [
                    {"name": t.get("name"), "post_count": t.get("post_count"),
                     "category": t.get("category")}
                    for t in data[:5]
                ]
            else:
                entry["found"] = False
                entry["status"] = "tag_not_found"
        elif resp.status_code == 404:
            entry["found"] = False
            entry["status"] = "not_found"
        else:
            entry["found"] = False
            entry["status"] = f"http_{resp.status_code}"
    except httpx.TimeoutException:
        entry["found"] = False
        entry["status"] = "request_timeout"
        entry["latency_ms"] = round((time.time() - t0) * 1000)
    except Exception as e:
        entry["found"] = False
        entry["status"] = "request_failed"
        entry["error"] = f"{type(e).__name__}: {str(e)[:200]}"

    results.append(entry)
    time.sleep(RATE_LIMIT)

client.close()

with open(OUTPUT, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# Summary
print(f"Results saved: {OUTPUT}")
found = sum(1 for r in results if r.get("found"))
not_found = sum(1 for r in results if not r.get("found"))
print(f"  Found: {found}, Not Found: {not_found}, Total: {len(results)}")
for r in results:
    status = "OK" if r.get("found") else "NO"
    name = r.get("canonical_name") or r.get("status", "?")
    posts = r.get("post_count", "?")
    cat = r.get("category", "?")
    herta_note = ""
    if "herta" in r["query_tag"]:
        herta_note = " <<< HERTA" if r.get("found") else " <<< HERTA NOT FOUND"
    print(f"  [{status}] {r['query_tag']:55s} → {str(name):45s} posts={posts} cat={cat}{herta_note}")
