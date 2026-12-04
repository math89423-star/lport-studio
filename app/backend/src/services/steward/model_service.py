"""Steward 模型盘点与模型检索。

盘点读 L-Port 已缓存的联合资产；检索只访问固定 HuggingFace API，不接受任意
URL，避免把工具变成 SSRF 入口。下载动作不在这里执行，只返回候选信息。
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Optional

from src.services.cluster.asset_service import AssetService
from src.services.cluster.gpu_config_service import GPUConfigService
from src.utils.logger import global_logger


class StewardModelService:
    @staticmethod
    def inventory(gpu_id: Optional[int] = None) -> dict[str, Any]:
        result = AssetService.get_federated_models(gpu_id)
        raw = result.get('data', {}) if isinstance(result, dict) else {}
        categories = []
        total = 0
        for category, items in raw.items():
            if category == 'custom_nodes' or not isinstance(items, list):
                continue
            count = len(items)
            total += count
            sample = []
            for item in items[:12]:
                path = item.get('path') if isinstance(item, dict) else str(item)
                if path:
                    sample.append(str(path).replace('\\', '/').split('/')[-1])
            categories.append({'name': category, 'count': count, 'sample': sample})
        categories.sort(key=lambda c: c['count'], reverse=True)
        gpus = GPUConfigService.list_all()
        return {
            'total_models': total,
            'category_count': len(categories),
            'categories': categories,
            'nodes': [
                {'id': g.id, 'name': g.name, 'models_path': g.models_path}
                for g in gpus if g.engine_type != 'cloud'
            ],
            'gpu_map_count': len(result.get('gpu_map', {})) if isinstance(result, dict) else 0,
            'source': 'lport_cached_assets',
        }

    @staticmethod
    def search(query: str, limit: int = 8) -> dict[str, Any]:
        q = (query or '').strip()
        if not q:
            raise ValueError('检索词不能为空')
        limit = max(1, min(int(limit or 8), 12))
        params = urllib.parse.urlencode({
            'search': q,
            'limit': limit,
            'sort': 'downloads',
            'direction': -1,
        })
        url = f'https://huggingface.co/api/models?{params}'
        req = urllib.request.Request(url, headers={'User-Agent': 'L-Port-Steward/1.0'})
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                payload = json.loads(resp.read().decode('utf-8', errors='replace'))
        except Exception as exc:
            global_logger.warning(f'⚠️ [Steward] HuggingFace 检索失败: {exc}')
            raise RuntimeError(f'模型检索失败: {exc}') from exc
        results = []
        for item in payload if isinstance(payload, list) else []:
            model_id = item.get('id') or item.get('modelId') or ''
            if not model_id:
                continue
            results.append({
                'id': model_id,
                'downloads': item.get('downloads', 0),
                'likes': item.get('likes', 0),
                'pipeline_tag': item.get('pipeline_tag'),
                'tags': [t for t in (item.get('tags') or []) if isinstance(t, str)][:8],
                'url': f'https://huggingface.co/{model_id}',
                'last_modified': item.get('lastModified'),
            })
        return {
            'query': q,
            'source': 'huggingface',
            'count': len(results),
            'results': results,
            'note': '需要具体的 resolve URL 才能发起下载审批；检索结果只用于定位仓库。',
        }
