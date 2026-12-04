# backend/app/core/sandbox.py
from src.utils.logger import global_logger
import re
import copy

class PhysicalSandbox:
    """底层执行器安全沙箱：焊死物理底线"""
    
    # 绝对物理极值定义
    MAX_WIDTH = 4096
    MAX_HEIGHT = 4096
    MAX_BATCH_SIZE = 8
    MAX_STEPS = 100
    MAX_CFG = 50.0      
    MAX_DENOISE = 1.0
    
    # 危险路径拦截正则 (防御 "../../" 等路径穿越攻击)
    PATH_TRAVERSAL_PATTERN = re.compile(r"(\.\./|\.\.\\|/etc/|/root|C:\\Windows)", re.IGNORECASE)

    @classmethod
    def enforce_circuit_breaker(cls, workflow_json: dict) -> dict:
        # 🔧 防御：如果传入的是 JSON 字符串，先反序列化
        import json
        if isinstance(workflow_json, str):
            global_logger.warning(f"⚠️ [沙箱] 收到 JSON 字符串而非 dict，自动反序列化")
            workflow_json = json.loads(workflow_json)

        safe_workflow = copy.deepcopy(workflow_json)

        # 封装一个强转并拦截的通用防御器
        def _enforce_limit(inputs_dict, key, max_val, node_id_str, val_type=int):
            if key in inputs_dict:
                try:
                    val = val_type(inputs_dict[key])
                    if val > max_val:
                        global_logger.warning(f"🛡️ [沙箱拦截] 节点 {node_id_str} {key}={val} 超出极值，强制截断至 {max_val}")
                        inputs_dict[key] = max_val
                except (ValueError, TypeError):
                    pass

        for node_id, node in safe_workflow.items():
            # 🔧 防御：如果 node 不是 dict，跳过
            if not isinstance(node, dict):
                global_logger.warning(f"⚠️ [沙箱] 节点 {node_id} 不是 dict 类型 (type={type(node)})，跳过检查")
                continue
            inputs = node.get("inputs", {})
            _enforce_limit(inputs, "width", cls.MAX_WIDTH, node_id, int)
            _enforce_limit(inputs, "height", cls.MAX_HEIGHT, node_id, int)
            _enforce_limit(inputs, "batch_size", cls.MAX_BATCH_SIZE, node_id, int)
            _enforce_limit(inputs, "steps", cls.MAX_STEPS, node_id, int)
            _enforce_limit(inputs, "cfg", cls.MAX_CFG, node_id, float)
            _enforce_limit(inputs, "denoise", cls.MAX_DENOISE, node_id, float)
            
            # 4. 路径穿越攻击防御保持不变...
            for key, val in inputs.items():
                if isinstance(val, str) and ("name" in key.lower() or "path" in key.lower() or "file" in key.lower()):
                    if cls.PATH_TRAVERSAL_PATTERN.search(val):
                        global_logger.critical(f"🛑 [安全警报] 节点 {node_id} 参数 '{key}' 触发路径穿越防御！非法值: {val}")
                        inputs[key] = "SAFE_FALLBACK_STRING.safetensors"
            
            safe_workflow[node_id]["inputs"] = inputs
            
        return safe_workflow