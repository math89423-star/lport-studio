"""Evaluation script for DecomposedHybridRetriever — Phase B.

Compares Decomposed FB + BGE against the current Hybrid FB + BGE baseline
on the dev v2 gold set.

Usage:
  python test_decomposed_retrieval.py                  # dev_v2, compare
  python test_decomposed_retrieval.py --gold holdout_v2 # final holdout test
  python test_decomposed_retrieval.py --gold dev_v2 --compare
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import List, Dict

_GLOSSARY_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(_GLOSSARY_DIR.parent.parent.parent.parent / "backend"))
sys.path.insert(0, str(_GLOSSARY_DIR.parent))

from glossary.src import retriever
from glossary.src.vector_retriever import VectorRetriever
from glossary.src.query_decomposer import QueryDecomposer
from glossary.src.decomposed_retriever import DecomposedHybridRetriever
from glossary.src.query_normalizer import normalize

_GOLD_FILES = {
    "dev_v2": "gold_sets/dev_v2.jsonl",
    "holdout_v2": "gold_sets/archive/holdout_v2.jsonl",
    "holdout_v3": "gold_sets/holdout_v3.jsonl",
    "dev": "gold_sets/archive/v1_dev.jsonl",
}


def load_gold_set(name: str = "dev_v2") -> List[dict]:
    filename = _GOLD_FILES.get(name, name)
    p = _GLOSSARY_DIR / filename
    entries = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def evaluate_retriever(
    gold_entries: List[dict],
    search_fn,
    index_entries: List[dict],
    index_size: int,
    retriever_name: str,
    top_k: int = 10,
) -> dict:
    """Standard evaluation (same metrics as test_retrieval.py)."""
    index_tags = {e["en"] for e in index_entries}

    total_pos = 0
    total_hit = 0
    total_pred = 0
    total_pred_hit = 0
    total_hard_neg = 0
    total_hard_neg_hit = 0
    total_ctx = 0
    total_ctx_hit = 0
    total_near_neg = 0
    total_near_neg_hit = 0
    hard_conf_count = 0
    near_conf_count = 0
    per_sample = []

    for entry in gold_entries:
        query = entry["query"]
        positive = set(entry["positive_tags"])
        optional = set(entry.get("optional_tags", []))
        negative = set(entry.get("negative_tags", []))
        near_negative = set(entry.get("near_negative_tags", []))
        context = set(entry.get("context_tags", []))

        evaluable_pos = positive & index_tags
        evaluable_ctx = context & index_tags
        evaluable_hard_neg = negative & index_tags
        evaluable_near_neg = near_negative & index_tags

        results = search_fn(query, top_k=top_k)
        pred_tags = {r["en"] for r in results}

        pos_hit = pred_tags & evaluable_pos
        ctx_hit = pred_tags & evaluable_ctx
        opt_hit = pred_tags & optional
        hard_neg_hit = pred_tags & evaluable_hard_neg
        near_neg_hit = pred_tags & evaluable_near_neg

        total_pos += len(evaluable_pos)
        total_hit += len(pos_hit)
        total_ctx += len(evaluable_ctx)
        total_ctx_hit += len(ctx_hit)
        total_pred += len(pred_tags)
        total_pred_hit += len(pos_hit) + len(opt_hit) + len(ctx_hit)
        total_hard_neg += len(evaluable_hard_neg)
        total_hard_neg_hit += len(hard_neg_hit)
        total_near_neg += len(evaluable_near_neg)
        total_near_neg_hit += len(near_neg_hit)

        if hard_neg_hit:
            hard_conf_count += 1
        if near_neg_hit:
            near_conf_count += 1

        # Track matched_unit info for decomposed results
        matched_units = defaultdict(list)
        for r in results:
            unit = r.get("matched_unit", "?")
            if unit and unit != "_whole_query_":
                matched_units[unit].append(r["en"])

        per_sample.append({
            "id": entry["id"],
            "query": query,
            "pos_hit": sorted(pos_hit),
            "ctx_hit": sorted(ctx_hit),
            "neg_hit": sorted(hard_neg_hit),
            "near_neg_hit": sorted(near_neg_hit),
            "pos_miss": sorted(evaluable_pos - pred_tags),
            "focus": entry.get("focus", []),
            "matched_units": dict(matched_units),
        })

    n = len(gold_entries)
    return {
        "config": {
            "retriever": retriever_name,
            "index_size": index_size,
            "gold_set": f"{n} entries",
            "top_k": top_k,
        },
        "metrics": {
            "Recall@K": round(total_hit / total_pos, 4) if total_pos else 0.0,
            "Precision@K": round(total_pred_hit / total_pred, 4) if total_pred else 0.0,
            "FPR@K (hard)": round(total_hard_neg_hit / total_hard_neg, 4) if total_hard_neg else 0.0,
            "Hard_Confusion": round(hard_conf_count / n, 4) if n else 0.0,
            "Near_Confusion": round(near_conf_count / n, 4) if n else 0.0,
            "Context_Recall": round(total_ctx_hit / total_ctx, 4) if total_ctx else 0.0,
        },
        "per_sample": per_sample,
    }


def print_comparison(baseline: dict, decomposed: dict):
    """Side-by-side comparison."""
    print()
    print("=" * 80)
    print(f"{'Metric':30s} {'Hybrid FB+BGE':>15s} {'Decomposed':>15s} {'Delta':>10s}")
    print("-" * 80)
    for metric in ["Recall@K", "Precision@K", "FPR@K (hard)",
                   "Hard_Confusion", "Near_Confusion", "Context_Recall"]:
        b = baseline["metrics"][metric]
        d = decomposed["metrics"][metric]
        delta = d - b
        sign = "+" if delta > 0 else ""
        print(f"{metric:30s} {b:15.4f} {d:15.4f} {sign}{delta:9.4f}")
    print("=" * 80)

    # Show which Misses the decomposed retriever fixed
    print("\n--- Miss Recovery Analysis ---")
    b_samples = {s["id"]: s for s in baseline["per_sample"]}
    d_samples = {s["id"]: s for s in decomposed["per_sample"]}

    for entry_id in sorted(b_samples):
        b_miss = set(b_samples[entry_id]["pos_miss"])
        d_miss = set(d_samples[entry_id]["pos_miss"])
        recovered = b_miss - d_miss
        new_miss = d_miss - b_miss
        if recovered:
            print(f"  [{entry_id}] Recovered: {sorted(recovered)}")
        if new_miss:
            print(f"  [{entry_id}] New Miss: {sorted(new_miss)}")

    # Show per-sample hit detail for decomposed
    print("\n--- Decomposed Per-Sample Detail ---")
    for s in decomposed["per_sample"]:
        print(f"  [{s['id']}] {s['query'][:60]}")
        print(f"    Hit:  {s['pos_hit']}")
        if s['neg_hit']:
            print(f"    NEG:  {s['neg_hit']}")
        if s['pos_miss']:
            print(f"    Miss: {s['pos_miss']}")
        if s['matched_units']:
            for unit, tags in sorted(s['matched_units'].items()):
                print(f"    {unit:16s} → {tags}")
        print()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=str, default="dev_v2",
                       choices=["dev_v2", "holdout_v2", "dev"])
    parser.add_argument("--top_k", type=int, default=10)
    parser.add_argument("--compare", action="store_true",
                       help="Compare against Hybrid FB+BGE baseline")
    args = parser.parse_args()

    entries = load_gold_set(name=args.gold)
    print(f"Gold set: {args.gold} ({len(entries)} entries)")

    # Build retrievers
    print("Loading retrievers...")
    t0 = time.time()
    exact = retriever.ExactRetriever(use_jieba=True)
    print(f"  Exact index: {exact.index_size} entries ({time.time()-t0:.1f}s)")

    t0 = time.time()
    vector = VectorRetriever()
    print(f"  Vector index: {vector.index_size} entries ({time.time()-t0:.1f}s)")

    # Baseline: Hybrid FB + BGE-M3
    index_entries = exact._entries
    index_size = exact.index_size

    if args.compare:
        print("\nRunning baseline: Hybrid FB (BGE-M3)...")
        t0 = time.time()
        hr_fb = retriever.HybridRetriever(
            exact, vector, strategy="vector_fallback", vector_score_threshold=0.60,
        )
        def baseline_fn(q, top_k=args.top_k):
            return hr_fb.hybrid_search(q, top_k=top_k)
        baseline = evaluate_retriever(
            entries, baseline_fn, index_entries, index_size,
            "Hybrid FB (BGE-M3)", top_k=args.top_k,
        )
        print(f"  Done in {time.time()-t0:.1f}s")

    # Decomposed retriever
    print("\nRunning DecomposedHybridRetriever...")
    t0 = time.time()
    decomposer = QueryDecomposer()
    decomposed_retriever = DecomposedHybridRetriever(
        exact, vector, decomposer,
        vector_threshold=0.60,
        per_unit_exact_k=5,
        per_unit_vector_k=5,
        whole_query_k=5,
        per_unit_tag_cap=3,
    )

    def decomposed_fn(q, top_k=args.top_k):
        return decomposed_retriever.search(q, top_k=top_k)
    decomposed = evaluate_retriever(
        entries, decomposed_fn, index_entries, index_size,
        "Decomposed FB (BGE-M3)", top_k=args.top_k,
    )
    print(f"  Done in {time.time()-t0:.1f}s")

    # Print results
    print(f"\n{'='*60}")
    print(f"Decomposed FB (BGE-M3) — Dev v2 Results")
    print(f"{'='*60}")
    m = decomposed["metrics"]
    for name in ["Recall@K", "Precision@K", "FPR@K (hard)", "Hard_Confusion",
                  "Near_Confusion", "Context_Recall"]:
        print(f"  {name:25s} {m[name]:8.4f}")

    if args.compare:
        print_comparison(baseline, decomposed)


if __name__ == "__main__":
    main()
