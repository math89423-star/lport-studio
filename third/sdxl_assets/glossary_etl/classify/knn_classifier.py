"""
knn_classifier.py — kNN 分类器 (taxonomy fallback)

职责:
  - 当 implication + taxonomy_map 无法确定分类时
  - 从已有 curated 词库中找 k 个最相似的邻居
  - 投票确定 category/subcategory

不依赖 LLM — 基于向量相似度的确定性投票。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class KnnClassifyResult:
    """kNN 分类结果"""
    en: str
    category: str = "unknown"
    subcategory: str = "unknown"
    confidence: float = 0.0       # [0, 1]
    neighbors: list[dict] = field(default_factory=list)  # top-k neighbors
    review_required: bool = True


class KnnClassifier:
    """基于现有 curated 词库的 kNN 分类器。

    要求:
      - curated_entries: list of {en, category, subcategory, ...}
      - model: SentenceTransformer 实例
    """

    def __init__(
        self,
        curated_entries: list[dict],
        model=None,
        k: int = 5,
        min_confidence: float = 0.6,
    ):
        self._entries = curated_entries
        self._model = model
        self._k = k
        self._min_confidence = min_confidence
        self._embeddings: Optional[any] = None
        self._en_list: list[str] = []
        self._cat_list: list[str] = []
        self._subcat_list: list[str] = []
        self._built = False

    def build(self):
        """编码所有 curated 条目用于相似度计算"""
        if self._model is None:
            raise ValueError("model is required for kNN classification")

        texts = []
        for e in self._entries:
            parts = []
            if e.get("zh_gloss"):
                parts.append(e["zh_gloss"])
            if e.get("en"):
                parts.append(e["en"].replace("_", " "))
            texts.append(" ".join(parts))

        self._embeddings = self._model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        self._en_list = [e.get("en", "") for e in self._entries]
        self._cat_list = [e.get("category", "unknown") for e in self._entries]
        self._subcat_list = [e.get("subcategory", "unknown") for e in self._entries]
        self._built = True
        print(f"[KnnClassifier] Built with {len(self._entries)} reference entries")

    def classify(self, query_en: str, query_zh: str = "") -> KnnClassifyResult:
        """对单个 tag 做 kNN 分类"""
        if not self._built:
            return KnnClassifyResult(en=query_en, review_required=True)

        import numpy as np

        # 编码查询
        query_text = f"{query_zh} {query_en.replace('_', ' ')}".strip()
        query_emb = self._model.encode([query_text], convert_to_numpy=True, show_progress_bar=False)

        # 余弦相似度
        similarities = np.dot(query_emb, self._embeddings.T)[0]
        top_k_idx = np.argsort(similarities)[::-1][:self._k]

        # 投票
        from collections import Counter
        cat_votes = Counter()
        subcat_votes = Counter()

        neighbors = []
        for idx in top_k_idx:
            sim = float(similarities[idx])
            if sim < 0.3:
                continue
            cat = self._cat_list[idx]
            subcat = self._subcat_list[idx]
            cat_votes[cat] += sim
            subcat_votes[(cat, subcat)] += sim
            neighbors.append({
                "en": self._en_list[idx],
                "category": cat,
                "subcategory": subcat,
                "similarity": round(sim, 4),
            })

        if not cat_votes:
            return KnnClassifyResult(en=query_en, review_required=True)

        top_cat = cat_votes.most_common(1)[0]
        top_subcat = max(subcat_votes.items(), key=lambda x: x[1])

        confidence = top_cat[1] / sum(cat_votes.values()) if sum(cat_votes.values()) > 0 else 0

        return KnnClassifyResult(
            en=query_en,
            category=top_cat[0],
            subcategory=top_subcat[0][1],
            confidence=round(confidence, 4),
            neighbors=neighbors[:self._k],
            review_required=confidence < self._min_confidence,
        )
