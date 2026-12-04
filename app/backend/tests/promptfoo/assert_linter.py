#!/usr/bin/env python3
"""promptfoo Python assertion: 运行 ProposalLinter 全套 13 条规则。

promptfoo 调用约定:
  入参: {assertion, prompt, output, test}
  返回: {pass: bool, score: float, reason: str}

在 promptfoo 的 Python 环境中: sys.path 自动含项目根目录。
"""

import json as _json
import sys
import os
from pathlib import Path
from typing import Any

# 确保 backend 在 Python path 中
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _extract_json(text: str) -> dict:
    """从 LLM 输出中提取 JSON 对象。"""
    text = text.strip()
    # 直接解析
    try:
        return _json.loads(text)
    except _json.JSONDecodeError:
        pass
    # 移除 markdown fence
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines)
        try:
            return _json.loads(text)
        except _json.JSONDecodeError:
            pass
    # 移除 Thinking: 前缀 (DeepSeek/Claude reasoning)
    thinking_marker = "Thinking:"
    think_idx = text.find(thinking_marker)
    if think_idx != -1:
        # 找 Thinking: 之后的 JSON 内容
        # 常见模式: "Thinking: ... (reasoning) ... { ... JSON ... }"
        after_think = text[think_idx + len(thinking_marker):]
        # 尝试在 Thinking 之后找 JSON
        import re
        json_match = re.search(r'\{.*\}', after_think, re.DOTALL)
        if json_match:
            try:
                return _json.loads(json_match.group())
            except _json.JSONDecodeError:
                pass
        # 如果 Thinking 后没有 JSON，尝试整个文本的最后一个 JSON
        brace_start = text.rfind('{')
        brace_end = text.rfind('}')
        if brace_start != -1 and brace_end > brace_start:
            try:
                return _json.loads(text[brace_start:brace_end + 1])
            except _json.JSONDecodeError:
                pass

    # 正则提取
    import re
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try:
            return _json.loads(match.group())
        except _json.JSONDecodeError:
            pass
    return {}


def _load_pack(case_id: str) -> dict:
    """从生成的 cases/ 目录加载 InspectionContextPack。"""
    cases_dir = Path(__file__).resolve().parent / "cases"
    case_file = cases_dir / f"{case_id}.json"
    if case_file.exists():
        data = _json.loads(case_file.read_text(encoding="utf-8"))
        return data.get("pack", {})
    return {}


def run_linter_assert(output: str, context: dict) -> dict:
    """promptfoo assertion 入口。

    Args:
        output: LLM 原始输出文本
        context: promptfoo 提供的上下文 {prompt, test: {vars}, ...}

    Returns:
        {pass: bool, score: float, reason: str}
    """
    case_id = context.get("test", {}).get("vars", {}).get("case_id", "unknown")
    pack = _load_pack(case_id)

    if not pack:
        return {
            "pass": False,
            "score": 0.0,
            "reason": f"[{case_id}] PACK_NOT_FOUND: 找不到用例 pack 文件",
        }

    # 1. 解析 LLM 输出
    raw_output = _extract_json(output)

    if not raw_output or raw_output == {}:
        return {
            "pass": False,
            "score": 0.0,
            "reason": f"[{case_id}] JSON_PARSE_FAILED: LLM 输出不是合法 JSON",
        }

    if "raw_text" in raw_output:
        return {
            "pass": False,
            "score": 0.1,
            "reason": f"[{case_id}] JSON_EXTRACT_FAILED: 仅回退到 raw_text",
        }

    # 2. 运行 ProposalLinter
    try:
        from src.schemas.static_review_ir import InspectionContextPack, ReviewProposalIR
        from src.services.proposal_linter import ProposalLinter

        context_pack = InspectionContextPack(**pack)
        linter = ProposalLinter()
        result = linter.lint(raw_output, context_pack)

        if result.ok:
            proposal_count = len(raw_output.get("proposals", []))
            finding_count = len(raw_output.get("findings", []))
            return {
                "pass": True,
                "score": 1.0,
                "reason": (
                    f"[{case_id}] ✅ LINTER_PASS | "
                    f"findings={finding_count}, proposals={proposal_count}"
                ),
            }
        else:
            codes = [f.code if hasattr(f, 'code') else f.get('code', '?') for f in result.failures]
            details = "; ".join(
                f"{f.code if hasattr(f, 'code') else f.get('code', '?')}: "
                f"{(f.message if hasattr(f, 'message') else f.get('message', ''))[:80]}"
                for f in result.failures
            )
            return {
                "pass": False,
                "score": 0.0 if any(
                    c in ("RAW_OUTPUT_NOT_JSON", "SCHEMA_INVALID")
                    for c in codes
                ) else 0.3,
                "reason": f"[{case_id}] ❌ LINTER_FAIL | codes={codes} | {details}",
            }

    except Exception as e:
        import traceback
        return {
            "pass": False,
            "score": 0.0,
            "reason": f"[{case_id}] ASSERT_ERROR: {str(e)}",
        }
