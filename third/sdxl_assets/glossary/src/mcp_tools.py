"""MCP Tools — standardized LLM-callable glossary verification tools.

Wraps ToolRouter + GlossaryVerificationService as JSON Schema tool definitions
compatible with OpenAI/Anthropic function-calling format.

Per SDXL_Translator_Rearchitecture_Plan.md §5:
  - ToolRouter routes: local service (always on) → Danbooru API (graceful degrade)
  - External results marked external_candidate → must pass verify_canonical
  - No content moderation (§0.5)
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

# ═══════════════════════════════════════════════════════════════════════
# Tool Definitions (JSON Schema, OpenAI/Anthropic compatible)
# ═══════════════════════════════════════════════════════════════════════

LOOKUP_TAG_TOOL = {
    "type": "function",
    "function": {
        "name": "lookup_tag",
        "description": (
            "Look up a canonical Danbooru tag by its English name. "
            "Returns full tag metadata (zh_gloss, category, subcategory, post_count, etc.) "
            "Verifies against local glossary first, then falls back to Danbooru API. "
            "Use this to confirm a tag exists and get its details before including it in output."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "The English Danbooru tag name to look up (e.g. 'white_hair', 'holding_umbrella').",
                },
            },
            "required": ["tag"],
        },
    },
}

SEARCH_CONCEPT_TOOL = {
    "type": "function",
    "function": {
        "name": "search_by_concept",
        "description": (
            "Search for canonical Danbooru tags matching a visual concept description. "
            "Accepts Chinese, English, or mixed input. Optional category_hint filters "
            "results to a specific category (character/body/clothing/pose/expression/"
            "composition/scene/lighting/object/style/quality). "
            "Use this when you need to translate a free-text concept into real canonical tags."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "concept": {
                    "type": "string",
                    "description": "The visual concept to search for (e.g. '撑伞', 'golden hair', 'rainy night').",
                },
                "category_hint": {
                    "type": "string",
                    "description": "Optional. Filter to a specific tag category.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Max results (default 10, max 20).",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["concept"],
        },
    },
}

VERIFY_CANONICAL_TOOL = {
    "type": "function",
    "function": {
        "name": "verify_canonical",
        "description": (
            "Verify whether one or more English tags exist in the local glossary. "
            "This is the CANONICAL RED LINE (§3.4): every tag entering the final "
            "prompt MUST pass this check. Returns a dict mapping each tag to a boolean. "
            "Use this BEFORE outputting any tag to ensure it is a real Danbooru tag."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of English tag names to verify.",
                },
            },
            "required": ["tags"],
        },
    },
}

FETCH_WIKI_TOOL = {
    "type": "function",
    "function": {
        "name": "fetch_wiki",
        "description": (
            "Fetch the Danbooru wiki definition for a tag. "
            "Returns the first meaningful definition paragraph (cleaned wikitext). "
            "Use this to understand what a tag actually means, especially for "
            "unfamiliar or ambiguous tags (IP/franchise names, rare attributes, etc.). "
            "May return 'unavailable' if offline."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "The English tag name to fetch wiki for.",
                },
            },
            "required": ["tag"],
        },
    },
}

LIST_CATEGORIES_TOOL = {
    "type": "function",
    "function": {
        "name": "list_categories",
        "description": (
            "List all available tag categories in the glossary. "
            "Returns the 11 canonical categories used for dimension-aware recall: "
            "character/body/clothing/pose/expression/composition/scene/lighting/object/style/quality. "
            "Use this to understand which categories exist when filtering search results."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
}

EXPLAIN_TAG_TOOL = {
    "type": "function",
    "function": {
        "name": "explain_tag",
        "description": (
            "Get detailed retrieval trace for a specific tag from the current search results. "
            "Returns: matched_field (which field caused the match), matched_unit (the query text "
            "that triggered the match), source (exact/vector/panoramic), polarity, score, "
            "confidence tier, and category. Use this to understand WHY a tag was retrieved."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "The English tag name to explain.",
                },
            },
            "required": ["tag"],
        },
    },
}

ALL_TOOL_DEFINITIONS = [
    LOOKUP_TAG_TOOL,
    SEARCH_CONCEPT_TOOL,
    VERIFY_CANONICAL_TOOL,
    FETCH_WIKI_TOOL,
    LIST_CATEGORIES_TOOL,
    EXPLAIN_TAG_TOOL,
]


# ═══════════════════════════════════════════════════════════════════════
# Tool Executor
# ═══════════════════════════════════════════════════════════════════════

class MCPToolExecutor:
    """Executes MCP tool calls against ToolRouter + VerificationService.

    Usage::

        executor = MCPToolExecutor()
        result = executor.dispatch("lookup_tag", {"tag": "white_hair"})
        # → '{"found": true, "source": "local", ...}'

        tools = executor.get_tool_definitions()
        # → [OpenAI-format tool schemas]
    """

    def __init__(self):
        from .tool_router import ToolRouter
        from .verification_service import GlossaryVerificationService

        self._router = ToolRouter()
        self._local = GlossaryVerificationService()
        self._last_results: Dict[str, dict] = {}  # cache for explain_tag

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Return all tool definitions for LLM function calling."""
        return list(ALL_TOOL_DEFINITIONS)

    def dispatch(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Execute a tool call. Returns JSON string result."""
        handler = getattr(self, f"_handle_{tool_name}", None)
        if handler is None:
            return json.dumps({"error": f"Unknown tool: {tool_name}"}, ensure_ascii=False)
        try:
            result = handler(arguments)
            if isinstance(result, dict):
                return json.dumps(result, ensure_ascii=False)
            return str(result)
        except Exception as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    def cache_results(self, results: List[dict]):
        """Cache search results for explain_tag lookups."""
        for r in results:
            tag = r.get("en", "")
            if tag:
                self._last_results[tag] = r

    # ── tool handlers ──────────────────────────────────────────────

    def _handle_lookup_tag(self, args: dict) -> dict:
        tag = args.get("tag", "").strip()
        if not tag:
            return {"found": False, "error": "empty tag"}
        result = self._router.lookup(tag)
        if result["found"]:
            data = result.get("data", {})
            return {
                "found": True,
                "source": result["source"],
                "external_candidate": result.get("external_candidate", False),
                "tag": data.get("en", tag),
                "zh_gloss": data.get("zh_gloss", ""),
                "zh_aliases": data.get("zh_aliases", []),
                "category": data.get("category", ""),
                "subcategory": data.get("subcategory", ""),
                "tier": data.get("tier", ""),
                "post_count": data.get("post_count", data.get("rank", 0)),
            }
        return {"found": False, "error": result.get("error", "not found")}

    def _handle_search_by_concept(self, args: dict) -> dict:
        concept = args.get("concept", "").strip()
        if not concept:
            return {"results": [], "total": 0}
        category_hint = args.get("category_hint", "").strip() or None
        top_k = min(args.get("top_k", 10), 20)
        results = self._router.search_concept(
            concept, category_hint=category_hint, top_k=top_k, include_external=True,
        )
        # Cache for explain_tag
        for r in results:
            self._last_results[r.get("en", "")] = r
        return {"results": results, "total": len(results)}

    def _handle_verify_canonical(self, args: dict) -> dict:
        tags = args.get("tags", [])
        if not tags:
            return {"verified": {}}
        verified = {}
        for tag in tags:
            v = self._router.verify_exists(tag)
            verified[tag] = {
                "exists_local": v["exists_local"],
                "exists_danbooru": v["exists_danbooru"],
                "external_candidate": v.get("external_candidate", False),
            }
        return {"verified": verified}

    def _handle_fetch_wiki(self, args: dict) -> dict:
        tag = args.get("tag", "").strip()
        if not tag:
            return {"found": False, "error": "empty tag"}
        return self._router.fetch_wiki(tag)

    def _handle_list_categories(self, args: dict) -> dict:
        cats = self._local.categories()
        return {
            "categories": cats,
            "count": len(cats),
            "dimension_mapping": {
                "character": "character",
                "body": "body",
                "clothing": "clothing",
                "pose": "pose",
                "expression": "expression",
                "composition": "composition",
                "scene": "scene",
                "lighting": "lighting",
                "object": "object",
                "style": "style",
                "quality": "quality",
            },
        }

    def _handle_explain_tag(self, args: dict) -> dict:
        tag = args.get("tag", "").strip()
        if not tag:
            return {"found": False, "error": "empty tag"}
        # Try cached results first
        cached = self._last_results.get(tag, {})
        if cached and cached.get("_explain"):
            explain = cached["_explain"]
            return {
                "found": True,
                "tag": tag,
                "matched_field": explain.get("matched_field", "unknown"),
                "matched_unit": explain.get("matched_unit", ""),
                "source": explain.get("source", "unknown"),
                "source_dimension": explain.get("source_dimension", ""),
                "polarity": explain.get("polarity", "positive"),
                "score": explain.get("score", 0.0),
                "confidence": explain.get("confidence", "low"),
                "category": explain.get("category", ""),
            }
        # Fallback: look up tag and return basic info
        result = self._router.lookup(tag)
        if result["found"]:
            data = result.get("data", {})
            return {
                "found": True,
                "tag": tag,
                "matched_field": "exact (post-hoc lookup)",
                "matched_unit": tag,
                "source": result["source"],
                "source_dimension": "",
                "polarity": "positive",
                "score": 1.0,
                "confidence": "high" if result["source"] == "local" else "medium",
                "category": data.get("category", ""),
            }
        return {"found": False, "error": result.get("error", "not in glossary")}


# ═══════════════════════════════════════════════════════════════════════
# Convenience: LLM-ready tools list
# ═══════════════════════════════════════════════════════════════════════

# Core tools for LLM-1 (classify) and LLM-2 (assemble).
# Empirically, 8B local models handle ≤3 tools reliably; 6 tools cause tool-loop exhaustion.
# fetch_wiki, list_categories, explain_tag are available via subset="full" for debugging.
CORE_TOOL_NAMES = {"verify_canonical", "lookup_tag", "search_by_concept"}


def get_mcp_tools(subset: str = "core") -> List[Dict[str, Any]]:
    """Return MCP tool definitions for LLM function calling.

    Args:
        subset: "core" (3 tools, default — LLM-1 + LLM-2 production),
                "full" (all 6 tools, debugging only)

    Usage in LLM node::

        from ...sdxl_family.glossary.src.mcp_tools import get_mcp_tools, MCPToolExecutor

        tools = get_mcp_tools()  # core 3 for production
        executor = MCPToolExecutor()
        # Pass `tools` to LLM as function definitions
        # On tool call: executor.dispatch(name, args) → result string
    """
    if subset == "full":
        return list(ALL_TOOL_DEFINITIONS)
    return [t for t in ALL_TOOL_DEFINITIONS
            if t["function"]["name"] in CORE_TOOL_NAMES]
