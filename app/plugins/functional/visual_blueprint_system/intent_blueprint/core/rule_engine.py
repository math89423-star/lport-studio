"""
Intent Blueprint · 规则引擎

1 类 Safety Guard（按 visual_blueprint_system_plan.md §6.4 Step 8）：
- sdxl_pollution_risk: SDXL 风险词根扫描（纯质量审查）

face_guard、blur_scope_guard 和 story_risk 对 Intent Node 始终 pass。
story_risk 关闭原因：L-Port 是创作工具，不做内容审查。创作规范由创作者自己负责。
"""

import re
from typing import List

from ..schemas import (
    VisualBlueprintIR,
    Safety,
    FaceGuard,
    BlurScopeGuard,
    StoryRiskGuard,
    SDXLPollutionGuard,
)


# =============================================================================
# 黑名单词库
# =============================================================================


SDXL_POLLUTION_PATTERNS = [
    r"\bobscured\b", r"\bcovered\b",
    r"\bblur\b", r"\bblurred\b", r"\bblurry\b",
    r"\bhidden\b", r"\bunclear\b",
    r"not_blurred", r"not_covered", r"unobscured",
]


# =============================================================================
# 辅助函数
# =============================================================================

def _scan_text(text: str, patterns: List[str]) -> List[str]:
    """扫描文本中匹配的模式，返回命中的模式列表（去重）。"""
    hits = []
    for pat in patterns:
        if re.search(pat, text, re.IGNORECASE):
            hits.append(pat)
    return hits


# =============================================================================
# Guard 函数
# =============================================================================

def run_face_guard(ir: VisualBlueprintIR) -> FaceGuard:
    """Intent Node 无图像，face_guard 始终 pass。"""
    return FaceGuard(status="pass", issues=[])


def run_blur_scope_guard(ir: VisualBlueprintIR) -> BlurScopeGuard:
    """Intent Node 无图像，blur_scope_guard 始终 pass。"""
    return BlurScopeGuard(status="pass", issues=[])


def run_story_risk_guard(ir: VisualBlueprintIR) -> StoryRiskGuard:
    """L-Port 不做内容审查 — 创作规范由创作者自己负责。始终 pass。"""
    return StoryRiskGuard(status="pass", terms=[])


def run_sdxl_pollution_guard(ir: VisualBlueprintIR) -> SDXLPollutionGuard:
    """扫描英文叙事中的 SDXL 风险词根。"""
    terms = []

    en_narrative = ir.panoramic_narrative.en
    hits = _scan_text(en_narrative, SDXL_POLLUTION_PATTERNS)
    for h in hits:
        terms.append(f"panoramic_narrative.en 命中 {h}")

    for dim_name in [
        "character", "body", "clothing", "pose",
        "expression", "composition", "scene", "lighting",
        "object", "style", "quality", "director_notes",
    ]:
        dim = getattr(ir.dimension_narratives, dim_name)
        hits = _scan_text(dim.en, SDXL_POLLUTION_PATTERNS)
        for h in hits:
            terms.append(f"dimension_narratives.{dim_name}.en 命中 {h}")

    if not terms:
        return SDXLPollutionGuard(status="pass", terms=[])

    return SDXLPollutionGuard(status="fail", terms=terms)


# =============================================================================
# 统一入口
# =============================================================================

def run_all_guards(ir: VisualBlueprintIR) -> Safety:
    """运行全部 4 类 guard 并返回 Safety 对象。"""
    return Safety(
        face_guard=run_face_guard(ir),
        blur_scope_guard=run_blur_scope_guard(ir),
        story_risk=run_story_risk_guard(ir),
        sdxl_pollution_risk=run_sdxl_pollution_guard(ir),
    )
