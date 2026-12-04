"""
测试端口路由
"""

import pytest
import sys
from pathlib import Path

# 添加 src 到路径
backend_src = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(backend_src))

from domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge


class TestPortRouting:
    """测试端口级路由"""

    def test_pipeline_edge_with_handles(self):
        """测试 PipelineEdge 支持端口句柄"""
        edge = PipelineEdge(
            from_node="node1",
            to_node="node2",
            source_handle="output1",
            target_handle="input1"
        )

        assert edge.from_node == "node1"
        assert edge.to_node == "node2"
        assert edge.source_handle == "output1"
        assert edge.target_handle == "input1"

    def test_pipeline_edge_without_handles(self):
        """测试 PipelineEdge 向后兼容（无端口句柄）"""
        edge = PipelineEdge(
            from_node="node1",
            to_node="node2"
        )

        assert edge.from_node == "node1"
        assert edge.to_node == "node2"
        assert edge.source_handle is None
        assert edge.target_handle is None

    def test_pipeline_with_port_routing(self):
        """测试管线支持端口路由"""
        nodes = [
            PipelineNode(id="node1", type="text_input", data={}),
            PipelineNode(id="node2", type="text_output", data={}),
        ]

        edges = [
            PipelineEdge(
                from_node="node1",
                to_node="node2",
                source_handle="text",
                target_handle="text"
            )
        ]

        pipeline = Pipeline(
            pipeline_id="test_pipeline",
            nodes=nodes,
            edges=edges
        )

        assert len(pipeline.edges) == 1
        assert pipeline.edges[0].source_handle == "text"
        assert pipeline.edges[0].target_handle == "text"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
