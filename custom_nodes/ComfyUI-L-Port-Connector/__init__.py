# ComfyUI/custom_nodes/ComfyUI-L-Port-Connector/__init__.py

import folder_paths
import subprocess
import inspect
import sys
import os
import threading
import shutil

from pathlib import Path
from server import PromptServer
from aiohttp import web
from urllib.parse import urlparse
try:
    import pynvml
    NVML_AVAILABLE = True
except ImportError:
    NVML_AVAILABLE = False


# 包含原生 GitHub、码云以及我们在服务端配置的镜像代理地址
ALLOWED_DOMAINS = [
    "github.com",
    "gitee.com",
    "mirror.ghproxy.com",
    "raw.githubusercontent.com"
]

# 🚀 创建 web 目录并部署工作流加载器
def deploy_workflow_loader():
    """在 Connector 插件目录下创建 web/extensions 子目录，部署工作流加载器"""
    try:
        # 获取当前插件目录
        plugin_dir = os.path.dirname(__file__)
        web_dir = os.path.join(plugin_dir, "web")
        extensions_dir = os.path.join(web_dir, "extensions")

        # 创建目录
        os.makedirs(extensions_dir, exist_ok=True)

        # 工作流加载器的 JS 代码
        loader_code = """// L-Port Workflow Loader Extension
// Auto-deployed by ComfyUI-L-Port-Connector

import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "LPort.WorkflowLoader",

  async setup() {
    console.log("🚀 [L-Port] Workflow Loader initialized");

    // 监听来自父窗口的 postMessage
    window.addEventListener('message', (event) => {
      if (event.data && event.data.type === 'loadWorkflow') {
        console.log("📥 [L-Port] Received workflow from parent");

        try {
          const workflow = event.data.workflow;
          if (!workflow) {
            console.error("❌ [L-Port] No workflow data");
            return;
          }

          // 加载工作流
          app.loadGraphData(workflow);
          console.log("✅ [L-Port] Workflow loaded");

          // 通知父窗口加载成功
          if (window.parent !== window) {
            window.parent.postMessage({
              type: 'workflowLoaded',
              success: true
            }, '*');
          }
        } catch (error) {
          console.error("❌ [L-Port] Load failed:", error);
          if (window.parent !== window) {
            window.parent.postMessage({
              type: 'workflowLoaded',
              success: false,
              error: error.message
            }, '*');
          }
        }
      }
    });

    // 检查 localStorage 中的工作流
    const checkLocalStorage = () => {
      try {
        const saved = localStorage.getItem('lport_workflow_to_load');
        if (saved) {
          console.log("📦 [L-Port] Loading from localStorage");
          const workflow = JSON.parse(saved);
          app.loadGraphData(workflow);
          localStorage.removeItem('lport_workflow_to_load');
          console.log("✅ [L-Port] Loaded from localStorage");
        }
      } catch (error) {
        console.error("❌ [L-Port] localStorage load failed:", error);
      }
    };

    // 延迟检查，确保 ComfyUI 已初始化
    setTimeout(checkLocalStorage, 1000);

    // 监听 storage 事件
    window.addEventListener('storage', (e) => {
      if (e.key === 'lport_workflow_to_load' && e.newValue) {
        console.log("📡 [L-Port] Storage event detected");
        checkLocalStorage();
      }
    });
  }
});
"""

        # 写入扩展文件
        loader_path = os.path.join(extensions_dir, "lport-workflow-loader.js")
        with open(loader_path, 'w', encoding='utf-8') as f:
            f.write(loader_code)

        print(f"[L-Port Connector] ✅ 工作流加载器已部署: {loader_path}")

    except Exception as e:
        print(f"[L-Port Connector] ⚠️ 部署工作流加载器失败: {e}")

# 在模块加载时自动部署
deploy_workflow_loader()

# 告诉 ComfyUI 这个插件有 web 资源
WEB_DIRECTORY = "./web"

# 🚀 在 ComfyUI 启动时自动部署工作流加载器扩展
def deploy_workflow_loader():
    """部署 L-Port 工作流加载器到 ComfyUI web/extensions"""
    try:
        # 获取 ComfyUI 的 web/extensions 目录
        comfy_base = folder_paths.base_path
        extensions_dir = os.path.join(comfy_base, "web", "extensions")

        if not os.path.exists(extensions_dir):
            print("[L-Port Connector] ⚠️ web/extensions 目录不存在，跳过部署")
            return

        # 工作流加载器的 JS 代码
        loader_code = """// L-Port Workflow Loader Extension
// Auto-deployed by ComfyUI-L-Port-Connector

import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "LPort.WorkflowLoader",

  async setup() {
    console.log("🚀 [L-Port] Workflow Loader initialized");

    // 监听来自父窗口的 postMessage
    window.addEventListener('message', (event) => {
      if (event.data && event.data.type === 'loadWorkflow') {
        console.log("📥 [L-Port] Received workflow from parent");

        try {
          const workflow = event.data.workflow;
          if (!workflow) {
            console.error("❌ [L-Port] No workflow data");
            return;
          }

          // 加载工作流
          app.loadGraphData(workflow);
          console.log("✅ [L-Port] Workflow loaded");

          // 通知父窗口加载成功
          if (window.parent !== window) {
            window.parent.postMessage({
              type: 'workflowLoaded',
              success: true
            }, '*');
          }
        } catch (error) {
          console.error("❌ [L-Port] Load failed:", error);
          if (window.parent !== window) {
            window.parent.postMessage({
              type: 'workflowLoaded',
              success: false,
              error: error.message
            }, '*');
          }
        }
      }
    });

    // 检查 localStorage 中的工作流
    const checkLocalStorage = () => {
      try {
        const saved = localStorage.getItem('lport_workflow_to_load');
        if (saved) {
          console.log("📦 [L-Port] Loading from localStorage");
          const workflow = JSON.parse(saved);
          app.loadGraphData(workflow);
          localStorage.removeItem('lport_workflow_to_load');
          console.log("✅ [L-Port] Loaded from localStorage");
        }
      } catch (error) {
        console.error("❌ [L-Port] localStorage load failed:", error);
      }
    };

    // 延迟检查，确保 ComfyUI 已初始化
    setTimeout(checkLocalStorage, 1000);

    // 监听 storage 事件
    window.addEventListener('storage', (e) => {
      if (e.key === 'lport_workflow_to_load' && e.newValue) {
        console.log("📡 [L-Port] Storage event detected");
        checkLocalStorage();
      }
    });
  }
});
"""

        # 写入扩展文件
        loader_path = os.path.join(extensions_dir, "lport-workflow-loader.js")
        with open(loader_path, 'w', encoding='utf-8') as f:
            f.write(loader_code)

        print(f"[L-Port Connector] ✅ 工作流加载器已部署: {loader_path}")

    except Exception as e:
        print(f"[L-Port Connector] ⚠️ 部署工作流加载器失败: {e}")

# 在模块加载时自动部署
deploy_workflow_loader()

@PromptServer.instance.routes.get("/lport/api/native_nodes")
async def lport_native_nodes(request):
    """【内存反射探针】穿透内存，提取所有 100% 官方原生节点"""
    import nodes
    native_nodes = []
    
    # 获取 custom_nodes 的绝对路径并统一斜杠格式
    # 统一使用小写进行绝对安全的跨平台路径比较
    custom_nodes_path = os.path.join(folder_paths.base_path, "custom_nodes").replace("\\", "/").lower()
    
    for node_name, node_class in nodes.NODE_CLASS_MAPPINGS.items():
        try:
            module_file = inspect.getfile(node_class).replace("\\", "/").lower()
            
            # 使用统一小写后的路径进行对比
            if custom_nodes_path not in module_file:
                native_nodes.append(node_name)
        except TypeError:
            pass
            
    return web.json_response({
        "status": "success",
        "count": len(native_nodes),
        "native_nodes": native_nodes
    })

@PromptServer.instance.routes.get("/lport/api/telemetry")
async def lport_telemetry(request):
    # psutil 延迟导入 — 资产扫描 (models_with_size/deep_scan) 不需要它
    try:
        import psutil as _psutil
        _PSUTIL_OK = True
    except ImportError:
        _PSUTIL_OK = False

    stats = {
        "status": "online",
        "cpu_percent": _psutil.cpu_percent(interval=0.1) if _PSUTIL_OK else 0,
        "ram": {
            "total_gb": round(_psutil.virtual_memory().total / (1024**3), 2) if _PSUTIL_OK else 0,
            "used_gb": round(_psutil.virtual_memory().used / (1024**3), 2) if _PSUTIL_OK else 0,
            "percent": _psutil.virtual_memory().percent if _PSUTIL_OK else 0
        },
        "gpus": []
    }

    if NVML_AVAILABLE:
        try:
            pynvml.nvmlInit()
            device_count = pynvml.nvmlDeviceGetCount()
            for i in range(device_count):
                handle = pynvml.nvmlDeviceGetHandleByIndex(i)
                meminfo = pynvml.nvmlDeviceGetMemoryInfo(handle)
                utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
                temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                
                stats["gpus"].append({
                    "name": pynvml.nvmlDeviceGetName(handle),
                    "vram_total_gb": round(meminfo.total / (1024**3), 2),
                    "vram_used_gb": round(meminfo.used / (1024**3), 2),
                    "vram_percent": round((meminfo.used / meminfo.total) * 100, 1),
                    "utilization_percent": utilization.gpu,
                    "temperature": temp
                })
            pynvml.nvmlShutdown()
        except Exception as e:
            stats["error"] = f"NVML 解析失败: {str(e)}"
    else:
        # 如果没有装 pynvml，至少用 torch 拿到准确的显存
        import torch
        if torch.cuda.is_available():
            for i in range(torch.cuda.device_count()):
                stats["gpus"].append({
                    "name": torch.cuda.get_device_name(i),
                    "vram_total_gb": round(torch.cuda.get_device_properties(i).total_memory / (1024**3), 2),
                    "vram_used_gb": round(torch.cuda.memory_allocated(i) / (1024**3), 2),
                    "utilization_percent": 0, # torch 拿不到利用率
                    "temperature": 0
                })

    return web.json_response(stats)

# L-Port 专属的高权限物理扫盘 API
@PromptServer.instance.routes.get("/lport/api/deep_scan")
async def lport_deep_scan(request):
    # 利用 ComfyUI 官方的 folder_paths 拿到绝对精准的 custom_nodes 路径
    custom_nodes_path = os.path.join(folder_paths.base_path, "custom_nodes")
    nodes_info = []

    if os.path.exists(custom_nodes_path):
        for entry in Path(custom_nodes_path).iterdir():
            if entry.is_dir() and not entry.name.startswith('.') and entry.name != "__pycache__":
                version_suffix = ""
                git_head = entry / ".git" / "HEAD"

                # 硬核读取 Git Hash
                if git_head.exists():
                    try:
                        head_content = git_head.read_text(encoding='utf-8', errors='ignore').strip()
                        if head_content.startswith("ref:"):
                            ref_path = entry / ".git" / head_content.split(" ")[1]
                            if ref_path.exists():
                                commit_hash = ref_path.read_text(encoding='utf-8', errors='ignore').strip()[:7]
                                version_suffix = f" [@{commit_hash}]"
                        else:
                            version_suffix = f" [@{head_content[:7]}]"
                    except Exception:
                        pass

                nodes_info.append(entry.name + version_suffix)

    # 返回极度纯净的 JSON 数据给 L-Port 主系统
    return web.json_response({
        "status": "success",
        "custom_nodes": nodes_info
    })

# L-Port 专属的模型文件扫描 API（包含文件大小）
@PromptServer.instance.routes.get("/lport/api/models_with_size")
async def lport_models_with_size(request):
    """动态扫描 models/ 下所有子目录，自动适配未来新增的模型类别"""
    models_data = {}

    # 定义模型文件扩展名（与 AssetScanner.MODEL_EXTENSIONS 同步）
    MODEL_EXTENSIONS = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.sft', '.gguf'}

    # 动态发现: 遍历 models/ 下所有子目录作为模型类别
    # folder_paths.get_folder_paths() 支持 extra_model_paths.yaml 多路径配置
    models_base = os.path.join(folder_paths.base_path, 'models')

    if not os.path.isdir(models_base):
        return web.json_response({"status": "success", "models": {}})

    for entry in sorted(os.listdir(models_base)):
        entry_path = os.path.join(models_base, entry)
        if not os.path.isdir(entry_path) or entry.startswith('.'):
            continue

        category = entry.lower()
        # 通过 folder_paths 获取该类别的所有配置路径（含 extra_model_paths.yaml）
        try:
            paths = folder_paths.get_folder_paths(entry)
        except Exception:
            paths = [entry_path]

        models_data[category] = []

        for base_path in paths:
            if not os.path.exists(base_path):
                continue

            try:
                # 遍历目录（最多4层深度，与 AssetScanner.MAX_SCAN_DEPTH 同步）
                for root, dirs, files in os.walk(base_path):
                    depth = root[len(base_path):].count(os.sep)
                    if depth >= 4:
                        dirs[:] = []
                        continue

                    for file in files:
                        if any(file.lower().endswith(ext) for ext in MODEL_EXTENSIONS):
                            file_path = os.path.join(root, file)
                            try:
                                file_size = os.path.getsize(file_path)
                                rel_path = os.path.relpath(file_path, base_path).replace('\\', '/')
                                models_data[category].append({
                                    'path': rel_path,
                                    'size': file_size
                                })
                            except Exception as e:
                                print(f"[L-Port Connector] 无法获取文件大小: {file_path}, 错误: {e}")
                                models_data[category].append({
                                    'path': rel_path,
                                    'size': 0
                                })
            except Exception as e:
                print(f"[L-Port Connector] 扫描目录失败: {base_path}, 错误: {e}")

    return web.json_response({
        "status": "success",
        "models": models_data
    })

@PromptServer.instance.routes.post("/lport/api/env_align")
@PromptServer.instance.routes.post("/lport/api/env_align/")
async def lport_env_align(request):
    """【高级物理探针】自动安装缺失的 Custom Nodes 并配置环境 (安全加固版)"""
    try:
        data = await request.json()
        git_urls = data.get("git_urls", [])
        custom_nodes_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "custom_nodes")
        
        results = []
        for url in git_urls:
            clean_url = str(url).strip()
            
            # 🛡️ 1. 协议与域名白名单审计 (防止目录穿越与协议滥用)
            parsed_url = urlparse(clean_url)
            
            # 仅允许 http 和 https 协议，拒绝 file:// 或其他变体
            if parsed_url.scheme not in ['http', 'https']:
                raise Exception(f"非法协议请求: {parsed_url.scheme}。仅支持 HTTPS 协议。")
            
            # 域名后缀检查：确保请求发送到了白名单内的信任域
            domain = parsed_url.netloc.lower()
            if not any(domain == d or domain.endswith("." + d) for d in ALLOWED_DOMAINS):
                raise Exception(f"非法的插件来源域名: {domain}。仅允许来自 GitHub 或 Gitee 的插件。")

            # 🛡️ 2. 插件名称提取与非法字符过滤
            # 确保 plugin_name 不包含 ../ 或 / 等可能导致目录穿越的字符
            plugin_name = clean_url.split("/")[-1].replace(".git", "").strip()
            # 移除所有路径分隔符，只保留文件名部分
            plugin_name = os.path.basename(plugin_name) 
            
            if not plugin_name or plugin_name in ['.', '..']:
                raise Exception(f"无法解析有效的插件名称: {clean_url}")

            target_dir = os.path.join(custom_nodes_path, plugin_name)
            
            print(f"\n[L-Port Connector] 🚀 准备安装插件: {plugin_name}")
            print(f"[L-Port Connector] 🔗 目标地址: {clean_url}")
            
            # 3. Git Clone 执行
            if not os.path.exists(target_dir):
                print(f"[L-Port Connector] 📦 正在执行安全 git clone...")
                try:
                    git_exe = shutil.which("git") or "git"
                    # 使用列表传参，原生免疫 shell 注入
                    subprocess.run([git_exe, "clone", clean_url, target_dir], check=True, capture_output=True)
                except subprocess.CalledProcessError as e:
                    err = e.stderr.decode('utf-8', errors='ignore') if e.stderr else e.stdout.decode('utf-8', errors='ignore')
                    raise Exception(f"Git Clone 失败: {err}")
            else:
                print(f"[L-Port Connector] ⏩ 目录已存在，跳过 Git Clone")
            
            # 4. Pip Install Requirements 
            req_file = os.path.join(target_dir, "requirements.txt")
            if os.path.exists(req_file):
                # 再次确认 req_file 确实在 target_dir 内部 (二次防御目录穿越)
                if not os.path.abspath(req_file).startswith(os.path.abspath(target_dir)):
                    raise Exception("检测到 requirements.txt 路径异常，拒绝安装。")

                print(f"[L-Port Connector] ⚙️ 正在安装依赖: requirements.txt")
                python_exe = sys.executable
                try:
                    subprocess.run([python_exe, "-m", "pip", "install", "-r", req_file], check=True, capture_output=True)
                except subprocess.CalledProcessError as e:
                    err = e.stderr.decode('utf-8', errors='ignore') if e.stderr else e.stdout.decode('utf-8', errors='ignore')
                    raise Exception(f"Pip Install 失败: {err}")
                    
            print(f"[L-Port Connector] ✅ 插件 {plugin_name} 安装完成！\n")
            results.append({"plugin": plugin_name, "status": "installed"})

        return web.json_response({"status": "success", "data": results})
        
    except Exception as e:
        err_msg = str(e)
        print(f"\n[L-Port Connector] ❌ 安装过程被拦截: {err_msg}\n")
        return web.json_response({"status": "error", "error": err_msg}, status=500)
    

@PromptServer.instance.routes.post("/lport/api/reboot")
async def lport_reboot(request):
    def restart_program():
        print("\n[L-Port Connector] 接收到中枢指令，正在执行核心重启...\n")
        # os.execv 会用一个全新的 Python 进程完美替换当前进程，保留所有启动参数
        os.execv(sys.executable, [sys.executable] + sys.argv)
        
    # 延迟 1 秒执行，保证 HTTP 200 响应能先成功发回给 L-Port 主系统
    threading.Timer(1.0, restart_program).start()
    
    return web.json_response({"status": "success", "message": "Core reboot sequence initiated."})
    
@PromptServer.instance.routes.post("/lport/api/shutdown")
async def lport_shutdown(request):
    def shutdown_program():
        print("\n[L-Port Connector] 接收到中枢指令，正在关闭 ComfyUI 进程...\n")
        try:
            import model_management
            model_management.unload_all_models()
            model_management.soft_empty_cache()
        except Exception as exc:
            print(f"[L-Port Connector] 关闭前清理显存失败: {exc}")
        os._exit(0)

    # 延迟 1 秒执行，保证 HTTP 200 响应能先成功发回给 L-Port 主系统
    threading.Timer(1.0, shutdown_program).start()
    return web.json_response({"status": "success", "message": "Shutdown sequence initiated."})


NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS']