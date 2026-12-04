"""
implication_walker.py — Danbooru implication 树上溯

职责:
  - 输入 en，输出 implication_parents + root_candidates
  - 上溯到 implication 链最顶端的通用概念 (root tag)
  - root tag 用于 taxonomy_mapper 的分类锚定

不依赖 LLM — 纯确定性 implication 链遍历。

Usage:
  from sdxl_assets.glossary_etl.classify.implication_walker import ImplicationWalker
  walker = ImplicationWalker(client)
  result = walker.walk("mary_janes")
  # result.parents = ["shoes", "footwear"]
  # result.roots = ["shoes"]  (最通用的概念)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from sdxl_assets.glossary_etl.sources.danbooru_client import DanbooruClient


@dataclass
class ImplicationWalkResult:
    """Implication 上溯结果"""
    en: str
    parents: list[str] = field(default_factory=list)       # 直接父级
    children: list[str] = field(default_factory=list)      # 直接子级
    root_candidates: list[str] = field(default_factory=list)  # 上溯到顶的 root tag(s)
    chain: list[list[str]] = field(default_factory=list)    # 每条上溯路径
    depth: int = 0
    error: Optional[str] = None


class ImplicationWalker:
    """Implication 链遍历器。

    算法:
      1. 查询 tag 的直接 implication_parents
      2. 对每个 parent 递归上溯 (带环检测)
      3. 收集所有到顶端的路径
      4. 终端节点 (无进一步 parent 的) 即为 root_candidates
    """

    MAX_DEPTH = 10       # 最大上溯深度
    MAX_PARENTS = 50     # 单层最多父级数

    def __init__(self, client: DanbooruClient):
        self._client = client
        self._cache: dict[str, Optional[ImplicationWalkResult]] = {}

    def walk(self, tag_name: str) -> ImplicationWalkResult:
        """对单个 tag 执行 implication 上溯。"""
        if tag_name in self._cache:
            cached = self._cache[tag_name]
            if cached is not None:
                return cached
            # None 表示之前查过但 API 无数据，重新尝试
            return ImplicationWalkResult(en=tag_name, error="API returned no data")

        imp_info = self._client.get_implications(tag_name)
        if not imp_info:
            result = ImplicationWalkResult(en=tag_name, error="Failed to fetch implications")
            self._cache[tag_name] = result
            return result

        result = ImplicationWalkResult(
            en=tag_name,
            parents=list(imp_info.implication_parents),
            children=list(imp_info.implication_children),
        )

        # 递归上溯找 root
        roots: set[str] = set()
        chains: list[list[str]] = []
        visited: set[str] = {tag_name}

        if not imp_info.implication_parents:
            # 无父级 — 自身就是 root
            roots.add(tag_name)
            chains.append([tag_name])
        else:
            for parent in imp_info.implication_parents[:self.MAX_PARENTS]:
                parent_result = self.walk(parent)
                if parent_result.error:
                    continue
                if parent_result.root_candidates:
                    roots.update(parent_result.root_candidates)
                for parent_chain in parent_result.chain:
                    chains.append([tag_name] + parent_chain)
                if not parent_result.root_candidates and not parent_result.parents:
                    roots.add(parent)

        result.root_candidates = sorted(roots)
        result.chain = chains
        result.depth = max((len(c) for c in chains), default=1)

        self._cache[tag_name] = result
        return result

    def get_roots_batch(self, tag_names: list[str]) -> dict[str, list[str]]:
        """批量获取 root candidates。返回 {tag_name: [root_candidates]}"""
        results: dict[str, list[str]] = {}
        for name in tag_names:
            walk_result = self.walk(name)
            if not walk_result.error:
                results[name] = walk_result.root_candidates
            else:
                results[name] = [name]  # fallback: 自身作为 root
        return results

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def clear_cache(self):
        self._cache.clear()
