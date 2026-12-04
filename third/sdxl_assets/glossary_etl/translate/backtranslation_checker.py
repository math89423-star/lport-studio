"""
backtranslation_checker.py — 回译校验器

职责:
  - 对 LLM 生成的中文候选做回译校验
  - 检测"中文候选语义 ≠ 英文原意"的信号
  - 不调用 LLM 做判断 — 基于向量相似度

原理: 如果 zh_gloss_candidate 的正确英文翻译与 en 不在同一语义空间，
     则可能存在翻译偏差。用 BGE-M3 的跨语言能力检测。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BacktranslationResult:
    """回译校验结果"""
    en: str
    zh_candidate: str
    cosine_similarity: float = 0.0         # en ↔ zh_candidate 的跨语言相似度
    en_self_similarity: float = 0.0        # en ↔ en (baseline, 应为 1.0)
    warning: bool = False
    note: str = ""


class BacktranslationChecker:
    """基于向量相似度的回译校验器。

    使用 BGE-M3 的跨语言能力:
      - encode(en) vs encode(zh_candidate) → cosine similarity
      - 若 similarity < threshold → warning

    注意:
      - 此检查只是风险信号，不是判决
      - 低 similarity 可能是正确的专业翻译 (LLM 知识 > 向量空间)
      - 仅产生 warning 供审计参考
    """

    def __init__(
        self,
        model=None,
        threshold: float = 0.60,
        warning_threshold: float = 0.45,
    ):
        self._model = model
        self._threshold = threshold
        self._warning_threshold = warning_threshold

    def check(self, en: str, zh_candidate: str) -> BacktranslationResult:
        """校验单个中文候选"""
        if not self._model or not zh_candidate:
            return BacktranslationResult(
                en=en, zh_candidate=zh_candidate,
                note="model not available or empty candidate",
            )

        en_text = en.replace("_", " ")
        embeddings = self._model.encode(
            [en_text, zh_candidate], convert_to_numpy=True, show_progress_bar=False,
        )
        import numpy as np
        en_emb = embeddings[0]
        zh_emb = embeddings[1]

        # cosine similarity
        sim = float(np.dot(en_emb, zh_emb) / (np.linalg.norm(en_emb) * np.linalg.norm(zh_emb) + 1e-8))

        result = BacktranslationResult(
            en=en,
            zh_candidate=zh_candidate,
            cosine_similarity=round(sim, 4),
        )

        if sim < self._warning_threshold:
            result.warning = True
            result.note = f"Very low cross-lingual similarity ({sim:.3f}), possible translation error"
        elif sim < self._threshold:
            result.warning = True
            result.note = f"Low cross-lingual similarity ({sim:.3f}), review recommended"

        return result

    def check_batch(
        self, pairs: list[tuple[str, str]]
    ) -> list[BacktranslationResult]:
        """批量校验 [(en, zh_candidate), ...]"""
        return [self.check(en, zh) for en, zh in pairs]
