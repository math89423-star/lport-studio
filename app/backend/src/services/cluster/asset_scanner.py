# backend/app/services/cluster/asset_scanner.py
"""
资产扫描引擎

职责：
- 优先通过 Connector API 远程扫描 (models_with_size + deep_scan)
- 远程不可用时回退物理扫盘（用户配置路径 → 遍历文件系统）
- 支持深度限制的递归扫描
- 支持文件大小获取
- 更新 GPU 的 cached_assets 字段

设计原则：
- 优先远程 — Connector 版本足够新时直接拉取 API 数据，跳过物理扫盘
- 优雅降级 — API 失败自动回退物理扫盘，兼容本地/SSHFS 场景
"""
import os
import json
from pathlib import Path
from typing import Dict, Any

from src.models.config_model import GPUConfig
from src.utils.logger import global_logger
from src.core.extensions import db


class AssetScanner:
    """
    资产扫描引擎：远程优先 + 物理降级

    优先通过 Connector API (models_with_size / deep_scan) 远程拉取资产，
    失败时回退到用户配置的 models_path / custom_nodes_path 物理扫盘。
    """
    MAX_SCAN_DEPTH = 4  # 最大扫描深度
    MODEL_EXTENSIONS = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.sft', '.gguf'}

    @classmethod
    def scan_gpu_assets(cls, gpu_id: int) -> None:
        """
        扫描 GPU 节点的资产（纯物理扫盘）

        Args:
            gpu_id: GPU 节点 ID

        Returns:
            None（直接更新数据库中的 cached_assets 字段）
        """
        found_assets: Dict[str, Any] = {}
        gpu = db.session.get(GPUConfig, gpu_id)
        if not gpu:
            return

        found_assets = {"custom_nodes": set()}

        # ═══════════════════════════════════════════════
        # 🆕 优先尝试 Connector API 远程扫描
        # ═══════════════════════════════════════════════
        remote_models_ok = False
        remote_custom_nodes_ok = False
        try:
            import urllib.request as _ur
            import json as _js

            # 1) 扫描模型
            req = _ur.Request(f"{gpu.url.rstrip('/')}/lport/api/models_with_size")
            with _ur.urlopen(req, timeout=15) as resp:
                data = _js.loads(resp.read())
                if data.get("status") == "success":
                    for cat, items in data.get("models", {}).items():
                        if items:
                            found_assets[cat] = items
                    remote_models_ok = True
        except Exception as e:
            global_logger.info(f"📡 [雷达] 节点[{gpu.name}] models_with_size 远程扫描失败: {e}")

        # 2) 扫描自定义节点（独立 try，deep_scan 不可用时不影响模型扫描）
        try:
            req2 = _ur.Request(f"{gpu.url.rstrip('/')}/lport/api/deep_scan")
            with _ur.urlopen(req2, timeout=15) as resp2:
                data2 = _js.loads(resp2.read())
                if data2.get("status") == "success":
                    cn_list = data2.get("custom_nodes", [])
                    if cn_list:
                        found_assets["custom_nodes"] = set(cn_list)
                        remote_custom_nodes_ok = True
        except Exception as e:
            global_logger.info(f"📡 [雷达] 节点[{gpu.name}] deep_scan 远程扫描失败: {e}")

        # ═══════════════════════════════════════════════
        # 物理扫盘逻辑 — 仅对远程未覆盖的资产类别执行
        # ═══════════════════════════════════════════════
        need_physical_models = not remote_models_ok
        need_physical_custom_nodes = not remote_custom_nodes_ok

        if need_physical_models or need_physical_custom_nodes:
            paths_config = gpu.get_asset_paths() or {}

            models_path = paths_config.get('models', [None])[0] if paths_config.get('models') else None
            custom_nodes_path = paths_config.get('custom_nodes', [None])[0] if paths_config.get('custom_nodes') else None

            # ==========================================
            # 模型文件扫描（远程已覆盖则跳过）
            # ==========================================
            if not need_physical_models:
                pass  # 远程 API 已提供模型数据
            elif not models_path:
                global_logger.info(f"📡 [雷达] 节点[{gpu.name}] 未配置 models_path，跳过模型扫描")
            elif not os.path.exists(models_path):
                global_logger.warning(f"⚠️ [雷达] 节点[{gpu.name}] 配置的 models_path 不存在: {models_path}")
            else:
                try:
                    models_dir = Path(models_path)
                    # 遍历第一级目录 (如 checkpoints, loras, vae)
                    for entry in models_dir.iterdir():
                        if entry.is_dir() and not entry.name.startswith('.'):
                            category_name = entry.name.lower()
                            if category_name not in found_assets:
                                found_assets[category_name] = []
                            # 使用 os.walk 并手动剪枝以限制深度
                            base_depth = len(entry.parts)
                            for root, dirs, files in os.walk(entry):
                                current_path = Path(root)
                                current_depth = len(current_path.parts) - base_depth

                                if current_depth >= cls.MAX_SCAN_DEPTH:
                                    dirs[:] = []
                                    continue

                                for file in files:
                                    if any(file.lower().endswith(ext) for ext in cls.MODEL_EXTENSIONS):
                                        file_path = current_path / file
                                        rel_path = file_path.relative_to(entry).as_posix()
                                        try:
                                            file_size = file_path.stat().st_size
                                            found_assets[category_name].append({
                                                'path': rel_path,
                                                'size': file_size
                                            })
                                        except Exception:
                                            found_assets[category_name].append({
                                                'path': rel_path,
                                                'size': 0
                                            })
                except Exception as e:
                    global_logger.warning(f"扫盘异常: {e}")

            # ==========================================
            # custom_nodes 扫描（远程已覆盖则跳过）
            # ==========================================
            if not need_physical_custom_nodes:
                pass  # 远程 API 已提供 custom_nodes 数据
            elif not custom_nodes_path:
                global_logger.info(f"📡 [雷达] 节点[{gpu.name}] 未配置 custom_nodes_path，跳过 custom_nodes 扫描")
            elif not os.path.exists(custom_nodes_path):
                global_logger.warning(f"⚠️ [雷达] 节点[{gpu.name}] 配置的 custom_nodes_path 不存在: {custom_nodes_path}")
            else:
                try:
                    for entry in Path(custom_nodes_path).iterdir():
                        if entry.is_dir() and not entry.name.startswith('.') and entry.name != "__pycache__":
                            node_name = entry.name
                            version_suffix = ""
                            git_head = entry / ".git" / "HEAD"
                            if git_head.exists():
                                try:
                                    head_content = git_head.read_text(encoding='utf-8', errors='ignore').strip()
                                    if head_content.startswith("ref:"):
                                        ref_path = entry / ".git" / head_content.split(" ")[1]
                                        if ref_path.exists():
                                            version_suffix = f" [@{ref_path.read_text(encoding='utf-8', errors='ignore').strip()[:7]}]"
                                    else:
                                        version_suffix = f" [@{head_content[:7]}]"
                                except Exception:
                                    pass
                            found_assets["custom_nodes"].add(node_name + version_suffix)
                except Exception as e:
                    global_logger.warning(f"custom_nodes 物理扫描异常: {e}")

            # ─── 去重：同名文件只保留在优先级最高的目录 ───
            CATEGORY_PRIORITY = [
                'checkpoints', 'diffusion_models', 'loras', 'vae',
                'controlnet', 'text_encoders', 'clip', 'clip_gguf',
                'unet_gguf', 'unet', 'embeddings', 'upscale_models',
                'sams',
            ]
            seen_files: dict = {}  # filename -> (category, item_dict)
            for cat in CATEGORY_PRIORITY:
                if cat not in found_assets:
                    continue
                deduped = []
                for item in found_assets[cat]:
                    fname = item['path'].split('/')[-1] if isinstance(item, dict) else str(item)
                    if fname not in seen_files:
                        seen_files[fname] = cat
                        deduped.append(item)
                found_assets[cat] = deduped
            # 未列入优先级的目录追加到末尾
            for cat, items in found_assets.items():
                if cat in CATEGORY_PRIORITY or cat == 'custom_nodes':
                    continue
                deduped = []
                for item in items:
                    fname = item['path'].split('/')[-1] if isinstance(item, dict) else str(item)
                    if fname not in seen_files:
                        seen_files[fname] = cat
                        deduped.append(item)
                found_assets[cat] = deduped

        # ─── 过滤并回写数据库（远程/本地共用）───
        clean_cache = {}
        for k, v in found_assets.items():
            if v:
                if k == "custom_nodes":
                    # custom_nodes 仍然是 set，转为 sorted list
                    clean_cache[k] = sorted(list(v))
                else:
                    # 模型文件已经是 list[dict]，直接使用
                    clean_cache[k] = v

        gpu.cached_assets = json.dumps(clean_cache, ensure_ascii=False)

        # 🆕 不再自动回写路径配置，路径由用户显式管理

        db.session.commit()
        global_logger.info(f"✅ [雷达] 节点[{gpu.name}] 资产探测入库完成 | 纯净分类数: {len(clean_cache)}")