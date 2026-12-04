# src/domain/plugin/entities/pipeline.py
"""管线领域实体"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import networkx as nx


@dataclass
class PipelineNode:
    """管线节点值对象"""
    id: str
    type: str
    data: Dict[str, Any]


@dataclass
class PipelineEdge:
    """管线连接值对象"""
    from_node: str
    to_node: str
    source_handle: Optional[str] = None  # 源端口名（输出端口）
    target_handle: Optional[str] = None  # 目标端口名（输入端口）


class Pipeline:
    """
    管线领域实体

    职责：
    - 管理节点和连接
    - 验证管线有效性
    - 计算执行顺序
    """

    def __init__(
        self,
        pipeline_id: str,
        nodes: List[PipelineNode],
        edges: List[PipelineEdge],
        created_at: Optional[datetime] = None
    ):
        self._id = pipeline_id
        self._nodes = nodes
        self._edges = edges
        self._created_at = created_at or datetime.utcnow()
        self._execution_order: Optional[List[str]] = None
        self._validate()

    def _validate(self):
        """验证管线有效性"""
        if not self._id:
            raise ValueError("管线 ID 不能为空")
        node_ids = [n.id for n in self._nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("节点 ID 必须唯一")
        node_id_set = set(node_ids)
        for edge in self._edges:
            if edge.from_node not in node_id_set:
                raise ValueError(f"边引用的起始节点不存在: {edge.from_node}")
            if edge.to_node not in node_id_set:
                raise ValueError(f"边引用的目标节点不存在: {edge.to_node}")

    @property
    def id(self) -> str:
        return self._id

    @property
    def nodes(self) -> List[PipelineNode]:
        return self._nodes

    @property
    def edges(self) -> List[PipelineEdge]:
        return self._edges

    def get_execution_order(self) -> List[str]:
        """获取执行顺序（拓扑排序）"""
        if self._execution_order is not None:
            return self._execution_order
        self._execution_order = self._build_execution_order()
        return self._execution_order

    def _build_execution_order(self) -> List[str]:
        """
        构建执行顺序（使用 NetworkX 拓扑排序）

        优势：
        - 工业级实现，更健壮
        - 自动检测环
        - 支持复杂图分析
        """
        G = self._build_graph()

        # 检测环
        if not nx.is_directed_acyclic_graph(G):
            cycles = list(nx.simple_cycles(G))
            raise ValueError(f"管线中存在循环依赖: {cycles[0] if cycles else '未知'}")

        # 拓扑排序
        try:
            return list(nx.topological_sort(G))
        except nx.NetworkXError as e:
            raise ValueError(f"拓扑排序失败: {e}")

    def _build_graph(self) -> nx.DiGraph:
        """构建 NetworkX 有向图"""
        G = nx.DiGraph()

        # 添加节点
        for node in self._nodes:
            G.add_node(node.id, type=node.type, data=node.data)

        # 添加边
        for edge in self._edges:
            G.add_edge(edge.from_node, edge.to_node)

        return G

    def get_parallel_levels(self) -> List[List[str]]:
        """
        获取可并行执行的节点分组

        返回：[[level0_nodes], [level1_nodes], ...]
        每个 level 内的节点可以并行执行
        """
        G = self._build_graph()
        return [list(generation) for generation in nx.topological_generations(G)]

    def get_critical_path(self) -> List[str]:
        """
        获取关键路径（最长执行链）

        用于识别性能瓶颈
        """
        G = self._build_graph()
        try:
            return nx.dag_longest_path(G)
        except nx.NetworkXError:
            return []

    def get_node_by_id(self, node_id: str) -> Optional[PipelineNode]:
        """根据 ID 获取节点"""
        for node in self._nodes:
            if node.id == node_id:
                return node
        return None

    def get_incoming_edges(self, node_id: str) -> List[PipelineEdge]:
        """获取所有指向某节点的入边"""
        return [e for e in self._edges if e.to_node == node_id]

    def get_outgoing_edges(self, node_id: str) -> List[PipelineEdge]:
        """获取所有从某节点出发的出边"""
        return [e for e in self._edges if e.from_node == node_id]

    def get_downstream_nodes(self, node_id: str) -> List[str]:
        """获取某节点的所有下游节点（拓扑序，不含自身）。

        用于 rerun-from-node：确定从 start_node 往下游跑哪些节点。
        以及 agent 影响分析：改某节点参数 → 列出受影响的下游节点。
        """
        G = self._build_graph()
        if node_id not in G:
            raise ValueError(f"节点不存在: {node_id}")
        descendants = nx.descendants(G, node_id)
        execution_order = self.get_execution_order()
        return [nid for nid in execution_order if nid in descendants]
