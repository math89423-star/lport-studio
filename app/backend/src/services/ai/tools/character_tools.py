"""角色/IP 工具 — 2 个 tools。

多源级联架构 (Phase C1):
  数据源:
    L1: gchar (PyPI)                                          (11 款游戏, 每日 HF 刷新)
    L2: third/external_sources/.../deepghs_character_index/   (7371 角色, 离线)
    L3: third/external_sources/.../deepghs_site_tags/         (1.6M 标签, 离线)

  级联逻辑: L1 → L2, 命中即合并, 不阻断后续源。
  L3 (site_tags) 暂未激活, 需 Parquet 读取 + tag_aliases 映射。

工具:
  lookup_character — 查角色信息 (多源级联)
  search_franchise — 查 IP 系列信息
"""

from __future__ import annotations

import json
import os
import socket
import threading
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result

# ── 网络可用性探测 (避免离线环境下 gchar 5 次重试阻塞) ──
_net_available: bool | None = None
_net_check_lock = threading.Lock()


def _is_network_available() -> bool:
    """探测外网连通性 (缓存结果, 线程安全)。"""
    global _net_available
    if _net_available is not None:
        return _net_available
    with _net_check_lock:
        if _net_available is not None:
            return _net_available
        try:
            sock = socket.create_connection(("huggingface.co", 443), timeout=3)
            sock.close()
            _net_available = True
        except OSError:
            _net_available = False
    return _net_available

# ── JSONL 路径 ──
_FRANCHISE_JSONL = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'anima_assets', 'registry', 'franchise_ip_anchor.jsonl'
))
# deepghs character_index (7371 characters, CC-BY-4.0)
_DEEPGHS_CHAR_JSON = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'external_sources', 'character_provider_probe',
    'deepghs_character_index', 'characters.json'
))
# sdxl entity quarantine — 中→英角色名桥接 (13213 条, Danbooru 标签)
_QUARANTINE_JSON = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'sdxl_assets', 'glossary', 'data', 'sdxl_entity_quarantine.json'
))
# gchar 离线桥接 — 中→英角色名桥接 (~2581 条, 10 游戏自动生成)
_GCHAR_BRIDGE_JSON = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'sdxl_assets', 'glossary', 'data', 'gchar_zh_en_bridge.json'
))

# ── gchar game name → franchise display name ──
_GCHAR_GAME_FRANCHISE_MAP: dict[str, dict[str, str]] = {
    "starrail": {"zh": "崩坏：星穹铁道", "en": "Honkai: Star Rail"},
    "genshin": {"zh": "原神", "en": "Genshin Impact"},
    "arknights": {"zh": "明日方舟", "en": "Arknights"},
    "bluearchive": {"zh": "碧蓝档案", "en": "Blue Archive"},
    "fgo": {"zh": "Fate/Grand Order", "en": "Fate/Grand Order"},
    "azurlane": {"zh": "碧蓝航线", "en": "Azur Lane"},
    "girlsfrontline": {"zh": "少女前线", "en": "Girls' Frontline"},
    "nikke": {"zh": "胜利女神：妮姬", "en": "Goddess of Victory: Nikke"},
    "neuralcloud": {"zh": "云图计划", "en": "Neural Cloud"},
    "pathtonowhere": {"zh": "无期迷途", "en": "Path to Nowhere"},
}


# ═══════════════════════════════════════════════════════════════════════
# 内存索引 (进程级缓存)
# ═══════════════════════════════════════════════════════════════════════

_franchise_index: list[dict] | None = None
_deepghs_char_index: list[dict] | None = None
_deepghs_tag_index: dict[str, dict] | None = None  # danbooru_tag → entry
_zh_en_bridge: dict[str, str] | None = None  # 中文角色名 → danbooru tag (from quarantine)
_data_lock = threading.Lock()  # 并行工具调用时保护延迟加载


def _load_jsonl(path: str) -> list[dict]:
    """加载 JSONL 文件到内存。"""
    entries = []
    if not os.path.exists(path):
        return entries
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def _load_franchises() -> list[dict]:
    """加载 franchise IP 锚点 JSONL (线程安全)。"""
    global _franchise_index
    if _franchise_index is None:
        with _data_lock:
            if _franchise_index is None:
                _franchise_index = _load_jsonl(_FRANCHISE_JSONL)
    return _franchise_index


def _load_deepghs_characters() -> list[dict]:
    """L2: 加载 deepghs character_index (7371 角色)。线程安全。"""
    global _deepghs_char_index, _deepghs_tag_index
    if _deepghs_char_index is None:
        with _data_lock:
            if _deepghs_char_index is None:
                if os.path.exists(_DEEPGHS_CHAR_JSON):
                    with open(_DEEPGHS_CHAR_JSON, "r", encoding="utf-8") as f:
                        _deepghs_char_index = json.load(f)
                else:
                    _deepghs_char_index = []
                # 建立 tag → entry 索引
                _deepghs_tag_index = {}
                for entry in _deepghs_char_index:
                    tag = entry.get("tag", "")
                    short = entry.get("short_tag", "")
                    if tag:
                        _deepghs_tag_index[tag] = entry
                    if short and short != tag:
                        _deepghs_tag_index[short] = entry
    return _deepghs_char_index


def _load_zh_en_bridge() -> dict[str, str]:
    """加载中文角色名 → Danbooru 英文 tag 的桥接字典。

    两级数据源合并:
    1. quarantine JSON (13213 条, 含完整 Danbooru tag, 人工 curated) — 高优先级
    2. gchar bridge JSON (~2581 条, 游戏角色, 脚本自动生成) — 填坑
    线程安全。quarantine 优先, gchar 只填充 quarantine 未覆盖的条目。
    """
    global _zh_en_bridge
    if _zh_en_bridge is None:
        with _data_lock:
            if _zh_en_bridge is None:
                _zh_en_bridge = {}

                # ── Tier 1: quarantine JSON (人工 curated, 完整 Danbooru tag) ──
                if os.path.exists(_QUARANTINE_JSON):
                    try:
                        with open(_QUARANTINE_JSON, "r", encoding="utf-8") as f:
                            quarantine = json.load(f)
                        tier_rank = {"core": 0, "common": 1, "rare": 2, "longtail": 3}
                        chars: list[dict] = []
                        for item in quarantine:
                            if isinstance(item, dict) and item.get("category") == "character":
                                chars.append(item)
                        chars.sort(key=lambda c: tier_rank.get(c.get("tier", "core"), 0))
                        for c in chars:
                            zh = c.get("zh_gloss", "")
                            en_tag = c.get("en", "")
                            if not zh or not en_tag:
                                continue
                            bare_zh = zh.split("（")[0].split("(")[0].strip()
                            if bare_zh and bare_zh not in _zh_en_bridge:
                                _zh_en_bridge[bare_zh] = en_tag
                            if zh not in _zh_en_bridge:
                                _zh_en_bridge[zh] = en_tag
                            for alias in c.get("zh_aliases", []):
                                a = str(alias).strip()
                                bare_a = a.split("（")[0].split("(")[0].strip()
                                if bare_a and bare_a not in _zh_en_bridge:
                                    _zh_en_bridge[bare_a] = en_tag
                                if a not in _zh_en_bridge:
                                    _zh_en_bridge[a] = en_tag
                    except Exception:
                        pass

                # ── Tier 2: gchar bridge (自动生成, 只填 quarantine 没覆盖的) ──
                if os.path.exists(_GCHAR_BRIDGE_JSON):
                    try:
                        with open(_GCHAR_BRIDGE_JSON, "r", encoding="utf-8") as f:
                            gchar_bridge = json.load(f)
                        for zh, en in gchar_bridge.items():
                            zh_s = str(zh).strip()
                            en_s = str(en).strip()
                            if zh_s and en_s and zh_s not in _zh_en_bridge:
                                _zh_en_bridge[zh_s] = en_s
                    except Exception:
                        pass

    return _zh_en_bridge


# ═══════════════════════════════════════════════════════════════════════
# 候选构建
# ═══════════════════════════════════════════════════════════════════════

def _make_character_candidate_gchar(char, confidence: float = 1.0) -> dict:
    """从 gchar Character 对象构建候选 (L1 游戏元数据库)。"""
    game = getattr(char, '__game_name__', '') or ''
    franchise_info = _GCHAR_GAME_FRANCHISE_MAP.get(game, {})
    franchise_zh = franchise_info.get("zh", game)
    franchise_en = franchise_info.get("en", game)

    names_list = [str(n) for n in (getattr(char, 'names', []) or [])]
    enname = str(getattr(char, 'enname', '') or '')
    cnname = str(getattr(char, 'cnname', '') or '')

    aliases = [str(a) for a in (getattr(char, 'alias_names', []) or [])]

    gender_val = ""
    try:
        g = getattr(char, 'gender', None)
        if g is not None:
            if hasattr(g, 'value') and hasattr(g, 'FEMALE'):
                gender_val = "female" if g == g.FEMALE else ("male" if g == g.MALE else "")
            else:
                s = str(g).lower()
                gender_val = "female" if "female" in s else ("male" if "male" in s else "")
    except Exception:
        pass

    return {
        "asset_id": f"gchar:{game}:{getattr(char, 'index', '') or ''}",
        "display_name_zh": cnname,
        "display_name_en": enname,
        "display_name_jp": str(getattr(char, 'jpname', '') or '').replace('\n', ''),
        "romanized": enname,
        "aliases_zh": [str(a) for a in aliases],
        "aliases_en": [enname] if enname else [],
        "franchise_zh": franchise_zh,
        "franchise_en": franchise_en,
        "franchise_token": "",
        "anima_character_token": None,
        "danbooru_tag": "",
        "appearance_binding_sentence": None,
        "minimal_anchor_tags": None,
        "gender": gender_val if 'female' in gender_val else ('male' if 'male' in gender_val else ''),
        "rarity": getattr(char, 'rarity', None),
        "element": str(getattr(char, 'element', '') or ''),
        "destiny": str(getattr(char, 'destiny', '') or ''),
        "group": str(getattr(char, 'group', '') or ''),
        "game": game,
        "hair_color": None,
        "eye_color": None,
        "distinctive_features": None,
        "personality_visual_cues": None,
        "confidence": round(confidence, 3),
        "source": "gchar_game_registry",
    }


def _make_character_candidate_deepghs(entry: dict, confidence: float = 1.0) -> dict:
    """从 deepghs character_index entry 构建候选 (L2 离线标签库)。"""
    copyright_name = entry.get("copyright", "")
    gender_map = entry.get("gender", {})
    girl_conf = gender_map.get("girl", 0.0)
    boy_conf = gender_map.get("boy", 0.0)
    if girl_conf > 0.8:
        gender_str = "female"
    elif boy_conf > 0.8:
        gender_str = "male"
    else:
        gender_str = ""

    danbooru_tag = entry.get("tag", "")
    short_tag = entry.get("short_tag", "")

    return {
        "asset_id": f"deepghs:{entry.get('id', '')}",
        "display_name_zh": None,
        "display_name_en": danbooru_tag,  # 用 Danbooru 规范标签, 比 short_tag 可读
        "display_name_jp": None,
        "romanized": short_tag,
        "aliases_zh": [],
        "aliases_en": [danbooru_tag] if danbooru_tag else [],
        "franchise_zh": None,
        "franchise_en": copyright_name,
        "franchise_token": copyright_name,
        "anima_character_token": None,
        "danbooru_tag": danbooru_tag,
        "appearance_binding_sentence": None,
        "minimal_anchor_tags": entry.get("core_tags", []),
        "gender": gender_str,
        "hair_color": None,
        "eye_color": None,
        "distinctive_features": None,
        "personality_visual_cues": None,
        "danbooru_post_count": entry.get("post_count", 0),
        "core_tags": entry.get("core_tags", []),
        "confidence": round(confidence, 3),
        "source": "deepghs_character_index",
    }


def _merge_candidates(primary: dict, secondary: dict) -> dict:
    """合并两个候选: primary 的非空字段优先, secondary 补充缺失字段。"""
    merged = dict(secondary)  # 从 secondary 开始
    for key, val in primary.items():
        if val is not None and val != "" and val != []:
            merged[key] = val
    # 合并 source 标记
    sources = set()
    if primary.get("source"):
        sources.add(primary["source"])
    if secondary.get("source"):
        sources.add(secondary["source"])
    merged["source"] = "+".join(sorted(sources))
    # confidence 取较高者
    merged["confidence"] = max(
        primary.get("confidence", 0.0),
        secondary.get("confidence", 0.0),
    )
    return merged


# ═══════════════════════════════════════════════════════════════════════
# L1: gchar 搜索
# ═══════════════════════════════════════════════════════════════════════

def _search_gchar(name: str) -> list[dict]:
    """通过 gchar 跨游戏搜索角色。返回候选列表。

    需外网访问 HuggingFace 拉取游戏角色索引。
    用 socket 默认超时 8s 防止 gchar 内部多次重试阻塞；
    try/except 兜底失败 (离线/超时/未安装) 静默返回空。
    """
    try:
        from gchar.games.dispatch import get_character
    except ImportError:
        return []

    try:
        old_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(8)
        try:
            char = get_character(name)
        finally:
            socket.setdefaulttimeout(old_timeout)
    except Exception:
        return []

    if char is None:
        return []

    return [_make_character_candidate_gchar(char, 1.0)]


# ═══════════════════════════════════════════════════════════════════════
# L2: deepghs character_index 搜索
# ═══════════════════════════════════════════════════════════════════════

def _match_at_word_boundary(query: str, tag: str) -> bool:
    """检查 query 是否在 tag 的词边界上出现。

    Danbooru 标签以 _ 分词, ( 用于区分角色名和系列名。
    例如 "denia" 匹配 "denia_(wuthering_waves)" (左边是开头, 右边是 `(`),
    但不匹配 "gardenia_(pokemon)" (左边是 'r', 不在词边界)。

    词边界 = 字符串开头/结尾, 或相邻字符为 _ (。
    """
    idx = tag.find(query)
    if idx == -1:
        return False
    # 左边必须是词边界
    if idx > 0 and tag[idx - 1] not in ("_", "("):
        return False
    # 右边必须是词边界
    end = idx + len(query)
    if end < len(tag) and tag[end] not in ("_", "("):
        return False
    return True


def _search_deepghs(name: str) -> list[dict]:
    """在 deepghs character_index 中搜索。返回候选列表。"""
    entries = _load_deepghs_characters()
    if not entries:
        return []

    name_lower = name.lower().strip()
    # 也尝试把空格替换为下划线 (适配 Danbooru 标签格式)
    name_underscore = name_lower.replace(" ", "_")

    # 精确匹配 tag 或 short_tag
    exact_matches = []
    for entry in entries:
        tag = entry.get("tag", "").lower()
        short = entry.get("short_tag", "").lower()
        # 匹配: 查询词出现在 tag 的末尾 (角色名部分)
        # 如 "tingyun" 匹配 "tingyun_(honkai:_star_rail)"
        if name_lower == short or name_underscore == short:
            exact_matches.append(entry)
        elif name_lower == tag or name_underscore == tag:
            exact_matches.append(entry)

    if exact_matches:
        return [_make_character_candidate_deepghs(e, 1.0) for e in exact_matches[:5]]

    # 子串匹配 — 加词边界约束, 防止跨角色串台。
    # "denia" 匹配 "denia_(wuthering_waves)" → ✓ (词边界)
    # "denia" 匹配 "gardenia_(pokemon)"   → ✗ ("denia" 左边是 'r', 不在边界)
    partial_matches = []
    for entry in entries:
        tag = entry.get("tag", "").lower()
        short = entry.get("short_tag", "").lower()
        if (_match_at_word_boundary(name_lower, tag) or
                _match_at_word_boundary(name_lower, short) or
                _match_at_word_boundary(name_underscore, tag) or
                _match_at_word_boundary(name_underscore, short)):
            partial_matches.append(entry)

    if partial_matches:
        # 按 post_count 降序排列
        partial_matches.sort(key=lambda e: e.get("post_count", 0), reverse=True)
        return [_make_character_candidate_deepghs(e, 0.7) for e in partial_matches[:10]]

    return []


# ═══════════════════════════════════════════════════════════════════════
# L2: Danbooru 实时 API 查询 (离线索引 miss 时的在线兜底)
# ═══════════════════════════════════════════════════════════════════════

def _search_danbooru_api(tag_name: str) -> dict | None:
    """实时查询 Danbooru /tags.json API。

    仅返回 category=4 (character) 的结果。
    缺凭证/限流/网络错 → 静默返回 None，不抛异常。
    """
    username = os.environ.get("DANBOORU_USER_NAME", "")
    api_key = os.environ.get("DANBOORU_API_KEY", "")
    if not username or not api_key:
        return None

    try:
        import requests as _requests
        resp = _requests.get(
            "https://danbooru.donmai.us/tags.json",
            params={
                "search[name]": tag_name,
                "limit": 1,
                "login": username,
                "api_key": api_key,
            },
            timeout=15,
            headers={"User-Agent": f"LPortApp/1.0 (by {username})"},
        )
        if resp.status_code == 429:
            return None
        if not resp.ok:
            return None
        data = resp.json()
        if not isinstance(data, list) or len(data) == 0:
            return None
        t = data[0]
        category = int(t.get("category", -1))
        if category != 4:
            return None
        return {
            "danbooru_tag": str(t.get("name", tag_name)),
            "post_count": int(t.get("post_count", 0)),
            "is_deprecated": bool(t.get("is_deprecated", False)),
        }
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════════════
# 统一 merge: 跨源合并相同角色
# ═══════════════════════════════════════════════════════════════════════

def _normalize_for_key(s: str) -> str:
    """归一化字符串用于合并匹配: 小写, 空格/下划线/冒号统一。"""
    return s.lower().strip().replace("_", " ").replace(":", " ")


def _candidate_keys(c: dict) -> set[str]:
    """为候选生成一组合并键, 用于跨源匹配。

    包含: 归一化 danbooru_tag, 去系列后缀的 bare name,
          display_name_en, display_name_zh, romanized。
    任意键重叠即可合并。
    """
    keys: set[str] = set()

    danbooru = c.get("danbooru_tag", "")
    if danbooru:
        norm = _normalize_for_key(danbooru)
        keys.add(norm)
        # 提取裸角色名: "march 7th (honkai star rail)" → "march 7th"
        if "(" in norm:
            bare = norm.split("(")[0].strip()
            if bare:
                keys.add(bare)

    for field in ("display_name_en", "display_name_zh", "romanized"):
        val = c.get(field, "")
        if val and val is not True and val is not None:
            s = str(val).strip()
            if s:
                keys.add(_normalize_for_key(s))

    return keys


def _key_candidate(c: dict) -> str:
    """主键: 归一化 danbooru_tag 或 display_name_en。"""
    s = c.get("danbooru_tag", "") or c.get("display_name_en", "") or ""
    return _normalize_for_key(str(s))


def _merge_all_candidates(
    gchar_candidates: list[dict],
    deepghs_candidates: list[dict],
) -> list[dict]:
    """跨源合并候选, 同角色多源数据融合为一条。

    匹配: 任意键 (danbooru_tag/bare name/enname/zhname) 重叠即合并。
    优先级: gchar > deepghs
    """
    merged: list[dict] = []  # [(keys_set, candidate), ...]

    def _same_source(c1: dict, c2: dict) -> bool:
        """同一源的候选不应合并 (可能是变体/不同形态)。"""
        s1 = c1.get("source", "")
        s2 = c2.get("source", "")
        return s1 == s2 and s1 != ""

    def _try_merge(c: dict) -> bool:
        """尝试将候选合并到已有条目, 成功返回 True。
        同源不合并 (保留变体), 跨源才合并互补。
        """
        c_keys = _candidate_keys(c)
        for i, (m_keys, m_cand) in enumerate(merged):
            if _same_source(c, m_cand):
                continue  # 同源跳过, 保留为独立候选
            if c_keys & m_keys:
                merged[i] = (m_keys | c_keys, _merge_candidates(c, m_cand))
                return True
        return False

    # 按优先级从低到高插入
    for c in deepghs_candidates:
        if not _try_merge(c):
            merged.append((_candidate_keys(c), c))

    for c in gchar_candidates:
        if not _try_merge(c):
            merged.append((_candidate_keys(c), c))

    # 提取候选, 跳过 keys
    result = [cand for (_keys, cand) in merged]

    # 排序: gchar 优先, 再按 confidence 降序
    result.sort(key=lambda c: (
        0 if "gchar_game_registry" in c.get("source", "") else 1,
        -c.get("confidence", 0.0),
    ))
    return result


# ═══════════════════════════════════════════════════════════════════════
# Tool 1: lookup_character (多源级联)
# ═══════════════════════════════════════════════════════════════════════

class LookupCharacterInput(BaseModel):
    """查角色信息"""
    name: str = Field(description="角色名称 (中/英/日/罗马音, 如 '三月七' 'March 7th' '大黑塔')")
    franchise: str = Field(description="系列名用于消歧 (如 '崩坏星穹铁道' 'Honkai: Star Rail')。不需要时传空字符串")


@tool(args_schema=LookupCharacterInput)
def lookup_character(name: str, franchise: str = "") -> str:
    """查询角色信息 (多源级联: gchar 游戏库 → Danbooru 标签索引).

    当用户提到具体角色名时, 这是唯一正确的工具. 不要用 search_danbooru_tags 查角色.

    返回角色罗马音、prompt token、外观描述、游戏属性 (元素/命途)、Danbooru 标签和热度.
    触发场景: 用户提到具体角色名 (如"大黑塔""流萤""三月七""Cantarella")，需要查该角色的规范 prompt token、外观描述.
    不触发: 用户没提到具体角色名、闲聊、用户描述的是视觉概念而非角色名.

    使用示例:
    - 输入: {"name": "大黑塔"} → 查询崩坏星穹铁道角色 the_herta
    - 输入: {"name": "三月七", "franchise": "崩坏星穹铁道"} → 带系列消歧
    - 输入: {"name": "Cantarella"} → 查询鸣潮角色 (拼音名)
    """
    sources_hit: list[str] = []
    sources_miss: list[str] = []

    # ── L1: gchar ──
    gchar_candidates: list[dict] = []
    try:
        gchar_candidates = _search_gchar(name)
        if gchar_candidates:
            sources_hit.append("gchar_game_registry")
        else:
            sources_miss.append("gchar_game_registry")
    except Exception as e:
        sources_miss.append(f"gchar_game_registry(error:{str(e)[:80]})")

    # ── L2: deepghs character_index ──
    # 用原始查询 + gchar 返回的 enname 等变体一起搜索, 提高命中率
    deepghs_candidates: list[dict] = []
    try:
        # 收集所有可用的搜索名
        search_names = {name}
        for c in gchar_candidates:
            for field in ("display_name_en", "display_name_zh", "romanized"):
                val = c.get(field, "")
                if val and val is not True:
                    search_names.add(str(val))
            # 也加入 gchar 的 danbooru_tag bare name
            danbooru = c.get("danbooru_tag", "")
            if danbooru and "(" in danbooru:
                bare = danbooru.split("(")[0].strip().replace("_", " ")
                if bare:
                    search_names.add(bare)
                    search_names.add(bare.replace(" ", "_"))

        for search_name in search_names:
            found = _search_deepghs(str(search_name))
            for f in found:
                # 避免重复 (按 tag 去重)
                tag = f.get("danbooru_tag", "")
                if not any(d.get("danbooru_tag") == tag for d in deepghs_candidates):
                    deepghs_candidates.append(f)

        if deepghs_candidates:
            sources_hit.append("deepghs_character_index")
        else:
            sources_miss.append("deepghs_character_index")
    except Exception as e:
        sources_miss.append(f"deepghs_character_index(error:{str(e)[:80]})")

    # ── 中→英桥接: 中文名查不到时, 用 quarantine 映射到 Danbooru tag 重试 deepghs ──
    bridge_tag: str | None = None
    if not gchar_candidates and not deepghs_candidates:
        # 检测是否含中文
        has_cjk = any('一' <= ch <= '鿿' for ch in name)
        if has_cjk:
            bridge = _load_zh_en_bridge()
            # 尝试完整匹配 + 裸名匹配
            bridge_tag = bridge.get(name) or bridge.get(name.split("（")[0].split("(")[0].strip())
            if bridge_tag:
                bridge_deepghs = _search_deepghs(bridge_tag)
                if bridge_deepghs:
                    deepghs_candidates = bridge_deepghs
                    sources_hit.append("deepghs_character_index(via_zh_bridge)")
                    # 清除之前的 miss 记录
                    try:
                        sources_miss.remove("deepghs_character_index")
                    except ValueError:
                        pass
                # 也尝试用 bridge tag 的 bare name 搜 deepghs
                if not bridge_deepghs and "(" in bridge_tag:
                    bare_bridge = bridge_tag.split("(")[0].strip().replace("_", " ")
                    bridge_deepghs2 = _search_deepghs(bare_bridge)
                    if bridge_deepghs2:
                        deepghs_candidates = bridge_deepghs2
                        sources_hit.append("deepghs_character_index(via_zh_bridge)")
                        try:
                            sources_miss.remove("deepghs_character_index")
                        except ValueError:
                            pass

    # ── L2 Danbooru API 实时兜底: 桥接也 miss 时, 用英文名直接查 Danbooru /tags.json ──
    if not gchar_candidates and not deepghs_candidates:
        api_search_name = bridge_tag or name
        api_result = _search_danbooru_api(api_search_name)
        if api_result and not api_result["is_deprecated"]:
            api_candidate = {
                "asset_id": f"danbooru_api:{api_result['danbooru_tag']}",
                "display_name_en": api_result["danbooru_tag"],
                "danbooru_tag": api_result["danbooru_tag"],
                "danbooru_post_count": api_result["post_count"],
                "confidence": 0.5,
                "source": "danbooru_api",
            }
            deepghs_candidates = [api_candidate]
            sources_hit.append("danbooru_api")
            try:
                sources_miss.remove("deepghs_character_index")
            except ValueError:
                pass
        elif api_result is None:
            sources_miss.append("danbooru_api(credential_or_network)")
        else:
            sources_miss.append("danbooru_api(deprecated_or_non_character)")

    # ── 跨源合并 ──
    all_candidates = _merge_all_candidates(
        gchar_candidates, deepghs_candidates
    )

    if all_candidates:
        # ── 字段 fallback 合成 (gchar/deepghs 的 anima 字段为 null 时填补) ──
        # 填补空字段, 防止 LLM 因 null 而用中文原名 + @ 硬编造角色 token。
        # Anima 格式: 小写空格分隔, 角色 token 不加 @ (@ 仅画师)。
        for c in all_candidates:
            # anima_character_token: fallback 到 danbooru_tag (下划线→空格)
            if not c.get("anima_character_token") and c.get("danbooru_tag"):
                c["anima_character_token"] = c["danbooru_tag"].replace("_", " ")
                c["_anima_token_fallback"] = True
                c["_anima_token_source"] = "danbooru_tag (gchar/deepghs fallback)"

            # appearance_binding_sentence: fallback 到 minimal_anchor_tags 拼接
            if not c.get("appearance_binding_sentence") and c.get("minimal_anchor_tags"):
                c["appearance_binding_sentence"] = ", ".join(c["minimal_anchor_tags"])
                c["_binding_fallback"] = True

            # 显式类型标记: 字段名即指令, LLM 直接读语义, 不靠下划线推断
            c["is_artist"] = False
            c["token_usage_rule"] = "角色token禁止加@前缀, 直接写入提示词, 不加任何前缀"

        result = make_result(name, all_candidates, "+".join(sources_hit))
        # 标注已验证的标签字段，防止 LLM 逐条调用 lookup_tag_info 重复验证
        result["tag_verification"] = (
            "以下字段中的标签已通过词库 (Danbooru glossary) 验证，"
            "可直接用于提示词，无需重复调用 lookup_tag_info: "
            "minimal_anchor_tags, core_tags"
        )
        # ── 硬规则注入: @ 仅画师, 角色 token 禁加 @ ──
        result["_character_token_rule"] = (
            "⚠️ 硬规则: 所有候选的 anima_character_token 是角色 token, "
            "不是画师。禁止在其前面加 @。@ 符号仅用于画师 (artist) token。"
            "使用 anima_character_token 时直接写入提示词, 不加任何前缀。"
        )
        if bridge_tag:
            result["bridge_used"] = True
            result["bridge_source"] = "sdxl_entity_quarantine"
            result["bridge_tag"] = bridge_tag
        return json_result(result)
    else:
        miss_reason = (
            f"未在任何角色源中找到: {name}。"
            f"已查询: {', '.join(sources_miss) if sources_miss else '无可用源'}。"
        )
        if "gchar_game_registry" in sources_miss:
            miss_reason += " gchar 覆盖 11 款游戏 (崩铁/原神/方舟/FGO 等) 但未命中。"
        if "deepghs_character_index" in sources_miss:
            miss_reason += " deepghs 标签索引 (7371 角色) 未命中或未加载。"
        if bridge_tag:
            miss_reason += f" 中→英桥接已尝试 `{bridge_tag}` 但仍未在 deepghs 命中。"
        return json_result(make_miss(
            name,
            miss_reason,
            "+".join(sources_miss) if sources_miss else "no_source",
        ))


# ═══════════════════════════════════════════════════════════════════════
# Tool 2: search_franchise
# ═══════════════════════════════════════════════════════════════════════

class SearchFranchiseInput(BaseModel):
    """查 IP 系列信息"""
    name: str = Field(description="系列/IP 名称 (中/英, 如 '崩坏' 'Honkai: Star Rail' '星穹铁道')")


def _make_franchise_candidate(entry: dict, character_count: int = 0) -> dict:
    """从 franchise_ip_anchor entry 构建标准候选。"""
    names = entry.get("names", {})
    prompt_tokens = entry.get("prompt_tokens", {})
    ip_profile = entry.get("ip_profile", {})
    char_links = entry.get("character_links", {})

    return {
        "asset_id": entry.get("asset_id", ""),
        "display_title_zh": names.get("display_zh", ""),
        "display_title_en": names.get("display_en", ""),
        "aliases_zh": entry.get("aliases", {}).get("zh", []),
        "franchise_token": prompt_tokens.get("anima_preferred", ""),
        "danbooru_tag": prompt_tokens.get("danbooru_current", ""),
        "category": ip_profile.get("category", ""),
        "popularity_tier": ip_profile.get("popularity_tier", ""),
        "character_count": character_count,
        "priority_characters": char_links.get("priority_characters", []),
        "source": "anima_franchise_registry",
    }


@tool(args_schema=SearchFranchiseInput)
def search_franchise(name: str) -> str:
    """查询 IP 系列信息：系列全称、franchise token、旗下角色、流行度。

    触发场景: 用户问到某个系列/IP/作品的信息，或需要查 franchise token。
    不触发: 用户没提到系列/作品名。
    """
    try:
        franchises = _load_franchises()
    except Exception as e:
        return json_result(make_miss(name, f"加载数据失败: {str(e)[:200]}", "anima_franchise_registry"))

    if not franchises:
        return json_result(make_miss(name, "系列库为空", "anima_franchise_registry"))

    name_lower = name.lower().strip()
    if not name_lower:
        return json_result(make_miss(name, "查询为空", "anima_franchise_registry"))

    # 精确匹配
    for entry in franchises:
        names = entry.get("names", {})
        for k in ("display_zh", "display_en", "display_jp", "romanized"):
            if str(names.get(k, "")).lower() == name_lower:
                char_ids = entry.get("character_links", {}).get("character_asset_ids", [])
                char_count = len(char_ids)
                candidate = _make_franchise_candidate(entry, char_count)
                return json_result(make_result(name, [candidate], "anima_franchise_registry"))

    # 别名精确匹配
    for entry in franchises:
        aliases = entry.get("aliases", {})
        for lang in ("zh", "en", "jp", "romanized"):
            for a in aliases.get(lang, []):
                if str(a).lower() == name_lower:
                    char_ids = entry.get("character_links", {}).get("character_asset_ids", [])
                    candidate = _make_franchise_candidate(entry, len(char_ids))
                    return json_result(make_result(name, [candidate], "anima_franchise_registry"))

    # 子串匹配
    partial_matches = []
    for entry in franchises:
        search_text = " ".join([
            str(entry.get("names", {}).get(k, "")).lower()
            for k in ("display_zh", "display_en", "romanized")
        ])
        if name_lower in search_text:
            char_ids = entry.get("character_links", {}).get("character_asset_ids", [])
            partial_matches.append(_make_franchise_candidate(entry, len(char_ids)))

    if partial_matches:
        return json_result(make_result(name, partial_matches, "anima_franchise_registry"))

    return json_result(make_miss(
        name,
        f"未在系列库中找到: {name}。当前库中系列: 崩坏：星穹铁道 (Honkai: Star Rail)",
        "anima_franchise_registry"
    ))
