# src/api/core/workflows.py
"""工作流模板 API（DDD 架构）"""

from flask import Blueprint, request, jsonify
from src.core.container import container
from src.application.dto.workflow_dto import GenerateWorkflowDTO
from src.utils.logger import global_logger

workflows_bp = Blueprint('workflows_ddd', __name__)


@workflows_bp.route('/', methods=['GET'])
def list_workflows():
    """
    列出工作流模板

    Query Parameters:
        published_only: bool - 是否只返回已发布的模板（默认 true）

    Returns:
        {
            "data": [WorkflowTemplateDTO, ...],
            "total": int
        }
    """
    try:
        published_only = request.args.get('published_only', 'true').lower() == 'true'

        use_case = container.list_workflows_use_case
        templates = use_case.execute(published_only=published_only)

        return jsonify({
            "data": [t.__dict__ for t in templates],
            "total": len(templates)
        }), 200

    except Exception as e:
        global_logger.error(f"列出工作流模板失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@workflows_bp.route('/<template_id>', methods=['GET'])
def get_workflow(template_id: str):
    """
    获取工作流模板详情

    Path Parameters:
        template_id: str - 模板 ID

    Returns:
        {
            "data": WorkflowTemplateDTO
        }
    """
    try:
        use_case = container.get_workflow_use_case
        template = use_case.execute(template_id)

        if not template:
            return jsonify({"error": f"模板不存在: {template_id}"}), 404

        return jsonify({"data": template.__dict__}), 200

    except Exception as e:
        global_logger.error(f"获取工作流模板失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@workflows_bp.route('/generate', methods=['POST'])
def generate_workflow():
    """
    生成工作流

    Request Body:
        {
            "template_id": str,
            "params": {
                "positive_prompt": str,
                "negative_prompt": str,
                "seed": int,
                ...
            }
        }

    Returns:
        {
            "data": {
                "workflow": dict - 生成的工作流 JSON
            }
        }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({"error": "请求体不能为空"}), 400

        template_id = data.get('template_id')
        params = data.get('params', {})

        if not template_id:
            return jsonify({"error": "template_id 不能为空"}), 400

        # 创建 DTO
        dto = GenerateWorkflowDTO(
            template_id=template_id,
            params=params
        )

        # 执行用例
        use_case = container.generate_workflow_use_case
        workflow = use_case.execute(dto)

        return jsonify({
            "data": {
                "workflow": workflow
            }
        }), 200

    except ValueError as e:
        global_logger.warning(f"生成工作流参数错误: {e}")
        return jsonify({"error": str(e)}), 400

    except Exception as e:
        global_logger.error(f"生成工作流失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500
