"""
plugin.py — DanbooruSearchOnline 外部插件注册入口

提供两个 L-Port 插件节点:
  1. DanbooruSearchRESTPlugin  — REST API 适配器
  2. DanbooruSearchMCPPlugin   — MCP 协议适配器

使用:
  from app.plugins.external.danbooru_search_online.plugin import (
      DanbooruSearchRESTPlugin,
      DanbooruSearchMCPPlugin,
  )
"""

from .adapter_rest import DanbooruSearchRESTPlugin
from .adapter_mcp import DanbooruSearchMCPPlugin

__all__ = [
    "DanbooruSearchRESTPlugin",
    "DanbooruSearchMCPPlugin",
]
