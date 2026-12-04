# src/domain/workflow/services/template_engine.py
"""模板引擎领域服务"""

import copy
import random
from typing import Dict, Any, Optional

from src.domain.workflow.entities.workflow_template import WorkflowTemplate
from src.domain.workflow.value_objects.exposed_param import ExposedParam
from src.utils.logger import global_logger


class TemplateEngine:
    """
    模板引擎领域服务

    职责：将参数安全地注入到工作流中
    """

    @staticmethod
    def generate_workflow(template: WorkflowTemplate, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        将参数注入到原始工作流中

        Args:
            template: 工作流模板
            params: 参数字典 {key: value}

        Returns:
            注入参数后的工作流

        Raises:
            ValueError: 模板数据无效
        """
        if not template.api_workflow:
            raise ValueError("无效的模板数据：api_workflow 为空")

        # 深拷贝工作流，避免修改原始数据
        workflow = copy.deepcopy(template.api_workflow)

        # 获取可见参数（hidden != true）
        visible_params = template.get_visible_params()

        if not visible_params:
            global_logger.warning(f"⚠️ 模板 [{template.id}] 未定义参数 Schema 映射表，原样返回只读工作流。")
            return workflow

        # 构建参数索引：key -> ExposedParam
        param_index = {p.key: p for p in visible_params}

        global_logger.info(f"🔍 [TemplateEngine] 模板 [{template.id}] Schema 参数数量: {len(param_index)}")
        global_logger.info(f"🔍 [TemplateEngine] 传入参数数量: {len(params)}")
        global_logger.info(f"🔍 [TemplateEngine] 传入参数 keys: {list(params.keys())}")

        # 遍历传入的参数
        for param_key, param_value in params.items():
            # 验证参数是否在允许列表中
            param_def = param_index.get(param_key)

            if not param_def:
                global_logger.debug(f"🛡️ 拦截：参数 '{param_key}' 不在模板合法暴露列表中，已被屏蔽。")
                continue

            # 注入参数到工作流
            TemplateEngine._inject_param(workflow, param_def, param_value)

        return workflow

    @staticmethod
    def _inject_param(workflow: Dict[str, Any], param_def: ExposedParam, param_value: Any):
        """
        将参数注入到工作流中

        Args:
            workflow: 工作流字典
            param_def: 参数定义
            param_value: 参数值
        """
        inject_list = param_def.inject

        if not inject_list:
            global_logger.warning(f"⚠️ 参数 '{param_def.key}' 的映射规则(inject)缺失，跳过注入。")
            return

        # 获取期望的类型
        expected_type = param_def.value_type or param_def.type

        # 遍历所有注入点
        for inject_target in inject_list:
            node_id = inject_target.node_id
            field_name = inject_target.field

            # 寻址节点
            target_node = TemplateEngine._find_node(workflow, node_id)

            if not target_node:
                global_logger.warning(f"⚠️ 未能在工作流中寻址到 Node ID [{node_id}]，'{param_def.key}' 注入失败。")
                continue

            # 定位到节点的 inputs 域
            if "inputs" not in target_node:
                global_logger.warning(f"⚠️ Node [{node_id}] 缺乏标准的 'inputs' 字典结构。")
                continue

            try:
                # 类型转换
                safe_value = TemplateEngine._cast_type(param_value, expected_type)

                # 特殊处理：seed = -1 时生成随机种子
                if expected_type == "seed" and safe_value == -1:
                    safe_value = random.randint(0, 0xffffffffffffffff)
                    global_logger.info(f"🎲 [Slot-Filling] seed=-1 已替换为随机种子: {safe_value}")

                target_node["inputs"][field_name] = safe_value
                global_logger.info(f"✅ [Slot-Filling] 成功注入: {param_def.key} -> Node({node_id}).{field_name} = {safe_value}")
            except Exception as e:
                global_logger.error(f"❌ [Slot-Filling] 参数 '{param_def.key}' 类型转换崩溃: {e}")

    @staticmethod
    def _find_node(workflow: Dict[str, Any], node_id: str) -> Optional[Dict[str, Any]]:
        """
        在工作流中查找节点

        Args:
            workflow: 工作流字典
            node_id: 节点 ID

        Returns:
            节点字典，如果未找到返回 None
        """
        if not isinstance(workflow, dict):
            return None

        # 纯粹的 ComfyUI API 格式 ({"3": {"inputs": {...}}, "4": {...}})
        if "nodes" not in workflow:
            return workflow.get(node_id)

        # 兼容 WebUI Graph 格式
        if "nodes" in workflow and isinstance(workflow["nodes"], list):
            for node in workflow["nodes"]:
                if str(node.get("id")) == node_id:
                    return node

        return None

    @staticmethod
    def _cast_type(value: Any, target_type: str) -> Any:
        """
        类型转换

        Args:
            value: 原始值
            target_type: 目标类型

        Returns:
            转换后的值
        """
        target_type = str(target_type).lower()

        if value is None:
            return ""

        # 精确类型
        if target_type == "int":
            return int(float(value))

        elif target_type == "float":
            return float(value)

        elif target_type == "string":
            return str(value)

        elif target_type == "bool":
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "on")
            return bool(value)

        # 兼容旧的 UIType
        elif target_type == "seed":
            return int(float(value))

        elif target_type in ("number", "slider"):
            try:
                float_val = float(value)
                if float_val == int(float_val):
                    return int(float_val)
                return float_val
            except (ValueError, TypeError):
                return 0

        elif target_type in ("integer"):
            return int(float(value))

        elif target_type in ("boolean"):
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "on")
            return bool(value)

        elif target_type in ("text", "combo", "asset_select", "image_upload"):
            return str(value)

        # 默认转为字符串
        return str(value)
