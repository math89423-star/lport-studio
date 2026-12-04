"""
wiki_cleaner.py — Danbooru Wiki 正文确定性清洗

等价于调查报告中的 clean_wiki_text() 逻辑:
  - 去除 [[链接]] 标记语法
  - 去除加粗符号
  - 去除标题前缀
  - 截断至 400 字 (可配置)

红线:
  - 此函数只清理格式，不做翻译/分类/判断
  - wiki 原文不进入发行词库 — 仅存于 reference_store
"""

from __future__ import annotations

import re


def clean_wiki_text(text: str, max_chars: int = 8000) -> str:
    """清洗 Danbooru Wiki body 的 MediaWiki 标记语法。

    返回纯文本，适合:
      - LLM 翻译时作为上下文
      - 审计侧快速浏览 Wiki 定义
      - 存储到 reference_store 作为证据

    注意: 此清洗是 lossy — 不保留结构化语义，仅保留可读文本。
    """
    if not isinstance(text, str) or not text:
        return ""

    # 去除格式标记 (非成对的 [b]/[i] 等)
    text = re.sub(r"(?<!\[)\[/?[a-z]+\]", "", text)

    # 去除标题 + 示例/参考等章节
    text = re.sub(
        r"h\d\.\s*(Examples?|See also|Colors?|External links?|Tags?|Related tags?|Aliases?)[^\n]*.*",
        "", text, flags=re.IGNORECASE | re.DOTALL,
    )

    # 去除其他 h 标题
    text = re.sub(r"h\d\.\s*\S+[^\n]*\n?", "", text)

    # 去除 ! 标签语法
    text = re.sub(r"!\w+\s*#\d+[^\n]*", "", text)

    # 转换 [[name|display]] → display
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)

    # 转换 [[name|]] → name (去括号)
    text = re.sub(
        r"\[\[([^\]|]+)\|\]\]",
        lambda m: m.group(1).split("(")[0].replace("_", " ").strip(),
        text,
    )

    # 转换 [[name]] → name
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)

    # 去除外部链接
    text = re.sub(r'"[^"]+":https?://\S+', "", text)

    # 去除粗体/斜体标记
    text = text.replace("'''", "").replace("''", "")

    # 去除列表项
    text = re.sub(r"^\*[^\n]*$", "", text, flags=re.MULTILINE)

    # 合并空白
    text = re.sub(r"\n{2,}", " ", text)
    text = text.replace("\n", " ").replace("\r", "")
    text = re.sub(r" {2,}", " ", text)

    # 截断
    result = text[:max_chars].strip()
    return result


def extract_wiki_definition(text: str) -> str:
    """从 Wiki body 提取第一段定义 (通常是标签的核心释义)。

    策略: 取清洗后文本的第一句 (以 . 或 。 为界)。
    若 Wiki 为 stub (< 100 字符)，返回全文。
    """
    if not text:
        return ""
    cleaned = clean_wiki_text(text)
    if len(cleaned) <= 100:
        return cleaned

    # 取第一句
    for delim in [". ", ".\n", "。"]:
        idx = cleaned.find(delim)
        if 20 < idx < 500:
            return cleaned[:idx + len(delim.rstrip())].strip()
    return cleaned[:300].strip()
