#!/usr/bin/env python3
"""
build_full_index.py — Build FAISS vector index for ALL classified glossary entries.

Uses local BGE-M3 model. Index includes: core + common + longtail entries
with category != other (excluding artists, meta, unclassified).

Usage:
  python build_full_index.py                    # Build + save
  python build_full_index.py --test             # Build + run retrieval test
  python build_full_index.py --model-path D:/... # Custom model path
"""

import json
import os
import sys
import time
from pathlib import Path
from collections import Counter

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
GLOSSARY_DIR = SCRIPT_DIR.parent
TAGS_PATH = GLOSSARY_DIR / "data" / "tags.json"
TAXONOMY_PATH = GLOSSARY_DIR / "data" / "taxonomy.json"
CACHE_DIR = GLOSSARY_DIR / "cache"
INDEX_PATH = CACHE_DIR / "faiss_full_bge-m3.bin"
META_PATH = CACHE_DIR / "faiss_full_bge-m3_meta.json"

# Local model path
LOCAL_MODEL = Path("D:/BaiduNetdiskDownload/model/hub/models--BAAI--bge-m3/snapshots/5617a9f61b028005a4858fdac845db406aefb181")

# Held-out test queries for Chinese → English tag retrieval
TEST_QUERIES = [
    ("蓝色眼睛", ["blue_eyes"]),
    ("金色长发", ["blonde_hair", "long_hair"]),
    ("穿着红色裙子的女孩", ["red_dress", "dress"]),
    ("夜间城市街道", ["night", "city", "street"]),
    ("坐在椅子上的猫娘", ["cat_girl", "sitting", "chair"]),
    ("日本高中制服", ["school_uniform", "serafuku"]),
    ("下雨的窗户", ["rain", "window"]),
    ("戴眼镜的双马尾", ["glasses", "twintails"]),
    ("樱花树下的和服少女", ["cherry_blossoms", "kimono"]),
    ("科幻机甲战斗", ["mecha", "robot", "fighting"]),
    ("阳光透过树叶", ["sunlight", "tree", "dappled_light"]),
    ("害羞脸红的表情", ["blush", "embarrassed"]),
    ("拿着剑的女骑士", ["female_knight", "sword", "holding"]),
    ("海滩上的泳装", ["swimsuit", "beach"]),
    ("星空夜景", ["starry_sky", "night_sky"]),
]


def load_entries():
    """Load entries for indexing: all tiers with valid category (not other)."""
    with open(TAGS_PATH, "r", encoding="utf-8") as f:
        tags = json.load(f)

    # Include: category in 11 valid taxonomy categories (not 'other')
    with open(TAXONOMY_PATH, "r", encoding="utf-8") as f:
        tax = json.load(f)
    valid_cats = set(tax["categories"].keys())

    entries = []
    skipped = Counter()
    for t in tags:
        cat = t.get("category", "other")
        if cat not in valid_cats:
            skipped["category=" + cat] += 1
            continue
        if t.get("_deprecated_note"):
            skipped["deprecated"] += 1
            continue
        entries.append(t)

    print(f"Loaded {len(entries)} entries for indexing (skipped: {dict(skipped)})")
    return entries


def build_embedding_text(entry):
    """Build text to embed: zh_gloss + zh_aliases."""
    parts = []
    gloss = entry.get("zh_gloss", "").strip()
    if gloss:
        parts.append(gloss)
    for a in entry.get("zh_aliases", [])[:5]:
        a = a.strip()
        if a and a not in parts:
            parts.append(a)
    return "；".join(parts) if parts else entry["en"]


def build_index(entries, model_path=None):
    """Build FAISS index from entries."""
    from sentence_transformers import SentenceTransformer
    import faiss

    model_name = str(model_path) if model_path else str(LOCAL_MODEL)
    print(f"Loading model: {model_name}")
    t0 = time.time()
    model = SentenceTransformer(model_name, device="cuda", trust_remote_code=False)
    print(f"  Model loaded in {time.time()-t0:.1f}s")

    texts = [build_embedding_text(e) for e in entries]
    entry_tags = [e["en"] for e in entries]

    print(f"Encoding {len(texts)} entries (batch_size=32)...")
    t0 = time.time()
    embeddings = model.encode(
        texts,
        show_progress_bar=True,
        normalize_embeddings=True,
        batch_size=32,
    )
    encode_time = time.time() - t0
    print(f"  Encoded in {encode_time:.1f}s ({len(texts)/encode_time:.0f} entries/s)")

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings.astype(np.float32))
    print(f"  FAISS index: {index.ntotal} vectors, dim={dim}")

    return index, entry_tags, embeddings


def save_index(index, entry_tags):
    """Persist FAISS index + metadata."""
    import faiss
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(INDEX_PATH))
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump({
            "tags": entry_tags,
            "model": str(LOCAL_MODEL),
            "total": len(entry_tags),
            "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, f, ensure_ascii=False)
    size_mb = os.path.getsize(INDEX_PATH) / 1024 / 1024
    print(f"  Saved: {INDEX_PATH} ({size_mb:.1f} MB)")


def run_retrieval_test(entries, embeddings, entry_tags):
    """Test retrieval on 15 Chinese queries."""
    print(f"\n{'='*60}")
    print("RETRIEVAL TEST")
    print(f"{'='*60}")

    # Build en→entry lookup
    en_to_entry = {e["en"]: e for e in entries}

    # Normalize embeddings for cosine similarity search
    query_model = None
    try:
        from sentence_transformers import SentenceTransformer
        query_model = SentenceTransformer(str(LOCAL_MODEL), device="cuda", trust_remote_code=False)
    except Exception:
        # Fall back to the same model used for encoding
        pass

    total_hits = 0
    total_expected = 0
    precision_at_5 = []

    for query, expected_tags in TEST_QUERIES:
        # Encode query
        q_emb = query_model.encode(
            [query],
            normalize_embeddings=True,
            batch_size=1,
        )
        # Cosine similarity search
        scores = np.dot(embeddings, q_emb.T).flatten()
        top_k = min(5, len(scores))
        top_indices = np.argsort(scores)[-top_k:][::-1]

        top_tags = [entry_tags[i] for i in top_indices]
        top_scores = [float(scores[i]) for i in top_indices]

        # Check how many expected tags were found in top 5
        hits = sum(1 for et in expected_tags if et in top_tags)
        total_hits += hits
        total_expected += len(expected_tags)
        precision_at_5.append(hits / len(expected_tags))

        print(f"\n  Query: {query}")
        print(f"  Expected: {expected_tags}")
        print(f"  Top 5:")
        for tag, score in zip(top_tags, top_scores):
            entry = en_to_entry.get(tag, {})
            gloss = entry.get("zh_gloss", "?")
            cat = entry.get("category", "?")
            marker = " ✓" if tag in expected_tags else ""
            print(f"    {score:.3f}  {tag} | {gloss} | {cat}{marker}")
        print(f"  Recall@5: {hits}/{len(expected_tags)}")

    avg_precision = sum(precision_at_5) / len(precision_at_5) if precision_at_5 else 0
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"  Total queries: {len(TEST_QUERIES)}")
    print(f"  Avg Recall@5: {avg_precision:.1%}")
    print(f"  Total hits: {total_hits}/{total_expected}")
    print(f"{'='*60}")


def main():
    test_mode = "--test" in sys.argv

    # Custom model path
    model_path = None
    for i, arg in enumerate(sys.argv):
        if arg == "--model-path" and i + 1 < len(sys.argv):
            model_path = sys.argv[i + 1]

    entries = load_entries()
    index, entry_tags, embeddings = build_index(entries, model_path=model_path)
    save_index(index, entry_tags)

    if test_mode:
        run_retrieval_test(entries, embeddings, entry_tags)

    print("\nDone.")


if __name__ == "__main__":
    main()
