"""SDXL 词库工具 — 3 个 core tools (不全量 6 个)。

复用 third/sdxl_assets/glossary/src/mcp_tools.MCPToolExecutor。
ToolRouter 内置本地词库 → Danbooru API 优雅降级。

工具:
  search_danbooru_tags — 按概念搜规范标签 (中/英/日输入)
  verify_tag           — 验证标签是否存在于词库
  lookup_tag_info      — 查标签详情 (批量, 中文释义/分类/使用量)
"""

from __future__ import annotations

import os
import sys
import importlib
import importlib.util
import threading
import types
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result, safe_call

# ── glossary 源码路径 ──
_GLOSSARY_PATH = os.path.abspath(os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..', '..', '..',
    'third', 'sdxl_assets', 'glossary'
))
_GLOSSARY_SRC = os.path.join(_GLOSSARY_PATH, 'src')


# ── 延迟初始化 executor (避免启动时加载 5.7MB JSON 阻塞) ──
# 使用 importlib 显式加载，绕过 backend src 包与 glossary src 的命名冲突。
_executor = None
_executor_lock = threading.Lock()  # 并行工具调用时保护 sys.modules 写入


def _load_glossary_module(name: str) -> "types.ModuleType":
    """从 glossary src 目录加载一个 Python 模块，使用独立的包命名空间。

    因为 backend 自身的 src 包 (app/backend/src/) 已在 sys.modules 中，
    不能直接 from src.mcp_tools import ... — 会和 backend src 冲突。
    这里把 glossary 的 src 子树映射到 ``glossary_src`` 包名下，相对 import
    (from .tool_router import ...) 正常工作。
    """
    full_name = f"glossary_src.{name}"
    mod_path = os.path.join(_GLOSSARY_SRC, f"{name}.py")
    spec = importlib.util.spec_from_file_location(full_name, mod_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _get_executor():
    """延迟初始化 MCPToolExecutor (首次调用时加载词库)。线程安全。"""
    global _executor
    if _executor is None:
        with _executor_lock:
            if _executor is None:
                # 确保包命名空间存在 (相对 import 需要 __package__)
                if "glossary_src" not in sys.modules:
                    pkg = types.ModuleType("glossary_src")
                    pkg.__path__ = [_GLOSSARY_SRC]
                    pkg.__package__ = "glossary_src"
                    sys.modules["glossary_src"] = pkg

                # 按依赖顺序加载: verification_service → tool_router → mcp_tools
                _load_glossary_module("verification_service")
                _load_glossary_module("tool_router")
                mcp = _load_glossary_module("mcp_tools")

                _executor = mcp.MCPToolExecutor()
    return _executor


# ═══════════════════════════════════════════════════════════════════════
# Tool 1: search_danbooru_tags
# ═══════════════════════════════════════════════════════════════════════

class SearchDanbooruTagsInput(BaseModel):
    """按概念搜索 Danbooru 规范标签"""
    query: str = Field(description="要搜索的视觉概念，中文/英文/日文均可 (如 '赛博朋克' 'long hair' '金色长发')")
    category_hint: str = Field(description="按标签分类过滤 (character/body/clothing/pose/expression/composition/scene/lighting/object/style/quality)。不需要过滤时传空字符串")
    top_k: int = Field(description="返回结果数量上限 (最多 20)")


@tool(args_schema=SearchDanbooruTagsInput)
def search_danbooru_tags(query: str, category_hint: str = "", top_k: int = 10) -> str:
    """搜索 Danbooru 规范标签。当用户用中文/自然语言描述一个视觉概念而你需要找到对应的英文标签时使用。
    例如: "赛博朋克" → 返回 cyberpunk / cyberpunk_cityscape 等规范标签。

    触发场景: 用户描述视觉元素/风格/场景/服装等概念 (如"蓝色长发""机械翅膀""和风").
    不触发: 闲聊、用户已有明确标签名时 (用 lookup_tag_info)、
           用户提到具体角色名时 (如"大黑塔""流萤""三月七" — 角色名查询请用 lookup_character)。
    """
    executor = _get_executor()
    args = {"concept": query, "top_k": min(top_k, 20)}
    if category_hint:
        args["category_hint"] = category_hint

    result = safe_call(
        executor.dispatch, "search_by_concept", args,
        tool_name="search_danbooru_tags",
    )

    if isinstance(result, str):
        import json as _json
        try:
            result = _json.loads(result)
        except Exception:
            return json_result(make_miss(query, "词库返回无法解析的结果", "danbooru_glossary"))

    results = result.get("results", [])
    if not results:
        return json_result(make_miss(
            query, "未在本地词库中找到匹配标签", "danbooru_glossary"
        ))

    candidates = []
    for r in results:
        candidates.append({
            "tag": r.get("en", ""),
            "zh_gloss": r.get("zh_gloss", ""),
            "zh_aliases": r.get("zh_aliases", []),
            "category": r.get("category", ""),
            "subcategory": r.get("subcategory", ""),
            "tier": r.get("tier", ""),
            "source": r.get("source", "local"),
            "external_candidate": r.get("external_candidate", False),
        })

    return json_result(make_result(query, candidates, "danbooru_glossary"))


# ═══════════════════════════════════════════════════════════════════════
# Tool 2: verify_tag
# ═══════════════════════════════════════════════════════════════════════

class VerifyTagInput(BaseModel):
    """验证标签是否存在于 Danbooru 词库"""
    tags: list[str] = Field(description="要验证的英文标签名列表 (如 ['white_hair', 'blue_eyes', 'not_a_real_tag'])")


@tool(args_schema=VerifyTagInput)
def verify_tag(tags: list[str]) -> str:
    """验证一个或多个英文标签是否存在于 Danbooru 词库中。
    返回每个标签的存在状态。用于确认标签的真实性，避免将不存在的标签写入 prompt。

    触发场景: 需要确认某个英文标签是否为真实 Danbooru 标签。
    不触发: 中文概念搜索 (用 search_danbooru_tags)。
    """
    tag_list = [t.strip() for t in tags if t.strip()]
    if not tag_list:
        return json_result(make_miss(tags, "未提供要验证的标签"))

    executor = _get_executor()
    result = safe_call(
        executor.dispatch, "verify_canonical", {"tags": tag_list},
        tool_name="verify_tag",
    )

    if isinstance(result, str):
        import json as _json
        try:
            result = _json.loads(result)
        except Exception:
            return json_result(make_miss(tags, "词库返回无法解析的结果", "danbooru_glossary"))

    verified = result.get("verified", {})
    candidates = []
    for tag, status in verified.items():
        exists = status.get("exists_local", False) or status.get("exists_danbooru", False)
        candidates.append({
            "tag": tag,
            "exists": exists,
            "exists_local": status.get("exists_local", False),
            "exists_danbooru": status.get("exists_danbooru", False),
            "external_candidate": status.get("external_candidate", False),
            "source": "danbooru_glossary",
        })

    return json_result(make_result(tags, candidates, "danbooru_glossary"))


# ═══════════════════════════════════════════════════════════════════════
# Tool 3: lookup_tag_info
# ═══════════════════════════════════════════════════════════════════════

class LookupTagInfoInput(BaseModel):
    """批量查询标签详细信息"""
    tags: list[str] = Field(description="要查询的英文标签名列表，一次可查多个 (如 ['long_hair', 'hairband', 'grey_hair'])")


@tool(args_schema=LookupTagInfoInput)
def lookup_tag_info(tags: list[str]) -> str:
    """查询指定标签的详细信息: 中文释义、分类、子分类、使用量等。
    支持批量查询多个标签，返回按标签名分组的字典。
    一次传入所有待校验标签，避免逐条调用浪费轮次。

    触发场景: 查某个已知标签的详细信息 (中文释义/分类/使用量)。
    不触发: 不确定标签名时 (先用 search_danbooru_tags)。
    """
    if not tags:
        return json_result(make_miss(
            str(tags), "未提供要查询的标签", "danbooru_glossary"
        ))

    executor = _get_executor()
    import json as _json
    results: dict = {}
    any_found = False

    for raw_tag in tags:
        tag = raw_tag.strip() if isinstance(raw_tag, str) else str(raw_tag)
        if not tag:
            continue
        result = safe_call(
            executor.dispatch, "lookup_tag", {"tag": tag},
            tool_name="lookup_tag_info",
        )

        if isinstance(result, str):
            try:
                result = _json.loads(result)
            except Exception:
                results[tag] = {
                    "found": False,
                    "reason": "词库返回无法解析的结果",
                }
                continue

        if not result.get("found"):
            results[tag] = {
                "found": False,
                "reason": f"未在本地词库中找到标签: {tag}",
            }
        else:
            any_found = True
            results[tag] = {
                "found": True,
                "tag": result.get("tag", tag),
                "zh_gloss": result.get("zh_gloss", ""),
                "zh_aliases": result.get("zh_aliases", []),
                "category": result.get("category", ""),
                "subcategory": result.get("subcategory", ""),
                "tier": result.get("tier", ""),
                "post_count": result.get("post_count", 0),
                "source": result.get("source", "local"),
                "external_candidate": result.get("external_candidate", False),
            }

    return json_result({
        "query": {"tags": tags},
        "found": any_found,
        "results": results,
        "source": "danbooru_glossary",
    })
