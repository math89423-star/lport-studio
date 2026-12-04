# backend/app/api/core/task_history/_params.py
"""
参数单归一化工具 — 独立模块避免循环导入
"""
import json


def normalize_params(raw_params):
    """
    将存储的 params 归一化为参数单（用户视角）。

    新旧格式兼容：
    - 新格式：直接存储参数单 dict
    - 旧格式：wrapper dict，参数单在嵌套的 'params' key 中
    """
    if not raw_params:
        return {}

    if isinstance(raw_params, str):
        try:
            raw_params = json.loads(raw_params)
        except (json.JSONDecodeError, TypeError):
            return {}

    if not isinstance(raw_params, dict):
        return {}

    # 旧格式检测：如果存在嵌套 'params' 子 dict，提取内层
    if 'params' in raw_params and isinstance(raw_params['params'], dict):
        inner = dict(raw_params['params'])
        # 从 wrapper 补充 template 元数据
        for k in ('template_id', 'template_name'):
            if k in raw_params and k not in inner:
                inner[k] = raw_params[k]
        return inner

    return raw_params


def parse_tags(raw_tags):
    """tags 混存兼容：JSON 数组 / 逗号串 / 单值，一律转为 list[str]。"""
    if not raw_tags:
        return []
    if isinstance(raw_tags, list):
        return [str(x).strip() for x in raw_tags if str(x).strip()]
    if isinstance(raw_tags, str):
        try:
            parsed = json.loads(raw_tags)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
            if isinstance(parsed, str):
                return [s.strip() for s in parsed.split(',') if s.strip()]
        except (json.JSONDecodeError, TypeError):
            pass
        return [s.strip() for s in raw_tags.split(',') if s.strip()]
    return [str(raw_tags)]

VIDEO_EXTS = ('.mp4', '.mov', '.webm', '.mkv')

def derive_kind(raw_tags, *urls):
    """素材两类：视频资源 vs 广告素材（动态/静止图，gif 归 image，与 Anime 侧一致）。
    显式 tag 优先，否则按文件后缀；默认 image。"""
    from urllib.parse import urlparse
    tags = parse_tags(raw_tags)
    if '视频资源' in tags:
        return 'video'
    if '广告素材' in tags:
        return 'image'
    for u in urls:
        if not u:
            continue
        path = urlparse(str(u)).path.lower()
        if path.endswith(VIDEO_EXTS):
            return 'video'
    return 'image'
