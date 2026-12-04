"""
Danbooru API 客户端 — 第一方只读抓取。

红线:
  - 此模块是 L-Port 与 Danbooru API 的唯一通信层
  - API 凭证通过环境变量注入，不写死在代码中
  - 法务未放行时使用 MockFixtures，不发真实请求
  - LLM 不得调用此模块的任何函数

环境变量:
  DANBOORU_USER_NAME  — Danbooru 用户名
  DANBOORU_API_KEY    — Danbooru API key
  DANBOORU_MOCK_MODE  — 若设为 "true"，使用 mock fixtures 替代真实 API

Usage:
  from sdxl_assets.glossary_etl.sources.danbooru_client import (
      DanbooruClient, MockDanbooruClient, get_client
  )
  client = get_client()
  tag_info = client.get_tag("mary_janes")
"""

from __future__ import annotations

import json
import os
import time
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ── Data types ──────────────────────────────────────────────────────────────

@dataclass
class DanbooruTagInfo:
    """/tags.json 单条返回 + /wiki_pages.json 合并后的 reference tag 数据"""
    en: str
    canonical_en: str
    is_deprecated: bool = False
    deprecated_to: Optional[str] = None
    post_count: int = 0
    danbooru_category: str = "unknown"   # general|artist|copyright|character|meta
    danbooru_rating: str = "unknown"     # safe|sensitive|questionable|explicit
    wiki_exists: bool = False
    wiki_body: Optional[str] = None       # 仅存于 reference_store，不进入发行物
    wiki_grounding_level: str = "none"    # full_wiki|stub|redirect_only|none
    other_names: list[str] = field(default_factory=list)
    other_names_zh_candidates: list[str] = field(default_factory=list)
    incoming_aliases: list[str] = field(default_factory=list)
    outgoing_alias_target: Optional[str] = None


@dataclass
class DanbooruImplicationInfo:
    """tag_implications 查询结果"""
    en: str
    implication_parents: list[str] = field(default_factory=list)
    implication_children: list[str] = field(default_factory=list)


@dataclass
class DanbooruRelatedInfo:
    """related_tags 查询结果"""
    en: str
    related: list[tuple[str, float, float]] = field(default_factory=list)
    # [(neighbor_tag, frequency, cosine_similarity), ...]


# ── Abstract base ───────────────────────────────────────────────────────────

class DanbooruClient(ABC):
    """Danbooru API 客户端抽象基类"""

    @abstractmethod
    def get_tag(self, tag_name: str) -> Optional[DanbooruTagInfo]:
        """查询单个 tag 的完整信息 (tags + wiki)"""
        ...

    @abstractmethod
    def get_tags_batch(self, tag_names: list[str]) -> dict[str, DanbooruTagInfo]:
        """批量查询 tags。返回 {tag_name: DanbooruTagInfo}，未找到的 key 不存在"""
        ...

    @abstractmethod
    def get_aliases(self, tag_name: str) -> tuple[list[str], Optional[str]]:
        """返回 (incoming_aliases, outgoing_alias_target)"""
        ...

    @abstractmethod
    def get_implications(self, tag_name: str) -> DanbooruImplicationInfo:
        """查询 implication 关系"""
        ...

    @abstractmethod
    def get_related(self, tag_name: str, limit: int = 50) -> DanbooruRelatedInfo:
        """查询 related_tags"""
        ...


# ── Real client (需法务放行 + 凭证) ─────────────────────────────────────────

class RealDanbooruClient(DanbooruClient):
    """通过 HTTPS 访问 Danbooru API 的真实客户端。

    仅在法务放行 + DANBOORU_USER_NAME/DANBOORU_API_KEY 均配置时使用。
    """

    BASE = "https://danbooru.donmai.us"

    def __init__(self, username: str, api_key: str):
        import requests
        self._username = username
        self._api_key = api_key
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": f"LPortGlossaryETL/1.0 (by {username})",
            "Accept": "application/json",
        })
        self._auth = {"login": username, "api_key": api_key}

    def _get(self, endpoint: str, params: dict) -> dict | list | None:
        import requests as req
        params.update(self._auth)
        for attempt in range(3):
            try:
                resp = self._session.get(
                    f"{self.BASE}{endpoint}",
                    params=params,
                    timeout=30,
                )
                if resp.status_code == 429:
                    time.sleep(180)
                    continue
                if resp.status_code == 404:
                    return None
                resp.raise_for_status()
                return resp.json()
            except req.RequestException:
                if attempt < 2:
                    time.sleep(2 ** attempt)
        return None

    def get_tag(self, tag_name: str) -> Optional[DanbooruTagInfo]:
        # Step 1: /tags.json
        tag_data = self._get("/tags.json", {"search[name]": tag_name, "limit": 1})
        if not tag_data or not isinstance(tag_data, list) or len(tag_data) == 0:
            return None
        t = tag_data[0]

        info = DanbooruTagInfo(
            en=tag_name,
            canonical_en=t.get("name", tag_name),
            is_deprecated=t.get("is_deprecated", False),
            post_count=int(t.get("post_count", 0)),
            danbooru_category={
                0: "general", 1: "artist", 3: "copyright",
                4: "character", 5: "meta",
            }.get(t.get("category"), "unknown"),
            danbooru_rating={
                "s": "safe", "q": "questionable", "e": "explicit",
            }.get(str(t.get("rating", "")).lower() if t.get("rating") else "", "unknown"),
        )

        # Step 2: /wiki_pages.json
        wiki_data = self._get("/wiki_pages.json", {"search[title]": info.canonical_en, "limit": 1})
        if wiki_data and isinstance(wiki_data, list) and len(wiki_data) > 0:
            w = wiki_data[0]
            info.wiki_exists = True
            info.wiki_body = w.get("body", "")
            info.other_names = self._parse_other_names(w.get("other_names", []))
            info.other_names_zh_candidates = self._extract_zh_candidates(info.other_names)
            # Determine grounding level
            body = info.wiki_body or ""
            if len(body) < 100:
                info.wiki_grounding_level = "stub"
            elif body.startswith("#redirect") or "[redirect" in body.lower():
                info.wiki_grounding_level = "redirect_only"
            else:
                info.wiki_grounding_level = "full_wiki"

        return info

    def get_tags_batch(self, tag_names: list[str]) -> dict[str, DanbooruTagInfo]:
        result = {}
        for name in tag_names:
            info = self.get_tag(name)
            if info:
                result[name] = info
            time.sleep(1.0 + random.random())  # 频率控制
        return result

    def get_aliases(self, tag_name: str) -> tuple[list[str], Optional[str]]:
        data = self._get("/tag_aliases.json", {"search[name]": tag_name, "limit": 1})
        if data and isinstance(data, list) and len(data) > 0:
            a = data[0]
            incoming = []
            outgoing = a.get("consequent_name") if a.get("antecedent_name") == tag_name else None
            return incoming, outgoing

        # 反向查: tag_name 可能是 antecedent (指向其他 tag)
        data2 = self._get("/tag_aliases.json", {
            "search[antecedent_name]": tag_name, "limit": 1,
        })
        if data2 and isinstance(data2, list) and len(data2) > 0:
            return [], data2[0].get("consequent_name")
        return [], None

    def get_implications(self, tag_name: str) -> DanbooruImplicationInfo:
        info = DanbooruImplicationInfo(en=tag_name)
        # Parents: tag_name is antecedent
        parents = self._get("/tag_implications.json", {
            "search[antecedent_name]": tag_name, "limit": 100,
        })
        if parents and isinstance(parents, list):
            info.implication_parents = [
                p.get("consequent_name", "") for p in parents if p.get("consequent_name")
            ]
        # Children: tag_name is consequent
        children = self._get("/tag_implications.json", {
            "search[consequent_name]": tag_name, "limit": 100,
        })
        if children and isinstance(children, list):
            info.implication_children = [
                c.get("antecedent_name", "") for c in children if c.get("antecedent_name")
            ]
        return info

    def get_related(self, tag_name: str, limit: int = 50) -> DanbooruRelatedInfo:
        info = DanbooruRelatedInfo(en=tag_name)
        data = self._get("/related_tag.json", {"query": tag_name})
        if not data:
            return info
        related_tags = data.get("related_tags", []) if isinstance(data, dict) else []
        if isinstance(data, list):
            related_tags = data
        for item in related_tags[:limit]:
            if isinstance(item, dict):
                name = item.get("tag", {}).get("name") if isinstance(item.get("tag"), dict) else item.get("name", "")
                freq = float(item.get("frequency", 0))
                cos = float(item.get("cosine_similarity", 0))
                if name:
                    info.related.append((name, freq, cos))
        return info

    @staticmethod
    def _parse_other_names(raw) -> list[str]:
        if isinstance(raw, list):
            return [str(x) for x in raw if x]
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
                return [str(x) for x in parsed if x] if isinstance(parsed, list) else [raw]
            except Exception:
                return [raw] if raw.strip() else []
        return []

    @staticmethod
    def _extract_zh_candidates(other_names: list[str]) -> list[str]:
        """确定性中文提取 — 等价于调查报告中的 extract_chinese_from_other_names"""
        import re
        hanzi = re.compile(
            r"[一-鿿㐀-䶿\U00020000-\U0002a6df"
            r"\U0002a700-\U0002ceaf豈-﫿]"
        )
        allowed = re.compile(
            r"[\s·・•\-—–,，.。、：:；;！!？?「」『』【】《》〈〉“”‘’（）()　]"
        )
        results = []
        for name in other_names:
            if not isinstance(name, str):
                continue
            if len(hanzi.findall(name)) < 2:
                continue
            residual = allowed.sub("", hanzi.sub("", name))
            if len(residual) == 0:
                results.append(name.strip())
        return results


# ── Mock client (法务未放行时使用) ──────────────────────────────────────────

class MockDanbooruClient(DanbooruClient):
    """Mock 客户端 — 用 fixtures 目录中的 JSON 文件替代真实 API。

    Fixtures 目录结构:
      fixtures/
        tags/{tag_name}.json           — /tags.json 返回
        wiki/{tag_name}.json           — /wiki_pages.json 返回
        aliases/{tag_name}.json        — /tag_aliases.json 返回
        implications/{tag_name}.json   — /tag_implications.json 返回
        related/{tag_name}.json        — /related_tag.json 返回
    """

    def __init__(self, fixtures_dir: Optional[Path] = None):
        if fixtures_dir is None:
            fixtures_dir = Path(__file__).resolve().parent.parent / "fixtures"
        self._dir = Path(fixtures_dir)

    def _read_json(self, subdir: str, tag_name: str) -> Optional[dict | list]:
        safe_name = tag_name.replace("/", "_").replace("\\", "_")
        path = self._dir / subdir / f"{safe_name}.json"
        if not path.exists():
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_tag(self, tag_name: str) -> Optional[DanbooruTagInfo]:
        tag_data = self._read_json("tags", tag_name)
        if not tag_data:
            return None
        if isinstance(tag_data, list):
            t = tag_data[0] if tag_data else {}
        else:
            t = tag_data

        info = DanbooruTagInfo(
            en=tag_name,
            canonical_en=t.get("name", tag_name),
            is_deprecated=t.get("is_deprecated", False),
            post_count=int(t.get("post_count", 0)),
            danbooru_category={
                0: "general", 1: "artist", 3: "copyright",
                4: "character", 5: "meta",
            }.get(t.get("category"), "unknown"),
            danbooru_rating={
                "s": "safe", "q": "questionable", "e": "explicit",
            }.get(str(t.get("rating", "")).lower() if t.get("rating") else "", "unknown"),
        )

        wiki_data = self._read_json("wiki", info.canonical_en)
        if wiki_data:
            w = wiki_data if isinstance(wiki_data, dict) else (wiki_data[0] if isinstance(wiki_data, list) and wiki_data else {})
            if w:
                info.wiki_exists = True
                info.wiki_body = w.get("body", "")
                info.other_names = self._parse_other_names(w.get("other_names", []))
                info.other_names_zh_candidates = RealDanbooruClient._extract_zh_candidates(info.other_names)
                body = info.wiki_body or ""
                if len(body) < 100:
                    info.wiki_grounding_level = "stub"
                elif body.startswith("#redirect") or "[redirect" in body.lower():
                    info.wiki_grounding_level = "redirect_only"
                else:
                    info.wiki_grounding_level = "full_wiki"

        return info

    def get_tags_batch(self, tag_names: list[str]) -> dict[str, DanbooruTagInfo]:
        result = {}
        for name in tag_names:
            info = self.get_tag(name)
            if info:
                result[name] = info
        return result

    def get_aliases(self, tag_name: str) -> tuple[list[str], Optional[str]]:
        data = self._read_json("aliases", tag_name)
        if not data:
            return [], None
        if isinstance(data, list) and data:
            a = data[0]
            return [], a.get("consequent_name")
        return [], None

    def get_implications(self, tag_name: str) -> DanbooruImplicationInfo:
        info = DanbooruImplicationInfo(en=tag_name)
        data = self._read_json("implications", tag_name)
        if data:
            info.implication_parents = data.get("parents", [])
            info.implication_children = data.get("children", [])
        return info

    def get_related(self, tag_name: str, limit: int = 50) -> DanbooruRelatedInfo:
        info = DanbooruRelatedInfo(en=tag_name)
        data = self._read_json("related", tag_name)
        if data:
            items = data.get("related_tags", data) if isinstance(data, dict) else data
            if isinstance(items, list):
                for item in items[:limit]:
                    if isinstance(item, dict):
                        name = item.get("tag", {}).get("name") if isinstance(item.get("tag"), dict) else item.get("name", "")
                        freq = float(item.get("frequency", 0))
                        cos = float(item.get("cosine_similarity", 0))
                        if name:
                            info.related.append((name, freq, cos))
                    elif isinstance(item, list) and len(item) >= 2:
                        info.related.append((str(item[0]), float(item[1]), 0.0))
        return info

    @staticmethod
    def _parse_other_names(raw) -> list[str]:
        return RealDanbooruClient._parse_other_names(raw)

    def ensure_fixture_dirs(self):
        """创建 fixtures 子目录结构"""
        for sub in ["tags", "wiki", "aliases", "implications", "related"]:
            (self._dir / sub).mkdir(parents=True, exist_ok=True)


# ── Factory ─────────────────────────────────────────────────────────────────

def get_client(fixtures_dir: Optional[Path] = None) -> DanbooruClient:
    """
    根据环境变量返回合适的客户端:
      - DANBOORU_MOCK_MODE=true → MockDanbooruClient
      - DANBOORU_USER_NAME + DANBOORU_API_KEY → RealDanbooruClient
      - 否则 → MockDanbooruClient (安全默认)
    """
    mock_mode = os.environ.get("DANBOORU_MOCK_MODE", "").lower() == "true"
    username = os.environ.get("DANBOORU_USER_NAME")
    api_key = os.environ.get("DANBOORU_API_KEY")

    if not mock_mode and username and api_key:
        return RealDanbooruClient(username, api_key)

    if not mock_mode and (not username or not api_key):
        import warnings
        warnings.warn(
            "Danbooru API 凭证未配置，使用 MockDanbooruClient。"
            "法务放行后请设置 DANBOORU_USER_NAME 和 DANBOORU_API_KEY 环境变量。"
        )

    return MockDanbooruClient(fixtures_dir)
