# backend/app/services/workflow/template_engine.py
import copy
import json

from src.utils.logger import global_logger
from src.models.workflow_template import WorkflowTemplate

class TemplateEngine:
    @staticmethod
    def generate_workflow(template: WorkflowTemplate, params: dict) -> dict:
        """
        将 LLM 提取的 params (Slots) 安全地注入到原始工作流中。
        """
        # 新架构：api_workflow 独立字段
        api_wf_raw = template.api_workflow
        if not api_wf_raw:
            raise ValueError("无效的模板数据：api_workflow 为空")

        try:
            workflow = json.loads(api_wf_raw) if isinstance(api_wf_raw, str) else copy.deepcopy(api_wf_raw)
            workflow = copy.deepcopy(workflow)

            # 兼容旧数据：如果 api_workflow 里还是 combined wrapper 格式
            if isinstance(workflow, dict) and "api_format" in workflow:
                workflow = copy.deepcopy(workflow["api_format"])

            # 检测是否误存了 frontend 格式
            if isinstance(workflow, dict) and "nodes" in workflow and "links" in workflow:
                global_logger.warning(f"⚠️ 模板 [{template.id}] api_workflow 字段存储了 frontend 格式，尝试转换")
                from src.services.workflow.workflow_converter import WorkflowConverter
                from src.services.gpu_service import GPUService
                gpu = GPUService.get_active_gpu()
                if gpu:
                    convert_result = WorkflowConverter.convert_via_comfyui(workflow, gpu.url)
                    if convert_result.get('success'):
                        workflow = convert_result['api_workflow']
                    else:
                        raise ValueError(f"工作流转换失败: {convert_result.get('error')}")
                else:
                    raise ValueError("无可用的 ComfyUI 节点进行格式转换")

            # 获取参数定义：优先从 ParamSchema，降级到 exposed_params
            schema_list = template.get_effective_params()
            # 只使用可见参数（hidden != true）
            schema_list = [p for p in schema_list if not p.get('hidden')]

        except Exception as e:
            raise ValueError(f"模板解析失败: {e}")

        # 构建参数索引：key -> param_def
        param_index = {p.get("key"): p for p in schema_list if isinstance(p, dict) and p.get("key")}

        global_logger.info(f"🔍 [TemplateEngine] 模板 [{template.id}] Schema 参数数量: {len(param_index)}")
        global_logger.info(f"🔍 [TemplateEngine] 传入参数数量: {len(params)}")
        global_logger.info(f"🔍 [TemplateEngine] 传入参数 keys: {list(params.keys())}")

        if not param_index:
            global_logger.warning(f"⚠️ 模板 [{template.id}] 未定义参数 Schema 映射表，原样返回只读工作流。")
            return workflow

        # 遍历外部系统（LLM 或前端）传进来的参数字典
        for param_key, param_value in params.items():
            # 去 Schema 里查字典，验证这个参数是否被允许修改
            param_def = param_index.get(param_key)

            # 忽略非授权字段，防止大模型幻觉瞎编参数名导致结构破坏
            if not param_def:
                global_logger.debug(f"🛡️ 拦截：参数 '{param_key}' 不在模板合法暴露列表中，已被屏蔽。")
                continue

            # 🔧 支持多坐标注入：inject 是数组 [{"node_id": "3", "field": "seed"}, {"node_id": "5", "field": "seed"}]
            inject_list = param_def.get("inject", [])

            if not inject_list:
                global_logger.warning(f"⚠️ 参数 '{param_key}' 的映射规则(inject)缺失，跳过注入。")
                continue

            # 获取期望的类型（用于类型转换）
            # 🔧 BUG-105 修复：优先读取 value_type，fallback 到 type
            expected_type = param_def.get("value_type") or param_def.get("type", "text")
            # 语义角色（seed/prompt/negative_prompt 等），与 value_type 正交
            semantic_role = param_def.get("semantic_role") or (
                "seed" if expected_type == "seed" else None
            )

            # 遍历所有注入点（支持一个参数注入到多个节点，如 LoRA 的 strength_model + strength_clip）
            for inject_target in inject_list:
                node_id = str(inject_target.get("node_id", ""))
                field_name = inject_target.get("field", "")

                if not node_id or not field_name:
                    global_logger.warning(f"⚠️ 参数 '{param_key}' 的注入点(node_id 或 field)缺失，跳过。")
                    continue

                # 🎯 寻址逻辑：兼容 ComfyUI 的原生 API JSON 结构
                target_node = None
                if isinstance(workflow, dict):
                    # 纯粹的 ComfyUI API 格式 ({"3": {"inputs": {...}}, "4": {...}})
                    if "nodes" not in workflow:
                        target_node = workflow.get(node_id)
                    # 兼容偶尔混入的 WebUI Graph 格式
                    elif "nodes" in workflow and isinstance(workflow["nodes"], list):
                        for n in workflow["nodes"]:
                            if str(n.get("id")) == node_id:
                                target_node = n
                                break

                if not target_node:
                    global_logger.warning(f"⚠️ 未能在工作流中寻址到 Node ID [{node_id}]，'{param_key}' 注入失败。")
                    continue

                # 定位到节点的 inputs 域
                if "inputs" in target_node:
                    try:
                        # 大模型经常把 seed: 1234 吐成 seed: "1234"
                        # ComfyUI 的 C++ 底层对类型极其敏感，这里必须强制纠正！
                        safe_value = TemplateEngine._cast_type(param_value, expected_type)

                        # 🔧 特殊处理：seed = -1 时生成随机种子（基于 semantic_role）
                        if semantic_role == "seed" and safe_value == -1:
                            import random
                            safe_value = random.randint(0, 0xffffffffffffffff)
                            global_logger.info(f"🎲 [Slot-Filling] seed=-1 已替换为随机种子: {safe_value}")

                        target_node["inputs"][field_name] = safe_value
                        global_logger.info(f"✅ [Slot-Filling] 成功注入: {param_key} -> Node({node_id}).{field_name} = {safe_value}")
                    except Exception as e:
                        global_logger.error(f"❌ [Slot-Filling] 参数 '{param_key}' 类型转换崩溃: {e}")
                else:
                    global_logger.warning(f"⚠️ Node [{node_id}] 缺乏标准的 'inputs' 字典结构。")

        return workflow

    @staticmethod
    def _cast_type(value, target_type: str):
        """
        防御类型转换器 (Type Coercion Armor)
        专治 LLM JSON 格式不稳定综合症

        🔧 BUG-105 修复：优先处理 value_type（"int", "float", "string", "bool"）
        然后兼容旧的 UIType（"slider", "seed", "number" 等）

        支持的 value_type（精确类型）：
        - int -> int
        - float -> float
        - string -> str
        - bool -> bool

        兼容的 UIType（向后兼容）：
        - text -> str
        - number -> float（旧行为：根据值判断，现已废弃）
        - slider -> float（旧行为：根据值判断，现已废弃）
        - seed -> int
        - combo -> str
        - asset_select -> str
        - image_upload -> str
        - boolean -> bool
        """
        target_type = str(target_type).lower()
        if value is None:
            return ""

        # ===== 优先处理 value_type（精确类型） =====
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

        # ===== 兼容旧的 UIType（向后兼容） =====
        # seed 类型：必须是 int
        elif target_type == "seed":
            return int(float(value))

        # number 类型：⚠️ 旧行为，已废弃，建议使用 value_type
        elif target_type == "number":
            try:
                float_val = float(value)
                if float_val == int(float_val):
                    return int(float_val)
                return float_val
            except (ValueError, TypeError) as e:
                global_logger.warning(f"参数 {param_key} 类型转换失败: {value} -> number, 错误: {e}, 使用默认值 0")
                return 0

        # slider 类型：⚠️ 旧行为，已废弃，建议使用 value_type
        elif target_type == "slider":
            try:
                float_val = float(value)
                if float_val == int(float_val):
                    return int(float_val)
                return float_val
            except (ValueError, TypeError) as e:
                global_logger.warning(f"参数 {param_key} 类型转换失败: {value} -> slider, 错误: {e}, 使用默认值 0.0")
                return 0.0

        # 兼容旧的类型名
        elif target_type in ("integer"):
            return int(float(value))

        # boolean 类型
        elif target_type in ("boolean"):
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "on")
            return bool(value)

        # text, combo, asset_select, image_upload 都转为字符串
        elif target_type in ("text", "combo", "asset_select", "image_upload"):
            return str(value)

        # 默认一律兜底为字符串
        return str(value)