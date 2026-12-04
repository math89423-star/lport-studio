"""Linter + NegativeBuilder — 确定性校验 + 负向构建。

Linter 在 Assembler 之后运行，检测危险词、冲突标签、格式问题。
不触发 LLM 重试——确定性代码不需要重试。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# ─── 危险词根（复用现有 risk_scanner 词表，扩充）─────────────────────

FORBIDDEN_PATTERNS_EN = [
    "blur", "blurred", "blurry", "obscured", "obscuring",
    "covered", "hidden", "unclear", "messy", "illegible",
    "not blurred", "not covered", "without blur", "no blur",
    "unobscured",
]

FORBIDDEN_PATTERNS_CN = [
    "模糊", "遮挡", "遮盖", "隐藏", "不清晰", "无法辨认",
    "看不清", "模糊不清",
]

# ─── 互斥标签对 ──────────────────────────────────────────────────────

MUTUALLY_EXCLUSIVE: List[List[str]] = [
    ["1girl", "1boy", "multiple girls", "2girls", "2boys"],
    ["long hair", "short hair"],
    ["day", "night"],
    ["outdoors", "indoors"],
    ["realistic", "anime style"],
    ["flat color", "realistic"],
    ["thick lines", "no lines"],
    ["monochrome", "vivid colors"],
    ["smile", "angry", "crying", "expressionless"],
    ["open mouth", "closed mouth"],
    ["sunlight", "moonlight"],
    ["rain", "snow"],
    ["from above", "from below"],
    ["close-up", "wide shot", "full body"],
    ["sitting", "standing", "lying", "running"],
    ["looking at viewer", "looking away"],
]


# ─── Linter 输出结构 ─────────────────────────────────────────────────

@dataclass
class LintIssue:
    rule: str
    severity: str  # "error" | "warn"
    message: str
    location: str = ""  # which tag or section


@dataclass
class LintReport:
    valid: bool = True
    issues: List[LintIssue] = field(default_factory=list)
    warnings: List[LintIssue] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "issue_count": len(self.issues),
            "warning_count": len(self.warnings),
            "issues": [{"rule": i.rule, "severity": i.severity, "message": i.message, "location": i.location} for i in self.issues],
            "warnings": [{"rule": w.rule, "severity": w.severity, "message": w.message, "location": w.location} for w in self.warnings],
        }


# ─── Linter ──────────────────────────────────────────────────────────

def lint(
    positive: str,
    negative: str = "",
    *,
    has_text_elements: bool = False,
    lora_triggers: Optional[List[str]] = None,
    safe_face_descriptions: Optional[List[str]] = None,
) -> LintReport:
    """对 Assembler 产出执行确定性校验。

    Args:
        positive: 正向 prompt。
        negative: 负向 prompt（可选）。
        has_text_elements: IR 是否包含文字需求。
        lora_triggers: LoRA 触发词列表（验证原样保留）。
        safe_face_descriptions: safe_face 列表（验证未被改写/加权）。

    Returns:
        LintReport 包含所有检测到的问题。
    """
    report = LintReport()

    _check_forbidden_patterns(positive, report)
    _check_chinese_in_positive(positive, report)
    _check_parentheses(positive, report)
    _check_forbidden_patterns_in_negative(negative, has_text_elements, report)
    _check_mutual_exclusion(positive, report)
    _check_lora_triggers(positive, lora_triggers or [], report)
    _check_safe_face(positive, safe_face_descriptions or [], report)
    _check_face_markers(positive, report)

    report.valid = len(report.issues) == 0
    return report


def _check_forbidden_patterns(text: str, report: LintReport) -> None:
    """扫描正向 prompt 中的危险词根（tag 边界匹配，避免子串误报）。"""
    text_lower = text.lower()
    tags_lower = [t.strip() for t in text_lower.split(",")]
    for pat in FORBIDDEN_PATTERNS_EN:
        pat_lower = pat.lower()
        # 检查每个 tag 是否包含危险词根
        for tag in tags_lower:
            tag_words = tag.strip().split()
            # 精确匹配：整个 tag 匹配 OR tag 中的某个词匹配
            if pat_lower == tag or pat_lower in tag_words:
                report.issues.append(LintIssue(
                    rule="FORBIDDEN_PATTERN",
                    severity="error",
                    message=f"正向 prompt 含危险词根: '{pat}'",
                    location=tag,
                ))
                break
    for pat in FORBIDDEN_PATTERNS_CN:
        if pat in text:
            report.issues.append(LintIssue(
                rule="FORBIDDEN_PATTERN_CN",
                severity="error",
                message=f"正向 prompt 含中文危险词: '{pat}'",
                location=pat,
            ))


def _check_chinese_in_positive(text: str, report: LintReport) -> None:
    """检查正向 prompt 是否混入中文。"""
    cjk = re.findall(r"[一-鿿]+", text)
    if cjk:
        report.warnings.append(LintIssue(
            rule="CHINESE_IN_POSITIVE",
            severity="warn",
            message=f"正向 prompt 含中文字符: {cjk[:5]}...",
            location=", ".join(cjk[:3]),
        ))


def _check_parentheses(text: str, report: LintReport) -> None:
    """检查未闭合括号（Danbooru 权重括号语法）。"""
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if depth < 0:
            report.issues.append(LintIssue(
                rule="UNMATCHED_PAREN",
                severity="error",
                message="多余的右括号 ')'",
            ))
            return
    if depth > 0:
        report.issues.append(LintIssue(
            rule="UNMATCHED_PAREN",
            severity="error",
            message=f"未闭合的左括号，depth={depth}",
        ))


def _check_forbidden_patterns_in_negative(
    negative: str,
    has_text_elements: bool,
    report: LintReport,
) -> None:
    """检查负向 prompt 的特定规则。"""
    # 文字任务：负向不得含 'text'
    if has_text_elements:
        neg_tags = [t.strip().lower() for t in negative.split(",")]
        for tag in neg_tags:
            if tag == "text":
                report.issues.append(LintIssue(
                    rule="TEXT_IN_NEGATIVE",
                    severity="error",
                    message="文字任务负向不得含 'text'，建议用 'random letters, gibberish text'",
                    location=tag,
                ))


def _check_mutual_exclusion(text: str, report: LintReport) -> None:
    """检查互斥标签是否同时出现。"""
    text_lower = text.lower()
    for group in MUTUALLY_EXCLUSIVE:
        found = [tag for tag in group if tag.lower() in text_lower]
        if len(found) >= 2:
            report.warnings.append(LintIssue(
                rule="MUTUAL_EXCLUSION",
                severity="warn",
                message=f"互斥标签同时出现: {found}",
                location=", ".join(found),
            ))


def _check_lora_triggers(text: str, triggers: List[str], report: LintReport) -> None:
    """检查 LoRA trigger 是否原样保留（逐字节匹配）。"""
    for trigger in triggers:
        if trigger and trigger not in text:
            report.issues.append(LintIssue(
                rule="LORA_TRIGGER_MISSING",
                severity="error",
                message=f"LoRA trigger '{trigger}' 未在 prompt 中找到（可能被改写或丢失）",
                location=trigger,
            ))


def _check_safe_face(text: str, faces: List[str], report: LintReport) -> None:
    """检查 safe_face_description_sdxl 是否被改写或加权。"""
    for face in faces:
        if face and face not in text:
            report.issues.append(LintIssue(
                rule="SAFE_FACE_MISSING",
                severity="error",
                message=f"safe_face_description_sdxl 在 prompt 中丢失",
                location=face[:60],
            ))
        # 检查是否被加了权重括号
        if face:
            weighted = f"({face}"
            if weighted in text:
                report.warnings.append(LintIssue(
                    rule="SAFE_FACE_WEIGHTED",
                    severity="warn",
                    message="safe_face_description_sdxl 被添加了权重括号，不应加权",
                    location=face[:60],
                ))


def _check_face_markers(text: str, report: LintReport) -> None:
    """检查是否含不该出现的面部标记语法（Pony/Illustrious 特定）。"""
    # 这些模型特定的 token 如果不在 LoRA trigger 中则可能是幻觉
    # 不做硬性报错，仅提醒
    markers = ["score_9", "score_8", "score_7", "source_pony", "source_anime"]
    found = [m for m in markers if m in text.lower()]
    if found:
        report.warnings.append(LintIssue(
            rule="FACE_MARKERS_DETECTED",
            severity="warn",
            message=f"检测到模型特定 marker (可能非预期): {found}",
            location=", ".join(found),
        ))


# ─── NegativeBuilder ──────────────────────────────────────────────────

# 负向基底（per task_mode 硬编码常量）
NEGATIVE_BASE: Dict[str, str] = {
    "general": "low quality, worst quality, bad anatomy, bad hands, jpeg artifacts, signature, watermark, text, error, extra digit, fewer digits, cropped, normal quality, blurry",
    "character_design": "low quality, worst quality, bad anatomy, bad hands, extra limbs, fused fingers, poorly drawn hands, poorly drawn face, multiple people, jpeg artifacts, signature, watermark, text, error, blurry",
    "composition_pose": "low quality, worst quality, bad anatomy, stiff, unnatural pose, extra limbs, missing limbs, bad hands, jpeg artifacts, signature, watermark, text, error, blurry",
    "style_reference": "low quality, worst quality, bad anatomy, jpeg artifacts, signature, watermark, text, error, blurry, photo, photographic, 3d, realistic",
    "scene_environment": "low quality, worst quality, bad anatomy, empty background, blank background, simple background, jpeg artifacts, signature, watermark, text, error, blurry",
    "comic": "low quality, worst quality, bad anatomy, panel borders, comic panel layout, speech bubble, multiple panels, extra limbs, bad hands, jpeg artifacts, signature, watermark, text, error, blurry",
}

# 文字任务负向替换：避免含 "text"
NEGATIVE_NO_TEXT_BASE = "low quality, worst quality, bad anatomy, jpeg artifacts, signature, watermark, random letters, gibberish text, error, blurry"


def build_negative(
    task_mode: str = "general",
    *,
    has_text_elements: bool = False,
    extra_negative: Optional[List[str]] = None,
) -> str:
    """按 task_mode 构建负向提示词。

    Args:
        task_mode: 创作任务模式。
        has_text_elements: IR 是否含文字需求 → 自动替换 text 相关负向。
        extra_negative: LlM 建议的额外负向标签（从 SemanticPlan.negative_tags）。

    Returns:
        负向 prompt 字符串。
    """
    if has_text_elements:
        base = NEGATIVE_NO_TEXT_BASE
    else:
        base = NEGATIVE_BASE.get(task_mode, NEGATIVE_BASE["general"])

    if extra_negative:
        # 去重：LLM 建议的 tag 若已在 base 中则跳过
        base_tags = set(t.strip().lower() for t in base.split(","))
        additions = [t for t in extra_negative if t.strip().lower() not in base_tags]
        if additions:
            base = base + ", " + ", ".join(additions)

    return base
