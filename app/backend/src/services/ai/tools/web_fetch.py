"""网页抓取工具 — 根据用户提供的 URL 抓取并提取正文内容。

仅当用户明确在消息中提供网页链接并要求阅读/解析时使用。
"""

from __future__ import annotations

import re
import requests
from pydantic import BaseModel, Field
from langchain_core.tools import tool
from bs4 import BeautifulSoup

from src.utils.logger import global_logger
from ._adapter_utils import make_result, make_miss, json_result, safe_call

# ── 网页抓取配置 ──
_TIMEOUT = 15  # 请求超时 (秒)
_MAX_CONTENT_CHARS = 8000  # 提取内容上限 (避免撑爆上下文)
_USER_AGENT = "L-Port-WebFetcher/1.0"
# 禁止抓取的域 (内网/本地)
_BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


class FetchWebpageInput(BaseModel):
    """抓取网页内容"""
    url: str = Field(description="要抓取的网页完整 URL (含 https:// 前缀)")
    max_chars: int = Field(description=f"返回内容最大字符数 (默认 {_MAX_CONTENT_CHARS})")


def _extract_text(html: str, max_chars: int) -> str:
    """从 HTML 中提取可读正文, 去除脚本/样式/导航等非内容元素。"""
    soup = BeautifulSoup(html, "lxml")

    # 移除不需要的元素
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "iframe"]):
        tag.decompose()

    # 移除常见的非正文 class/id (侧栏、广告、评论等)
    noise_selectors = [
        "[class*='sidebar']", "[class*='nav']", "[class*='footer']",
        "[class*='comment']", "[class*='advertisement']", "[class*='ad-']",
        "[id*='sidebar']", "[id*='nav']", "[id*='footer']",
        "[class*='menu']", "[role='navigation']",
    ]
    for selector in noise_selectors:
        for tag in soup.select(selector):
            tag.decompose()

    text = soup.get_text(separator="\n", strip=True)

    # 压缩连续空行
    text = re.sub(r"\n{3,}", "\n\n", text)
    # 压缩连续空白行
    text = re.sub(r"[ \t]+", " ", text)

    if len(text) > max_chars:
        text = text[:max_chars] + f"\n\n… (内容已截断, 原文 {len(text)} 字符)"
    return text


def _validate_url(url: str) -> str | None:
    """校验 URL 合法性, 返回错误信息或 None (通过)。"""
    if not url.startswith(("https://", "http://")):
        return "URL 必须以 http:// 或 https:// 开头"

    # 阻止内网/本地地址
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if hostname in _BLOCKED_HOSTS:
            return f"禁止抓取内网地址: {hostname}"
        if hostname.startswith("192.168.") or hostname.startswith("10.") or hostname.startswith("172.16."):
            return f"禁止抓取内网地址: {hostname}"
    except Exception:
        return "无法解析 URL"

    return None


@tool(args_schema=FetchWebpageInput)
def fetch_webpage(url: str, max_chars: int = _MAX_CONTENT_CHARS) -> str:
    """抓取指定网页并提取正文内容。当用户明确发送了一个网页链接并希望了解其内容时使用。

    触发场景: 用户提供了具体 URL, 要求"读一下这个链接"、"根据这个网页回答"等。
    不触发: 用户只是提到某个网站但没有给完整 URL, 或需要搜索信息 (用 web_search)。

    返回网页标题和正文文本, 自动去除脚本/样式/导航等非内容元素。
    """
    # ── 1. 校验 URL ──
    error = _validate_url(url)
    if error:
        return json_result(make_miss(url, error, "web_fetch"))

    # ── 2. 抓取网页 ──
    try:
        resp = requests.get(
            url,
            timeout=_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
            allow_redirects=True,
        )
        resp.raise_for_status()
    except requests.exceptions.Timeout:
        return json_result(make_miss(
            url, f"请求超时 ({_TIMEOUT}s)", "web_fetch"
        ))
    except requests.exceptions.ConnectionError:
        return json_result(make_miss(
            url, "无法连接到目标服务器", "web_fetch"
        ))
    except requests.exceptions.HTTPError as e:
        return json_result(make_miss(
            url, f"HTTP 错误: {e.response.status_code}" if e.response is not None else f"HTTP 错误: {e}",
            "web_fetch"
        ))
    except requests.exceptions.RequestException as e:
        return json_result(make_miss(
            url, f"请求失败: {str(e)[:200]}", "web_fetch"
        ))

    # ── 3. 检查 Content-Type ──
    content_type = resp.headers.get("Content-Type", "").lower()
    if "text/html" not in content_type and "text/plain" not in content_type:
        return json_result(make_miss(
            url, f"不支持的内容类型: {content_type} (仅支持 HTML/纯文本)", "web_fetch"
        ))

    # ── 4. 提取正文 ──
    try:
        if "text/html" in content_type:
            resp.encoding = resp.apparent_encoding  # 自动检测编码
            text = _extract_text(resp.text, max_chars)
        else:
            text = resp.text[:max_chars]

        title = ""
        if "text/html" in content_type:
            soup = BeautifulSoup(resp.text, "lxml")
            if soup.title and soup.title.string:
                title = soup.title.string.strip()
    except Exception as e:
        return json_result(make_miss(
            url, f"HTML 解析失败: {str(e)[:200]}", "web_fetch"
        ))

    if not text.strip():
        return json_result(make_miss(
            url, "网页内容为空", "web_fetch"
        ))

    global_logger.info(f"[FetchWebpage] `{url}` -> {len(text)} chars, title={title[:50]}")
    return json_result({
        "query": {"url": url},
        "found": True,
        "title": title,
        "text": text,
        "content_length": len(text),
        "source": "web_fetch",
    })
