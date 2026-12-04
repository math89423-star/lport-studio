"""全量 Danbooru 标签搜索工具 — 1 个 tool。

数据源: third/external_sources/.../deepghs_site_tags/danbooru.donmai.us/tags.parquet
(1,593,780 标签, 79MB parquet)。首次调用时通过 pyarrow 构建轻量 name→(post_count,category)
内存索引, 进程级缓存。

与 curated glossary_tools 的关系:
  - curated (15,521 条): 有中文释义/别名/分类/子分类/使用量 — 首选
  - full (1.6M 条): 只有 name/post_count/category — curated 未命中时的 fallback

工具:
  search_all_danbooru_tags — 在 1.6M 全量库中按标签名搜索
"""

from __future__ import annotations

import os
import re
import threading
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result

# ── Parquet 路径 ──
_TAGS_PARQUET = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'external_sources', 'character_provider_probe',
    'deepghs_site_tags', 'danbooru.donmai.us', 'tags.parquet'
))

# Danbooru category → human-readable label
_CATEGORY_LABELS: dict[int, str] = {
    0: "general",
    1: "artist",
    3: "copyright",
    4: "character",
    5: "meta",
}


# ═══════════════════════════════════════════════════════════════════════
# 内存索引 (进程级缓存, 首次调用构建)
# ═══════════════════════════════════════════════════════════════════════

# 索引结构: dict[name_lower] = {"name": original_name, "post_count": int, "category": int}
_tag_index: dict[str, dict] | None = None
_index_loaded: bool = False
_index_error: str | None = None
_index_lock = threading.Lock()  # 并行工具调用时保护 parquet 加载


def _build_tag_index() -> dict[str, dict]:
    """从 tags.parquet 构建轻量 name→info 索引。

    只提取 name / post_count / category / is_deprecated 四列。
    首次加载约 5-10 秒, 内存 ~35-40MB。
    """
    global _tag_index, _index_loaded, _index_error

    if _index_loaded:
        return _tag_index if _tag_index is not None else {}

    with _index_lock:
        if _index_loaded:
            return _tag_index if _tag_index is not None else {}

        try:
            import pyarrow.parquet as pq
        except ImportError:
            _index_error = "pyarrow 未安装, 无法读取 tags.parquet"
            _index_loaded = True
            _tag_index = {}
            return {}

        if not os.path.exists(_TAGS_PARQUET):
            _index_error = f"tags.parquet 不存在: {_TAGS_PARQUET}"
            _index_loaded = True
            _tag_index = {}
            return {}

        try:
            table = pq.read_table(_TAGS_PARQUET, columns=['name', 'post_count', 'category', 'is_deprecated'])
        except Exception as e:
            _index_error = f"读取 tags.parquet 失败: {str(e)[:200]}"
            _index_loaded = True
            _tag_index = {}
            return {}

        index: dict[str, dict] = {}
        name_col = table.column('name')
        post_count_col = table.column('post_count')
        category_col = table.column('category')
        deprecated_col = table.column('is_deprecated')

        for i in range(len(table)):
            # 排除已废弃标签
            if deprecated_col[i].as_py():
                continue
            name = name_col[i].as_py()
            key = name.lower()
            # 同一标签名只保留 post_count 最高的条目
            existing = index.get(key)
            pc = post_count_col[i].as_py()
            if existing is None or pc > existing["post_count"]:
                index[key] = {
                    "name": name,
                    "post_count": pc,
                    "category": category_col[i].as_py(),
                }

        _tag_index = index
        _index_loaded = True
        return index


def _get_tag_index() -> tuple[dict[str, dict], str | None]:
    """获取标签索引, 返回 (index, error_message)。"""
    index = _build_tag_index()
    return index, _index_error


# ═══════════════════════════════════════════════════════════════════════
# Tool: search_all_danbooru_tags
# ═══════════════════════════════════════════════════════════════════════

class SearchAllDanbooruTagsInput(BaseModel):
    """在 1.6M 全量 Danbooru 标签库中搜索"""
    query: str = Field(description="要搜索的标签关键词, 英文 (如 'white_hair' 'cyberpunk' 'sakura')")
    top_k: int = Field(description="返回结果数量上限 (最多 30)")


@tool(args_schema=SearchAllDanbooruTagsInput)
def search_all_danbooru_tags(query: str, top_k: int = 15) -> str:
    """在 1,590,000+ 全量 Danbooru 标签库中按标签名搜索。
    返回匹配标签的规范名、post 数和分类。仅标签名匹配, 不含中文释义。

    触发场景: curated search_danbooru_tags 未找到小众/冷门标签时使用。
    不触发: 已有明确标签名需查释义时 (用 lookup_tag_info); 中文概念搜索 (先用 search_danbooru_tags)。
    """
    index, error = _get_tag_index()

    if error and not index:
        return json_result(make_miss(query, f"全量标签索引不可用: {error}", "danbooru_full"))

    if not index:
        return json_result(make_miss(query, "全量标签索引为空", "danbooru_full"))

    query_norm = query.lower().strip()
    if not query_norm:
        return json_result(make_miss(query, "查询为空", "danbooru_full"))

    top_k = min(max(1, top_k), 30)

    # 查询变体: 下划线/空格互转
    query_variants = {query_norm}
    if "_" in query_norm:
        query_variants.add(query_norm.replace("_", " "))
    if " " in query_norm:
        query_variants.add(query_norm.replace(" ", "_"))

    # 子串匹配所有 key, 按 post_count 降序
    matches: list[dict] = []
    for key, info in index.items():
        score = 0.0
        name = info["name"].lower()

        # 精确匹配 → 最高分
        if query_norm == name or any(v == name for v in query_variants):
            score = 1.0
        elif query_norm in key or any(v in key for v in query_variants):
            # 子串匹配 → 基础分 + 越短越精确
            score = 0.7
            # 前缀匹配加分
            if key.startswith(query_norm) or any(key.startswith(v) for v in query_variants):
                score += 0.15
        else:
            continue

        matches.append({
            "name": info["name"],
            "post_count": info["post_count"],
            "category": _CATEGORY_LABELS.get(info["category"], f"unknown({info['category']})"),
            "score": round(score, 3),
        })

    if not matches:
        return json_result(make_miss(
            query,
            f"在全量标签库 (1.6M) 中未找到匹配 '{query}' 的标签",
            "danbooru_full",
        ))

    # 按 post_count 降序, 取 top_k
    matches.sort(key=lambda m: m["post_count"], reverse=True)
    top = matches[:top_k]

    candidates = []
    for m in top:
        candidates.append({
            "tag": m["name"],
            "post_count": m["post_count"],
            "category": m["category"],
            "source": "danbooru_full",
        })

    result = make_result(query, candidates, "danbooru_full")
    result["total_matches"] = len(matches)
    result["index_size"] = len(index)
    return json_result(result)
