"""C0-M: Hugging Face dataset repo tree inspector.

Lists file trees for deepghs datasets to discover actual paths
before downloading samples.
"""

import json, os, sys, time

try:
    from huggingface_hub import HfApi
except ImportError as e:
    print(f"FATAL: {e}")
    sys.exit(1)

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "..",
    "third", "external_sources", "character_provider_probe", "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

api = HfApi()

repos = [
    "deepghs/site_tags",
    "deepghs/character_index",
    "deepghs/game_character_skins",
    "deepghs/generic_character_skins",
    "deepghs/game_characters",
]

results = {}
for repo_id in repos:
    print("=" * 100)
    print(f"REPO: {repo_id}")
    entry = {"repo_id": repo_id}
    try:
        info = api.dataset_info(repo_id)
        entry["sha"] = getattr(info, "sha", None)
        entry["last_modified"] = str(getattr(info, "last_modified", None))
        entry["tags"] = getattr(info, "tags", None)
        print(f"  sha: {entry['sha']}")
        print(f"  last_modified: {entry['last_modified']}")
        print(f"  tags: {entry['tags']}")
    except Exception as e:
        entry["info_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        print(f"  INFO ERROR: {entry['info_error']}")

    try:
        files = list(api.list_repo_files(repo_id=repo_id, repo_type="dataset"))
        entry["file_count"] = len(files)
        entry["files"] = files[:500]  # Truncate at 500
        print(f"  file_count: {len(files)}")
        # Show first 50 and key files
        for f in files[:50]:
            print(f"    {f}")
        if len(files) > 50:
            print(f"    ... ({len(files) - 50} more)")
        # Highlight game-specific paths
        game_keywords = ["starrail", "star_rail", "genshin", "arknights", "fgo",
                         "herta", "march", "huohuo", "nahida", "furina", "firefly"]
        for f in files:
            if any(k in f.lower() for k in game_keywords):
                print(f"    >>> MATCH: {f}")
    except Exception as e:
        entry["files_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        print(f"  FILES ERROR: {entry['files_error']}")

    results[repo_id] = entry
    time.sleep(0.5)  # Rate limit

# Save full JSON
output_json = os.path.join(OUTPUT_DIR, "hf_repo_tree_summary.json")
with open(output_json, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

# Save readable text summary
output_txt = os.path.join(OUTPUT_DIR, "hf_repo_tree_summary.txt")
with open(output_txt, "w", encoding="utf-8") as f:
    for repo_id, entry in results.items():
        f.write(f"{'='*100}\n")
        f.write(f"REPO: {repo_id}\n")
        f.write(f"  sha: {entry.get('sha')}\n")
        f.write(f"  last_modified: {entry.get('last_modified')}\n")
        f.write(f"  file_count: {entry.get('file_count')}\n")
        files = entry.get("files", [])
        for fn in files[:200]:
            f.write(f"  {fn}\n")
        if len(files) > 200:
            f.write(f"  ... ({len(files) - 200} more)\n")
        f.write("\n")

print(f"\nJSON: {output_json}")
print(f"TXT:  {output_txt}")
