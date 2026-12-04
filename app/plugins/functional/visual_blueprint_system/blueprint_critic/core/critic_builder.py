"""
Blueprint Critic 响应解析与校验模块 — critique_only

critic 只输出 critique（问题列表）。
  - 输出从上万 token 降到几百 token → 治本解决 Node 3 超时。
  - critique 作为诊断信号记入 diagnostics，不写回蓝图。
  - 数据结构保留将来喂回下游的可能（issues[].concept_id + current_value + expected_value）。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

# Valid critique fields
VALID_ISSUE_TYPES = {"source_honesty", "dimension_mismatch", "layer_misclassification", "composite_field"}
VALID_SEVERITIES = {"error", "warn"}
REQUIRED_ISSUE_FIELDS = {"concept_id", "type", "severity", "description", "suggestion"}


def _extract_json(raw_text: str) -> Dict[str, Any]:
    """从 LLM 原始响应中提取 JSON 对象。

    处理三种情况：
    1. 纯 JSON 文本
    2. Markdown ```json ... ``` 代码块包裹
    3. Markdown ``` ... ``` 无语言标记包裹

    Raises:
        ValueError: 无法提取有效的 JSON
    """
    text = raw_text.strip()

    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试提取 markdown json 代码块
    fence_pattern = r"```(?:json)?\s*\n?(.*?)\n?```"
    matches = re.findall(fence_pattern, text, re.DOTALL)
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue

    # 尝试找到最外层 { } 边界
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass

    raise ValueError("无法从 LLM 响应中提取有效的 JSON 对象")


def _validate_critique(critique_data: Dict[str, Any]) -> List[str]:
    """校验 critique 输出的结构完整性。

    v2.0 critique_only: 只检查 critique 字段，不需要检查 visual_blueprint。

    Args:
        critique_data: LLM 输出的 critique 字典

    Returns:
        校验错误列表，空列表表示通过
    """
    errors: List[str] = []

    if not isinstance(critique_data, dict):
        return ["critique 不是 JSON 对象"]

    # 检查必需字段
    if "total_issues" not in critique_data:
        errors.append("critique 缺少 total_issues 字段")
    else:
        total = critique_data["total_issues"]
        if not isinstance(total, int) or total < 0:
            errors.append(f"total_issues 必须是非负整数，实际: {total}")

    if "pass_audit" not in critique_data:
        errors.append("critique 缺少 pass_audit 字段")

    issues = critique_data.get("issues", [])
    if not isinstance(issues, list):
        errors.append("issues 必须是数组")
        return errors

    # 检查每个 issue
    for i, issue in enumerate(issues):
        if not isinstance(issue, dict):
            errors.append(f"issues[{i}] 不是 JSON 对象")
            continue

        # 检查必需字段
        for field in REQUIRED_ISSUE_FIELDS:
            if field not in issue:
                errors.append(f"issues[{i}] 缺少 {field} 字段")

        # 校验 type
        issue_type = issue.get("type", "")
        if issue_type and issue_type not in VALID_ISSUE_TYPES:
            errors.append(
                f"issues[{i}].type='{issue_type}' 不在合法类型中: {VALID_ISSUE_TYPES}"
            )

        # 校验 severity
        severity = issue.get("severity", "")
        if severity and severity not in VALID_SEVERITIES:
            errors.append(
                f"issues[{i}].severity='{severity}' 不在合法值中: {VALID_SEVERITIES}"
            )

    # 一致性检查
    if isinstance(critique_data.get("total_issues"), int):
        expected = critique_data["total_issues"]
        actual = len(issues)
        if expected != actual:
            # 宽松处理：LLM 计数可能不精确
            critique_data["total_issues"] = actual

    return errors


def _empty_critique() -> Dict[str, Any]:
    """构建空 critique（LLM 未返回有效 critique 时的回退）。"""
    return {
        "total_issues": 0,
        "pass_audit": True,
        "issues": [],
        "summary": "Critique unavailable — LLM output could not be parsed",
    }


def build_critic_output(
    raw_llm_response: str,
    original_ir: Dict[str, Any],
    schemas_module=None,  # kept for backward compatibility, unused in v2.0
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """解析 LLM 响应，提取 critique，校验并返回。

    v2.0 critique_only: 不修改蓝图，只返回 critique 作为诊断信号。
    返回 (original_ir, critique_dict)。

    Args:
        raw_llm_response: LLM 返回的原始文本
        original_ir: 输入的原始 IR（v2.0 不做修改，原样返回）
        schemas_module: 保留参数（v1.0 兼容），v2.0 不使用

    Returns:
        (original_ir, critique_dict)
        - original_ir: 始终返回原始蓝图（不修改）
        - critique_dict: 包含 total_issues / pass_audit / issues / summary
          - 成功时：LLM 输出的 critique
          - 失败时：空 critique + errors 数组
    """
    # Step 1: 解析 LLM JSON
    try:
        llm_output = _extract_json(raw_llm_response)
    except ValueError as e:
        critique = _empty_critique()
        critique["parse_error"] = f"LLM 响应 JSON 解析失败: {e}"
        return original_ir, _error_critique(f"LLM 响应 JSON 解析失败: {e}")

    if not isinstance(llm_output, dict):
        return original_ir, _error_critique("LLM 响应不是 JSON 对象")

    # Step 2: v2.0 — 仅提取 critique 字段
    critique_data = llm_output.get("critique")

    if critique_data is None:
        # 兼容旧版: LLM 可能仍输出 critic_report（误触旧 prompt）
        old_critic_report = llm_output.get("critic_report")
        if old_critic_report and isinstance(old_critic_report, dict):
            # 旧格式回退: 尝试从 critic_report 提取 issues
            old_issues = old_critic_report.get("issues", [])
            old_summary = old_critic_report.get("summary", {})
            critique_data = {
                "total_issues": len(old_issues),
                "pass_audit": len(old_issues) == 0,
                "issues": [
                    {
                        "concept_id": iss.get("field_path", "?"),
                        "type": "composite_field",  # best-effort mapping
                        "severity": iss.get("severity", "warn"),
                        "description": iss.get("reason", ""),
                        "suggestion": iss.get("corrected", ""),
                        "current_value": iss.get("original", ""),
                        "expected_value": iss.get("corrected", ""),
                    }
                    for iss in old_issues
                ],
                "summary": f"旧版 critic_report 回退: total_issues={old_summary.get('total_issues', 0) if isinstance(old_summary, dict) else 0}",
                "_legacy_fallback": True,
            }
        else:
            return original_ir, _error_critique("LLM 响应缺少 'critique' 字段（v2.0 critique_only 格式要求）")

    if not isinstance(critique_data, dict):
        return original_ir, _error_critique("LLM 响应中 'critique' 不是 JSON 对象")

    # Step 3: 校验 critique 结构
    validation_errors = _validate_critique(critique_data)

    # Step 4: 附加元数据
    critique_data["_validation_errors"] = validation_errors
    critique_data["_valid"] = len(validation_errors) == 0

    # Step 5: 成功 — 返回原始蓝图 + critique
    return original_ir, critique_data


def _error_critique(message: str) -> Dict[str, Any]:
    """构建错误 critique。"""
    return {
        "total_issues": 0,
        "pass_audit": False,
        "pass_audit_reason": "critique_parse_failed",
        "issues": [],
        "summary": message,
        "errors": [message],
        "_valid": False,
        "_validation_errors": [message],
    }


# ═══════════════════════════════════════════════
# Deterministic pre-scan
# ═══════════════════════════════════════════════

_LEGAL_DIMS = {"character", "body", "clothing", "pose", "expression",
               "composition", "scene", "lighting", "object", "style", "quality"}

_MOTION_KEYWORDS = [
    "hui shou", "zhuan shen", "ce zuo", "zhan li", "xing zou", "ben pao",
    "tang", "yi", "dun", "hui tou", "tai tou", "di tou", "ju shou", "hui shou",
    "mai bu", "tiao yue", "xuan zhuan", "fu shen",
]
# Actual Chinese keywords stored as list for matching
_MOTION_CN = [
    "回首", "转身", "侧坐", "坐", "站立",
    "行走", "奔跑", "躺", "倚", "蹲",
    "回头", "抬头", "低头", "举手", "挥手",
    "迈步", "跳跃", "旋转", "俯身",
]

_COMPOSITE_INDICATORS = [
    "发", "眸", "眼", "瞳", "肤",
    "少女", "少年", "男性", "女性",
    "男孩", "女孩",
    "身着", "穿着", "佩戴", "手持", "足軬",
]


def run_deterministic_pre_scan(kcs: list) -> list:
    """Scan key_concepts for deterministic issues (no LLM judgment needed).

    Shared by _e2e_nodes.py (test) and plugin.py (production).
    Returns critique issues in the same format as LLM critique output.
    """
    issues = []

    for kc in kcs:
        cid = kc.get("concept_id", "?")
        dim = kc.get("dimension", "")
        src = kc.get("source", "")
        imp = kc.get("importance", "")
        mc = kc.get("must_cover", False)
        cn = kc.get("text_cn", "")
        role = kc.get("prompt_role", "")

        # Rule 1: Illegal dimension
        if dim and dim not in _LEGAL_DIMS:
            issues.append({
                "concept_id": cid, "type": "dimension_mismatch",
                "severity": "error",
                "description": f"dimension '{dim}' not in legal set",
                "suggestion": "Reassign to closest legal dimension",
                "current_value": f"dimension={dim}",
                "expected_value": "dimension in legal set",
                "_source": "deterministic_pre_scan",
            })

        # Rule 2: user_stated + decorative
        if src == "user_stated" and imp == "decorative":
            issues.append({
                "concept_id": cid, "type": "layer_misclassification",
                "severity": "error",
                "description": "user_stated concept marked decorative",
                "suggestion": "Change importance to core or important",
                "current_value": f"source=user_stated, importance=decorative",
                "expected_value": "importance=core or important",
                "_source": "deterministic_pre_scan",
            })

        # Rule 3: defaulted + core
        if src == "defaulted" and imp == "core":
            issues.append({
                "concept_id": cid, "type": "layer_misclassification",
                "severity": "warn",
                "description": "defaulted concept marked core",
                "suggestion": "Downgrade to important or decorative",
                "current_value": f"source=defaulted, importance=core",
                "expected_value": "importance=important or decorative",
                "_source": "deterministic_pre_scan",
            })

        # Rule 4: restraint role + must_cover
        if role == "restraint" and mc:
            issues.append({
                "concept_id": cid, "type": "layer_misclassification",
                "severity": "warn",
                "description": "restraint concept has must_cover=true",
                "suggestion": "Set must_cover=false",
                "current_value": "must_cover=true, prompt_role=restraint",
                "expected_value": "must_cover=false",
                "_source": "deterministic_pre_scan",
            })

        # Rule 5: Motion keyword + dim=expression → should be pose
        if dim == "expression" and any(kw in cn for kw in _MOTION_CN):
            issues.append({
                "concept_id": cid, "type": "dimension_mismatch",
                "severity": "warn",
                "description": f"concept has motion keyword but dim=expression",
                "suggestion": "Change dimension to pose",
                "current_value": "dimension=expression",
                "expected_value": "dimension=pose",
                "_source": "deterministic_pre_scan",
            })

        # Rule 6: Composite field detection
        indicator_count = sum(1 for kw in _COMPOSITE_INDICATORS if kw in cn)
        if indicator_count >= 3:
            issues.append({
                "concept_id": cid, "type": "composite_field",
                "severity": "warn",
                "description": f"concept has {indicator_count} visual feature indicators",
                "suggestion": "Consider splitting into separate concepts",
                "current_value": f"text_cn={cn[:50]}",
                "expected_value": "N independent concepts or explicit composite label",
                "_source": "deterministic_pre_scan",
            })

    return issues
