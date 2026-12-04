# backend/app/services/cluster/env_alignment.py
import json
import os
import urllib.request
import time
import re

from src.utils.logger import global_logger
from src.utils.hmac_auth import sign_request

from flask import has_app_context

class EnvAlignmentService:
    NODE_MAP_URL = "https://cdn.jsdelivr.net/gh/ltdrdata/ComfyUI-Manager@main/extension-node-map.json"
    LOCAL_CACHE_PATH = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data', 'node-map.json')

    # 引入带 TTL (Time-To-Live) 的生命周期缓存机制
    _cached_node_map = None
    _node_map_timestamp = 0
    NODE_MAP_TTL = 3600  # 字典映射表缓存 1 小时

    # 反向索引: class_type → [(git_url, title), ...] (从 URL-keyed map 构建)
    _cached_reverse_index = None
    _reverse_index_timestamp = 0
    REVERSE_INDEX_TTL = 3600

    _cached_native_nodes = None
    _native_nodes_timestamp = 0
    NATIVE_NODES_TTL = 600  # 探针原生节点缓存 10 分钟 (600秒)

    # 降级标记 — node-map 不可用时为 True
    _node_map_degraded = False

    @classmethod
    def get_node_map(cls) -> dict:
        current_time = time.time()
        # 只有在缓存为空，或者已经过期时，才重新拉取
        if cls._cached_node_map is None or (current_time - cls._node_map_timestamp) > cls.NODE_MAP_TTL:
            fetched = cls._try_fetch_node_map()
            if fetched:
                cls._cached_node_map = fetched
                cls._node_map_timestamp = current_time
                cls._node_map_degraded = False  # 成功获取，清除降级标记
            elif cls._cached_node_map is None:
                # 没有任何缓存可用，降级到空 map，靠启发式
                global_logger.error("❌ 节点映射字典完全不可用，将依赖启发式推断")
                cls._node_map_degraded = True
                return {}
        return cls._cached_node_map or {}

    @classmethod
    def _try_fetch_node_map(cls) -> dict:
        """三层降级：CDN (3s) → 本地文件 → None"""
        # 1. 尝试 CDN（缩短超时）
        try:
            global_logger.info(f"🔄 [缓存更新] 正在从 {cls.NODE_MAP_URL} 拉取节点映射字典...")
            req = urllib.request.Request(cls.NODE_MAP_URL)
            with urllib.request.urlopen(req, timeout=3) as response:
                data = json.loads(response.read())
                # 写入本地文件作为持久缓存
                cls._write_local_cache(data)
                global_logger.info(f"✅ [缓存更新] 映射字典加载完毕 ({len(data)} 条)")
                return data
        except Exception as e:
            global_logger.warning(f"⚠️ CDN 拉取节点映射失败 ({e})，尝试本地缓存...")

        # 2. 回退到本地文件
        try:
            if os.path.exists(cls.LOCAL_CACHE_PATH):
                with open(cls.LOCAL_CACHE_PATH, 'r', encoding='utf-8') as f:
                    data = json.loads(f.read())
                    global_logger.info(f"📁 [本地缓存] 加载节点映射 ({len(data)} 条)")
                    return data
        except Exception as e:
            global_logger.warning(f"⚠️ 本地缓存读取失败: {e}")

        # 3. 无任何可用数据
        return None

    @classmethod
    def _write_local_cache(cls, data: dict) -> None:
        """将节点映射写入本地文件"""
        try:
            cache_dir = os.path.dirname(cls.LOCAL_CACHE_PATH)
            os.makedirs(cache_dir, exist_ok=True)
            with open(cls.LOCAL_CACHE_PATH, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception as e:
            global_logger.warning(f"⚠️ 无法写入本地节点映射缓存: {e}")

    @classmethod
    def get_native_nodes(cls) -> set:
        current_time = time.time()
        if cls._cached_native_nodes is not None and (current_time - cls._native_nodes_timestamp) < cls.NATIVE_NODES_TTL:
            return cls._cached_native_nodes

        fallback = {"ImageScale", "ImageScaleBy", "ImageInvert", "LatentUpscale", "LatentUpscaleBy", "LatentCrop", "KSamplerAdvanced", "SaveImage", "LoadImage", "KSampler"}

        try:
            active_gpu = None
            if has_app_context():
                from src.services.gpu_service import GPUService  # 延迟导入防循环
                active_gpu = GPUService.get_active_gpu()

            if active_gpu:
                req = urllib.request.Request(f"{active_gpu.url}/lport/api/native_nodes", headers=sign_request())
                with urllib.request.urlopen(req, timeout=3) as response:
                    data = json.loads(response.read())
                    cls._cached_native_nodes = set(data.get("native_nodes", []))
                    cls._native_nodes_timestamp = current_time # 刷新时间戳
                    global_logger.info(f"🧬 [探针回传] 成功更新原生节点缓存！({len(cls._cached_native_nodes)} 个)")
                    return cls._cached_native_nodes
        except Exception as e:
            global_logger.warning(f"⚠️ 无法更新原生节点缓存，降级使用旧缓存或白名单: {e}")
            
        return cls._cached_native_nodes or fallback

    @classmethod
    def guess_rogue_node(cls, m_class: str) -> str:
        """启发式节点推断引擎"""
        # 🌟 核心升维：抛弃硬编码，直接使用动态反射回来的原生节点集合！
        native_nodes = cls.get_native_nodes()
        if m_class in native_nodes:
            return "📦 官方原生基础节点 (无须下载，若缺失请升级 ComfyUI 本体版本)"

        # 知名第三方大包的命名特征推断字典保持不变
        m_lower = m_class.lower()
        heuristic_rules = {
            "cr ": "🔌 ComfyUI_Comfyroll_CustomNodes (https://github.com/Suzie1/ComfyUI_Comfyroll_CustomNodes.git)",
            "impact": "🔌 ComfyUI-Impact-Pack (https://github.com/ltdrdata/ComfyUI-Impact-Pack.git)",
            "was ": "🔌 was-node-suite-comfyui (https://github.com/WASasquatch/was-node-suite-comfyui.git)",
            "ipadapter": "🔌 ComfyUI_IPAdapter_plus (https://github.com/cubiq/ComfyUI_IPAdapter_plus.git)",
            "reactor": "🔌 comfyui-reactor-node (https://github.com/Gourieff/comfyui-reactor-node.git)",
            "faceid": "🔌 ComfyUI_IPAdapter_plus (https://github.com/cubiq/ComfyUI_IPAdapter_plus.git)",
            "layer": "🔌 ComfyUI-layerdiffusion (https://github.com/huchenlei/ComfyUI-layerdiffusion.git)",
            "rgthree": "🔌 rgthree-comfy (https://github.com/rgthree/rgthree-comfy.git)",
            "controlnet": "🔌 comfyui_controlnet (https://github.com/Fannovel16/comfyui_controlnet.git)",
            "dwpose": "🔌 comfyui-dwpose (https://github.com/IDEA-Research/DWPose.git)",
            "ultralytics": "🔌 ComfyUI-Impact-Pack (https://github.com/ltdrdata/ComfyUI-Impact-Pack.git)"
        }

        for keyword, hint in heuristic_rules.items():
            if keyword in m_lower:
                global_logger.info(f"✨ [启发式推断引擎] 成功识破伪装: '{m_class}' 属于 '{keyword}' 家族！")
                return hint

        return "⚠️ 未知变种插件或官方新节点 (暂无自动推断记录)"

    @classmethod
    def _build_reverse_index(cls) -> dict:
        """从 URL-keyed node-map 构建 class_type → [(url, title), ...] 反向索引

        extension-node-map.json 格式 (两种变体):
          {"<git_url>": ["<class_type>", ...]}
          {"<git_url>": [["<class_type>", ...], {"title_aux": "..."}]}
        """
        node_map = cls.get_node_map()
        if not node_map:
            return {}

        reverse: dict[str, list] = {}
        for key, value in node_map.items():
            if not isinstance(value, list) or len(value) == 0:
                continue
            # 兼容两种格式
            class_list = []
            if isinstance(value[0], list):
                class_list = value[0]
            else:
                class_list = value

            url = str(key).strip()
            title = url.split('/')[-1].replace('.git', '')
            if not url.startswith('http'):
                continue

            for ct in class_list:
                ct_clean = str(ct).strip()
                if ct_clean not in reverse:
                    reverse[ct_clean] = []
                # 不重复添加
                existing_urls = [u for u, _ in reverse[ct_clean]]
                if url not in existing_urls:
                    reverse[ct_clean].append((url, title))

        global_logger.info(f"🔀 [反向索引] 构建完成: {len(reverse)} 个 class_type, {len(node_map)} 个源")
        return reverse

    @classmethod
    def _get_reverse_index(cls) -> dict:
        """带 TTL 的反向索引缓存"""
        import time
        current_time = time.time()
        if (cls._cached_reverse_index is None
                or (current_time - cls._reverse_index_timestamp) > cls.REVERSE_INDEX_TTL):
            cls._cached_reverse_index = cls._build_reverse_index()
            cls._reverse_index_timestamp = current_time
        return cls._cached_reverse_index or {}

    @classmethod
    def resolve_missing_node_hint(cls, m_class: str) -> dict:
        """修复后的节点溯源: 反向索引查找 → 启发式 → 显式降级

        node-map 不可用时返回可区分的降级状态 (非逐节点"暂无推断记录")。
        """
        clean_class = str(m_class).strip()
        reverse_index = cls._get_reverse_index()

        # 1. 反向索引查找 (修复了 URL 键 bug)
        matches = reverse_index.get(clean_class, [])
        if matches:
            url, title = matches[0]  # 取第一个匹配
            plugin_url = url.strip()
            if not plugin_url.endswith(".git"):
                plugin_url += ".git"
            return {
                "hint": f"🔌 {title} ({plugin_url})",
                "git_url": plugin_url,
            }

        # 2. 启发式推断 (保留原生节点检查 + 9 条规则)
        guessed_hint = cls.guess_rogue_node(clean_class)
        git_url = None
        if "http" in guessed_hint:
            match = re.search(r'(https?://[^\s)]+\.git)', guessed_hint)
            if match:
                git_url = match.group(1)

        # 3. node-map 为空 → 显式降级标记 (与"查无"区分)
        if not reverse_index and cls._node_map_degraded:
            return {
                "hint": f"⚠️ 溯源数据源不可用 — {guessed_hint}",
                "git_url": git_url,
            }

        return {"hint": guessed_hint, "git_url": git_url}

    @classmethod
    def analyze_missing_nodes(cls, workflow: dict, object_info: dict) -> list:
        """
        🚨 修复 3：补齐缺失的核心分析引擎
        扫描工作流，对比目标机器的 object_info，精准找出缺失节点
        """
        node_classes = set()
        
        # 兼容 ComfyUI 的两种主流 JSON 格式 (API 图格式 与 WebUI 节点格式)
        if isinstance(workflow, dict):
            if "nodes" in workflow and isinstance(workflow["nodes"], list):
                for n in workflow["nodes"]:
                    if isinstance(n, dict) and "type" in n:
                        node_classes.add(n["type"])
            else:
                for k, v in workflow.items():
                    if isinstance(v, dict) and "class_type" in v:
                        node_classes.add(v["class_type"])
                        
        available_classes = set(object_info.keys())
        missing_plugins = []
        
        for m_class in node_classes:
            if m_class not in available_classes:
                info = cls.resolve_missing_node_hint(m_class)
                missing_plugins.append({
                    "name": m_class,
                    "hint": info["hint"],
                    "git_url": info["git_url"]
                })
                
        return missing_plugins
    
    @classmethod
    def dispatch_install_command(cls, gpu_url: str, git_urls: list) -> dict:
        try:
            base_url = str(gpu_url).rstrip('/')
            target_url = f"{base_url}/lport/api/env_align"
            
            proxy_urls = []
            # 🚨 定义严格的正则匹配
            # 该正则匹配以 https://github.com 开头，且前面没有被任何代理前缀包装过的 URL
            # ^https?:\/\/github\.com 表示只匹配原生的 GitHub 地址
            github_pattern = re.compile(r'^https?://github\.com')

            for url in git_urls:
                clean_url = str(url).strip()
                
                # 🛡️ 严格正则检查：
                # 1. 必须匹配原生的 github.com
                # 2. 只有匹配成功的才执行代理包装，避免了已带代理 URL 的二次污染
                if github_pattern.match(clean_url):
                    # 将 https://github.com/user/repo 转换为代理格式
                    clean_url = f"https://mirror.ghproxy.com/{clean_url}"
                    global_logger.info(f"🔗 [镜像注入] 已为原生 GitHub 地址挂载代理: {clean_url}")
                else:
                    global_logger.debug(f"⏭️ [跳过代理] URL 已被包装或非 GitHub 地址: {clean_url}")

                proxy_urls.append(clean_url)
                
            payload = json.dumps({"git_urls": proxy_urls}).encode('utf-8')
            
            global_logger.info(f"📡 [探针通信] 正在向 {target_url} 发送 POST 指令...")
            
            req = urllib.request.Request(
                target_url,
                data=payload,
                headers={**sign_request(payload), 'Content-Type': 'application/json'},
                method='POST'
            )
            
            # 兼容大型插件包 (如 ControlNet, Impact-Pack) 的深度克隆与编译时间
            with urllib.request.urlopen(req, timeout=600) as response:
                return json.loads(response.read())
                
        except urllib.error.HTTPError as e:
            error_body = "未知探针内部错误"
            try:
                error_body = e.read().decode('utf-8', errors='ignore')
            except Exception as decode_err:
                global_logger.debug(f"解码探针错误响应失败: {decode_err}")
            if e.code == 405:
                raise Exception(f"HTTP 405: 探针拒绝了 POST 请求。")
            raise Exception(f"探针底层执行失败 (HTTP {e.code}): {error_body}")
        except Exception as e:
            raise Exception(f"探针通信阻断: {e}")