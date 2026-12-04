"""资产库查询工具 — 让 Agent 查询本地已录入的模型资产。

工具:
  list_available_models — 列出所有已启用的 checkpoint 和 LoRA (名称/类型/架构族/语义角色)
"""

from __future__ import annotations

import json
from pydantic import BaseModel, Field
from langchain_core.tools import tool

from ._adapter_utils import make_result, make_miss, json_result


class ListAvailableModelsInput(BaseModel):
    """列出本地资产库中的模型"""
    asset_type: str = Field(description="筛选资产类型: 'checkpoint' 或 'lora'。不需要筛选时传空字符串")
    architecture_family: str = Field(description="按架构族筛选: 'sdxl' / 'pony' / 'illustrious' / 'noobai' / 'anima' / 'flux' / 'sd15'。不需要筛选时传空字符串")


@tool(args_schema=ListAvailableModelsInput)
def list_available_models(
    asset_type: str = "",
    architecture_family: str = "",
) -> str:
    """列出本地资产库中已启用的 checkpoint / LoRA 模型。
    返回精简摘要: 名称(name)、类型(type: checkpoint/lora)、架构族(family)、语义角色(role)。

    概念映射: checkpoint = 主模型 = diffusion model = 底模，三者是同一概念。

    ⚠️ 硬规则: 如果用户未明确指定要看哪种类型 (checkpoint/主模型/diffusion model / lora)，
    必须先反问用户想看主模型(checkpoint) 还是 LoRA，禁止在未确认类型的情况下
    一次性拉全量。用户说"模型"/"主模型"/"底模"/"diffusion model"时只查 checkpoint。

    触发场景: 用户指定了类型后调用；用户追问推荐/详情时按需调用。
    不触发: 闲聊、纯知识问答、用户尚未确认类型时。
    """
    try:
        from src.services.ai.asset_pack_resolver import AssetPackResolver

        a_type = asset_type.strip() if asset_type else None
        arch = architecture_family.strip().lower() if architecture_family else None

        checkpoints = AssetPackResolver.get_all_enabled_assets(
            "checkpoint", require_metadata=True
        )
        # diffusion_model 在数据库中为独立 asset_type，但概念上等同 checkpoint
        diffusion_models = AssetPackResolver.get_all_enabled_assets(
            "diffusion_model", require_metadata=True
        )
        checkpoints = checkpoints + diffusion_models

        loras = AssetPackResolver.get_all_enabled_assets(
            "lora", require_metadata=True
        )

        # 过滤
        if a_type == "checkpoint":
            loras = []
        elif a_type == "lora":
            checkpoints = []
            diffusion_models = []

        if arch:
            checkpoints = [c for c in checkpoints
                           if (c.get("architecture_family") or "").lower() == arch]
            loras = [l for l in loras
                     if (l.get("architecture_family") or "").lower() == arch]

        def _format_asset(asset: dict) -> dict:
            meta = asset.get("metadata") or {}
            display_name = meta.get("display_name", "") or asset.get("filename", "")
            raw_type = asset.get("asset_type", "")
            # 标准化: diffusion_model 在概念上等同 checkpoint
            if raw_type == "diffusion_model":
                raw_type = "checkpoint"
            return {
                "name": display_name,
                "type": raw_type,
                "family": asset.get("architecture_family", "") or "未分类",
                "role": asset.get("semantic_role", "") or None,
            }

        checkpoint_list = [_format_asset(c) for c in checkpoints]
        lora_list = [_format_asset(l) for l in loras]

        candidates = checkpoint_list + lora_list

        if not candidates:
            reason = "资产库中暂无已录入元数据的模型"
            if arch:
                reason = f"资产库中无架构族为 '{architecture_family}' 的模型"
            elif a_type:
                reason = f"资产库中无类型为 '{asset_type}' 的模型"
            return json_result(make_miss(
                f"type={asset_type}, arch={architecture_family}",
                reason,
                "asset_library",
            ))

        result = make_result(
            f"type={asset_type}, arch={architecture_family}",
            candidates,
            "asset_library",
        )
        result["stats"] = {
            "total": len(candidates),
            "checkpoints": len(checkpoint_list),
            "loras": len(lora_list),
        }

        return json_result(result)

    except Exception as e:
        return json_result(make_miss(
            f"type={asset_type}, arch={architecture_family}",
            f"查询资产库失败: {str(e)[:200]}",
            "asset_library",
        ))
