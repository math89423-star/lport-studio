# backend/app/services/cluster/asset_service.py
# 联合资产查询服务 — 替代 api/system/assets.py 中的业务逻辑

import json
import urllib.request
from typing import List, Optional, Dict, Any

from src.models.config_model import GPUConfig
from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.health_watchdog import GPUWatchdog


class AssetService:
    """跨探针联合资产查询、合并、去重"""

    @staticmethod
    def build_federated_assets(gpus: List[GPUConfig], snapshot: dict) -> dict:
        """跨探针合并资产，去重。

        Returns:
            {"nodes": [...], "assets": {category: {path: [gpu_names]}}, "object_info": {}}
        """
        global_assets: Dict[str, Dict[str, list]] = {}
        nodes_info: list = []

        for gpu in gpus:
            nodes_info.append({
                "id": gpu.id, "name": gpu.name, "url": gpu.url,
                "is_active": gpu.is_active,
                "status": snapshot.get(gpu.id, {}).get("status", "offline"),
            })
            cached = gpu.get_cached_assets() if isinstance(gpu.get_cached_assets(), dict) else {}
            for category, items in cached.items():
                if not isinstance(items, list):
                    continue
                if category not in global_assets:
                    global_assets[category] = {}

                for item in items:
                    if isinstance(item, dict):
                        clean_path = str(item.get('path', '')).replace('\\', '/')
                    else:
                        clean_path = str(item).replace('\\', '/')

                    if clean_path:
                        existing_key = next(
                            (k for k in global_assets[category].keys()
                             if k.lower() == clean_path.lower()),
                            clean_path
                        )
                        gpu_name_list = global_assets[category].setdefault(existing_key, [])
                        if gpu.name not in gpu_name_list:
                            gpu_name_list.append(gpu.name)

        nodes_info.sort(key=lambda x: (not x["is_active"], x["status"] == "offline"))
        return {"nodes": nodes_info, "assets": global_assets, "object_info": {}}

    @staticmethod
    def build_probe_assets(gpus: List[GPUConfig], snapshot: dict) -> list:
        """按探针分组返回资产"""
        result = []
        for gpu in gpus:
            assets = gpu.get_cached_assets() if isinstance(gpu.get_cached_assets(), dict) else {}
            result.append({
                "probe_id": gpu.id,
                "probe_name": gpu.name,
                "probe_url": gpu.url,
                "status": snapshot.get(gpu.id, {}).get("status", "offline"),
                "is_active": gpu.is_active,
                "assets": assets,
            })
        return result

    @staticmethod
    def get_federated_models(gpu_id: Optional[int] = None) -> dict:
        """联合模型查询 + 去重 + GPU 归属图。

        Returns:
            {"data": {category: [...]}, "gpu_map": {path: [{id, name}]}}
        """
        gpus = (GPUConfigService.list_all()
                if not gpu_id or str(gpu_id).lower() in ['null', 'undefined', '', 'auto', '0']
                else [GPUConfigService.get_by_id(int(gpu_id))])

        federated: Dict[str, Any] = {}
        gpu_map: Dict[str, list] = {}

        for gpu in (gpus or []):
            for category, items in gpu.get_cached_assets().items():
                if category == 'custom_nodes':
                    federated.setdefault(category, set()).update(items)
                else:
                    federated.setdefault(category, [])
                    federated[category].extend(items)
                    for item in items:
                        path = item.get('path') if isinstance(item, dict) else item
                        if path:
                            gpu_map.setdefault(path, []).append(
                                {"id": gpu.id, "name": gpu.name}
                            )

        result = {}
        for k, v in federated.items():
            if k == 'custom_nodes':
                result[k] = sorted(list(v))
            else:
                seen = {}
                for item in v:
                    path = item.get('path')
                    if path and path not in seen:
                        seen[path] = item
                result[k] = list(seen.values())

        return {"data": result, "gpu_map": gpu_map}

    @staticmethod
    def get_federated_custom_nodes(gpu_id: Optional[int] = None) -> list:
        """跨探针聚合 custom_nodes"""
        gpus = (GPUConfigService.list_all()
                if not gpu_id or str(gpu_id).lower() in ['null', 'undefined', '', 'auto', '0']
                else [GPUConfigService.get_by_id(int(gpu_id))])

        nodes_set = set()
        for gpu in (gpus or []):
            assets = gpu.get_cached_assets()
            if 'custom_nodes' in assets and isinstance(assets['custom_nodes'], list):
                nodes_set.update(assets['custom_nodes'])
        return sorted(list(nodes_set))

    @staticmethod
    def fetch_comfyui_schema() -> dict:
        """从活跃 ComfyUI 实例获取 object_info 并过滤"""
        active_gpu = GPUConfigService.get_first_active()
        if not active_gpu:
            raise ValueError("No active GPU")
        object_info = json.loads(
            urllib.request.urlopen(
                urllib.request.Request(f"{active_gpu.url}/object_info"),
                timeout=5.0
            ).read()
        )
        sanitized = {
            n: d for n, d in object_info.items()
            if n not in {"SaveImage", "PreviewImage", "LoadImage", "LoadImageMask"}
            and not any(bad in d.get("category", "").lower()
                        for bad in {"utils", "math", "_for_testing"})
            and d.get("input", {}).get("required")
        }
        return {"source_node": active_gpu.name, "schema": sanitized}
