"""上下文装配: Layer 构建 + ContextAssembly 容器 + token 估算 — 从 chat_service.py 提取。

职责:
- _build_layer1_static / _build_layer2_session / _build_layer3_canvas / _build_layer3_creative:
  Layer 1~3 System Prompt 组装 (静态→会话→动态, 按缓存友好度分层)
- ContextAssembly: 上下文装配结果容器 (messages + system_prompt + 元数据)
- _estimate_input_tokens: Class A token 预算估算

依赖: prompt_loader + text_utils (同包); ChatService 类方法 (inline import 避免循环)
"""

from __future__ import annotations

import json
from typing import Any, Dict

from src.services.ai.copilot.prompt_loader import _get_layer_templates
from src.services.ai.copilot.prompt_loader import _safe_format


class ContextAssembly:
    """上下文装配结果 — PHASE 1 上下文装配阶段的产出。

    将资料/VLM/条件块/层/历史组装为完整消息链 + Layer 1 system_prompt,
    供 PHASE 2 (LLM 调用) 直接消费。
    """
    __slots__ = ('messages', 'system_prompt', 'referenced_attachments', 'vlm_unavailable')

    def __init__(
        self,
        messages: list[dict[str, Any]],
        system_prompt: str,
        referenced_attachments: list[dict[str, Any]],
        vlm_unavailable: bool = False,
    ):
        self.messages = messages
        self.system_prompt = system_prompt
        self.referenced_attachments = referenced_attachments
        self.vlm_unavailable = vlm_unavailable


# Class A 输入 token 预算上限 (16k 窗口留 2k 输出余量)
_CLASS_A_TOKEN_BUDGET: int = 14_000


def _estimate_input_tokens(messages: list[dict[str, Any]], system_prompt: str) -> int:
    """估算 PHASE 2 输入 token 总数 (Layer 1 + 消息链)。

    使用 tiktoken cl100k_base 编码器, 与 ChatResult 的 token 统计同源。
    Class A 硬上限: 16k 窗口, 输入预算 ≤ 14k (留 2k 给输出)。
    """
    from src.services.ai.token_counter import count_text_tokens
    total = count_text_tokens(system_prompt or "")
    for m in (messages or []):
        total += count_text_tokens(m.get("content", "") or "")
    return total


# ═══════════════════════════════════════════════════════════════════════════
# Layer 1~3 System Prompt 组装 (按缓存友好度分层)
# ═══════════════════════════════════════════════════════════════════════════
# 从 ChatService 静态方法提取为独立函数。
# 需调用 ChatService 静态方法时使用 inline import 避免循环依赖。


def _build_layer1_static(domain: str = "pipeline") -> str:
    """组装 Layer 1 静态 System Prompt — 不含任何每轮变化的动态值。

    pipeline: 注入 available_node_types (app 生命周期内不变)。
    creative: 纯静态, 无占位符。
    """
    templates = _get_layer_templates(domain)
    if domain.startswith("creative"):
        return templates["1"]  # 纯静态, 无占位符
    # inline import 避免循环: context_assembler → chat_service
    from src.services.ai.copilot.chat_service import ChatService
    available_node_types = ChatService._get_available_node_types()
    return _safe_format(templates["1"],
        available_node_types=available_node_types,
    )


def _build_layer2_session(domain: str = "pipeline") -> str:
    """组装 Layer 2 会话级 System Prompt。

    pipeline: 空 (模型列表已移至 CONDITION:model_list 按需注入)。
    creative: 仅模板列表 (很小, 始终注入), 模型列表同样按需注入。
    """
    templates = _get_layer_templates(domain)

    if domain.startswith("creative"):
        from src.services.ai.copilot.chat_service import ChatService
        available_templates = ChatService._get_available_templates()
        return _safe_format(templates["2"],
            available_templates=available_templates,
        )
    else:
        # pipeline Layer 2 已空
        return ""


def _build_layer3_canvas(context: Dict[str, Any], domain: str = "pipeline") -> str:
    """组装 Layer 3 画布状态 (pipeline 域) — 每轮变化的动态值, 放最末。

    含 instance_status (GPUWatchdog 实时快照) — 实例状态每轮可能变化,
    从 Layer 2 移至 Layer 3 以保护 Layer 1+2+历史 的前缀缓存命中。
    """
    from src.services.ai.copilot.chat_service import ChatService

    templates = _get_layer_templates(domain)
    node_count = context.get("node_count", 0)
    edge_count = context.get("edge_count", 0)
    edge_summary = context.get("edge_summary", "") or "(无线)"
    selected_nodes = context.get("selected_nodes", "无")
    execution_error = context.get("execution_error")
    instance_status = ChatService._get_instance_status()

    if execution_error:
        execution_status = f"上次执行失败: {execution_error}"
    else:
        execution_status = "空闲 (无执行错误)"

    truncation_notice = ""
    if context.get("truncated"):
        truncation_notice = (
            "[注意] 画布节点列表过长已被截断 (仅注入前 30 个节点)。"
            "如果你需要了解未列出的节点, 请直接询问用户。"
        )

    return _safe_format(templates["3"],
        node_count=node_count,
        edge_count=edge_count,
        edge_list=edge_summary,
        selected_nodes=selected_nodes,
        execution_status=execution_status,
        truncation_notice=truncation_notice,
        instance_status=instance_status,
    )


def _build_layer3_creative(context: Dict[str, Any], domain: str = "creative") -> str:
    """组装 Layer 3 参数单状态 (creative 域) — 每轮变化的动态值。

    含 instance_status (GPUWatchdog 实时快照) — 实例状态每轮可能变化,
    从 Layer 2 移至 Layer 3 以保护 Layer 1+2+历史 的前缀缓存命中。
    """
    from src.services.ai.copilot.chat_service import ChatService

    templates = _get_layer_templates(domain)
    mode = context.get("mode", "txt2img")
    template_id = context.get("template_id", "")
    template_name = context.get("template_name", "未知")
    model_family = context.get("model_family", "") or "未设定"
    param_count = context.get("param_count", 0)
    instance_status = ChatService._get_instance_status()

    # 参数结构摘要: 参数名+类型的简明列表
    schema_raw = context.get("schema_summary", "无")
    schema_summary = schema_raw if schema_raw else "无"

    # 参数当前值摘要 — JSON → 行式列表 (每行一个 key: value)
    # 原始 JSON 对 8B 模型不友好: 注意力衰减导致早期 key (ckpt_name 等) 易丢失
    values_raw = context.get("values_summary", "")
    if values_raw and values_raw != "无":
        try:
            parsed = json.loads(values_raw)
            lines: list[str] = []
            for k, v in parsed.items():
                if v is None or v == '':
                    lines.append(f"  {k}: (空)")
                else:
                    lines.append(f"  {k}: {v}")
            values_summary = '\n'.join(lines) if lines else "无"
        except (json.JSONDecodeError, TypeError):
            values_summary = values_raw  # 保底: 原样透传
    else:
        values_summary = "无"

    return _safe_format(templates["3"],
        mode=mode,
        template_id=template_id,
        template_name=template_name,
        model_family=model_family,
        param_count=param_count,
        schema_summary=schema_summary,
        values_summary=values_summary,
        instance_status=instance_status,
    )
