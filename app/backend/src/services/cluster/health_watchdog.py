# backend/app/services/cluster/health_watchdog.py
"""
GPU Health Watchdog

Responsibilities:
- Monitor cluster GPU nodes health, hardware status, and asset synchronization
- Redis-backed cache for cross-worker visibility (gunicorn --preload safe)
- Cleanup stale data and zombie cache entries
"""
import threading
import time
from datetime import datetime
from typing import Dict, Any, Optional
from flask import Flask

from src.models.config_model import GPUConfig
from src.core.extensions import db
from src.utils.logger import global_logger
from src.infrastructure.adapters.engine import AdapterFactory
from src.infrastructure.cache.gpu_cache import GPUCacheStore

# ==========================================
# Redis-backed GPU Status Cache
# ==========================================
# Replaces the old in-process GPU_STATUS_CACHE dict that was invisible
# across gunicorn fork() boundaries when --preload is used.
# Initialized in start() once the deployment context is available.
_cache_store: Optional[GPUCacheStore] = None

_watchdog_stop_event = threading.Event()
_watchdog_thread: Optional[threading.Thread] = None


class GPUWatchdog:
    """
    GPU Health Watchdog

    Monitors cluster GPU nodes for health, hardware status, and triggers asset synchronization.
    Includes stale data cleanup. Cache is Redis-backed for cross-worker visibility.
    """

    @staticmethod
    def start(app):
        """Initialize Redis cache store and launch the polling daemon thread."""
        global _watchdog_thread, _cache_store

        if _cache_store is None:
            from src.infrastructure.deployment import get_deployment_context
            ctx = get_deployment_context()
            redis_url = getattr(ctx, 'get_redis_url', lambda: 'redis://localhost:6379/0')()
            _cache_store = GPUCacheStore(redis_url)

        if _watchdog_thread is None or not _watchdog_thread.is_alive():
            _watchdog_stop_event.clear()

            # 🔥 启动时立即执行一次健康检查
            global_logger.info("🐕 [万能雷达] 启动时执行初始健康检查...")
            try:
                with app.app_context():
                    all_gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').all()
                    for gpu in all_gpus:
                        if gpu.is_active:
                            GPUWatchdog._check_gpu(gpu)
                global_logger.info("✅ [万能雷达] 初始健康检查完成")
            except Exception as e:
                global_logger.error(f"❌ [万能雷达] 初始健康检查失败: {e}")

            _watchdog_thread = threading.Thread(target=GPUWatchdog._poll_loop, args=(app,), daemon=True)
            _watchdog_thread.start()
            global_logger.info("🐕 [万能雷达] 异构引擎心跳与资产巡检守护进程已启动")

    @staticmethod
    def stop():
        _watchdog_stop_event.set()
        if _watchdog_thread:
            _watchdog_thread.join(timeout=2)
            global_logger.info("🐕 [万能雷达] 巡检守护进程已安全停止")

    # ── 指数退避: 离线节点不再每 15s 干敲 ──
    # 连续失败次数 → 退避间隔 (秒): 0→0, 1→30, 2→60, 3→120, 4+→300 (5min 封顶)
    _BACKOFF_SCHEDULE = [0, 30, 60, 120, 300]

    @staticmethod
    def _backoff_seconds(consecutive_failures: int) -> int:
        """根据连续失败次数返回退避间隔。4+ 次封顶 300s。"""
        idx = min(consecutive_failures, len(GPUWatchdog._BACKOFF_SCHEDULE) - 1)
        return GPUWatchdog._BACKOFF_SCHEDULE[idx]

    @staticmethod
    def _poll_loop(app):
        """巡检主循环：数据库同步与 Redis 缓存清理 (含指数退避)"""
        while not _watchdog_stop_event.is_set():
            try:
                with app.app_context():
                    all_gpus = GPUConfig.query.filter(GPUConfig.engine_type != 'cloud').all()
                    db_gpu_ids = {gpu.id for gpu in all_gpus}

                    # 🌟 清理"僵尸缓存"（DB 中已删除但 Redis 中残留的条目）
                    if _cache_store:
                        _cache_store.delete_stale(db_gpu_ids)

                    now = time.time()
                    for gpu in all_gpus:
                        if gpu.is_active:
                            # 退避检查: 离线节点的 next_check_at 未到则跳过
                            if _cache_store:
                                cached = _cache_store.get(gpu.id)
                                next_at = (cached or {}).get("next_check_at", 0)
                                if next_at and now < next_at:
                                    continue  # 还在退避期内, 跳过本轮
                            GPUWatchdog._check_gpu(gpu)
                        else:
                            if _cache_store:
                                cached = _cache_store.get(gpu.id)
                                if cached and cached.get("status") != "disabled":
                                    cached["status"] = "disabled"
                                    cached.pop("next_check_at", None)  # 禁用无需退避
                                    _cache_store.set(gpu.id, cached)

            except Exception as e:
                global_logger.error(f"🐕 [万能雷达] 巡检主循环发生异常: {e}")

            time.sleep(15)

    @staticmethod
    def _check_gpu(gpu):
        """执行具体的单节点同步与测活逻辑。读写 Redis-backed cache store。"""
        if _cache_store is None:
            return

        # 1. 从 Redis 获取或初始化缓存快照
        cache_data = _cache_store.get(gpu.id)
        if cache_data is None:
            cache_data = {
                "gpu_status": "offline",
                "comfyui_status": "offline",
                "status": "offline",
                "gpu_name": "Unknown",
                "queue_depth": 0,
                "vram_total_mb": 0,
                "vram_free_mb": 0,
                "vram_used_mb": 0,
                "temperature": 0,
                "last_seen": None,
                "consecutive_failures": 0,
                "assets_synced": False,
                "url": gpu.url,
            }

        # 🌟 检测地址变更
        if cache_data.get("url") != gpu.url:
            global_logger.info(f"🔄 [雷达] 检测到节点[{gpu.name}]地址变更，准备重扫资产...")
            cache_data["assets_synced"] = False
            cache_data["url"] = gpu.url

        try:
            adapter = AdapterFactory.get_adapter(gpu.engine_type)

            # 🌟 第一步：检测 GPU 硬件状态
            prev_gpu_status = cache_data.get("gpu_status", "offline")
            gpu_hardware_online = False
            try:
                ping_res = adapter.ping(gpu.url)
                gpu_hardware_status = ping_res.get("status", "offline")
                gpu_hardware_online = (gpu_hardware_status == "online")

                cache_data.update({
                    "gpu_status": gpu_hardware_status,
                    "gpu_name": ping_res.get("gpu_name", "Unknown"),
                    "vram_total_mb": ping_res.get("vram_total_mb", 0),
                    "vram_free_mb": ping_res.get("vram_free_mb", 0),
                    "vram_used_mb": ping_res.get("vram_total_mb", 0) - ping_res.get("vram_free_mb", 0),
                    "temperature": ping_res.get("temperature", 0),
                })

                if gpu_hardware_online:
                    if prev_gpu_status != "online":
                        global_logger.info(f"✅ [雷达] GPU 硬件上线: {gpu.name}")
                    else:
                        global_logger.debug(f"✅ [雷达] GPU 硬件在线: {gpu.name}")
                else:
                    if prev_gpu_status != "offline":
                        global_logger.warning(f"📡 [雷达] GPU 硬件离线: {gpu.name}")
                    else:
                        global_logger.debug(f"📡 [雷达] GPU 硬件离线: {gpu.name}")

            except Exception as e:
                if prev_gpu_status != "offline":
                    global_logger.warning(f"📡 [雷达] GPU 硬件检测失败 [{gpu.name}]: {e}")
                else:
                    global_logger.debug(f"📡 [雷达] GPU 硬件检测失败 [{gpu.name}]: {e}")
                cache_data["gpu_status"] = "offline"

            # 🌟 第二步：检测引擎服务状态
            comfyui_online = False
            if gpu.engine_type == 'cloud':
                cache_data.update({"comfyui_status": "n/a", "queue_depth": 0})
                new_status = "online" if gpu_hardware_online else "offline"
                cache_data["assets_synced"] = True
            else:
                prev_comfyui_status = cache_data.get("comfyui_status", "offline")
                try:
                    from src.services.cluster.comfy_service import ComfyService
                    comfyui_check = ComfyService.check_comfyui_status(gpu.url)
                    comfyui_online = comfyui_check.get("comfyui_online", False)

                    cache_data.update({
                        "comfyui_status": "online" if comfyui_online else "offline",
                        "queue_depth": comfyui_check.get("queue_running", 0) + comfyui_check.get("queue_pending", 0),
                    })

                    if comfyui_online:
                        if prev_comfyui_status != "online":
                            global_logger.info(f"✅ [雷达] ComfyUI 服务上线: {gpu.name}")
                        else:
                            global_logger.debug(f"✅ [雷达] ComfyUI 服务在线: {gpu.name}")
                    else:
                        if prev_comfyui_status != "offline":
                            global_logger.warning(f"📡 [雷达] ComfyUI 服务离线: {gpu.name} - {comfyui_check.get('error', 'Unknown')}")
                        else:
                            global_logger.debug(f"📡 [雷达] ComfyUI 服务离线: {gpu.name}")

                except Exception as e:
                    if prev_comfyui_status != "offline":
                        global_logger.warning(f"📡 [雷达] ComfyUI 服务检测失败 [{gpu.name}]: {e}")
                    else:
                        global_logger.debug(f"📡 [雷达] ComfyUI 服务检测失败 [{gpu.name}]: {e}")
                    cache_data["comfyui_status"] = "offline"
                    cache_data["queue_depth"] = 0

                new_status = "online" if (gpu_hardware_online and comfyui_online) else "offline"

            # 节点从在线→离线：重置资产同步标记
            was_online = cache_data.get("status") == "online"
            if was_online and new_status == "offline":
                global_logger.warning(f"📡 [雷达] 算力节点[{gpu.name}] ({gpu.url}) 失去响应，已标记为离线。")
                if not gpu_hardware_online:
                    global_logger.warning(f"  原因：GPU 硬件离线")
                if gpu.engine_type != 'cloud' and not comfyui_online:
                    global_logger.warning(f"  原因：ComfyUI 服务未启动")
                cache_data["assets_synced"] = False

            cache_data["status"] = new_status

            # 2. 资产扫描 (仅在线节点)
            if new_status == "online" and not cache_data.get("assets_synced"):
                try:
                    from src.services.cluster.asset_scanner import AssetScanner
                    db.session.refresh(gpu)
                    AssetScanner.scan_gpu_assets(gpu.id)
                    cache_data["assets_synced"] = True
                except Exception as inner_e:
                    global_logger.warning(f"⚠️ [雷达] 节点[{gpu.name}] 资产感知异常: {inner_e}")

            # 3. 在线心跳 & 离线退避
            if new_status == "online":
                cache_data["last_seen"] = datetime.now().isoformat()
                cache_data["consecutive_failures"] = 0
                cache_data.pop("next_check_at", None)
                try:
                    gpu.mark_seen()
                    db.session.commit()
                except Exception as e:
                    global_logger.warning(f"更新 GPU {gpu.name} 最后活动时间失败: {e}")
                    db.session.rollback()
            else:
                # 离线节点: 递增连续失败次数 + 指数退避
                prev_failures = cache_data.get("consecutive_failures", 0)
                cache_data["consecutive_failures"] = prev_failures + 1
                backoff = GPUWatchdog._backoff_seconds(cache_data["consecutive_failures"])
                cache_data["next_check_at"] = time.time() + backoff
                if prev_failures == 0 or backoff >= 300:
                    # 首次离线 或 达到封顶: 打一次 WARNING, 之后静默到退避期
                    global_logger.warning(
                        f"📡 [雷达] 节点[{gpu.name}] 离线, 退避 {backoff}s "
                        f"(连续失败 {cache_data['consecutive_failures']} 次)"
                    )

        except Exception as e:
            prev_was_offline = cache_data.get("status") == "offline"
            cache_data["consecutive_failures"] = cache_data.get("consecutive_failures", 0) + 1
            backoff = GPUWatchdog._backoff_seconds(cache_data["consecutive_failures"])
            cache_data["next_check_at"] = time.time() + backoff

            if not prev_was_offline:
                global_logger.warning(f"📡 [雷达] 节点[{gpu.name}] 探测异常: {e}")
            elif cache_data["consecutive_failures"] <= 1 or backoff >= 300:
                # 首次进入异常状态 或 已达退避封顶: 打一次 WARNING
                global_logger.warning(
                    f"📡 [雷达] 节点[{gpu.name}] 持续离线, 退避 {backoff}s "
                    f"(连续失败 {cache_data['consecutive_failures']} 次): {e}"
                )
            else:
                global_logger.debug(
                    f"📡 [雷达] 节点[{gpu.name}] 退避中 ({backoff}s, "
                    f"失败 {cache_data['consecutive_failures']} 次): {e}"
                )

            if cache_data["consecutive_failures"] >= 2:
                cache_data["status"] = "offline"
                cache_data["gpu_status"] = "offline"
                cache_data["comfyui_status"] = "offline"
                cache_data["assets_synced"] = False

            try:
                db.session.rollback()
            except Exception:
                pass

        finally:
            # Write back to Redis (replaces old in-process GPU_STATUS_CACHE write)
            if _cache_store:
                _cache_store.set(gpu.id, cache_data)

    @staticmethod
    def get_snapshot():
        """返回全部 GPU 状态快照（从 Redis 直读，跨 worker 一致）"""
        if _cache_store is None:
            return {}
        return _cache_store.get_all()

    @staticmethod
    def invalidate_node(gpu_id):
        """手动失效单个节点缓存（供 DELETE /gpu 等路由调用）"""
        if _cache_store:
            _cache_store.delete(gpu_id)
            global_logger.info(f"🗑️ [雷达] 已手动注销节点缓存: {gpu_id}")

    @staticmethod
    def set_assets_synced(gpu_id: int, value: bool):
        """外部写入 assets_synced 标记（供 assets.py 路由调用，替代直接写 dict）"""
        if _cache_store is None:
            return
        cached = _cache_store.get(gpu_id)
        if cached is not None:
            cached["assets_synced"] = value
            _cache_store.set(gpu_id, cached)