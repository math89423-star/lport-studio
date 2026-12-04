# backend/app/services/workflow/workflow_node_enumerator.py
"""WorkflowNodeEnumerator — 确定性节点枚举器

0 LLM, 零网络依赖。
输入原始 workflow JSON, 输出全量 {class_type, count, node_ids, modes, locations} 全集。
覆盖顶层节点、子图 (definitions)、分组 (groups)。
包含 mute/bypass 节点, 仅排除虚拟 UI 节点白名单。

诊断链路与执行转换链路彻底分离:
- 缺失节点检测 → 消费 WorkflowNodeEnumerator (本模块)
- 模型提取 → 消费 WorkflowNodeEnumerator.raw_nodes + links
- 格式转换 → WorkflowConverter 回归执行服务本职
"""

from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

logger = logging.getLogger(__name__)


@dataclass
class NodeEntry:
    """单个 class_type 的聚合信息"""
    class_type: str
    count: int
    node_ids: List[int]
    modes: List[str]              # "normal" | "mute" | "bypass"
    locations: List[str]          # "top_level" | "definition:<key>" | "group"


@dataclass
class EnumerationResult:
    """枚举结果"""
    total_nodes: int
    unique_class_types: int
    entries: Dict[str, NodeEntry]
    raw_nodes: List[dict]         # 非虚拟节点完整数据 (含 widgets_values/inputs/type)
    links: List                   # 原始 links 列表 (供 link tracing)


class WorkflowNodeEnumerator:
    """确定性节点枚举器"""

    # 虚拟 UI 节点白名单 — 精确匹配, 不含功能性节点
    VIRTUAL_UI_NODES: Set[str] = {
        "Note",
        "Reroute",
        "PrimitiveNode",
        "Primitive",
    }

    # mode 含义映射 (ComfyUI 前端惯例)
    MODE_MAP = {0: "normal", 2: "mute", 4: "bypass"}

    @staticmethod
    def enumerate(workflow_json: dict) -> EnumerationResult:
        """入口: 输入 workflow JSON dict, 返回 EnumerationResult.

        同时支持两种 ComfyUI 格式:
        - 前端格式: {"nodes": [...], "links": [...]}
        - API 格式:  {"nodeId": {"class_type": ..., "inputs": {...}}, ...}

        Returns:
            EnumerationResult 含全量 class_type 统计 + raw_nodes + links
        """
        entries: Dict[str, NodeEntry] = {}
        raw_nodes: List[dict] = []
        links: List = []

        if not isinstance(workflow_json, dict):
            return EnumerationResult(0, 0, entries, raw_nodes, links)

        links = workflow_json.get("links", []) or []
        nodes = workflow_json.get("nodes", []) or []

        # ── 格式检测 ──
        is_frontend = isinstance(nodes, list) and len(nodes) > 0
        is_api = not is_frontend and any(
            isinstance(v, dict) and "class_type" in v
            for v in workflow_json.values()
        ) if workflow_json else False

        # ── 1. 前端格式: nodes + definitions + groups ──
        if is_frontend:
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                class_type = node.get("type") or node.get("class_type") or ""
                if not class_type:
                    continue
                if WorkflowNodeEnumerator._is_virtual_ui(class_type):
                    continue

                node_id = node.get("id")
                mode = node.get("mode", 0)
                mode_str = WorkflowNodeEnumerator.MODE_MAP.get(mode, str(mode))
                raw_nodes.append(node)

                if class_type not in entries:
                    entries[class_type] = NodeEntry(
                        class_type=class_type, count=0, node_ids=[], modes=[], locations=[])
                e = entries[class_type]
                e.count += 1
                e.node_ids.append(node_id)
                e.modes.append(mode_str)
                e.locations.append("top_level")

            # 子图 (definitions)
            definitions = workflow_json.get("definitions") or {}
            if isinstance(definitions, dict):
                for def_key, def_nodes in definitions.items():
                    if isinstance(def_nodes, list):
                        for dn in def_nodes:
                            if not isinstance(dn, dict):
                                continue
                            ct = dn.get("type") or dn.get("class_type") or ""
                            if not ct or WorkflowNodeEnumerator._is_virtual_ui(ct):
                                continue
                            node_id = dn.get("id")
                            mode = dn.get("mode", 0)
                            mode_str = WorkflowNodeEnumerator.MODE_MAP.get(mode, str(mode))
                            location = f"definition:{def_key}"
                            raw_nodes.append(dn)

                            if ct not in entries:
                                entries[ct] = NodeEntry(
                                    class_type=ct, count=0, node_ids=[], modes=[], locations=[])
                            e = entries[ct]
                            e.count += 1
                            e.node_ids.append(node_id)
                            e.modes.append(mode_str)
                            e.locations.append(location)

            # 分组 (groups)
            groups = workflow_json.get("groups") or []
            if isinstance(groups, list):
                for group in groups:
                    if not isinstance(group, dict):
                        continue
                    group_nodes = group.get("nodes") or []
                    if isinstance(group_nodes, list):
                        for gn in group_nodes:
                            if not isinstance(gn, dict):
                                continue
                            ct = gn.get("type") or gn.get("class_type") or ""
                            if not ct or WorkflowNodeEnumerator._is_virtual_ui(ct):
                                continue
                            node_id = gn.get("id")
                            mode = gn.get("mode", 0)
                            mode_str = WorkflowNodeEnumerator.MODE_MAP.get(mode, str(mode))
                            location = "group"
                            raw_nodes.append(gn)

                            if ct not in entries:
                                entries[ct] = NodeEntry(
                                    class_type=ct, count=0, node_ids=[], modes=[], locations=[])
                            e = entries[ct]
                            e.count += 1
                            e.node_ids.append(node_id)
                            e.modes.append(mode_str)
                            e.locations.append(location)

        # ── 2. API 格式: {"nodeId": {"class_type": ..., "inputs": {...}}, ...} ──
        elif is_api:
            for node_key, node_val in workflow_json.items():
                if not isinstance(node_val, dict):
                    continue
                class_type = node_val.get("class_type") or ""
                if not class_type:
                    continue
                if WorkflowNodeEnumerator._is_virtual_ui(class_type):
                    continue

                # 解析 node_id (可能是数字字符串或 int)
                try:
                    node_id = int(node_key)
                except (ValueError, TypeError):
                    node_id = node_key

                # 构建 frontend 兼容的 raw_node 用于模型提取
                inputs = node_val.get("inputs", {})
                fake_node = {
                    "id": node_id,
                    "type": class_type,
                    "class_type": class_type,
                    "mode": 0,
                    "widgets_values": [],   # API 格式 widget 值已在 inputs 中
                    "inputs": inputs,        # 直接带 inputs dict → Pass B 提取模型
                }
                raw_nodes.append(fake_node)

                if class_type not in entries:
                    entries[class_type] = NodeEntry(
                        class_type=class_type, count=0, node_ids=[], modes=[], locations=[])
                e = entries[class_type]
                e.count += 1
                e.node_ids.append(node_id)
                e.modes.append("normal")
                e.locations.append("top_level")

        total = len(raw_nodes)
        unique = len(entries)
        logger.info(f"[WorkflowNodeEnumerator] 枚举完成: {total} 个节点, {unique} 个唯一 class_type")

        return EnumerationResult(
            total_nodes=total,
            unique_class_types=unique,
            entries=entries,
            raw_nodes=raw_nodes,
            links=links,
        )

    @staticmethod
    def get_all_class_types(workflow_json: dict) -> Set[str]:
        """便捷方法: 返回所有 class_type 的集合"""
        result = WorkflowNodeEnumerator.enumerate(workflow_json)
        return set(result.entries.keys())

    @staticmethod
    def _is_virtual_ui(class_type: str) -> bool:
        """判断是否为虚拟 UI 节点 (不应算作缺失节点)"""
        ct = class_type.strip()
        if ct in WorkflowNodeEnumerator.VIRTUAL_UI_NODES:
            return True
        # 清除管道符后缀后再次检查 (如 "Reroute|rgthree")
        base = ct.split("|")[0].split("/")[0]
        if base in WorkflowNodeEnumerator.VIRTUAL_UI_NODES:
            return True
        return False
