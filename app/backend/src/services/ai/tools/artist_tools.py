"""Anima 画师库工具 — 2 个 tools。

数据源: third/anima_assets/registry/artist_anchor.jsonl (210 条画师锚点)。
首次调用时加载到内存索引，进程级缓存。

工具:
  search_artists  — 按风格/场景/角色类型/作品名搜索画师
  get_artist_info — 获取指定画师详细信息 (token/风格/风险)
"""

from __future__ import annotations

import json
import os
import threading
from functools import lru_cache
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result, safe_call

# ── JSONL 路径 ──
_ARTIST_JSONL = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'anima_assets', 'registry', 'artist_anchor.jsonl'
))


# ═══════════════════════════════════════════════════════════════════════
# 内存索引 (进程级缓存, 首次调用加载)
# ═══════════════════════════════════════════════════════════════════════

_artist_index: list[dict] | None = None
_artist_lock = threading.Lock()  # 并行工具调用时保护 JSONL 加载


def _load_artists() -> list[dict]:
    """加载 artist_anchor.jsonl 到内存。约 210 条, 每条 ~3KB, 总计 <1MB."""
    global _artist_index
    if _artist_index is not None:
        return _artist_index

    with _artist_lock:
        if _artist_index is not None:
            return _artist_index

        artists = []
        if not os.path.exists(_ARTIST_JSONL):
            _artist_index = artists
            return artists

        with open(_ARTIST_JSONL, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    artists.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        _artist_index = artists
        return artists


def _build_search_text(entry: dict) -> str:
    """从画师条目提取所有可搜索文本字段，拼接为搜索目标字符串。"""
    parts = []

    # 名称
    names = entry.get("names", {})
    for k in ("display_zh", "display_en", "display_jp", "romanized"):
        v = names.get(k, "")
        if v:
            parts.append(str(v))

    # 别名
    aliases = entry.get("aliases", {})
    for lang in ("zh", "en", "jp", "romanized"):
        for a in aliases.get(lang, []):
            if a:
                parts.append(str(a))

    # token
    prompt_tokens = entry.get("prompt_tokens", {})
    pref = prompt_tokens.get("anima_preferred", "")
    if pref:
        parts.append(pref)

    # 适配风格/场景/角色类型/产品标签
    suitable = entry.get("suitable_for", {})
    for key in ("moods", "scenes", "character_types", "product_labels"):
        for item in suitable.get(key, []):
            if item:
                parts.append(str(item))

    # 视觉签名关键词
    vs = entry.get("visual_signature", {})
    for key in vs:
        for item in vs.get(key, []):
            if item:
                parts.append(str(item))

    # 识别档案
    rp = entry.get("recognition_profile", {})
    for key in ("representative_works", "associated_franchises", "user_recognition_cues"):
        for item in rp.get(key, []):
            if item:
                parts.append(str(item))
    for key in ("commercial_roles",):
        for item in rp.get(key, []):
            if item:
                parts.append(str(item))

    return " ".join(parts).lower()


def _make_artist_candidate(entry: dict, confidence: float = 0.0) -> dict:
    """从 raw JSONL entry 构建标准候选 dict。"""
    names = entry.get("names", {})
    suitable = entry.get("suitable_for", {})
    prompt_tokens = entry.get("prompt_tokens", {})
    rp = entry.get("recognition_profile", {})
    risks = entry.get("risks", {})
    selection = entry.get("selection_policy", {})

    return {
        "asset_id": entry.get("asset_id", ""),
        "display_name": names.get("display_zh", ""),
        "display_name_en": names.get("display_en", ""),
        "romanized": names.get("romanized", ""),
        "anima_token": prompt_tokens.get("anima_preferred", ""),
        "danbooru_tag": prompt_tokens.get("danbooru_current", ""),
        "suitable_moods": suitable.get("moods", []),
        "suitable_scenes": suitable.get("scenes", []),
        "suitable_character_types": suitable.get("character_types", []),
        "product_labels": suitable.get("product_labels", []),
        "representative_works": rp.get("representative_works", []),
        "user_recognition_cues": rp.get("user_recognition_cues", []),
        "living_artist_sensitive": risks.get("living_artist_sensitive", False),
        "requires_user_confirmation": selection.get("requires_user_confirmation", True),
        "evidence_level": entry.get("evidence", {}).get("evidence_level", ""),
        "confidence": round(confidence, 3),
        "source": "anima_artist_registry",
    }


# ═══════════════════════════════════════════════════════════════════════
# Tool 1: search_artists
# ═══════════════════════════════════════════════════════════════════════

class SearchArtistsInput(BaseModel):
    """搜索 Anima 画师"""
    query: str = Field(description="搜索关键词: 风格名/场景名/作品名/角色类型/画师名 (如 '古风' '赛博朋克' '碧蓝航线画师' '适合温柔少女风')")


@tool(args_schema=SearchArtistsInput)
def search_artists(query: str) -> str:
    """搜索 Anima 画师库，按风格、场景、作品名、角色类型等查找匹配的画师。
    返回画师列表含 anima_token(@xxx)、适配风格、代表作品。

    触发场景: 用户问"有哪些画师适合X风格"、"推荐画师"、"谁画过Y作品"。
    不触发: 用户没有问画师推荐、闲聊。
    """
    try:
        artists = _load_artists()
    except Exception as e:
        return json_result(make_miss(query, f"加载画师库失败: {str(e)[:200]}", "anima_artist_registry"))

    if not artists:
        return json_result(make_miss(query, "画师库为空", "anima_artist_registry"))

    query_lower = query.lower().strip()
    if not query_lower:
        return json_result(make_miss(query, "查询为空", "anima_artist_registry"))

    scored: list[tuple[float, dict]] = []
    for entry in artists:
        search_text = _build_search_text(entry)
        score = 0.0

        # 精确匹配
        if query_lower == search_text:
            score = 1.0
        elif query_lower in search_text:
            # 查询出现在搜索文本中 → 基础分 + 位置加分
            pos = search_text.find(query_lower)
            score = 0.7 + (0.15 if pos < 100 else 0.0)
            # 名称字段精确匹配 → 额外加分
            names = entry.get("names", {})
            for k in ("display_zh", "display_en", "display_jp", "romanized"):
                if str(names.get(k, "")).lower() == query_lower:
                    score = max(score, 0.95)
                    break
        elif any(word in search_text for word in query_lower.split()):
            # 多词部分匹配
            words = query_lower.split()
            matched = sum(1 for w in words if w in search_text)
            score = 0.3 * (matched / len(words))

        if score <= 0:
            continue

        scored.append((score, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:15]

    candidates = [_make_artist_candidate(entry, conf) for conf, entry in top]
    return json_result(make_result(query, candidates, "anima_artist_registry"))


# ═══════════════════════════════════════════════════════════════════════
# Tool 2: get_artist_info
# ═══════════════════════════════════════════════════════════════════════

class GetArtistInfoInput(BaseModel):
    """获取画师详细信息"""
    name: str = Field(description="画师名称 (中/英/罗马音均可, 如 '监督' 'Kantoku' 'kantoku')")


@tool(args_schema=GetArtistInfoInput)
def get_artist_info(name: str) -> str:
    """获取指定画师的完整信息: anima_token、视觉风格、适用场景、不适场景、风险、作品列表。

    触发场景: 用户指定了画师名，想了解该画师的详细信息。
    不触发: 不确定画师名时 (先用 search_artists 搜索)。
    """
    try:
        artists = _load_artists()
    except Exception as e:
        return json_result(make_miss(name, f"加载画师库失败: {str(e)[:200]}", "anima_artist_registry"))

    name_lower = name.lower().strip()
    if not name_lower:
        return json_result(make_miss(name, "查询为空", "anima_artist_registry"))

    # 精确匹配: 先搜名称字段
    for entry in artists:
        names = entry.get("names", {})
        for k in ("display_zh", "display_en", "display_jp", "romanized"):
            if str(names.get(k, "")).lower() == name_lower:
                candidate = _make_artist_candidate(entry, 1.0)
                # 追加详细信息
                vs = entry.get("visual_signature", {})
                unsuitable = entry.get("unsuitable_for", {})
                risks = entry.get("risks", {})
                token_policy = entry.get("token_policy", {})
                candidate.update({
                    "visual_signature": {
                        "line_quality": vs.get("line_quality", []),
                        "color_palette": vs.get("color_palette", []),
                        "lighting_style": vs.get("lighting_style", []),
                        "face_style": vs.get("face_style", []),
                        "atmosphere_keywords": vs.get("atmosphere_keywords", []),
                    },
                    "unsuitable_for": {
                        "moods": unsuitable.get("moods", []),
                        "scenes": unsuitable.get("scenes", []),
                        "warnings": unsuitable.get("warnings", []),
                    },
                    "risks": {
                        "living_artist_sensitive": risks.get("living_artist_sensitive"),
                        "nsfw_association": risks.get("nsfw_association"),
                        "overdominance_risk": risks.get("overdominance_risk"),
                        "style_drift_risk": risks.get("style_drift_risk"),
                        "multi_artist_drift_risk": risks.get("multi_artist_drift_risk"),
                    },
                    "token_policy": {
                        "exact_match_only": token_policy.get("exact_match_only"),
                        "renderer_slot": token_policy.get("renderer_slot"),
                        "max_combo_count": token_policy.get("max_combo_count"),
                    },
                })
                candidate["confidence"] = 1.0
                return json_result(make_result(name, [candidate], "anima_artist_registry"))

    # 别名匹配
    for entry in artists:
        aliases = entry.get("aliases", {})
        for lang in ("zh", "en", "jp", "romanized"):
            for a in aliases.get(lang, []):
                if str(a).lower() == name_lower:
                    candidate = _make_artist_candidate(entry, 0.95)
                    return json_result(make_result(name, [candidate], "anima_artist_registry"))

    # 模糊匹配 (子串)
    partial_matches = []
    for entry in artists:
        search_text = _build_search_text(entry)
        if name_lower in search_text:
            partial_matches.append(entry)

    if partial_matches:
        candidates = [_make_artist_candidate(e, 0.6) for e in partial_matches[:5]]
        return json_result(make_result(name, candidates, "anima_artist_registry"))

    return json_result(make_miss(name, f"未在画师库中找到: {name}", "anima_artist_registry"))
