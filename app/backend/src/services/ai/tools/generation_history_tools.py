"""生图历史查询工具 — 让 Agent 能查看用户的生成历史。

工具:
  query_generation_history — 查询最近的生图记录 (prompt / 参数单 / 模型)
"""

from __future__ import annotations

import json
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result
from src.core.extensions import db
from src.models.task_log import TaskLog


def _task_to_candidate(task: TaskLog) -> dict:
    """将一条 TaskLog 记录转为 Agent 可消费的候选条目。"""
    # 解析 params JSON
    parsed_params = {}
    if task.params:
        try:
            parsed_params = json.loads(task.params) if isinstance(task.params, str) else task.params
        except Exception:
            pass

    # 提取模板信息 (params 可能是 {template_id, template_name, params: {...}} 或扁平 dict)
    template_id = None
    template_name = None
    inner_params = parsed_params
    if isinstance(parsed_params, dict):
        if "template_id" in parsed_params and "params" in parsed_params:
            template_id = parsed_params.get("template_id")
            template_name = parsed_params.get("template_name")
            inner_params = parsed_params.get("params", {})
        elif "template_id" in parsed_params:
            template_id = parsed_params.get("template_id")
            template_name = parsed_params.get("template_name")

    # 参数摘要: key 列表 + 少量关键值
    param_keys = []
    param_snippet = {}
    if isinstance(inner_params, dict):
        for k, v in inner_params.items():
            param_keys.append(k)
            # 对短值展示实际内容，长值只标类型
            if isinstance(v, str) and len(v) <= 80:
                param_snippet[k] = v
            elif isinstance(v, str):
                param_snippet[k] = f"<{len(v)} chars>"
            elif isinstance(v, (int, float, bool)):
                param_snippet[k] = v

    return {
        "task_id": task.id,
        "display_name": task.display_name or "",
        "prompt": (task.prompt or "")[:300],
        "negative_prompt": (task.negative_prompt or "")[:150],
        "param_keys": param_keys,
        "param_snippet": param_snippet,
        "template_id": template_id,
        "template_name": template_name,
        "checkpoint_name": task.checkpoint_name or "",
        "status": task.status,
        "engine_type": task.engine_type,
        "image_url": task.image_url or "",
        "is_favorite": task.is_favorite,
        "execution_time_ms": task.execution_time_ms or 0,
        "created_at": task.created_at.isoformat() + "Z" if task.created_at else "",
    }


# ═══════════════════════════════════════════════════════════════════════
# Tool: query_generation_history
# ═══════════════════════════════════════════════════════════════════════

class QueryGenerationHistoryInput(BaseModel):
    """查询用户的生图历史记录"""
    limit: int = Field(description="返回记录数量上限 (最多 30)")
    search: str = Field(description="按 prompt 关键词搜索，如 'cyberpunk' 'portrait'。不搜索时传空字符串")
    favorites_only: bool = Field(description="仅返回用户收藏的记录")


@tool(args_schema=QueryGenerationHistoryInput)
def query_generation_history(
    limit: int = 10,
    search: str = "",
    favorites_only: bool = False,
) -> str:
    """查询用户的生图历史记录。返回最近 N 条生成任务的摘要信息 (prompt、参数单键名、
    使用的模型等)。当用户询问"我之前生成了什么"、"那张图用了什么参数"、
    "复原上次的参数"、"用 XX 模型生成过什么"等问题时调用。

    触发场景: 用户提到历史记录/之前生成/对比调优/复原参数。
    不触发: 闲聊、纯知识问答、与用户生图历史无关的查询。
    """
    try:
        query = TaskLog.query.filter(
            TaskLog.status == "completed",
            TaskLog.is_deleted == False,  # noqa: E712
        )

        if favorites_only:
            query = query.filter(TaskLog.is_favorite == True)  # noqa: E712

        if search:
            query = query.filter(TaskLog.prompt.ilike(f"%{search}%"))

        tasks = query.order_by(TaskLog.created_at.desc()).limit(min(limit, 30)).all()

        if not tasks:
            reason = "暂无生成历史记录"
            if search:
                reason = f"未找到包含 '{search}' 的生成记录"
            elif favorites_only:
                reason = "暂无收藏的生成记录"
            return json_result(make_miss(
                search or "history",
                reason,
                "generation_history",
            ))

        candidates = [_task_to_candidate(t) for t in tasks]

        # 附加统计摘要
        total_count = TaskLog.query.filter(
            TaskLog.status == "completed",
            TaskLog.is_deleted == False,  # noqa: E712
        ).count()

        stats = {
            "total_completed": total_count,
            "returned": len(candidates),
            "favorites_only": favorites_only,
            "search": search if search else None,
        }

        result = make_result(
            search or "recent_generations",
            candidates,
            "generation_history",
        )
        result["stats"] = stats

        return json_result(result)

    except Exception as e:
        return json_result(make_miss(
            search or "history",
            f"查询生图历史失败: {str(e)[:200]}",
            "generation_history",
        ))
