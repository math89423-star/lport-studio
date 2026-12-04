"""ToolRouter — unified verification routing with graceful degradation.

Per SDXL_Translator_Rearchitecture_Plan.md §5.2.2.

Architecture:
  查证请求 → ToolRouter
                ├─ 本地词库 service（永远在，零网络）
                └─ Danbooru API 分支（有网挂上；离线返回 unavailable）

Discipline:
  - NO scattered Danbooru calls in LLM-1/LLM-2 code.  Everything goes through here.
  - External results are marked external_candidate — must pass local verify_canonical.
  - External results never enter high/medium confidence directly.
  - Offline → Danbooru branch returns "unavailable", LLM falls back to local-only.
"""

from __future__ import annotations

import json
import time
import urllib.request
import urllib.parse
from typing import List, Dict, Optional

from .verification_service import GlossaryVerificationService


class ToolRouter:
    """Unified verification routing: local → Danbooru (graceful degradation).

    Usage::

        router = ToolRouter()
        result = router.lookup("white_hair")
        # → {"source": "local", "found": True, "data": {...}}
        # or if tag not found locally:
        # → {"source": "danbooru", "found": True, "data": {...}, "external_candidate": True}
        # or offline:
        # → {"source": "danbooru", "found": False, "error": "unavailable"}
    """

    DANBOORU_BASE = "https://danbooru.donmai.us"
    DANBOORU_RATE = 0.5       # seconds between API calls
    DANBOORU_TIMEOUT = 15     # seconds per request
    USER_AGENT = "L-Port-SDXL-Translator/2.0"

    def __init__(self):
        self._local = GlossaryVerificationService()
        self._last_call: float = 0.0  # rate limiter

    # ── primary API ──────────────────────────────────────────────────

    def lookup(self, tag: str) -> dict:
        """Look up a tag: local first, Danbooru as fallback.

        Returns:
            {
                "source": "local" | "danbooru",
                "found": bool,
                "data": dict | None,         # full tag entry if found
                "external_candidate": bool,   # True if from Danbooru (needs verify_canonical)
                "error": str | None,
            }
        """
        # 1. Local lookup (always first — zero network)
        local = self._local.lookup_tag(tag)
        if local:
            return {
                "source": "local",
                "found": True,
                "data": local,
                "external_candidate": False,
                "error": None,
            }

        # 2. Danbooru fallback (network-dependent)
        danbooru = self._danbooru_tag_info(tag)
        if danbooru and danbooru.get("found"):
            return {
                "source": "danbooru",
                "found": True,
                "data": danbooru.get("data"),
                "external_candidate": True,  # MUST pass local verify_canonical before use
                "error": None,
            }

        return {
            "source": "none",
            "found": False,
            "data": None,
            "external_candidate": False,
            "error": danbooru.get("error", "not found") if danbooru else "not found",
        }

    def verify_exists(self, tag: str) -> dict:
        """Verify tag existence against local + Danbooru.

        Returns:
            {"exists_local": bool, "exists_danbooru": bool | None, "external_candidate": bool}
        """
        local = self._local.verify_canonical(tag)
        if local:
            return {"exists_local": True, "exists_danbooru": None, "external_candidate": False}

        danbooru = self._danbooru_tag_exists(tag)
        if danbooru is True:
            return {"exists_local": False, "exists_danbooru": True, "external_candidate": True}
        elif danbooru is False:
            return {"exists_local": False, "exists_danbooru": False, "external_candidate": False}
        else:
            # None = unavailable (offline or error)
            return {"exists_local": False, "exists_danbooru": None, "external_candidate": False}

    def search_concept(self, concept: str, *, category_hint: str = "",
                       top_k: int = 10, include_external: bool = False) -> List[dict]:
        """Search for tags by concept description.

        Always searches local glossary first.  If include_external=True and
        local results are sparse, also hits Danbooru search API.

        All external results are marked external_candidate=True.
        """
        results = self._local.search_by_concept(concept, category_hint=category_hint, top_k=top_k)

        if results:
            return [{"source": "local", "external_candidate": False, **r} for r in results]

        if not include_external:
            return results

        # Local sparse → try Danbooru
        ext = self._danbooru_search_tags(concept, limit=top_k)
        return [{"source": "danbooru", "external_candidate": True, **r} for r in ext]

    def fetch_wiki(self, tag: str) -> dict:
        """Fetch Danbooru wiki for a tag.

        Returns:
            {"found": bool, "body": str | None, "error": str | None}
        """
        return self._danbooru_wiki(tag)

    def available(self) -> Dict[str, bool]:
        """Check what verification sources are currently available."""
        return {
            "local": True,  # always
            "danbooru": self._danbooru_probe(),
        }

    # ── Danbooru API (private) ────────────────────────────────────────

    def _rate_limit(self):
        """Enforce rate limiting between Danbooru API calls."""
        elapsed = time.time() - self._last_call
        if elapsed < self.DANBOORU_RATE:
            time.sleep(self.DANBOORU_RATE - elapsed)
        self._last_call = time.time()

    def _danbooru_get(self, path: str) -> Optional[dict]:
        """Low-level Danbooru API GET. Returns parsed JSON or None on failure."""
        self._rate_limit()
        url = f"{self.DANBOORU_BASE}{path}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": self.USER_AGENT})
            with urllib.request.urlopen(req, timeout=self.DANBOORU_TIMEOUT) as resp:
                return json.loads(resp.read())
        except Exception:
            return None

    def _danbooru_tag_info(self, tag: str) -> Optional[dict]:
        """Get tag info from Danbooru API."""
        path = f"/tags.json?search[name]={urllib.parse.quote(tag)}&limit=1"
        data = self._danbooru_get(path)
        if data and len(data) > 0:
            info = data[0]
            return {
                "found": True,
                "data": {
                    "en": info.get("name", tag),
                    "category": self._map_danbooru_category(info.get("category", -1)),
                    "post_count": info.get("post_count", 0),
                    "is_deprecated": info.get("is_deprecated", False),
                },
            }
        return {"found": False, "error": None}

    def _danbooru_tag_exists(self, tag: str) -> Optional[bool]:
        """Check if tag exists on Danbooru. Returns None if unavailable."""
        path = f"/tags.json?search[name]={urllib.parse.quote(tag)}&limit=1"
        data = self._danbooru_get(path)
        if data is None:
            return None  # unavailable
        return len(data) > 0

    def _danbooru_search_tags(self, query: str, limit: int = 10) -> List[dict]:
        """Search Danbooru tags by name pattern."""
        path = f"/tags.json?search[name_matches]={urllib.parse.quote(query)}*&search[order]=count&limit={limit}"
        data = self._danbooru_get(path)
        if not data:
            return []
        results = []
        for item in data[:limit]:
            results.append({
                "en": item.get("name", ""),
                "category": self._map_danbooru_category(item.get("category", -1)),
                "post_count": item.get("post_count", 0),
                "score": 0.6,  # external candidate — lower confidence
            })
        return results

    def _danbooru_wiki(self, tag: str) -> dict:
        """Fetch Danbooru wiki page for a tag."""
        path = f"/wiki_pages.json?search[title]={urllib.parse.quote(tag)}&limit=1"
        data = self._danbooru_get(path)
        if data is None:
            return {"found": False, "body": None, "error": "unavailable"}
        if data and len(data) > 0:
            body = data[0].get("body", "")
            return {"found": True, "body": self._clean_wikitext(body), "error": None}
        return {"found": False, "body": None, "error": "no wiki page"}

    def _danbooru_probe(self) -> bool:
        """Quick probe: is Danbooru API reachable?"""
        try:
            url = f"{self.DANBOORU_BASE}/tags.json?search[name]=1girl&limit=1"
            req = urllib.request.Request(url, headers={"User-Agent": self.USER_AGENT})
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status == 200
        except Exception:
            return False

    # ── helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _map_danbooru_category(cat_id: int) -> str:
        """Map Danbooru numeric category to our 11-class taxonomy."""
        _MAP = {
            0: "character",   # general → character (most tags fall here)
            1: "character",   # artist → not used for generation, but character-related
            3: "object",      # copyright → franchise, map to object
            4: "character",   # character
            5: "body",        # meta → body features
        }
        return _MAP.get(cat_id, "other")

    @staticmethod
    def _clean_wikitext(body: str, max_chars: int = 500) -> str:
        """Extract first meaningful definition from Danbooru wikitext."""
        import re
        if not body:
            return ""
        lines = []
        for line in body.split("\n"):
            line = line.strip()
            if not line:
                continue
            # Skip metadata lines
            if any(line.startswith(s) for s in ("h4.", "!", "[section", "{{", "See also:", "Not to be confused")):
                continue
            # Strip wikitext markup
            line = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]|]+)\]\]", r"\1", line)  # [[target|text]] → text
            line = re.sub(r"\{\{[^}]+\}\}", "", line)  # {{template}}
            line = re.sub(r"''+(.*?)''+", r"\1", line)  # '''bold''' → bold
            line = re.sub(r"\[https?://[^\]]+\]", "", line)  # [url]
            cleaned = line.strip()
            if len(cleaned) >= 15:
                lines.append(cleaned)
        result = " ".join(lines)
        return result[:max_chars]
