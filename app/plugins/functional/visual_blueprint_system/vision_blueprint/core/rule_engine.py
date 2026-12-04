"""
Vision Blueprint · 规则引擎

3 类 Safety Guard（按 visual_blueprint_ir_v1.md §7）：
- face_guard: 面部描述安全检查（质量审查）
- blur_scope_guard: 模糊词作用域检查（质量审查）
- sdxl_pollution_risk: SDXL 风险词根扫描（质量审查）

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

# v1.0→v2.0 维度更名兼容：outfit 已并入 clothing，旧名单保留做映射。
_DIM_ALIAS = {"outfit": "clothing"}


def _dim_text(dims, name: str):
    dim = getattr(dims, name, None)
    if dim is None:
        dim = getattr(dims, _DIM_ALIAS.get(name, name), None)
    if dim is None:
        return "", ""
    return getattr(dim, "cn", "") or "", getattr(dim, "en", "") or ""

FACE_POLLUTION_PATTERNS = [
    # 中文
    r"脸部模糊", r"侧脸模糊", r"五官虚化", r"眼睛模糊",
    r"面部区域模糊", r"面部遮挡", r"五官不可辨",
    r"脸部区域", r"模糊处理",
    # 英文
    r"face\s*obscured", r"face\s*covered", r"facial\s*blur",
    r"rectangular\s*blur", r"blurred\s*face", r"unclear\s*face",
    # 否定式正向词
    r"unobscured\s*face", r"not\s+blurred", r"not\s+covered",
]

OCCLUSION_POLLUTION_PATTERNS = [
    r"矩形遮挡", r"马赛克遮挡", r"色块遮挡",
    r"mosaic", r"censored", r"rectangle\s*blur",
    r"square\s*blur",
]


SDXL_POLLUTION_PATTERNS = [
    r"\bobscured\b", r"\bcovered\b",
    r"\bblur\b", r"\bblurred\b", r"\bblurry\b",
    r"\bhidden\b", r"\bunclear\b",
    r"not_blurred", r"not_covered", r"unobscured",
]

# SDXL 例外上下文（允许 mask 指实物面具）
SDXL_ALLOWED_CONTEXTS = [
    r"mask\s*(?:hat|prop|accessory|costume|festival|cosmetic)",
    r"(?:hat|prop|accessory|costume|festival|cosmetic)\s*mask",
]

BLUR_WHITELIST = {
    "前景花卉虚化", "远景花田柔化", "云雾柔焦", "空气透视",
    "背景景深", "水面倒影朦胧", "云层柔化",
    "foreground_flowers", "distant_flower_field", "mist",
    "atmospheric_perspective", "background_depth_of_field",
    "water_reflection", "cloud_softness",
}

FORBIDDEN_BLUR_TARGETS = [
    "face", "side_face", "features", "eye", "mouth", "nose",
    "脸部", "侧脸", "五官", "眼睛", "嘴", "鼻子",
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

def run_face_guard(ir: VisualBlueprintIR, strict: bool = True) -> FaceGuard:
    """检查面部描述是否符合 A/B/C 分类规则。

    规则：
    1. 全景叙事/维度叙事中不得出现面部污染词
    2. 所有 subject 的 safe_face_description 不得含污染词
    3. B 类必须有 occluder_name
    4. A/C 类 occluder_name 必须为 null

    strict=False 时，违规项降级为 warn 而非 fail。
    """
    issues = []

    # 检查全景叙事和维度叙事
    text = ir.panoramic_narrative.cn + ir.panoramic_narrative.en
    for dim_name in [
        "entity_count", "character", "composition", "pose",
        "outfit", "scene", "lighting", "style", "director_notes",
    ]:
        cn, en = _dim_text(ir.dimension_narratives, dim_name)
        text += f"\n{cn}\n{en}"

    hits = _scan_text(text, FACE_POLLUTION_PATTERNS)
    for h in hits:
        issues.append(f"叙事中出现面部污染词: {h}")

    # 检查 subject 级别
    if ir.fact_card:
        for s in ir.fact_card.subjects:
            safe_text = s.safe_face_description_zh + " " + " ".join(s.safe_face_description_sdxl)
            safe_hits = _scan_text(safe_text, FACE_POLLUTION_PATTERNS)
            for h in safe_hits:
                issues.append(f"Subject {s.id} safe_face_description 含污染词: {h}")

            occ_hits = _scan_text(safe_text, OCCLUSION_POLLUTION_PATTERNS)
            for h in occ_hits:
                issues.append(f"Subject {s.id} safe_face_description 含遮挡污染词: {h}")

            # B 类 occluder_name 非空检查（宽松警告，Pydantic validator 已做硬检查）
            if s.face_classification == "B" and not s.occluder_name:
                issues.append(f"Subject {s.id} B 类但 occluder_name 为空")
            if s.face_classification in ("A", "C") and s.occluder_name:
                issues.append(f"Subject {s.id} {s.face_classification} 类不应有 occluder_name")

    if not issues:
        return FaceGuard(status="pass", issues=[])
    status = "fail" if strict else "warn"
    return FaceGuard(status=status, issues=issues)


def run_blur_scope_guard(ir: VisualBlueprintIR) -> BlurScopeGuard:
    """检查模糊词作用域是否合法。

    规则：
    1. allowed_blur_targets 中不得包含面部相关词
    2. 全景叙事中如有"模糊"相关词，必须仅修饰白名单目标
    """
    issues = []

    if ir.fact_card:
        for target in ir.fact_card.lighting.allowed_blur_targets:
            target_lower = target.lower()
            for forbidden in FORBIDDEN_BLUR_TARGETS:
                if forbidden in target_lower:
                    issues.append(f"allowed_blur_targets 包含禁止目标: '{target}' (含 '{forbidden}')")
                    break

    # 检查叙事中是否存在非白名单的模糊描述
    narrative_text = ir.panoramic_narrative.cn
    blur_mentions = re.findall(r"[一-鿿]{0,5}(?:模糊|虚化|柔化|柔焦)[一-鿿]{0,5}", narrative_text)
    for mention in blur_mentions:
        is_allowed = any(wl in mention for wl in BLUR_WHITELIST if isinstance(wl, str) and wl[:1] >= '一')
        if not is_allowed:
            issues.append(f"全景叙事中出现未授权模糊描述: '{mention.strip()}'")

    status = "fail" if issues else "pass"
    return BlurScopeGuard(status=status, issues=issues)


def run_story_risk_guard(ir: VisualBlueprintIR) -> StoryRiskGuard:
    """L-Port 不做内容审查 — 创作规范由创作者自己负责。始终 pass。"""
    return StoryRiskGuard(status="pass", terms=[])


def run_sdxl_pollution_guard(ir: VisualBlueprintIR) -> SDXLPollutionGuard:
    """扫描 SDXL 风险词根。

    重点检查 safe_face_description_sdxl 和英文叙事。
    """
    terms = []

    if ir.fact_card:
        for s in ir.fact_card.subjects:
            for tag in s.safe_face_description_sdxl:
                hits = _scan_text(tag, SDXL_POLLUTION_PATTERNS)
                for h in hits:
                    terms.append(f"Subject {s.id} sdxl: '{tag}' 命中 {h}")

    en_narrative = ir.panoramic_narrative.en
    hits = _scan_text(en_narrative, SDXL_POLLUTION_PATTERNS)
    for h in hits:
        terms.append(f"panoramic_narrative.en 命中 {h}")

    for dim_name in [
        "entity_count", "character", "composition", "pose",
        "outfit", "scene", "lighting", "style", "director_notes",
    ]:
        _, en = _dim_text(ir.dimension_narratives, dim_name)
        hits = _scan_text(en, SDXL_POLLUTION_PATTERNS)
        for h in hits:
            terms.append(f"dimension_narratives.{dim_name}.en 命中 {h}")

    if not terms:
        return SDXLPollutionGuard(status="pass", terms=[])

    status = "fail" if terms else "pass"
    return SDXLPollutionGuard(status=status, terms=terms)


# =============================================================================
# 统一入口
# =============================================================================

def run_all_guards(ir: VisualBlueprintIR, strict_face_guard: bool = True) -> Safety:
    """运行全部 4 类 guard 并返回 Safety 对象。

    strict_face_guard=False 时，面部检查违规降级为 warn。
    """
    return Safety(
        face_guard=run_face_guard(ir, strict=strict_face_guard),
        blur_scope_guard=run_blur_scope_guard(ir),
        story_risk=run_story_risk_guard(ir),
        sdxl_pollution_risk=run_sdxl_pollution_guard(ir),
    )
