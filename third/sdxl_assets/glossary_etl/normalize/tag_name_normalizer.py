"""
tag_name_normalizer.py — tag 名规范化工具

职责:
  - 统一 tag 名格式 (小写 + 下划线)
  - 识别含括号的 qualifier tag (如 hatsune_miku_(vocaloid))
  - 去除/保留 qualifier 供下游使用

纯确定性函数，不调 LLM。
"""

import re


def normalize_tag_name(raw: str) -> str:
    """规范化 tag 名: lowercase, 空格→下划线, 去首尾空白"""
    return raw.strip().lower().replace(" ", "_")


def extract_qualifier(tag_name: str) -> tuple[str, str]:
    """提取 tag 的 qualifier 部分。

    Returns:
        (base_name, qualifier)
        例: "hatsune_miku_(vocaloid)" → ("hatsune_miku", "vocaloid")
             "mary_janes" → ("mary_janes", "")
    """
    m = re.search(r"_\(([^)]+)\)$", tag_name)
    if m:
        base = tag_name[:m.start()]
        qualifier = m.group(1)
        return base, qualifier
    return tag_name, ""


def strip_qualifier(tag_name: str) -> str:
    """去除 tag 的 qualifier 后缀"""
    base, _ = extract_qualifier(tag_name)
    return base


def human_readable(tag_name: str) -> str:
    """下划线→空格，用于人类阅读"""
    return tag_name.replace("_", " ").strip()


_QUALIFIER_RE = re.compile(r"_\(([^)]+)\)$")


def has_qualifier(tag_name: str) -> bool:
    """tag 是否含 qualifier 后缀"""
    return bool(_QUALIFIER_RE.search(tag_name))
