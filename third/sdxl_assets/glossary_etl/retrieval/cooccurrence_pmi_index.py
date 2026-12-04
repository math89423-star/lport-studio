"""
cooccurrence_pmi_index.py — PMI 共现索引 (只做重排/相容性, 不自动扩 prompt)

P0 红线: PMI 只能用于:
  1. 候选重排 (rerank)
  2. 相容性评分 (compatibility score)
  3. 前端 related tags 推荐
  4. 分歧审查辅助 (evidence.cooccurrence_evidence)

禁止:
  - 自动扩 prompt
  - 自动塞 related tags
  - 自动替代用户意图

数据来源: 第一方从 Danbooru related_tag API 抓取 + PMI 计算。
不直接使用外部 cooccurrence_clean.parquet。
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np


@dataclass
class CoocEdge:
    """单条共现边"""
    tag_a: str
    tag_b: str
    count: int            # 共现次数
    pmi: float = 0.0      # 逐点互信息
    npmi: float = 0.0     # 归一化 PMI ([-1, 1])


class CooccurrencePMIIndex:
    """PMI 共现索引。

    构建:
      1. 从第一方 Danbooru related_tag API 收集原始共现数据
      2. 计算 PMI = log2(cooc * D / (count_a * count_b))
      3. NPMI = PMI / -log2(P(cooc))
      4. 双向索引 (tag_a → neighbors + tag_b → neighbors)

    不支持自动扩 prompt。
    """

    def __init__(self):
        # tag → [(neighbor, count, npmi), ...]  按 npmi 降序
        self._forward: dict[str, list[tuple[str, int, float]]] = {}
        # tag → post_count
        self._post_counts: dict[str, int] = {}
        self._total_sources: int = 0   # D (语料库总文档数的近似)
        self._loaded: bool = False

    def build_from_raw_cooc(
        self,
        raw_edges: list[tuple[str, str, int]],   # [(tag_a, tag_b, count), ...]
        post_counts: dict[str, int],
        min_count: int = 5,
        min_npmi: float = 0.1,
    ):
        """从原始共现数据构建 PMI 索引。

        Args:
            raw_edges: [(tag_a, tag_b, count), ...]  不要求有序
            post_counts: {tag_name: post_count}
            min_count: 最少共现次数 (过滤噪声)
            min_npmi: 最小 NPMI 阈值
        """
        import math
        t0 = time.time()
        self._post_counts = dict(post_counts)
        self._total_sources = max(post_counts.values()) if post_counts else 1

        # 聚合 + 过滤
        edge_counts: dict[tuple[str, str], int] = defaultdict(int)
        for a, b, cnt in raw_edges:
            if cnt >= min_count:
                key = (a, b) if a < b else (b, a)
                edge_counts[key] += cnt

        print(f"[CoocIndex] Aggregated {len(edge_counts)} unique edges from {len(raw_edges)} raw pairs")

        # 计算 PMI/NPMI
        for (a, b), cooc in edge_counts.items():
            count_a = post_counts.get(a, 1)
            count_b = post_counts.get(b, 1)
            if count_a <= 0 or count_b <= 0:
                continue

            # PMI
            numerator = cooc * self._total_sources / (count_a * count_b)
            if numerator <= 1.0:
                continue
            pmi = math.log2(numerator)

            # NPMI
            p_a_b = cooc / self._total_sources
            if p_a_b >= 1.0:
                npmi = 1.0
            else:
                npmi = pmi / -math.log2(p_a_b)

            if npmi < min_npmi:
                continue

            # 双向存储
            self._forward.setdefault(a, []).append((b, cooc, npmi))
            self._forward.setdefault(b, []).append((a, cooc, npmi))

        # 按 NPMI 降序排列
        for tag in self._forward:
            self._forward[tag].sort(key=lambda x: -x[2])

        self._loaded = True
        print(f"[CoocIndex] Built in {time.time() - t0:.1f}s: {len(self._forward)} tags, "
              f"{sum(len(v) for v in self._forward.values())} directed edges")

    def get_neighbors(
        self, tag: str, limit: int = 20, min_npmi: float = 0.0
    ) -> list[tuple[str, int, float]]:
        """获取 tag 的 PMI 邻居。

        Returns:
            [(neighbor_tag, cooc_count, npmi), ...] 按 NPMI 降序
        """
        if not self._loaded:
            return []
        neighbors = self._forward.get(tag, [])
        if min_npmi > 0:
            neighbors = [(n, c, s) for n, c, s in neighbors if s >= min_npmi]
        return neighbors[:limit]

    def rerank_by_compatibility(
        self,
        seed_tags: list[str],
        candidates: list[str],
        limit: int = 30,
    ) -> list[tuple[str, float]]:
        """基于 PMI 相容性对候选列表重排。

        算法:
          对每个候选 tag，计算其与所有 seed_tags 的累计 NPMI。
          原始排名仅作 tiebreak。

        Args:
            seed_tags: 已选标签列表
            candidates: 待重排候选标签
            limit: 返回上限

        Returns:
            [(tag, compatibility_score), ...] 按得分降序
        """
        if not self._loaded or not seed_tags:
            return [(c, 0.0) for c in candidates[:limit]]

        scores: dict[str, float] = {}
        for candidate in candidates:
            total = 0.0
            hits = 0
            for seed in seed_tags:
                neighbors = dict(self._forward.get(seed, []))
                if candidate in neighbors:
                    _, _, npmi = next((x for x in self._forward[seed] if x[0] == candidate), (candidate, 0, 0))
                    total += npmi
                    hits += 1
            # 平均 NPMI * hit_rate bonus
            if hits > 0:
                scores[candidate] = (total / hits) * (1.0 + 0.2 * (hits - 1))
            else:
                scores[candidate] = 0.0

        ranked = sorted(scores.items(), key=lambda x: -x[1])
        return ranked[:limit]

    def get_compatibility(self, tag_a: str, tag_b: str) -> float:
        """两两 NPMI 相容性评分"""
        if not self._loaded:
            return 0.0
        neighbors = dict(self._forward.get(tag_a, []))
        _, _, npmi = neighbors.get(tag_b, (tag_b, 0, 0.0))
        return npmi

    def get_evidence_for_audit(self, tag: str, limit: int = 5) -> list[dict]:
        """为审计队列提供共现证据"""
        neighbors = self.get_neighbors(tag, limit)
        return [
            {"neighbor": n, "count": c, "npmi": round(s, 4)}
            for n, c, s in neighbors
        ]

    def save(self, path: Path):
        """保存索引 (JSON + 分片)"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        import json
        data = {
            "post_counts": self._post_counts,
            "total_sources": self._total_sources,
            "forward": {k: [(n, c, round(s, 6)) for n, c, s in v] for k, v in self._forward.items()},
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    @classmethod
    def load(cls, path: Path) -> "CooccurrencePMIIndex":
        import json
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        idx = cls()
        idx._post_counts = data["post_counts"]
        idx._total_sources = data["total_sources"]
        idx._forward = {
            k: [(n, c, s) for n, c, s in v]
            for k, v in data["forward"].items()
        }
        idx._loaded = True
        print(f"[CoocIndex] Loaded: {len(idx._forward)} tags")
        return idx

    @property
    def tag_count(self) -> int:
        return len(self._forward)
