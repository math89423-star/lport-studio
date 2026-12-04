"""VBS Translator 质量扫描 — 共享模块

被 blueprint_to_flux 和 blueprint_to_cloud 的 post_scan 共用。
仅扫描低质量提示词模式（模糊/虚化/遮挡等），不限制创作内容。
"""

from __future__ import annotations
import re
from typing import Dict, Any, List


# ── 低质量模式（命中 → warn/regenerate）──────────────────────────────
_QUALITY_PATTERNS: List[str] = [
    # 英文
    r"\bobscured\b", r"\bcovered\b",
    r"\bblur\b", r"\bblurred\b", r"\bblurry\b",
    r"\bhidden\b", r"\bunclear\b",
    r"not[\s_]blurred", r"not[\s_]covered", r"unobscured",
    # 中文面部模糊词
    r"脸部模糊", r"侧脸模糊", r"五官虚化", r"五官不可辨",
    r"面部遮挡", r"面部区域模糊",
]


def _pattern_key(pat: str) -> str:
    """命中词的可读名字：只去掉 \b 边界标记。

    旧写法用 lstrip("\\b")/rstrip("\\b")，会把单词自己的 b 也吃掉
    （"\\bblurry\\b" → "lurry"）——报告里显示的命中词是残缺的。
    """
    return pat.replace("\\b", "")


def _scan(text: str, patterns: List[str]) -> List[str]:
    """扫描文本，返回命中的正则模式列表（去重）。"""
    seen: set[str] = set()
    hits: List[str] = []
    for pat in patterns:
        if re.search(pat, text, re.IGNORECASE):
            clean = _pattern_key(pat)
            if clean not in seen:
                seen.add(clean)
                hits.append(clean)
    return hits


# ── 语境豁免：模糊词出现在「背景/前景/景深」语境里是正常构图指令 ───────────
# 实测误报：`blurry background, sharp focus`（标准景深写法）被判成低质量，
# 整条提示词 status=fail —— 扫描是独立审计，不拦交付，但噪音会淹没真信号。
# 这里只豁免**紧邻**的构图语境（窗口 24 字符内），不放过"脸是模糊的"那种真问题。
_HARMLESS_CTX = re.compile(
    r"background|foreground|bokeh|depth of field|背景|前景|远景|景深", re.IGNORECASE)


def _in_harmless_context(text: str, start: int, end: int) -> bool:
    """模糊词是否只出现在「背景/前景/景深」语境里。"""
    after = text[end:end + 24]
    before = text[max(0, start - 16):start]
    return bool(_HARMLESS_CTX.search(after) or _HARMLESS_CTX.search(before))


def _drop_harmless_hits(text: str, hits: List[str]) -> List[str]:
    """剔除"只出现在构图语境里"的误报命中。"""
    if not hits:
        return hits
    kept: List[str] = []
    for h in hits:
        pat = next((p for p in _QUALITY_PATTERNS if _pattern_key(p) == h), None)
        if pat is None:
            kept.append(h)
            continue
        spans = [m.span() for m in re.finditer(pat, text, re.IGNORECASE)]
        if spans and all(_in_harmless_context(text, s, e) for s, e in spans):
            continue  # 全部是构图语境 → 误报，丢弃
        kept.append(h)
    return kept


def scan_prompt(prompt: str, *, enabled: bool = True) -> Dict[str, Any]:
    """对已生成的 prompt 执行低质量模式扫描。

    不涉及内容审查 —— L-Port 是工具，创作规范由创作者自己负责。
    仅标记可能输出低质量生成结果的提示词模式（模糊/虚化/遮挡等）。

    Returns:
        dict 包含 source/status/hits/action/message，
        可直接序列化为 safety_report 输出端口的值。
    """
    if not enabled:
        return {
            "source": "translator_post_scan",
            "status": "disabled",
            "hits": [],
            "action": "allow",
            "message": "post_scan 已关闭（enable_post_check=False）",
        }

    hits = _drop_harmless_hits(prompt, _scan(prompt, _QUALITY_PATTERNS))

    if not hits:
        return {
            "source": "translator_post_scan",
            "status": "pass",
            "hits": [],
            "action": "allow",
            "message": "未命中低质量模式",
        }

    return {
        "source": "translator_post_scan",
        "status": "warn",
        "hits": hits,
        "action": "regenerate",
        "message": f"提示词可能产出低质量结果（命中: {', '.join(hits)}），建议重新生成",
    }
