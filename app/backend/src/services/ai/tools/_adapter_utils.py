"""统一 adapter 工具函数 — 三工具共用的输出契约和错误处理。

输出契约 (锁定):
  所有工具一律返回 {"query": <原始查询>, "candidates": [...], "found": true/false}
  错误/未命中: found=false + 空 candidates + 原因, 禁止抛裸异常炸对话链
  候选 Only: 工具返回候选, LLM 呈现给用户, 不替用户选

架构族兼容映射:
  SDXL 基座: Illustrious / NoobAI / Pony / Animagine 均为 SDXL 架构微调,
  共享 Danbooru 标签体系和工作流结构。模板查询时自动跨族展开。
⚠️ 模型资产 (checkpoint/LoRA) 不做跨族展开 — LoRA 按族训练不可互换。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

# ═══════════════════════════════════════════════════════════════════════════
# 架构族兼容映射 — 仅模板端 (提示词语法相同 → 模板/工作流互通)
# ⚠️ 模型资产不做跨族 — LoRA 按族训练不可互换
# ═══════════════════════════════════════════════════════════════════════════

# SDXL 基座的衍生模型族 (均为 SDXL 微调, 模板/工作流互通)
_SDXL_DERIVED = frozenset({"illustrious", "noobai", "pony", "animagine"})

# 子族 → 基座族 (模板查询方向: 子族展开到基座)
_SUB_TO_BASE: dict[str, str] = {
    sub: "sdxl" for sub in _SDXL_DERIVED
}


def expand_for_template_match(mf: Optional[str]) -> frozenset[str] | None:
    """模板匹配方向: 子族查询时展开到基座族。

    Illustrious/Pony/NoobAI/Animagine 与 SDXL 共享提示词语法/工作流结构 →
    查询 "illustrious" 模板时也匹配 model_family="sdxl" 的模板。
    ⚠️ 仅用于模板 — 模型资产 (checkpoint/LoRA) 族间不可互换。

    方向: 子族 → 基座 (单向)
    """
    if not mf:
        return None
    mf = mf.lower()
    base = _SUB_TO_BASE.get(mf)
    if base:
        return frozenset({mf, base})
    return frozenset({mf})



@dataclass
class AdapterResult:
    """统一工具返回体 — 候选列表 + 来源, 绝不返回结论."""
    query: str
    candidates: list[dict[str, Any]] = field(default_factory=list)
    found: bool = False
    source: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "query": self.query,
            "candidates": self.candidates,
            "found": self.found,
        }
        if self.source:
            d["source"] = self.source
        if self.reason:
            d["reason"] = self.reason
        return d


def make_result(query: str, candidates: list[dict[str, Any]], source: str = "") -> dict[str, Any]:
    """构造结果。candidates 非空时 found=true，空时自动降级为 found=false。"""
    if not candidates:
        return make_miss(query, "未找到匹配结果", source)
    return AdapterResult(
        query=query,
        candidates=candidates,
        found=True,
        source=source,
    ).to_dict()


def make_miss(query: str, reason: str = "", source: str = "") -> dict[str, Any]:
    """构造未命中结果 (found=false, candidates=[])。"""
    return AdapterResult(
        query=query,
        candidates=[],
        found=False,
        source=source,
        reason=reason,
    ).to_dict()


def json_result(result: dict[str, Any]) -> str:
    """将 dict 结果序列化为 JSON 字符串 (供 LLM 消费)。"""
    return json.dumps(result, ensure_ascii=False)


def safe_call(fn, *args, tool_name: str = "unknown", **kwargs) -> dict[str, Any]:
    """安全调用工具函数 — try/except 包装, 永返回 dict 不抛异常。

    无论 fn 抛出任何异常, 一律转为 found=false 结果,
    禁止裸异常炸穿对话链 (吸取 image_url 炸全链教训)。
    """
    try:
        result = fn(*args, **kwargs)
        if isinstance(result, dict):
            return result
        if isinstance(result, str):
            # 尝试解析 JSON 字符串
            try:
                return json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return make_miss(
                    query=str(args[0]) if args else "",
                    reason=f"工具返回非 JSON 字符串: {result[:200]}",
                    source=tool_name,
                )
        return make_miss(
            query=str(args[0]) if args else "",
            reason=f"工具返回未知类型: {type(result).__name__}",
            source=tool_name,
        )
    except Exception as e:
        return make_miss(
            query=str(args[0]) if args else "",
            reason=f"工具调用异常: {str(e)[:300]}",
            source=tool_name,
        )
