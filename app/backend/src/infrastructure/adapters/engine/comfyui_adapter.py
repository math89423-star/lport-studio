# infrastructure/adapters/engine/comfyui_adapter.py
import urllib.request
import urllib.parse
import urllib.error
import json
import time
import requests 
import websocket 

from src.core.sandbox import PhysicalSandbox
from src.infrastructure.adapters.engine.base_adapter import BaseEngineAdapter
from src.utils.logger import global_logger

class ComfyUIAdapter(BaseEngineAdapter):
    """
    ComfyUI 专用适配器。
    完美继承了 ComfyUI 的原生 WebSocket 进度监听与节点防爆沙箱。
    """
    
    def ping(self, url: str) -> dict:
        try:
            req_queue = urllib.request.Request(f"{url}/queue")
            resp_queue = urllib.request.urlopen(req_queue, timeout=2.0)
            queue_data = json.loads(resp_queue.read())
            pending = len(queue_data.get("queue_pending", []))
            running = len(queue_data.get("queue_running", []))
            queue_depth = pending + running

            req_stats = urllib.request.Request(f"{url}/system_stats")
            resp_stats = urllib.request.urlopen(req_stats, timeout=2.0)
            stats_data = json.loads(resp_stats.read())

            vram_total, vram_free, gpu_name, temperature = 0, 0, "Unknown", 0
            devices = stats_data.get("devices") or stats_data.get("system", {}).get("devices", [])
            if devices:
                device = devices[0]
                vram_total = int(device.get("vram_total", 0) / (1024 * 1024))
                vram_free = int(device.get("vram_free", 0) / (1024 * 1024))
                gpu_name = device.get("name", "Unknown GPU")
                temperature = device.get("temperature", 0)

            return {
                "status": "busy" if queue_depth > 0 else "online",
                "queue_depth": queue_depth,
                "vram_total_mb": vram_total,
                "vram_free_mb": vram_free,
                "gpu_name": gpu_name,
                "temperature": temperature
            }
        except Exception as e:
            global_logger.debug(f"获取 ComfyUI 状态失败 ({url}): {e}")
            return {"status": "offline", "queue_depth": 0, "vram_total_mb": 0, "vram_free_mb": 0, "gpu_name": "Unknown", "temperature": 0}

    def scan_assets(self, url: str) -> dict:
        try:
            req_obj = urllib.request.Request(f"{url}/object_info")
            resp_obj = urllib.request.urlopen(req_obj, timeout=3.0)
            obj_info = json.loads(resp_obj.read())
            
            remote_assets = {"checkpoints": [], "loras": [], "controlnet": []}
            if "CheckpointLoaderSimple" in obj_info:
                remote_assets["checkpoints"] = obj_info["CheckpointLoaderSimple"]["input"]["required"].get("ckpt_name", [[]])[0]
            if "LoraLoader" in obj_info:
                remote_assets["loras"] = obj_info["LoraLoader"]["input"]["required"].get("lora_name", [[]])[0]
            if "ControlNetLoader" in obj_info:
                remote_assets["controlnet"] = obj_info["ControlNetLoader"]["input"]["required"].get("control_net_name", [[]])[0]
            return remote_assets
        except Exception as e:
            global_logger.warning(f"抓取 ComfyUI 资产快照失败 ({url}): {e}")
            raise ConnectionError(f"抓取 ComfyUI 资产快照失败: {url}")

    def submit_task(self, payload: dict, url: str, client_id: str = None) -> str:
        global_logger.info(f"🔍 [DEBUG] 原始 payload 前 1000 字符: {json.dumps(payload, ensure_ascii=False)[:1000]}")

        # 在发往物理机前进行沙箱审查
        safe_workflow = PhysicalSandbox.enforce_circuit_breaker(payload)

        # 🔍 调试：打印沙箱处理后的工作流
        global_logger.info(f"🔍 [DEBUG] 沙箱处理后 safe_workflow 前 1000 字符: {json.dumps(safe_workflow, ensure_ascii=False)[:1000]}")

        p = {"prompt": safe_workflow}
        if client_id: p["client_id"] = client_id

        data = json.dumps(p).encode('utf-8')
        req = urllib.request.Request(f"{url}/prompt", data=data)
        try:
            response = urllib.request.urlopen(req, timeout=10)
            result = json.loads(response.read())

            if "node_errors" in result and result["node_errors"]:
                error_msgs = []
                for node_id, err_data in result["node_errors"].items():
                    class_type = err_data.get("class_type", f"Node #{node_id}")
                    for e in err_data.get("errors", []):
                        error_msgs.append(f"[{class_type}]: {e.get('message', '')} {e.get('details', '')}")
                raise Exception(f"参数校验失败: {' | '.join(error_msgs)}")

            return result.get("prompt_id")
        except urllib.error.HTTPError as e:
            # 🔍 调试：尝试读取错误响应
            try:
                error_body = e.read().decode('utf-8')
                global_logger.error(f"❌ ComfyUI 400 错误详情: {error_body}")
            except Exception as decode_err:
                global_logger.debug(f"解码 ComfyUI 错误响应失败: {decode_err}")
            raise Exception(f"请求 ComfyUI 失败: {e}")

    def fetch_result(self, task_id: str, url: str, timeout: int = 300, get_all: bool = False):
        start_time = time.time()
        not_found_count = 0
        while time.time() - start_time < timeout:
            history = self._get_history(task_id, url)
            if task_id in history:
                outputs = history[task_id].get("outputs", {})
                images_bytes = []
                for node_id, node_output in outputs.items():
                    if "images" in node_output:
                        for image_info in node_output["images"]:
                            img_bytes = self._download_image(image_info["filename"], image_info.get("subfolder", ""), image_info.get("type", "output"), url)
                            images_bytes.append(img_bytes)
                            if not get_all: return img_bytes # 兼容单图返回
                if get_all: return images_bytes
                raise Exception("任务已完成，但未能找到图片输出节点！")
            
            try:
                req = urllib.request.Request(f"{url}/queue")
                resp = urllib.request.urlopen(req, timeout=5)
                queue_data = json.loads(resp.read())
                running = queue_data.get("queue_running", [])
                pending = queue_data.get("queue_pending", [])
                active_ids = [task[1] for task in running] + [task[1] for task in pending]
                
                if task_id not in active_ids and task_id not in history:
                    not_found_count += 1
                    if not_found_count >= 3:
                        raise Exception("ComfyUI 渲染报错或执行中断！请查看底层控制台。")
                else:
                    not_found_count = 0 
            except Exception as e:
                if "渲染报错或执行中断" in str(e): raise e

            time.sleep(2)
        raise Exception("ComfyUI 生成超时")

    def interrupt(self, url: str) -> bool:
        try:
            base_url = url.rstrip('/')
            res_int = requests.post(f"{base_url}/interrupt", timeout=5)
            res_int.raise_for_status() 
            res_q = requests.post(f"{base_url}/queue", json={"clear": True}, timeout=5)
            res_q.raise_for_status()
            return True
        except requests.exceptions.RequestException:
            return False

    def listen_progress(self, url: str, client_id: str, task_id: str, progress_dict: dict, stop_event=None):
        ws_url = url.replace("http://", "ws://").replace("https://", "wss://") + f"/ws?clientId={client_id}"
        try:
            ws = websocket.WebSocket()
            ws.connect(ws_url, timeout=5)
            ws.settimeout(1.0) 
            
            while True:
                if stop_event and stop_event.is_set(): break
                try:
                    out = ws.recv()
                    if isinstance(out, str):
                        message = json.loads(out)
                        data = message.get('data', {})
                        if message['type'] == 'progress':
                            progress_dict[task_id] = {
                                "step": data['value'], "max_step": data['max'],
                                "node": progress_dict.get(task_id, {}).get("node", "")
                            }
                        elif message['type'] == 'executing':
                            if data.get('node') is None: break
                        else:
                            # status / execution_start / execution_cached 等 — 只更新 node 信息
                            node = data.get('node')
                            if node:
                                progress_dict[task_id] = {
                                    "step": progress_dict.get(task_id, {}).get("step", 0),
                                    "max_step": progress_dict.get(task_id, {}).get("max_step", 0),
                                    "node": node
                                }
                except websocket.WebSocketTimeoutException:
                    continue
        except Exception as e:
            global_logger.warning(f"⚠️ [ComfyUI] WebSocket 监听异常: task_id={task_id}, error={e}")
        finally:
            try:
                ws.close()
                global_logger.debug(f"[ComfyUI] WebSocket 已关闭: task_id={task_id}")
            except Exception as e:
                global_logger.error(f"❌ [ComfyUI] WebSocket 关闭失败: task_id={task_id}, error={e}")

    def upload_asset(self, asset_bytes: bytes, filename: str, url: str) -> dict:
        files = {"image": (filename, asset_bytes)}
        try:
            response = requests.post(f"{url}/upload/image", files=files, timeout=10)
            response.raise_for_status()
            return response.json() 
        except Exception as e:
            raise Exception(f"上传前置资产至 ComfyUI 失败: {e}")

    # ============ 私有辅助方法 ============
    def _get_history(self, prompt_id, url):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(f"{url}/history/{prompt_id}")).read())
        except Exception: return {}

    def _download_image(self, filename, subfolder, folder_type, url):
        query = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": folder_type})
        return urllib.request.urlopen(urllib.request.Request(f"{url}/view?{query}")).read()