"""LLM tool schema for glossary tag search — OpenAI function-calling format."""

from __future__ import annotations

from typing import Any, Dict, List

from .retriever import search, list_categories, get_category_label, lookup_tag

# ─── OpenAI tool definition ───────────────────────────────────────────

GLOSSARY_TOOL_DEFINITION: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "search_danbooru_tags",
        "description": (
            "Search the Danbooru tag glossary for canonical English tags "
            "matching a given concept, keyword, or visual description. "
            "Use this tool whenever you need to translate a visual concept "
            "(e.g. '金色长发', 'rainy night street', 'fighting pose') into "
            "precise, canonical Danbooru tags that will be correctly understood "
            "by SDXL image generation models. "
            "Returns the top matching tags with relevance scores."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "The concept or keyword to search for. Can be "
                        "Chinese (e.g. '长发'), English (e.g. 'long hair'), "
                        "or a short phrase (e.g. 'rainy night street'). "
                        "Keep queries short and focused — one concept per call."
                    ),
                },
                "categories": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Optional. Filter results to specific tag categories. "
                        "Available categories: "
                        + ", ".join(list_categories())
                        + ". "
                        "Use when you need tags of a specific type (e.g. "
                        "['lighting'] for lighting-related tags)."
                    ),
                },
                "top_k": {
                    "type": "integer",
                    "description": "Max number of results to return (default 10, max 20).",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["query"],
        },
    },
}


# ─── tool executor ─────────────────────────────────────────────────────

def execute_tool(tool_name: str, arguments: Dict[str, Any]) -> str:
    """Execute a glossary tool call and return a JSON string result.

    Args:
        tool_name: Must be ``"search_danbooru_tags"`` or ``"lookup_tag"``.
        arguments: Tool-specific arguments dict.

    Returns:
        JSON-encoded result string.
    """
    import json

    if tool_name == "search_danbooru_tags":
        results = search(
            query=arguments.get("query", ""),
            categories=arguments.get("categories"),
            top_k=min(arguments.get("top_k", 10), 20),
        )
        # Format results for LLM consumption: compact but readable
        formatted = []
        for r in results:
            zh_raw = r.get("zh_aliases") or r.get("zh", [])
            formatted.append({
                "tag": r["en"],
                "zh": r.get("zh_gloss", ", ".join(zh_raw) if isinstance(zh_raw, list) else str(zh_raw)),
                "zh_aliases": zh_raw if isinstance(zh_raw, list) else [zh_raw],
                "synonyms": r.get("synonyms", []),
                "category": get_category_label(r.get("category", "")),
                "subcategory": r.get("subcategory", ""),
                "tier": r.get("tier", ""),
                "score": r.get("score", 0),
            })
        return json.dumps({"results": formatted, "total": len(formatted)}, ensure_ascii=False)

    if tool_name == "lookup_tag":
        result = lookup_tag(arguments.get("tag", ""))
        if result:
            zh_raw = result.get("zh_aliases") or result.get("zh", [])
            return json.dumps({
                "found": True,
                "tag": result["en"],
                "zh": result.get("zh_gloss", ", ".join(zh_raw) if isinstance(zh_raw, list) else str(zh_raw)),
                "category": get_category_label(result.get("category", "")),
                "subcategory": result.get("subcategory", ""),
                "tier": result.get("tier", ""),
            }, ensure_ascii=False)
        return json.dumps({"found": False}, ensure_ascii=False)

    return json.dumps({"error": f"Unknown tool: {tool_name}"})


# ─── additional lookup tool ────────────────────────────────────────────

LOOKUP_TOOL_DEFINITION: Dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "lookup_tag",
        "description": (
            "Verify whether a specific English tag exists in the Danbooru glossary. "
            "Use this to confirm a tag's canonical form before including it in output."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "The English tag to verify (e.g. 'blonde hair').",
                },
            },
            "required": ["tag"],
        },
    },
}


def get_all_tool_definitions() -> List[Dict[str, Any]]:
    """Return all glossary tool definitions for LLM function calling."""
    return [GLOSSARY_TOOL_DEFINITION, LOOKUP_TOOL_DEFINITION]
