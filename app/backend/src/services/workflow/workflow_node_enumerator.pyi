# backend/app/services/workflow/workflow_node_enumerator.pyi
"""WorkflowNodeEnumerator 接口定义 — 确定性节点枚举器

输入原始 workflow JSON (前端格式), 输出全量 class_type 统计。
覆盖顶层节点、子图(definitions)、分组(groups)。
仅排除虚拟 UI 节点白名单 (Note/Reroute/Primitive)。

约束:
- 0 LLM, 零网络依赖
- 包含 mute/bypass 节点 (诊断需要完整依赖集)
- 转换器回归执行服务本职, 不再为诊断服务
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

@dataclass
class NodeEntry:
    """单个 class_type 的聚合信息"""
    class_type: str
    count: int                                    # 实例数
    node_ids: List[int]                           # 所有节点 ID
    modes: List[str]                              # "normal" | "mute" | "bypass" (一一对应 node_ids)
    locations: List[str]                          # "top_level" | "definition:<key>" | "group"

@dataclass
class EnumerationResult:
    """枚举结果"""
    total_nodes: int                              # 总节点数 (排除虚拟 UI)
    unique_class_types: int
    entries: Dict[str, NodeEntry]                 # class_type → NodeEntry
    raw_nodes: List[dict]                         # 原始节点数据 (含 widgets_values/inputs, 含虚拟 UI)

class WorkflowNodeEnumerator:
    """确定性节点枚举器

    同时支持两种 ComfyUI 格式:
    - 前端格式: {"nodes": [...], "links": [...]}
    - API 格式:  {"nodeId": {"class_type": ..., "inputs": {...}}, ...}

    用法::

        result = WorkflowNodeEnumerator.enumerate(workflow_json)
        # 缺失节点检测:
        missing = set(result.entries.keys()) - object_info_keys
        # 模型提取 (API 格式会构造 frontend 兼容 raw_nodes):
        assets = WorkflowAnalyzer.extract_required_assets(result)
    """

    # 虚拟 UI 节点白名单 — class_type 匹配 (含子串匹配的变体)
    VIRTUAL_UI_PATTERNS: tuple = (
        "Note", "Reroute", "PrimitiveNode", "Primitive",
        "Context", "ContextNode", "Mute", "Bypass",
    )

    @staticmethod
    def enumerate(workflow_json: dict) -> EnumerationResult:
        """入口: 输入 workflow JSON dict, 返回 EnumerationResult"""
        ...

    @staticmethod
    def get_all_class_types(workflow_json: dict) -> Set[str]:
        """便捷方法: 返回所有 class_type 的集合"""
        ...
