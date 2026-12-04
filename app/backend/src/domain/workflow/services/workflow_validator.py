# src/domain/workflow/services/workflow_validator.py
"""工作流验证器领域服务"""

from typing import Dict, Any, List, Set

from src.utils.logger import global_logger


class WorkflowValidator:
    """
    工作流验证器领域服务

    职责：验证工作流的完整性和正确性
    """

    @staticmethod
    def validate_workflow_structure(workflow: Dict[str, Any]) -> bool:
        """
        验证工作流结构

        Args:
            workflow: 工作流字典

        Returns:
            是否有效
        """
        if not isinstance(workflow, dict):
            global_logger.error("工作流必须是字典类型")
            return False

        # 检查是否为空
        if not workflow:
            global_logger.error("工作流不能为空")
            return False

        # 检查是否为 ComfyUI API 格式
        is_api_format = "nodes" not in workflow

        if is_api_format:
            # API 格式：{"3": {"inputs": {...}}, "4": {...}}
            for node_id, node in workflow.items():
                if not isinstance(node, dict):
                    global_logger.error(f"节点 {node_id} 必须是字典类型")
                    return False

                if "inputs" not in node:
                    global_logger.error(f"节点 {node_id} 缺少 inputs 字段")
                    return False

                if "class_type" not in node:
                    global_logger.error(f"节点 {node_id} 缺少 class_type 字段")
                    return False

        else:
            # Frontend 格式：{"nodes": [...], "links": [...]}
            if "nodes" not in workflow or not isinstance(workflow["nodes"], list):
                global_logger.error("Frontend 格式工作流缺少 nodes 数组")
                return False

        return True

    @staticmethod
    def extract_required_assets(workflow: Dict[str, Any]) -> Dict[str, Set[str]]:
        """提取工作流所需的资产 — 委托给统一的 WorkflowAnalyzer."""
        from src.services.workflow.workflow_analyzer import WorkflowAnalyzer
        return WorkflowAnalyzer.extract_required_assets(workflow)
