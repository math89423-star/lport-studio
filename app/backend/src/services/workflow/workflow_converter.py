# backend/app/services/workflow/workflow_converter.py
import json

import urllib.request
import urllib.error

from src.utils.logger import global_logger

class WorkflowConverter:
    """工作流格式转换器 — 前端格式 ↔ API 格式

    职责: 为本机执行服务，不为诊断服务。
    诊断链路 (节点/模型检测) 走 WorkflowNodeEnumerator, 与转换器分离。
    """

    @staticmethod
    def detect_format(workflow_json: dict) -> str:
        """自动检测输入是前端格式还是 API 格式"""
        if "nodes" in workflow_json and "links" in workflow_json:
            return "frontend"
        # API 格式特征：顶层 key 是节点 ID，每个值有 class_type
        for key, value in workflow_json.items():
            if isinstance(value, dict) and "class_type" in value:
                return "api"
        return "unknown"

    @staticmethod
    def extract_missing_node_types(frontend_workflow: dict, object_info: dict) -> list:
        """
        从前端格式工作流中提取所有 class_type，
        与 ComfyUI 的 object_info 对比，找出缺失的节点。
        """
        required_types = set()
        for node in frontend_workflow.get("nodes", []):
            node_type = node.get("type", "")
            if node_type and not node_type.startswith("Reroute"):
                required_types.add(node_type)
        
        installed_types = set(object_info.keys())
        missing = required_types - installed_types
        
        # 直接返回纯字符串列表！
        # 只有这样，外层的 Github 图谱溯源逻辑才能正确完成字符串匹配
        return sorted(list(missing))

    @staticmethod
    def convert_frontend_to_api(frontend_workflow: dict, object_info: dict = None) -> dict:
        """
        本地转换：将前端格式转换为 API 格式。
        模仿 ComfyUI 前端 graphToPrompt() 的逻辑：
        - 用 object_info 确定每个节点的 input 定义（哪些是连接输入，哪些是 widget）
        - widget_values 按 object_info 中 required/optional 的 widget 顺序依次消费
        - 连接输入从 links 中查找
        """
        warnings = []
        if object_info is None:
            warnings.append("缺少 object_info，转换结果可能不完整：widget 值可能丢失")

        try:
            nodes = frontend_workflow.get("nodes", [])
            links = frontend_workflow.get("links", [])

            # link_id → link 数据
            link_by_id = {}
            for link in links:
                if len(link) >= 6:
                    link_by_id[link[0]] = link

            # 构建 node_id → node
            node_by_id = {}
            for node in nodes:
                nid = node.get("id")
                if nid is not None:
                    node_by_id[nid] = node

            api_workflow = {}

            for node in nodes:
                node_id = node.get("id")
                node_type = node.get("type", "")
                if node_id is None or not node_type:
                    continue
                if node.get("mode") in (2, 4):
                    continue

                inputs = {}
                widgets_values = node.get("widgets_values") or []
                node_inputs_defs = node.get("inputs") or []
                widget_idx = 0

                # 已连接的 input slot 名称集合
                connected_input_names = set()
                for inp_def in node_inputs_defs:
                    link_id = inp_def.get("link")
                    if link_id is not None and link_id in link_by_id:
                        connected_input_names.add(inp_def.get("name", ""))

                if object_info and node_type in object_info:
                    # 精确模式：用 object_info 确定 input 定义
                    oi = object_info[node_type]
                    oi_input = oi.get("input", {})
                    oi_required = oi_input.get("required", {})
                    oi_optional = oi_input.get("optional", {})

                    all_oi_inputs = list(oi_required.items()) + list(oi_optional.items())

                    for input_name, input_spec in all_oi_inputs:
                        # input_spec: [type_str, ...] 或 [["option1","option2"], ...]
                        is_link_type = (
                            isinstance(input_spec, list)
                            and len(input_spec) > 0
                            and isinstance(input_spec[0], str)
                            and input_spec[0].isupper()
                            and input_spec[0] not in ("BOOLEAN", "INT", "FLOAT", "STRING")
                        )

                        # 检查该 input 是否通过连线提供
                        linked = False
                        for inp_def in node_inputs_defs:
                            if inp_def.get("name") == input_name:
                                link_id = inp_def.get("link")
                                if link_id is not None and link_id in link_by_id:
                                    lk = link_by_id[link_id]
                                    inputs[input_name] = [str(lk[1]), lk[2]]
                                    linked = True
                                break

                        if linked:
                            continue

                        if is_link_type:
                            # 纯连接类型但未连接，跳过（可选输入）
                            continue

                        # widget 类型：从 widgets_values 消费
                        if widget_idx < len(widgets_values):
                            val = widgets_values[widget_idx]
                            # 跳过 ComfyUI 前端的控制 widget（如 seed 后面的 control_after_generate）
                            inputs[input_name] = val
                            widget_idx += 1

                            # seed/noise_seed 后面通常跟一个 control_after_generate widget
                            if input_name in ("seed", "noise_seed") and widget_idx < len(widgets_values):
                                ctrl_val = widgets_values[widget_idx]
                                if isinstance(ctrl_val, str) and ctrl_val in ("fixed", "increment", "decrement", "randomize"):
                                    widget_idx += 1
                        else:
                            pass
                else:
                    # 无 object_info 回退：简化映射
                    for inp_def in node_inputs_defs:
                        input_name = inp_def.get("name", "")
                        link_id = inp_def.get("link")
                        if link_id is not None and link_id in link_by_id:
                            lk = link_by_id[link_id]
                            inputs[input_name] = [str(lk[1]), lk[2]]

                    # widgets 没有 object_info 无法精确映射，跳过
                    # 这种情况下转换结果可能不完整

                api_workflow[str(node_id)] = {
                    "class_type": node_type,
                    "inputs": inputs
                }

                if node.get("title"):
                    api_workflow[str(node_id)]["_meta"] = {"title": node["title"]}

            return {"api_workflow": api_workflow, "success": True, "error": None, "warnings": warnings or None}

        except Exception as e:
            global_logger.error(f"[WorkflowConverter] 本地转换失败: {e}")
            return {
                "api_workflow": None,
                "success": False,
                "error": f"本地转换失败: {str(e)}",
                "warnings": warnings or None,
            }

    @staticmethod
    def convert_via_comfyui(frontend_workflow: dict, comfyui_url: str, object_info: dict = None) -> dict:
        """
        将前端格式转换为 API 格式。
        优先使用本地转换 + object_info（不触发 ComfyUI 执行），
        仅在本地转换失败时回退到 ComfyUI 远程端点。
        """
        # 如果没有 object_info，先尝试获取
        if not object_info:
            try:
                req = urllib.request.Request(f"{comfyui_url.rstrip('/')}/object_info")
                with urllib.request.urlopen(req, timeout=10) as resp:
                    object_info = json.loads(resp.read())
                    global_logger.info(f"✅ [WorkflowConverter] 获取 object_info 成功，{len(object_info)} 个节点类型")
            except Exception as e:
                global_logger.warning(f"⚠️ [WorkflowConverter] 获取 object_info 失败: {e}")

        # 本地转换（带 object_info 精确映射）
        local_result = WorkflowConverter.convert_frontend_to_api(frontend_workflow, object_info)
        if local_result.get('success') and local_result.get('api_workflow'):
            api_wf = local_result['api_workflow']
            has_class_type = any(
                isinstance(v, dict) and 'class_type' in v
                for v in api_wf.values()
            )
            if has_class_type:
                global_logger.info("✅ [WorkflowConverter] 本地转换成功，跳过远程端点")
                return local_result

        global_logger.info("⚠️ [WorkflowConverter] 本地转换不完整，回退到远程端点")

        convert_url = f"{comfyui_url.rstrip('/')}/workflow/convert"
        queue_url = f"{comfyui_url.rstrip('/')}/queue"
        interrupt_url = f"{comfyui_url.rstrip('/')}/interrupt"

        try:
            # 1. 暂停队列 + 记录现有任务
            existing_prompt_ids = set()
            try:
                queue_req = urllib.request.Request(queue_url)
                with urllib.request.urlopen(queue_req, timeout=5) as resp:
                    queue_before = json.loads(resp.read())
                    for item in queue_before.get('queue_pending', []):
                        if len(item) >= 2:
                            existing_prompt_ids.add(item[1])
            except Exception:
                pass

            # 2. 调用转换端点
            payload = json.dumps(frontend_workflow).encode('utf-8')
            req = urllib.request.Request(
                convert_url,
                data=payload,
                headers={'Content-Type': 'application/json'},
                method='POST'
            )
            response = urllib.request.urlopen(req, timeout=15)
            result = json.loads(response.read())

            # 3. 立即中断当前执行 + 删除新增任务
            try:
                int_req = urllib.request.Request(interrupt_url, data=b'', method='POST')
                urllib.request.urlopen(int_req, timeout=3)
            except Exception:
                pass

            try:
                queue_req = urllib.request.Request(queue_url)
                with urllib.request.urlopen(queue_req, timeout=5) as resp:
                    queue_after = json.loads(resp.read())
                    new_ids = []
                    for item in queue_after.get('queue_pending', []):
                        if len(item) >= 2 and item[1] not in existing_prompt_ids:
                            new_ids.append(item[1])
                    for item in queue_after.get('queue_running', []):
                        if len(item) >= 2 and item[1] not in existing_prompt_ids:
                            new_ids.append(item[1])
                    for pid in new_ids:
                        try:
                            dp = json.dumps({"delete": [pid]}).encode('utf-8')
                            dr = urllib.request.Request(queue_url, data=dp, headers={'Content-Type': 'application/json'}, method='POST')
                            urllib.request.urlopen(dr, timeout=5)
                        except Exception:
                            pass
                    if new_ids:
                        global_logger.info(f"🗑️ [WorkflowConverter] 已清理 {len(new_ids)} 个意外任务")
            except Exception:
                pass

            if not result or result == {}:
                return WorkflowConverter.convert_frontend_to_api(frontend_workflow)

            if isinstance(result, dict) and any(
                isinstance(v, dict) and "class_type" in v
                for v in result.values()
            ):
                return {"api_workflow": result, "success": True, "error": None}

            if "output" in result:
                return {"api_workflow": result["output"], "success": True, "error": None}
            if "prompt" in result:
                return {"api_workflow": result["prompt"], "success": True, "error": None}

            return {"api_workflow": result, "success": True, "error": None}

        except urllib.error.HTTPError:
            return WorkflowConverter.convert_frontend_to_api(frontend_workflow)
        except Exception:
            return WorkflowConverter.convert_frontend_to_api(frontend_workflow)