"""画布状态查询工具 — 让 Agent 查询当前管线画布上的节点/连线/选中状态。

工具:
  get_canvas_state — 返回当前画布摘要: 节点数、连线数、选中节点详情、执行状态
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from langchain_core.tools import tool

from src.services.ai.copilot.session_context import get_current_context
from ._adapter_utils import make_result, make_miss, json_result


class GetCanvasStateInput(BaseModel):
    """查询当前画布状态"""
    detail: str = Field(description="详细程度: 'summary' (节点数+连线数+选中节点名) / 'full' (含连线详情+未选中节点名)")


@tool(args_schema=GetCanvasStateInput)
def get_canvas_state(detail: str = "summary") -> str:
    """查询当前管线画布的状态: 节点数量、连线拓扑、当前选中的节点、执行状态。

    当用户询问"当前画布上有什么节点""选中了哪个节点""有哪些连线"
    "当前状态是什么"时使用。返回画布实时快照。

    ⚠️ 概念区分:
    - 本工具查的是画布上的管线节点 (pipeline nodes)，不是模型资产
    - 节点 ≠ 模型。节点是管线处理单元，模型是 checkpoints/LoRA
    - 查节点用本工具，查模型用 list_available_models
    """

    ctx = get_current_context()

    if ctx is None:
        return json_result(make_miss(
            "canvas_state",
            "当前无活跃画布上下文。请确认已打开管线编辑器并选中了画布。",
            "canvas_context",
        ))

    node_count = ctx.get("node_count", 0)
    edge_count = ctx.get("edge_count", 0)
    edge_summary = ctx.get("edge_summary", "") or "(无线)"
    selected_nodes = ctx.get("selected_nodes", "无")
    execution_error = ctx.get("execution_error")
    truncated = ctx.get("truncated", False)

    if execution_error:
        execution_status = f"上次执行失败: {execution_error}"
    else:
        execution_status = "空闲 (无执行错误)"

    candidates = [{
        "node_count": node_count,
        "edge_count": edge_count,
        "selected_nodes": selected_nodes,
        "execution_status": execution_status,
    }]

    if detail == "full":
        candidates[0]["edge_summary"] = edge_summary
        candidates[0]["truncated"] = truncated

    result = make_result("canvas_state", candidates, "canvas_context")
    result["note"] = (
        "画布快照为当前请求时刻的状态。"
        "节点详情需用户选中后查看，或从上下文 [可用节点类型] 获取节点类型定义。"
    )
    if truncated:
        result["warning"] = "节点列表因过长已被截断 (仅含前 30 个节点)"

    return json_result(result)
