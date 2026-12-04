"""Hash 服务 — checkpoint input_hash / output_hash 计算。

input_hash 计算规则（来自 plan §4）:
- key 排序稳定的 canonical JSON
- 去除 timestamp, duration, 日志, UI 状态
- 计入: resolved_inputs, params, upstream output_hash, node type/version
- 不计入: run_id, breakpoint 状态, pause 状态

output_hash 计算:
- 输出字段标准化
- 去除 timestamp, duration, display-only 字段
- 图片类 artifact 未落地时用结构化字段 hash
"""

import hashlib
import json
from typing import Any, Dict, List, Optional


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj: Any) -> str:
    """生成 key 排序稳定的 canonical JSON 字符串。

    使用紧凑分隔符（无空格）确保跨 Python 版本/实现一致。
    """
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False,
        separators=(',', ':'), default=_json_default,
    )


def _json_default(obj: Any) -> Any:
    """处理 datetime/set 等 JSON 不可序列化类型。"""
    if hasattr(obj, 'isoformat'):
        return obj.isoformat()
    if isinstance(obj, set):
        return sorted(obj, key=str)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def compute_input_hash(
    node_id: str,
    node_type: str,
    resolved_inputs: Dict[str, Any],
    params: Dict[str, Any],
    upstream_hashes: List[Dict[str, Any]],
    node_impl_version: Optional[str] = None,
    graph_version: Optional[str] = None,
) -> str:
    """计算节点的 input_hash（SHA-256）。

    upstream_hashes 格式: [{"upstream_node_id": "...", "output_hash": "..."}]
    """
    # 清理 params 中的 UI/display 字段
    params_clean = _clean_params(params)

    # 清理 inputs 中的敏感字段
    inputs_clean = _clean_resolved_inputs(resolved_inputs)

    payload = {
        "hash_schema_version": "input_hash_v1",
        "node_id": node_id,
        "node_type": node_type,
        "resolved_inputs": inputs_clean,
        "params": params_clean,
        "upstream": sorted(upstream_hashes, key=lambda x: x.get("upstream_node_id", "")),
    }
    if node_impl_version:
        payload["node_impl_version"] = node_impl_version
    if graph_version:
        payload["graph_version"] = graph_version

    return sha256_hex(canonical_json(payload).encode('utf-8'))


def compute_output_hash(
    output: Dict[str, Any],
    output_schema_version: Optional[str] = None,
) -> str:
    """计算节点的 output_hash（SHA-256）。

    去除 timestamp/duration/display-only 字段后标准化。
    """
    output_clean = _clean_output(output)

    payload = {
        "hash_schema_version": "output_hash_v1",
        "output": output_clean,
    }
    if output_schema_version:
        payload["output_schema_version"] = output_schema_version

    return sha256_hex(canonical_json(payload).encode('utf-8'))


def compute_renderer_hash(
    template_hash: str,
    positive_prompt: str,
    negative_prompt: str,
    generation_settings: Dict[str, Any],
    model_files: Optional[Dict[str, str]] = None,
    lora_fingerprints: Optional[List[str]] = None,
) -> str:
    """计算 renderer 专属 hash（ComfyUI 工作流 + prompt + 模型）。

    用于 Phase 7: 当 renderer input 未变时跳过 ComfyUI 调用，直接复用缓存。
    """
    payload = {
        "hash_schema_version": "renderer_hash_v1",
        "template_hash": template_hash,
        "positive_prompt_sha256": sha256_hex(positive_prompt.encode('utf-8')),
        "negative_prompt_sha256": sha256_hex(negative_prompt.encode('utf-8')),
        "generation_settings": canonical_json(generation_settings),
    }
    if model_files:
        payload["model_files"] = model_files
    if lora_fingerprints:
        payload["lora_fingerprints"] = sorted(lora_fingerprints)

    return sha256_hex(canonical_json(payload).encode('utf-8'))


def compute_artifact_hash(file_path: str) -> str:
    """计算文件 artifact 的 SHA-256。"""
    sha = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            sha.update(chunk)
    return sha.hexdigest()


# ── 清理辅助 ──

_STRIP_KEYS = frozenset({
    'timestamp', 'duration', 'created_at', 'updated_at', 'started_at',
    'completed_at', 'run_id', 'execution_time_ms', 'log', 'logs',
    'debug_info', 'trace_id', 'span_id',
})


def _clean_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """清理参数中的非语义字段。"""
    if not params:
        return {}
    return {
        k: v for k, v in params.items()
        if k not in _STRIP_KEYS
        and not k.startswith('ui_')
        and not k.startswith('display_')
    }


def _clean_resolved_inputs(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """清理 resolved inputs 中的非语义字段。"""
    if not inputs:
        return {}
    return {
        k: v for k, v in inputs.items()
        if k not in _STRIP_KEYS
    }


def _clean_output(output: Dict[str, Any]) -> Dict[str, Any]:
    """清理输出中的非语义字段。"""
    if not output:
        return {}
    return {
        k: v for k, v in output.items()
        if k not in _STRIP_KEYS
        and not k.startswith('_display')
        and not k.startswith('_ui')
    }
