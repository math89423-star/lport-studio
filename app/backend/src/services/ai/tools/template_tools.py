"""创作模板查询工具 — 让 Agent 查询平台上已发布的参数单模板。

工具:
  list_available_templates — 列出所有已发布的创作模板 (id/名称/模型族/任务类型/引擎范围)

架构族兼容映射: SDXL 基座的微调模型 (Illustrious/Pony/NoobAI/Animagine) 与 SDXL 模板
共享 Danbooru 标签体系和工作流结构，查询时自动展开匹配。
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result, expand_for_template_match


class ListAvailableTemplatesInput(BaseModel):
    """列出平台上已发布的创作模板"""
    model_family: str = Field(description="按模型族筛选: 'anima' / 'pony' / 'illustrious' / 'noobai' / 'sdxl' / 'animagine' / 'flux'。不需要筛选时传空字符串")
    task_type: str = Field(description="按任务类型筛选: 'txt2img' / 'img2img' / 'inpaint'。不需要筛选时传空字符串")
    engine_scope: str = Field(description="按引擎范围筛选: 'local' (本地) / 'cloud' (云端)。不需要筛选时传空字符串")


@tool(args_schema=ListAvailableTemplatesInput)
def list_available_templates(
    model_family: str = "",
    task_type: str = "",
    engine_scope: str = "",
) -> str:
    """列出平台上已发布的创作模板 (参数单模版)。

    返回模板摘要: 名称(name)、ID(id)、模型族(model_family)、任务类型(task_type)、
    引擎范围(engine_scope)、描述(description)。

    ⚠️ 概念区分 (硬规则):
    - 模板 (template) = 参数单 (param sheet) = 工作流 (workflow, 在本页面语境下)
    - 模板 ≠ 模型 (model/checkpoint/LoRA)
    - 当用户说"模版""模板""参数单""工作流"时，用本工具而非 list_available_models

    触发场景: 用户询问有哪些模板可切换、列出模板、搜索特定模型族的模板等。
    """

    try:
        from src.models.workflow_template import WorkflowTemplate

        query_parts = []
        if model_family:
            query_parts.append(f"model_family={model_family.strip().lower()}")
        if task_type:
            query_parts.append(f"task_type={task_type.strip().lower()}")
        if engine_scope:
            query_parts.append(f"engine_scope={engine_scope.strip().lower()}")
        query_str = ", ".join(query_parts) if query_parts else "all"

        templates = WorkflowTemplate.query.filter_by(is_published=True) \
            .order_by(WorkflowTemplate.sort_order, WorkflowTemplate.name).all()

        # 应用过滤
        mf = model_family.strip().lower() if model_family else None
        tt = task_type.strip().lower() if task_type else None
        es = engine_scope.strip().lower() if engine_scope else None

        # 架构兼容展开: e.g. "illustrious" → {"illustrious", "sdxl"}
        mf_expanded = expand_for_template_match(mf)

        filtered = []
        for t in templates:
            t_mf = (t.model_family or "").lower()
            if mf_expanded is not None and t_mf not in mf_expanded:
                continue
            if tt and (t.task_type or "").lower() != tt:
                continue
            if es and (t.engine_scope or "").lower() != es:
                continue
            filtered.append(t)

        if not filtered:
            reason = "平台上暂无已发布的创作模板"
            if model_family:
                expanded_note = ""
                if mf_expanded and len(mf_expanded) > 1:
                    others = sorted(mf_expanded - {mf})
                    expanded_note = f" (已跨架构展开: {', '.join(others)} 族同属 SDXL 基座)"
                reason = f"无模型族为 '{model_family}' 的已发布模板{expanded_note}"
            elif task_type:
                reason = f"无任务类型为 '{task_type}' 的已发布模板"
            return json_result(make_miss(query_str, reason, "workflow_template"))

        candidates = []
        for t in filtered:
            candidates.append({
                "id": t.id,
                "name": t.name,
                "model_family": t.model_family or "未指定",
                "task_type": t.task_type or "",
                "engine_scope": t.engine_scope or "local",
                "description": (t.description or "")[:200],
            })

        result = make_result(query_str, candidates, "workflow_template")
        result["stats"] = {
            "total": len(candidates),
        }

        return json_result(result)

    except Exception as e:
        return json_result(make_miss(
            f"model_family={model_family}, task_type={task_type}",
            f"查询模板列表失败: {str(e)[:200]}",
            "workflow_template",
        ))
