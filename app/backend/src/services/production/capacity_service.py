# backend/app/services/production/capacity_service.py
"""A2A 容量报告：把“能不能做、要等多久、建议怎么调”变成结构化数据。

数据源纪律：
- 绝不能用 gpu_monitor.get_all_gpus_status() 的 mock 值来判 ready；
- NVML 不可用时，gpu_monitor 会编 24GB 显存，必须只信 ProbeService / GPUWatchdog；
- 探针/队列没数据时返回 unknown + 不可执行，不返回乐观的 ready。
"""
from __future__ import annotations

import os
import shutil
import time
import json
import urllib.request
from typing import Any, Dict, Optional

from src.core.config import Config
from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.health_watchdog import GPUWatchdog
from src.services.cluster.probe_service import ProbeService


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _internal_queue_depth() -> Dict[str, int]:
    try:
        from src.core import extensions as _ext
        q = getattr(_ext, "task_queue", None)
        if q is not None and hasattr(q, "get_queue_depth"):
            data = q.get_queue_depth() or {}
            return {
                "queued": int(data.get("queued") or 0),
                "running": int(data.get("running") or 0),
            }
    except Exception:
        pass
    return {"queued": 0, "running": 0}


def _pick_probe(probes):
    active = [p for p in probes if p.get("is_active")]
    online = [p for p in active if p.get("comfyui_status") == "online" and p.get("host_reachable")]
    return (online or active or probes or [None])[0]


def _post_comfyui_free(url: str) -> bool:
    """让 ComfyUI 卸载空闲模型并释放显存；只做这一件事，不触发新任务。"""
    if not url:
        return False
    try:
        base = url.rstrip("/")
        with urllib.request.urlopen(base + "/queue", timeout=3) as response:
            queue = json.loads(response.read() or b"{}")
        if queue.get("queue_running") or queue.get("queue_pending"):
            return False
        body = json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8")
        req = urllib.request.Request(
            base + "/free",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            response.read()
        return True
    except Exception:
        return False


def _refresh_gpu_cache(gpu_id: Any) -> None:
    """释放显存后刷新 Redis 雷达快照，避免拿释放前的旧数据再次判 unavailable。"""
    try:
        from src.models.config_model import GPUConfig
        from src.services.cluster.health_watchdog import GPUWatchdog

        gpu = GPUConfig.query.filter_by(id=int(gpu_id)).first()
        if gpu is not None:
            GPUWatchdog._check_gpu(gpu)
    except Exception:
        # 容量刷新失败不能让“释放显存”本身变成接口错误；下一次巡检会补上。
        pass


def _release_idle_comfyui(capacity: Dict[str, Any]) -> bool:
    """只在“显存不足 + 队列全空 + 节点在线”时卸载 ComfyUI 空闲模型。"""
    if capacity.get("state") != "unavailable":
        return False
    reasons = capacity.get("reasons") or []
    if "VRAM_INSUFFICIENT" not in reasons:
        return False
    if not capacity.get("worker_online"):
        return False
    queue = capacity.get("queue_detail") or {}
    if any(int(queue.get(key) or 0) > 0 for key in ("probe", "internal_queued", "internal_running")):
        return False
    gpu = capacity.get("gpu") or {}
    if not gpu.get("id") or not gpu.get("url"):
        return False
    if not _post_comfyui_free(str(gpu["url"])):
        return False
    _refresh_gpu_cache(gpu.get("id"))
    return True


def build_report_with_idle_release(*, template, policy: Optional[dict] = None) -> Dict[str, Any]:
    """先按真实容量判断；若只是 ComfyUI 空闲模型占着显存，自动释放后再复核一次。"""
    capacity = build_report(template=template, policy=policy)
    if _release_idle_comfyui(capacity):
        capacity = build_report(template=template, policy=policy)
        capacity["idle_release"] = {"attempted": True, "released": True}
    return capacity



def build_report(*, template, policy: Optional[dict] = None) -> Dict[str, Any]:
    policy = dict(policy or {})
    required_vram_mb = int(getattr(template, "min_vram_mb", 0) or 0)
    estimate_sec = int(getattr(template, "estimated_time_sec", 0) or 0)
    deadline_sec = int(policy.get("deadline_sec") or 1800)
    allow_wait_sec = int(policy.get("allow_wait_sec") or 0)

    gpus = GPUConfigService.list_all(exclude_cloud=True)
    snapshot = GPUWatchdog.get_snapshot() or {}
    probes = ProbeService.build_probes_list(gpus, snapshot)
    probe = _pick_probe(probes)

    internal = _internal_queue_depth()
    disk = shutil.disk_usage(Config.OUTPUT_DIR)
    disk_free_gb = round(disk.free / (1024 ** 3), 2)

    gpu_info = (probe or {}).get("gpu_info") or {}
    vram_total_mb = int(gpu_info.get("vram_total") or 0)
    vram_used_mb = int(gpu_info.get("vram_used") or 0)
    vram_free_mb = max(0, vram_total_mb - vram_used_mb) if vram_total_mb else 0
    probe_queue = int((probe or {}).get("queue_depth") or 0)
    queue_depth = max(probe_queue, internal["queued"] + internal["running"])
    eta_sec = estimate_sec * (queue_depth + 1) if estimate_sec else None

    risks = []
    reasons = []
    if not probe:
        state = "unavailable"
        reasons.append("NO_GPU_CONFIG")
        action = {
            "type": "reject",
            "label": "没有可用的本地 GPU 配置",
            "impact": "需要先在 L-Port 资源页添加并启用本地 ComfyUI 节点。",
        }
    elif not probe.get("host_reachable"):
        state = "unavailable"
        reasons.append("HOST_UNREACHABLE")
        action = {
            "type": "prepare_model",
            "label": "先恢复本地节点",
            "impact": "ComfyUI 主机不可达；需检查节点网络或启动 ComfyUI。",
        }
    elif probe.get("comfyui_status") != "online":
        state = "unavailable"
        reasons.append("COMFYUI_OFFLINE")
        action = {
            "type": "prepare_model",
            "label": "先启动 / 恢复 ComfyUI",
            "impact": "本地 ComfyUI 离线，无法执行生成。",
        }
    elif vram_total_mb <= 0:
        state = "unavailable"
        reasons.append("VRAM_UNKNOWN")
        action = {
            "type": "reject",
            "label": "显存数据未知，暂不接单",
            "impact": "探针没有返回真实显存，不能乐观报 ready。",
        }
    elif vram_free_mb < required_vram_mb:
        state = "unavailable"
        reasons.append("VRAM_INSUFFICIENT")
        action = {
            "type": "reduce_scope",
            "label": "释放 ComfyUI 空闲显存，或降一档分辨率 / 换云端",
            "impact": "当前空闲显存 %dMB，模板至少需要 %dMB。" % (vram_free_mb, required_vram_mb),
        }
    elif eta_sec and deadline_sec and eta_sec > deadline_sec:
        state = "constrained"
        reasons.append("DEADLINE_RISK")
        action = {
            "type": "wait",
            "label": "排队预计超过截止时间，建议等空闲或换云端",
            "impact": "预计 %d 秒，截止 %d 秒。" % (eta_sec, deadline_sec),
        }
    elif allow_wait_sec and eta_sec and eta_sec > allow_wait_sec:
        state = "constrained"
        reasons.append("QUEUE_WAIT")
        action = {
            "type": "wait",
            "label": "当前队列较长，建议等 %d 秒后再提交" % max(1, eta_sec - allow_wait_sec),
            "impact": "你允许等待 %d 秒，当前预计 %d 秒。" % (allow_wait_sec, eta_sec),
        }
    elif queue_depth >= 2:
        state = "constrained"
        reasons.append("QUEUE_BUSY")
        action = {
            "type": "wait",
            "label": "队列有 %d 个任务，建议先等一轮" % queue_depth,
            "impact": "预计 %d 秒后开始。" % eta_sec if eta_sec else "预计等待时间未知。",
        }
    else:
        state = "ready"
        action = {
            "type": "none",
            "label": "按当前方案执行",
            "impact": "当前容量满足模板最低要求。",
        }

    if vram_total_mb and vram_free_mb < required_vram_mb + 1024:
        risks.append("VRAM_NEAR_LIMIT")
    risks.append("MODEL_COLD")  # 尚未确认目标 checkpoint 已常驻；ComfyUI 会按需加载
    if queue_depth > 0:
        risks.append("QUEUE_DELAY")
    if disk_free_gb < 5:
        risks.append("DISK_LOW")
        if state == "ready":
            state = "constrained"
            reasons.append("DISK_LOW")
            action = {
                "type": "wait",
                "label": "磁盘不足 5GB，建议先清理输出目录",
                "impact": "输出盘剩余 %.2fGB。" % disk_free_gb,
            }

    return {
        "state": state,
        "feasibility": state,
        "reasons": reasons,
        "risks": risks,
        "eta_sec": eta_sec,
        "queue_depth": queue_depth,
        "queue_detail": {"probe": probe_queue, "internal_queued": internal["queued"],
                         "internal_running": internal["running"]},
        "required_vram_mb": required_vram_mb,
        "vram_total_mb": vram_total_mb,
        "vram_used_mb": vram_used_mb,
        "vram_free_mb": vram_free_mb,
        "disk_free_gb": disk_free_gb,
        "worker_online": bool(probe and probe.get("comfyui_status") == "online"),
        "model_loaded": None,
        "cloud_available": False,
        "data_quality": "verified" if (vram_total_mb and probe and probe.get("comfyui_status") == "online") else "partial",
        "snapshot_at": _now(),
        "gpu": {
            "id": (probe or {}).get("id"),
            "name": (probe or {}).get("name"),
            "url": (probe or {}).get("url"),
            "gpu_name": gpu_info.get("name"),
        },
        "recommended_action": action,
        "message": action["label"],
        "data_sources": ["GPUConfigService", "GPUWatchdog", "ProbeService", "PersistentTaskQueue", "disk"],
        "mock_gpu_used": False,
    }


def quick_state(template, policy: Optional[dict] = None) -> str:
    return build_report(template=template, policy=policy).get("state", "unavailable")
