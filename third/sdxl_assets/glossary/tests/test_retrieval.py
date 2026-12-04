"""Phase 2 retrieval evaluation — dual-model (MiniLM vs BGE-M3), v2 gold set.

Usage:
  python test_retrieval.py                              # holdout_v2, --compare (default)
  python test_retrieval.py --gold holdout_v2             # v2 holdout
  python test_retrieval.py --gold holdout_v1             # v1 holdout (archived)
  python test_retrieval.py --retriever exact             # single retriever
  python test_retrieval.py --retriever hybrid_rrf_bge    # single BGE hybrid
  python test_retrieval.py --compare                     # run all retrievers
  python test_retrieval.py --ids h2_001-h2_010 --focus body
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import List, Dict, Optional, Callable

_GLOSSARY_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(_GLOSSARY_DIR.parent.parent.parent.parent / "backend"))
sys.path.insert(0, str(_GLOSSARY_DIR.parent))

from glossary.src import retriever
from glossary.src.query_normalizer import normalize

_GOLD_FILES = {
    "holdout_v2": "gold_sets/archive/holdout_v2.jsonl",
    "holdout_v3": "gold_sets/holdout_v3.jsonl",
    "holdout_v1": "gold_sets/archive/v1_holdout.jsonl",
    "dev_v2": "gold_sets/dev_v2.jsonl",
    "dev": "gold_sets/archive/v1_dev.jsonl",
}


def load_gold_set(path: Optional[str] = None, *, name: str = "holdout_v2") -> List[dict]:
    if path:
        p = Path(path)
    else:
        filename = _GOLD_FILES.get(name, name)
        p = _GLOSSARY_DIR / filename
    entries = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


# ─── evaluate (v2: context_tags + near_negative_tags support) ──────────

def evaluate(
    gold_entries: List[dict],
    search_fn: Callable,
    *,
    index_entries: List[dict],
    index_size: int,
    retriever_name: str = "Retriever",
    top_k: int = 10,
) -> dict:
    """Run a retriever against a gold set and compute all metrics.

    v2 additions:
      - context_tags: don't count toward core Recall, report as Context Recall.
      - near_negative_tags: don't count as hard FPR, report as Near Confusion.
    """
    per_sample: List[dict] = []

    # Hard metrics (positive vs hard_negative)
    total_pos = 0
    total_hit = 0
    total_pred = 0
    total_pred_hit = 0
    total_hard_neg = 0
    total_hard_neg_hit = 0

    # Context metrics (1girl/1boy/2girls — "cheap hits")
    total_ctx = 0
    total_ctx_hit = 0

    # Near negative metrics (soft confusion)
    total_near_neg = 0
    total_near_neg_hit = 0

    # Counters
    hard_confusion_count = 0  # entries with hard_negative hits
    near_confusion_count = 0  # entries with near_negative hits
    ooi_count = 0
    ooi_total_pos = 0

    index_tags = {e["en"] for e in index_entries}

    for entry in gold_entries:
        query = entry["query"]
        positive = set(entry["positive_tags"])
        optional = set(entry.get("optional_tags", []))
        negative = set(entry.get("negative_tags", []))  # hard negative
        near_negative = set(entry.get("near_negative_tags", []))  # soft negative
        context = set(entry.get("context_tags", []))  # count tags
        focus = entry.get("focus", [])

        # OOI check — positive + context
        all_pos = positive | context
        ooi = all_pos - index_tags
        ooi_count += len(ooi)
        ooi_total_pos += len(all_pos)

        evaluable_pos = positive & index_tags
        evaluable_ctx = context & index_tags
        evaluable_hard_neg = negative & index_tags
        evaluable_near_neg = near_negative & index_tags

        results = search_fn(query, top_k=top_k)
        pred_tags = {r["en"] for r in results}

        # Core hits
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
            hard_confusion_count += 1
        if near_neg_hit:
            near_confusion_count += 1

        per_sample.append({
            "id": entry["id"],
            "query": query,
            "pos_hit": sorted(pos_hit),
            "ctx_hit": sorted(ctx_hit),
            "opt_hit": sorted(opt_hit),
            "neg_hit": sorted(hard_neg_hit),
            "near_neg_hit": sorted(near_neg_hit),
            "pos_miss": sorted(evaluable_pos - pred_tags),
            "ctx_miss": sorted(evaluable_ctx - pred_tags),
            "focus": focus,
            "ooi": sorted(ooi),
        })

    n = len(gold_entries)

    recall = total_hit / total_pos if total_pos > 0 else 0.0
    precision = total_pred_hit / total_pred if total_pred > 0 else 0.0
    fpr = total_hard_neg_hit / total_hard_neg if total_hard_neg > 0 else 0.0
    hard_confusion = hard_confusion_count / n if n > 0 else 0.0
    near_confusion = near_confusion_count / n if n > 0 else 0.0
    ctx_recall = total_ctx_hit / total_ctx if total_ctx > 0 else 0.0
    ooi_rate = ooi_count / ooi_total_pos if ooi_total_pos > 0 else 0.0

    all_focus = set()
    covered_focus = set()
    for sample in per_sample:
        all_focus.update(sample["focus"])
        if sample["pos_hit"]:
            covered_focus.update(sample["focus"])
    category_coverage = len(covered_focus) / len(all_focus) if all_focus else 0.0

    focus_stats: Dict[str, dict] = {}
    for fc in all_focus:
        fc_samples = [s for s in per_sample if fc in s["focus"]]
        fc_pos = 0
        fc_hit = 0
        fc_conf = 0
        for s in fc_samples:
            entry = next(e for e in gold_entries if e["id"] == s["id"])
            evaluable = set(entry["positive_tags"]) & index_tags
            fc_pos += len(evaluable)
            fc_hit += len(s["pos_hit"])
            if s["neg_hit"]:
                fc_conf += 1
        focus_stats[fc] = {
            "recall": fc_hit / fc_pos if fc_pos > 0 else 0.0,
            "confusion": fc_conf / len(fc_samples) if fc_samples else 0.0,
            "samples": len(fc_samples),
        }

    return {
        "config": {
            "retriever": retriever_name,
            "index_size": index_size,
            "index_filter": "core + reviewed=true + category!=other",
            "gold_set": f"{n} entries",
            "top_k": top_k,
        },
        "metrics": {
            "Recall@K": round(recall, 4),
            "Precision@K": round(precision, 4),
            "FPR@K (hard)": round(fpr, 4),
            "Hard_Confusion": round(hard_confusion, 4),
            "Near_Confusion": round(near_confusion, 4),
            "Context_Recall": round(ctx_recall, 4),
            "Category_Coverage": round(category_coverage, 4),
            "Out_of_Index_Rate": round(ooi_rate, 4),
        },
        "focus_breakdown": {
            k: {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in v.items()}
            for k, v in focus_stats.items()
        },
        "per_sample": per_sample,
    }


# ─── report ──────────────────────────────────────────────────────────

def print_report(results: dict, out_path: Optional[str] = None):
    lines = []
    cfg = results["config"]
    m = results["metrics"]

    lines.append("=" * 60)
    lines.append("Retrieval Evaluation Report (v2)")
    lines.append("=" * 60)
    lines.append(f"Retriever:  {cfg['retriever']}")
    lines.append(f"Index:      {cfg['index_size']} tags ({cfg['index_filter']})")
    lines.append(f"Gold set:   {cfg['gold_set']} (K={cfg['top_k']})")
    lines.append("")

    lines.append("-- Core Metrics (excluding context_tags) --")
    for name in ["Recall@K", "Precision@K", "FPR@K (hard)", "Hard_Confusion",
                  "Near_Confusion"]:
        val = m[name]
        lines.append(f"  {name:25s} {val:8.4f}  {'*' if val < 0.5 else ''}")

    lines.append("")
    lines.append("-- Auxiliary Metrics --")
    for name in ["Context_Recall", "Category_Coverage", "Out_of_Index_Rate"]:
        val = m[name]
        lines.append(f"  {name:25s} {val:8.4f}")

    lines.append("")
    lines.append("-- Per-Focus Breakdown --")
    lines.append(f"  {'Focus':20s} {'Recall':>8s}  {'Confusion':>10s}  {'Samples':>8s}")
    lines.append(f"  {'-'*18}  {'-'*8}  {'-'*10}  {'-'*8}")
    for fc, stats in sorted(results["focus_breakdown"].items()):
        lines.append(
            f"  {fc:20s} {stats['recall']:8.4f}  {stats['confusion']:10.4f}  {stats['samples']:8d}"
        )

    lines.append("")
    lines.append("-- Per-Sample Detail --")
    for s in results["per_sample"]:
        lines.append(f"  [{s['id']}] {s['query'][:50]}")
        lines.append(f"    Focus: {s['focus']}")
        lines.append(f"    Hit:   {s['pos_hit']}")
        if s['ctx_hit']:
            lines.append(f"    Ctx:   {s['ctx_hit']}")
        if s['opt_hit']:
            lines.append(f"    Opt:   {s['opt_hit']}")
        if s['neg_hit']:
            lines.append(f"    NEG:   {s['neg_hit']}  <-- hard confusion")
        if s['near_neg_hit']:
            lines.append(f"    NEAR:  {s['near_neg_hit']}  <-- near confusion")
        if s['pos_miss']:
            lines.append(f"    Miss:  {s['pos_miss']}")
        if s['ctx_miss']:
            lines.append(f"    CtxMiss: {s['ctx_miss']}")
        if s['ooi']:
            lines.append(f"    OOI:   {s['ooi']}  (not in current index)")
        lines.append("")

    report = "\n".join(lines)
    print(report)

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\nReport saved to: {out_path}")

    return report


def print_comparison(results: Dict[str, dict]):
    """Side-by-side comparison with Hybrid focus."""
    print("=" * 110)
    print(f"{'Retriever':40s} {'Recall':>8s} {'Prec':>8s} {'FPR_h':>8s} {'HardConf':>9s} {'NearConf':>9s} {'CtxRec':>8s}")
    print("-" * 110)

    for name, r in sorted(results.items()):
        m = r["metrics"]
        print(
            f"{name:40s} {m['Recall@K']:8.4f} {m['Precision@K']:8.4f} "
            f"{m['FPR@K (hard)']:8.4f} {m['Hard_Confusion']:9.4f} "
            f"{m['Near_Confusion']:9.4f} {m['Context_Recall']:8.4f}"
        )
    print("=" * 110)

    # Best per metric
    print()
    for metric in ["Recall@K", "Precision@K"]:
        best_name = max(results, key=lambda n: results[n]["metrics"][metric])
        best_val = results[best_name]["metrics"][metric]
        print(f"  Best {metric:25s}: {best_name:40s} ({best_val:.4f})")
    for metric in ["FPR@K (hard)", "Hard_Confusion", "Near_Confusion"]:
        best_name = min(results, key=lambda n: results[n]["metrics"][metric])
        best_val = results[best_name]["metrics"][metric]
        print(f"  Best {metric:25s}: {best_name:40s} ({best_val:.4f})")


# ─── retriever factory (dual model: MiniLM + BGE-M3) ──────────────────

def _build_retrievers():
    """Create all retriever instances — MiniLM and BGE-M3 variants."""
    from glossary.src.vector_retriever import VectorRetriever

    # Exact retrievers
    er_exact = retriever.ExactRetriever(use_jieba=False)
    er_jieba = retriever.ExactRetriever(use_jieba=True)

    # Vector — MiniLM (old)
    vr_minilm = VectorRetriever(model_name="paraphrase-multilingual-MiniLM-L12-v2",
                                 query_instruction="")

    # Vector — BGE-M3 (new)
    vr_bge = VectorRetriever(model_name="BAAI/bge-m3")

    # Hybrid RRF — MiniLM
    hr_rrf_minilm = retriever.HybridRetriever(
        er_jieba, vr_minilm, strategy="rrf", vector_score_threshold=0.55,
    )
    # Hybrid RRF — BGE-M3
    hr_rrf_bge = retriever.HybridRetriever(
        er_jieba, vr_bge, strategy="rrf", vector_score_threshold=0.55,
    )

    # Hybrid fallback — MiniLM
    hr_fb_minilm = retriever.HybridRetriever(
        er_jieba, vr_minilm, strategy="vector_fallback", vector_score_threshold=0.60,
    )
    # Hybrid fallback — BGE-M3
    hr_fb_bge = retriever.HybridRetriever(
        er_jieba, vr_bge, strategy="vector_fallback", vector_score_threshold=0.60,
    )

    index_entries = er_exact._entries
    index_size = er_exact.index_size

    return {
        "Exact (regex)": {
            "search_fn": er_exact.exact_search,
            "entries": index_entries, "size": index_size,
        },
        "Exact (jieba)": {
            "search_fn": er_jieba.exact_search,
            "entries": index_entries, "size": index_size,
        },
        "Vector (MiniLM)": {
            "search_fn": vr_minilm.vector_search,
            "entries": vr_minilm._entries, "size": vr_minilm.index_size,
        },
        "Vector (BGE-M3)": {
            "search_fn": vr_bge.vector_search,
            "entries": vr_bge._entries, "size": vr_bge.index_size,
        },
        "Hybrid RRF (MiniLM)": {
            "search_fn": hr_rrf_minilm.hybrid_search,
            "entries": index_entries, "size": index_size,
        },
        "Hybrid RRF (BGE-M3)": {
            "search_fn": hr_rrf_bge.hybrid_search,
            "entries": index_entries, "size": index_size,
        },
        "Hybrid FB (MiniLM)": {
            "search_fn": hr_fb_minilm.hybrid_search,
            "entries": index_entries, "size": index_size,
        },
        "Hybrid FB (BGE-M3)": {
            "search_fn": hr_fb_bge.hybrid_search,
            "entries": index_entries, "size": index_size,
        },
    }


# ─── compare ─────────────────────────────────────────────────────────

def compare_retrievers(
    gold_entries: List[dict],
    *,
    top_k: int = 10,
) -> Dict[str, dict]:
    configs = _build_retrievers()
    results = {}
    for name, cfg in configs.items():
        print(f"Running: {name} ...")
        results[name] = evaluate(
            gold_entries,
            cfg["search_fn"],
            index_entries=cfg["entries"],
            index_size=cfg["size"],
            retriever_name=name,
            top_k=top_k,
        )
    return results


# ─── CLI ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", type=str, help="ID range, e.g. h2_001-h2_010")
    parser.add_argument("--focus", type=str, help="Filter by focus area")
    parser.add_argument("--top_k", type=int, default=10)
    parser.add_argument("--output", type=str, help="Output report file path")
    parser.add_argument(
        "--gold", type=str, default="holdout_v2",
        choices=["holdout_v1", "holdout_v2", "dev"],
        help="Which gold set (default: holdout_v2)",
    )
    parser.add_argument(
        "--retriever", type=str, default="exact",
        choices=[
            "exact", "exact_jieba",
            "vector_minilm", "vector_bge",
            "hybrid_rrf_minilm", "hybrid_rrf_bge",
            "hybrid_fb_minilm", "hybrid_fb_bge",
        ],
    )
    parser.add_argument("--compare", action="store_true",
                        help="Run all 8 retrievers and print comparison")
    args = parser.parse_args()

    entries = load_gold_set(name=args.gold)

    if args.ids:
        start, end = args.ids.split("-")
        entries = [e for e in entries if start <= e["id"] <= end]
    if args.focus:
        entries = [e for e in entries if args.focus in e.get("focus", [])]

    if args.compare:
        results = compare_retrievers(entries, top_k=args.top_k)
        print_comparison(results)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                # Header
                f.write("Retrieval Evaluation — Round 2 Comparison\n")
                f.write("=" * 80 + "\n")
                f.write(f"Gold set: {args.gold}, K={args.top_k}\n")
                f.write(f"Index: {results[list(results.keys())[0]]['config']['index_size']} tags\n\n")
                # Metrics table
                for name, r in sorted(results.items()):
                    m = r["metrics"]
                    f.write(f"--- {name} ---\n")
                    for mn, mv in m.items():
                        f.write(f"  {mn:25s} {mv:8.4f}\n")
                    f.write("\n")
                # Per-sample for best Hybrid BGE
                best_name = max(results, key=lambda n: results[n]["metrics"]["Recall@K"])
                f.write(f"\n--- Per-Sample Detail ({best_name}) ---\n")
                for s in results[best_name]["per_sample"]:
                    f.write(f"[{s['id']}] {s['query'][:60]}\n")
                    f.write(f"  Hit: {s['pos_hit']}\n")
                    if s['neg_hit']:
                        f.write(f"  NEG: {s['neg_hit']}\n")
                    if s['pos_miss']:
                        f.write(f"  Miss: {s['pos_miss']}\n")
                    f.write("\n")
            print(f"\nComparison saved to: {args.output}")
        return

    # Single retriever mode
    configs = _build_retrievers()
    name_map = {
        "exact": "Exact (regex)",
        "exact_jieba": "Exact (jieba)",
        "vector_minilm": "Vector (MiniLM)",
        "vector_bge": "Vector (BGE-M3)",
        "hybrid_rrf_minilm": "Hybrid RRF (MiniLM)",
        "hybrid_rrf_bge": "Hybrid RRF (BGE-M3)",
        "hybrid_fb_minilm": "Hybrid FB (MiniLM)",
        "hybrid_fb_bge": "Hybrid FB (BGE-M3)",
    }
    name = name_map[args.retriever]
    cfg = configs[name]

    results = evaluate(
        entries,
        cfg["search_fn"],
        index_entries=cfg["entries"],
        index_size=cfg["size"],
        retriever_name=name,
        top_k=args.top_k,
    )
    out_path = args.output or str(_GLOSSARY_DIR / "_eval_report.txt")
    print_report(results, out_path)


if __name__ == "__main__":
    main()
