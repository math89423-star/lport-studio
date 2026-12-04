"""VectorRetriever — semantic retrieval via sentence-transformers + FAISS.

Builds a FAISS flat inner-product index from ``embedding_text`` of all
glossary entries (same filtered set as ExactRetriever). Embeddings are
L2-normalized so inner-product equals cosine similarity.

Index is persisted to disk; rebuild only happens when entry list changes.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List, Optional

import numpy as np

from .retriever import build_retrieval_doc, ExactRetriever

logger = logging.getLogger(__name__)

# Default: BGE-M3 — retrieval-trained multilingual embedding, 568M, dim=1024
DEFAULT_MODEL = "BAAI/bge-m3"

# BGE retrieval instruction — MUST be prepended to query side for BGE models.
# Without this prefix, retrieval quality drops significantly (common pitfall).
# Non-BGE models (e.g. MiniLM) should use an empty string.
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class VectorRetriever:
    """Semantic vector search over glossary entries.

    Usage::

        vr = VectorRetriever()
        results = vr.vector_search("a girl with blue eyes", top_k=10)
    """

    def __init__(
        self,
        entries: Optional[List[dict]] = None,
        *,
        model_name: str = DEFAULT_MODEL,
        index_dir: Optional[Path] = None,
        device: Optional[str] = None,
        query_instruction: Optional[str] = None,
        trust_remote_code: bool = False,
    ):
        """
        Args:
            entries: Entry list (same filter as ExactRetriever). If None,
                     auto-loads via ExactRetriever._build_index_entries().
            model_name: Sentence-transformers model name or path.
            index_dir: Directory for cached FAISS index files.
            device: Torch device ("cpu", "cuda", "mps"). Auto-detect if None.
            query_instruction: Prepended to query before encoding.
            trust_remote_code: Passed to SentenceTransformer for models
                requiring custom code (e.g. Jina, Qwen3).
            query_instruction: Prepended to query before encoding.
                Auto-set to BGE_QUERY_INSTRUCTION for BGE models (default),
                empty string for non-BGE. Pass "" to force disable.
        """
        if entries is None:
            entries = ExactRetriever._build_index_entries()
        self._entries = entries
        self._model_name = model_name
        self._model = None  # lazy loaded
        self._index_dir = Path(index_dir) if index_dir else Path(__file__).parent.parent / "cache"
        self._device = device or self._detect_device()
        self._trust_remote_code = trust_remote_code
        self._index: Optional["faiss.Index"] = None  # type: ignore[name-defined]

        # Auto-detect query instruction: BGE models need it, others don't
        if query_instruction is None:
            self._query_instruction = BGE_QUERY_INSTRUCTION if "bge" in model_name.lower() else ""
        else:
            self._query_instruction = query_instruction

        self._entry_tags = [e["en"] for e in self._entries]
        self._en_to_idx = {e["en"]: i for i, e in enumerate(self._entries)}

        self._load_or_build_index()

    # ── device detection ──

    @staticmethod
    def _detect_device() -> str:
        try:
            import torch
            if torch.cuda.is_available():
                return "cuda"
            if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                return "mps"
        except ImportError:
            pass
        return "cpu"

    # ── public properties ──

    @property
    def index_size(self) -> int:
        return len(self._entries)

    # ── model lazy loading ──

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model: %s (device=%s, trust_remote_code=%s)", self._model_name, self._device, self._trust_remote_code)
        self._model = SentenceTransformer(self._model_name, device=self._device, trust_remote_code=self._trust_remote_code)

    # ── index persistence ──

    def _index_path(self) -> Path:
        safe = self._model_name.replace("/", "_").replace("\\", "_")
        return self._index_dir / f"faiss_{safe}.bin"

    def _meta_path(self) -> Path:
        safe = self._model_name.replace("/", "_").replace("\\", "_")
        return self._index_dir / f"faiss_{safe}_meta.json"

    def _load_or_build_index(self):
        """Load cached FAISS index if current, else build and cache."""
        idx_path = self._index_path()
        meta_path = self._meta_path()

        if idx_path.exists() and meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                if meta.get("tags") == self._entry_tags:
                    import faiss
                    self._index = faiss.read_index(str(idx_path))
                    logger.info("Loaded cached FAISS index (%d vectors)", self._index.ntotal)
                    return
                logger.info("FAISS index stale (entries changed), rebuilding ...")
            except Exception:
                logger.warning("Failed to load cached index, rebuilding ...")

        logger.info("Building FAISS index from %d entries ...", len(self._entries))
        self._build_index()
        self._save_index()

    def _build_index(self):
        """Encode all entry embedding_text and build FAISS index."""
        self._load_model()
        import faiss

        texts = [
            build_retrieval_doc(e).get("embedding_text", e["en"])
            for e in self._entries
        ]
        embeddings = self._model.encode(
            texts,
            show_progress_bar=True,
            normalize_embeddings=True,
            batch_size=16,
        )
        dim = embeddings.shape[1]
        self._index = faiss.IndexFlatIP(dim)  # IP = inner product = cosine (normalized)
        self._index.add(embeddings.astype(np.float32))

    def _save_index(self):
        """Persist FAISS index + metadata to disk."""
        import faiss
        faiss.write_index(self._index, str(self._index_path()))
        with open(self._meta_path(), "w", encoding="utf-8") as f:
            json.dump({"tags": self._entry_tags}, f, ensure_ascii=False)
        logger.info("Index saved to %s", self._index_path())

    def rebuild_index(self):
        """Force rebuild (call after glossary entries change)."""
        self._entry_tags = [e["en"] for e in self._entries]
        self._en_to_idx = {e["en"]: i for i, e in enumerate(self._entries)}
        self._index = None
        self._load_or_build_index()

    # ── search ──

    def vector_search(
        self,
        query: str,
        *,
        top_k: int = 20,
        score_threshold: float = 0.0,
    ) -> List[dict]:
        """Search by embedding cosine similarity.

        Args:
            query: User query string.
            top_k: Max results to return.
            score_threshold: Minimum cosine similarity (0.0–1.0).

        Returns:
            Scored result dicts with ``source: "embedding"``.
        """
        if not query or not query.strip():
            return []
        if self._index is None or self._index.ntotal == 0:
            return []

        self._load_model()

        # Prepend retrieval instruction for BGE models
        query_text = self._query_instruction + query if self._query_instruction else query

        query_vec = self._model.encode(
            [query_text],
            normalize_embeddings=True,
        ).astype(np.float32)

        scores_arr, indices_arr = self._index.search(query_vec, top_k)

        results: List[dict] = []
        for score, idx in zip(scores_arr[0], indices_arr[0]):
            if idx < 0 or idx >= len(self._entries):
                continue
            if float(score) < score_threshold:
                continue
            doc = build_retrieval_doc(self._entries[idx])
            doc["score"] = round(float(score), 3)
            doc["source"] = "embedding"
            results.append(doc)

        return results
