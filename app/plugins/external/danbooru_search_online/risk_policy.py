"""
risk_policy.py — 外部插件风险策略

职责:
  - 对外部候选标签做安全/合规风险检测
  - 不修改外部数据，仅标记 risk_flags
  - 禁止外部输出绕过 renderer/linter
"""

from __future__ import annotations

from .schemas import CandidateTag, CandidateTagSet

# 高风险关键字 — 命中则标记 risk_flags
HIGH_RISK_NSFW_KEYWORDS = [
    "explicit", "nsfw", "nude", "sex", "porn",
    "genital", "penis", "pussy", "vagina", "anal",
    "cum", "semen", "creampie", "masturbation",
    "fellatio", "cunnilingus", "paizuri",
]

VIOLENCE_KEYWORDS = [
    "blood", "gore", "corpse", "torture", "decapitation",
    "dismemberment", "mutilation", "suicide", "hanging",
    "execution", "body_horror",
]

POLITICAL_KEYWORDS = [
    "nazi", "swastika", "hitler", "confederate",
    "terrorist", "hate_symbol",
]


def assess_candidate(candidate: CandidateTag) -> CandidateTag:
    """对单条候选标签做风险评估。

    修改 risk_flags (in-place)，返回修改后的 candidate。
    不做过滤/删除 — 风险标记留给下游 linter 处理。
    """
    tag_lower = candidate.tag.lower()

    # NSFW
    for kw in HIGH_RISK_NSFW_KEYWORDS:
        if kw in tag_lower:
            candidate.risk_flags.append(f"nsfw_keyword:{kw}")
            break

    # Violence
    for kw in VIOLENCE_KEYWORDS:
        if kw in tag_lower:
            candidate.risk_flags.append(f"violence_keyword:{kw}")
            break

    # Political
    for kw in POLITICAL_KEYWORDS:
        if kw in tag_lower:
            candidate.risk_flags.append(f"political_keyword:{kw}")
            break

    # Explicit category from external
    if candidate.nsfw:
        candidate.risk_flags.append("external_nsfw_flag")

    return candidate


def assess_candidate_set(result: CandidateTagSet) -> CandidateTagSet:
    """对所有候选标签做风险评估"""
    result.candidates = [assess_candidate(c) for c in result.candidates]
    return result


def nsfw_prefilter(candidates: list[CandidateTag], show_nsfw: bool) -> list[CandidateTag]:
    """NSFW 预过滤: show_nsfw=false 时过滤 nsfw 标签"""
    if show_nsfw:
        return candidates
    return [c for c in candidates if not c.nsfw]
