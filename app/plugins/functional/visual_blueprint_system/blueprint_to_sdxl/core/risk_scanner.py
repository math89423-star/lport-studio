"""
SDXL Translator 专用 · 生成后风险词扫描器

按 visual_blueprint_system_plan.md §8.3：
SDXL 翻译器必须在生成 prompt 后进行风险词根扫描，确保输出不含污染词。
"""

import re
from typing import List, Dict, Any


SDXL_FORBIDDEN_PATTERNS = [
    r"\bobscured\b",
    r"\bcovered\b",
    r"\bblur\b",
    r"\bblurred\b",
    r"\bblurry\b",
    r"\bhidden\b",
    r"\bunclear\b",
    r"not[\s_]blurred",
    r"not[\s_]covered",
    r"unobscured",
    r"no[\s_]blur",
    r"without[\s_]blur",
]

SDXL_FORBIDDEN_CN = [
    r"模糊",
    r"遮挡",
    r"遮盖",
    r"隐藏",
    r"不清晰",
    r"无法辨认",
]


def scan_prompt(prompt: str) -> Dict[str, Any]:
    """扫描生成的 SDXL prompt 中的风险词。

    Returns:
        {"status": "pass"|"fail", "hits": [命中词列表], "clean": bool}
    """
    hits: List[str] = []

    for pat in SDXL_FORBIDDEN_PATTERNS:
        if re.search(pat, prompt, re.IGNORECASE):
            hits.append(pat)

    for pat in SDXL_FORBIDDEN_CN:
        if re.search(pat, prompt):
            hits.append(pat)

    if not hits:
        return {"status": "pass", "hits": [], "clean": True}

    return {"status": "fail", "hits": hits, "clean": False}


def build_regeneration_hint(hits: List[str]) -> str:
    """根据命中的风险词构建重新生成时的修正提示。"""
    hint_parts = ["你的上一次输出包含以下禁止词，请重新生成，确保不使用这些词："]
    for h in hits:
        hint_parts.append(f"  - 禁止词模式: {h}")
    hint_parts.append("\n请用安全的正向描述替换。例如：")
    hint_parts.append("  - 如需描述面部清晰 → 直接描述面部特征（eyes, nose, smile 等）")
    hint_parts.append("  - 如需描述遮挡物 → 直接描述遮挡物本身（hat, glasses, hand 等）")
    hint_parts.append("  - 不要使用 'not blurred' 等否定式正向词 — 直接省略面部的负面描述")
    return "\n".join(hint_parts)
