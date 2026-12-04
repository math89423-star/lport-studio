"""
multiview_index_builder.py — 四视图 BGE-M3 向量索引构建器

四个视图:
  view_en        — en + synonyms (英文匹配)
  view_zh_core   — zh_gloss only (核心中文)
  view_zh_alias  — zh_aliases only (别名中文)
  view_wiki_hint — wiki_summary / definition_hint / taxonomy path

检索流程:
  exact match (en/zh_alias/zh_gloss) → dense multi-view top-80 → reranker top-30
  → gate (category/tier/safety/renderer_allowed) → PMI rerank → output

红线:
  - 不再把 zh_gloss + aliases + wiki + notes 拼成一个大文本向量
  - 四视图独立编码，query 侧按意图融合
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np


@dataclass
class MultiviewIndexConfig:
    """四视图索引配置"""
    model_name: str = "BAAI/bge-m3"
    local_model_path: str = "my_model_bge_m3"
    device: str = "cuda"
    embedding_dim: int = 1024
    batch_size: int = 64
    index_dir: str = "multiview_index_v2"
    cache_size_mb: int = 500


@dataclass
class MultiviewEntry:
    """单条四视图条目"""
    en: str
    zh_gloss: str = ""
    zh_aliases: list[str] = field(default_factory=list)
    synonyms: list[str] = field(default_factory=list)
    wiki_hint: str = ""               # wiki summary / definition hint / taxonomy path
    category: str = ""
    subcategory: str = ""
    tier: str = ""
    safety_route: str = ""
    renderer_allowed: bool = False
    post_count: int = 0
    rank: float = 0.0

    # 四路 embedding (构建时填充)
    emb_en: Optional[np.ndarray] = None
    emb_zh_core: Optional[np.ndarray] = None
    emb_zh_alias: Optional[np.ndarray] = None
    emb_wiki_hint: Optional[np.ndarray] = None

    def build_texts(self) -> dict[str, str]:
        """构建四个视图的文本"""
        return {
            "view_en": self._build_en_text(),
            "view_zh_core": self._build_zh_core_text(),
            "view_zh_alias": self._build_zh_alias_text(),
            "view_wiki_hint": self._build_wiki_hint_text(),
        }

    def _build_en_text(self) -> str:
        parts = [self.en.replace("_", " ")]
        parts.extend(s.replace("_", " ") for s in self.synonyms[:5])
        return ", ".join(parts)

    def _build_zh_core_text(self) -> str:
        return self.zh_gloss

    def _build_zh_alias_text(self) -> str:
        if not self.zh_aliases:
            return self.zh_gloss
        return ", ".join(self.zh_aliases[:5])

    def _build_wiki_hint_text(self) -> str:
        parts = []
        if self.wiki_hint:
            parts.append(self.wiki_hint[:200])
        parts.append(f"category:{self.category}")
        parts.append(f"subcategory:{self.subcategory}")
        return ", ".join(parts)


@dataclass
class ExactMatchIndex:
    """精确匹配索引 — 不走 dense"""
    en_to_idx: dict[str, int] = field(default_factory=dict)
    zh_alias_to_idx: dict[str, list[int]] = field(default_factory=dict)
    zh_gloss_to_idx: dict[str, list[int]] = field(default_factory=dict)

    def lookup_exact_en(self, query: str) -> Optional[int]:
        """精确英文匹配"""
        normalized = query.lower().replace(" ", "_").strip()
        return self.en_to_idx.get(normalized)

    def lookup_exact_zh(self, query: str) -> list[int]:
        """精确中文匹配 (别名/gloss)"""
        q = query.strip()
        results = []
        # alias 精确
        if q in self.zh_alias_to_idx:
            results.extend(self.zh_alias_to_idx[q])
        # gloss 精确
        if q in self.zh_gloss_to_idx:
            results.extend(self.zh_gloss_to_idx[q])
        return list(set(results))


class MultiviewIndexBuilder:
    """四视图索引构建器。

    构建流程:
      1. 从 candidate_entries 构建 MultiviewEntry 列表
      2. 为每个视图编码 (BGE-M3)
      3. 构建精确匹配索引
      4. 保存为 safetensors + parquet 格式
    """

    def __init__(self, config: Optional[MultiviewIndexConfig] = None):
        self.config = config or MultiviewIndexConfig()
        self._entries: list[MultiviewEntry] = []
        self._exact_index: ExactMatchIndex = ExactMatchIndex()
        self._model = None

        # 四路 embedding 矩阵
        self._emb_en: Optional[np.ndarray] = None
        self._emb_zh_core: Optional[np.ndarray] = None
        self._emb_zh_alias: Optional[np.ndarray] = None
        self._emb_wiki_hint: Optional[np.ndarray] = None

    def add_entry(self, entry: MultiviewEntry):
        self._entries.append(entry)

    def add_entries(self, entries: list[MultiviewEntry]):
        self._entries.extend(entries)

    def build(self, entries: Optional[list[MultiviewEntry]] = None):
        """执行全量构建"""
        if entries:
            self._entries = entries
        if not self._entries:
            raise ValueError("No entries to build index from")

        t0 = time.time()
        print(f"[MultiviewIndex] Building index for {len(self._entries)} entries...")

        # 加载模型
        self._load_model()

        # 编码四个视图
        for view_name, attr_name, text_fn in [
            ("en", "_emb_en", lambda e: e.build_texts()["view_en"]),
            ("zh_core", "_emb_zh_core", lambda e: e.build_texts()["view_zh_core"]),
            ("zh_alias", "_emb_zh_alias", lambda e: e.build_texts()["view_zh_alias"]),
            ("wiki_hint", "_emb_wiki_hint", lambda e: e.build_texts()["view_wiki_hint"]),
        ]:
            texts = [text_fn(e) for e in self._entries]
            print(f"  Encoding view: {view_name} ({len(texts)} texts)...", end=" ")
            t_view = time.time()
            embeddings = self._encode(texts)
            setattr(self, attr_name, embeddings)
            print(f"{time.time() - t_view:.1f}s")

        # 构建精确匹配索引
        self._build_exact_index()

        print(f"[MultiviewIndex] Build complete in {time.time() - t0:.1f}s")
        print(f"  Entries: {len(self._entries)}")
        print(f"  Exact en: {len(self._exact_index.en_to_idx)}")
        print(f"  Exact zh_alias: {len(self._exact_index.zh_alias_to_idx)}")
        print(f"  Exact zh_gloss: {len(self._exact_index.zh_gloss_to_idx)}")

    def save(self, output_dir: Path):
        """保存索引到磁盘"""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # 保存 embeddings (numpy arrays)
        for attr_name in ["_emb_en", "_emb_zh_core", "_emb_zh_alias", "_emb_wiki_hint"]:
            emb = getattr(self, attr_name)
            if emb is not None:
                np.save(output_dir / f"{attr_name}.npy", emb)

        # 保存 metadata (entries as JSON)
        metadata = []
        for e in self._entries:
            metadata.append({
                "en": e.en,
                "zh_gloss": e.zh_gloss,
                "zh_aliases": e.zh_aliases,
                "synonyms": e.synonyms,
                "wiki_hint": e.wiki_hint,
                "category": e.category,
                "subcategory": e.subcategory,
                "tier": e.tier,
                "safety_route": e.safety_route,
                "renderer_allowed": e.renderer_allowed,
                "post_count": e.post_count,
                "rank": e.rank,
            })
        with open(output_dir / "entries.json", "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

        # 保存精确匹配索引
        exact_data = {
            "en_to_idx": self._exact_index.en_to_idx,
            "zh_alias_to_idx": {k: v for k, v in self._exact_index.zh_alias_to_idx.items()},
            "zh_gloss_to_idx": {k: v for k, v in self._exact_index.zh_gloss_to_idx.items()},
        }
        with open(output_dir / "exact_index.json", "w", encoding="utf-8") as f:
            json.dump(exact_data, f, ensure_ascii=False)

        # 保存 config
        config_path = output_dir / "config.json"
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump({
                "model_name": self.config.model_name,
                "embedding_dim": self.config.embedding_dim,
                "num_entries": len(self._entries),
                "views": ["en", "zh_core", "zh_alias", "wiki_hint"],
            }, f, ensure_ascii=False, indent=2)

        print(f"[MultiviewIndex] Saved to {output_dir}")

    @classmethod
    def load(cls, input_dir: Path, config: Optional[MultiviewIndexConfig] = None) -> "MultiviewIndexBuilder":
        """从磁盘加载索引"""
        input_dir = Path(input_dir)
        builder = cls(config)

        # 加载 embeddings
        for attr_name in ["_emb_en", "_emb_zh_core", "_emb_zh_alias", "_emb_wiki_hint"]:
            path = input_dir / f"{attr_name}.npy"
            if path.exists():
                setattr(builder, attr_name, np.load(path))

        # 加载 metadata
        with open(input_dir / "entries.json", "r", encoding="utf-8") as f:
            metadata_list = json.load(f)
        for m in metadata_list:
            builder._entries.append(MultiviewEntry(**m))

        # 加载精确匹配索引
        with open(input_dir / "exact_index.json", "r", encoding="utf-8") as f:
            exact_data = json.load(f)
        builder._exact_index.en_to_idx = exact_data["en_to_idx"]
        builder._exact_index.zh_alias_to_idx = {k: v for k, v in exact_data["zh_alias_to_idx"].items()}
        builder._exact_index.zh_gloss_to_idx = {k: v for k, v in exact_data["zh_gloss_to_idx"].items()}

        print(f"[MultiviewIndex] Loaded {len(builder._entries)} entries from {input_dir}")
        return builder

    def _build_exact_index(self):
        """构建精确匹配哈希索引"""
        self._exact_index = ExactMatchIndex()
        for i, e in enumerate(self._entries):
            # en
            self._exact_index.en_to_idx[e.en] = i
            for syn in e.synonyms:
                if syn not in self._exact_index.en_to_idx:
                    self._exact_index.en_to_idx[syn] = i
            # zh_alias
            for alias in e.zh_aliases:
                self._exact_index.zh_alias_to_idx.setdefault(alias, []).append(i)
            # zh_gloss
            if e.zh_gloss:
                self._exact_index.zh_gloss_to_idx.setdefault(e.zh_gloss, []).append(i)

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer

        # 优先本地模型
        local = Path(self.config.local_model_path)
        if local.exists():
            print(f"[MultiviewIndex] Loading local model: {local}")
            self._model = SentenceTransformer(str(local), device=self.config.device)
        else:
            print(f"[MultiviewIndex] Loading model: {self.config.model_name}")
            self._model = SentenceTransformer(self.config.model_name, device=self.config.device)

    def _encode(self, texts: list[str]) -> np.ndarray:
        if self._model is None:
            self._load_model()
        return self._model.encode(
            texts,
            batch_size=self.config.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
        )

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    def get_entry(self, index: int) -> Optional[MultiviewEntry]:
        if 0 <= index < len(self._entries):
            return self._entries[index]
        return None
