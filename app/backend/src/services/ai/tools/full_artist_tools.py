"""Anima 2B 全量画师索引工具 — 2 个 tools。

数据源: third/external_sources/Anima-Style-Explorer/Anima2B_Artist_Index_59k.txt
(59,676 画师, Anima 2B 训练快照, 按频率排序)。

⚠️ 声明: 此文件为第三方索引 (third_party_index), 非 L-Port 自有数据。
来源: https://github.com/ThetaCursed/Anima-Style-Explorer

与 curated artist_tools 的关系:
  - curated (210 条): 有风格/场景/角色类型/风险/作品等丰富元数据 — 首选
  - full (59k 条): 只有画师名 + 频率序 — curated 未命中时查漏

工具:
  search_all_artists      — 在 59k 画师索引中按名搜索
  verify_artist_training  — 检查画师是否在 Anima 2B 训练数据中
"""

from __future__ import annotations

import os
import re
import threading
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result

# ── 画师索引路径 ──
_ARTIST_TXT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'external_sources', 'Anima-Style-Explorer',
    'Anima2B_Artist_Index_59k.txt'
))


# ═══════════════════════════════════════════════════════════════════════
# 内存索引 (进程级缓存, 首次调用构建)
# ═══════════════════════════════════════════════════════════════════════

# _artist_names: 原始 token (含 @) 列表, 保持频率降序
# _artist_search_keys: 并行列表, 去 @ 和 LaTeX 转义的纯名 (用于搜索)
# _artist_set: set, 纯名快速精确匹配
_artist_names: list[str] | None = None
_artist_search_keys: list[str] | None = None
_artist_set: set[str] | None = None
_artist_loaded: bool = False
_artist_error: str | None = None
_artist_lock = threading.Lock()  # 并行工具调用时保护文件加载


def _unescape_latex(text: str) -> str:
    """去除 LaTeX 转义: \\( → ( , \\) → )"""
    return text.replace("\\)", ")").replace("\\(", "(")


def _load_artist_index():
    """加载 Anima 2B 画师索引 (59,676 条, 864KB)。

    首次调用 ~0.5s, 内存 < 5MB。
    """
    global _artist_names, _artist_search_keys, _artist_set, _artist_loaded, _artist_error

    if _artist_loaded:
        return

    with _artist_lock:
        if _artist_loaded:
            return

        if not os.path.exists(_ARTIST_TXT):
            _artist_error = f"画师索引文件不存在: {_ARTIST_TXT}"
            _artist_loaded = True
            _artist_names = []
            _artist_search_keys = []
            _artist_set = set()
            return

        try:
            with open(_ARTIST_TXT, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except Exception as e:
            _artist_error = f"读取画师索引失败: {str(e)[:200]}"
            _artist_loaded = True
            _artist_names = []
            _artist_search_keys = []
            _artist_set = set()
            return

        names: list[str] = []
        search_keys: list[str] = []
        seen: set[str] = set()

        for line in lines:
            stripped = line.strip()
            if not stripped.startswith("@"):
                continue
            if stripped in seen:
                continue
            seen.add(stripped)

            names.append(stripped)
            # 去 @ → 纯画师名
            bare = stripped[1:]
            # 去 LaTeX 转义 → 可搜索名
            clean = _unescape_latex(bare)
            search_keys.append(clean.lower())

        _artist_names = names
        _artist_search_keys = search_keys
        _artist_set = set(search_keys)
        _artist_loaded = True


def _get_artist_data() -> tuple[list[str], list[str], set[str], str | None]:
    """返回 (names, search_keys, set, error_message)。"""
    _load_artist_index()
    return (
        _artist_names or [],
        _artist_search_keys or [],
        _artist_set or set(),
        _artist_error,
    )


# ═══════════════════════════════════════════════════════════════════════
# Tool 1: search_all_artists
# ═══════════════════════════════════════════════════════════════════════

class SearchAllArtistsInput(BaseModel):
    """在 Anima 2B 全量画师索引中搜索"""
    query: str = Field(description="画师名关键词 (中/英/罗马音均可, 如 '监督' 'kantoku' 'tony')")
    top_k: int = Field(description="返回数量上限 (最多 30)")


@tool(args_schema=SearchAllArtistsInput)
def search_all_artists(query: str, top_k: int = 15) -> str:
    """在 Anima 2B 模型的 59,676 画师训练索引中按名搜索。
    返回画师的 Anima 2B token (含 @) 格式和频率排名 (train_rank)。
    索引按训练样本数降序, 排名靠前 = 训练样本多 = 模型识别力强。

    ⚠️ 这是第三方索引 (third_party_index), 数据来自 Anima-Style-Explorer 项目,
    非 L-Port 自有。画师 token 格式为 @name, 与 curated artist_tools 的 anima_token 同源。

    触发场景: curated search_artists 未找到小众画师时使用; 验证某画师是否在模型训练集中。
    不触发: 用户提及的是已知画师 (先用 curated get_artist_info / search_artists)。
    """
    names, keys, _, error = _get_artist_data()

    if error and not names:
        return json_result(make_miss(query, f"画师索引不可用: {error}", "anima2b_artist_index"))

    if not names:
        return json_result(make_miss(query, "画师索引为空", "anima2b_artist_index"))

    query_norm = query.lower().strip()
    if not query_norm:
        return json_result(make_miss(query, "查询为空", "anima2b_artist_index"))

    top_k = min(max(1, top_k), 30)

    # 精确匹配
    try:
        exact_idx = keys.index(query_norm)
        token = names[exact_idx]
        clean_name = _unescape_latex(token[1:])
        return json_result(make_result(query, [{
            "artist_name": clean_name,
            "anima_token": token,
            "train_rank": exact_idx + 1,
            "confidence": 1.0,
            "third_party_index": True,
            "source": "anima2b_artist_index",
        }], "anima2b_artist_index"))
    except ValueError:
        pass

    # 子串匹配
    matches: list[tuple[int, str, str]] = []  # (rank, token, clean_name)
    for i, key in enumerate(keys):
        if query_norm in key:
            token = names[i]
            clean_name = _unescape_latex(token[1:])
            matches.append((i + 1, token, clean_name))
        if len(matches) >= top_k * 2:
            break  # 收集够多后停止, 保持频率优先

    if not matches:
        return json_result(make_miss(
            query,
            f"在 Anima 2B 画师索引 (59,676 条) 中未找到匹配 '{query}' 的画师",
            "anima2b_artist_index",
        ))

    candidates = []
    for rank, token, clean_name in matches[:top_k]:
        candidates.append({
            "artist_name": clean_name,
            "anima_token": token,
            "train_rank": rank,
            "third_party_index": True,
            "source": "anima2b_artist_index",
        })

    result = make_result(query, candidates, "anima2b_artist_index")
    result["total_matches"] = len(matches)
    result["index_size"] = len(names)
    return json_result(result)


# ═══════════════════════════════════════════════════════════════════════
# Tool 2: verify_artist_training
# ═══════════════════════════════════════════════════════════════════════

class VerifyArtistTrainingInput(BaseModel):
    """验证画师是否在 Anima 2B 训练集中"""
    name: str = Field(description="画师名 (英文/罗马音, 如 'kantoku' 'dairi' 'wlop')")


@tool(args_schema=VerifyArtistTrainingInput)
def verify_artist_training(name: str) -> str:
    """检查指定画师是否在 Anima 2B 模型的 59,676 训练画师列表中。
    返回是否找到, 及对应的 Anima token (@name 格式) 和训练排名。

    触发场景: 需要确认某个画师名是否为 Anima 2B 支持的合法 token。
    不触发: 需要了解画师风格/作品/风险 (用 curated get_artist_info)。
    """
    names, keys, artist_set, error = _get_artist_data()

    if error and not names:
        return json_result(make_miss(name, f"画师索引不可用: {error}", "anima2b_artist_index"))

    name_norm = name.lower().strip().lstrip("@")
    if not name_norm:
        return json_result(make_miss(name, "查询为空", "anima2b_artist_index"))

    # 精确匹配
    if name_norm in artist_set:
        idx = keys.index(name_norm)
        token = names[idx]
        clean_name = _unescape_latex(token[1:])
        return json_result(make_result(name, [{
            "artist_name": clean_name,
            "anima_token": token,
            "train_rank": idx + 1,
            "in_training_set": True,
            "third_party_index": True,
            "source": "anima2b_artist_index",
        }], "anima2b_artist_index"))

    # 别名匹配: name 出现在 token 的某个部分
    # 如 "dairi" 在 "@dairi" 中, "sunset beach" 在 "@hammer \\(sunset beach\\)" 中
    # 注意: 带空格的查询按完整子串匹配, 不拆词 (避免 "sunset" 单词匹配太多)
    for i, (key, token) in enumerate(zip(keys, names)):
        if name_norm in key:
            clean_name = _unescape_latex(token[1:])
            return json_result(make_result(name, [{
                "artist_name": clean_name,
                "anima_token": token,
                "train_rank": i + 1,
                "in_training_set": True,
                "match_type": "partial",
                "third_party_index": True,
                "source": "anima2b_artist_index",
            }], "anima2b_artist_index"))

    return json_result(make_miss(
        name,
        f"画师 '{name}' 未在 Anima 2B 训练索引 (59,676 条) 中找到",
        "anima2b_artist_index",
    ))
