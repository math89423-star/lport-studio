"""
other_names_extractor.py — Danbooru other_names 中文候选提取器

等价于调查报告中的 extract_chinese_from_other_names() 逻辑。

职责:
  - 从 Danbooru Wiki other_names 数组中提取纯中文候选
  - 纯确定性: 正则 + 字符检测，不调 LLM
"""

from __future__ import annotations

import re

# 中文字符范围 (含扩展区)
_HANZI_RE = re.compile(
    r"[一-鿿㐀-䶿\U00020000-\U0002a6df"
    r"\U0002a700-\U0002ceaf豈-﫿]"
)

# 允许的非汉字字符 (标点/空白)
_ALLOWED_NON_HANZI = re.compile(
    r"[\s·・•\-—–,，.。、：:；;！!？?「」『』【】《》〈〉“”‘’（）()　]"
)


def extract_chinese_from_other_names(other_names_raw) -> list[str]:
    """从 other_names 中提取所有纯中文候选。

    Args:
        other_names_raw: list[str] | str | None

    Returns:
        纯中文字符串列表 (保序，去重)
    """
    if not other_names_raw:
        return []

    names = _normalize_to_list(other_names_raw)
    results = []
    seen = set()

    for name in names:
        if not isinstance(name, str):
            continue
        name = name.strip()
        if not name:
            continue
        if len(_HANZI_RE.findall(name)) < 2:
            continue
        residual = _ALLOWED_NON_HANZI.sub("", _HANZI_RE.sub("", name))
        if len(residual) == 0 and name not in seen:
            seen.add(name)
            results.append(name)

    return results


def _normalize_to_list(raw) -> list[str]:
    """将 other_names 的多种格式统一为 list[str]"""
    if isinstance(raw, list):
        return [str(x) for x in raw if x]
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw or raw in ("[]", "nan", "None"):
            return []
        import json
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if x]
        except Exception:
            pass
        return [raw] if raw else []
    return []
