# infrastructure/cache/gpu_cache.py
"""
GPU status cache backed by Redis Hash.

Single source of truth for GPU health snapshots across all gunicorn workers.
Replaces the old in-process dict (GPU_STATUS_CACHE) that was invisible across
fork() boundaries when gunicorn --preload is used.

Structure:
    Key:   gpu:status              (Redis Hash)
    Field: <gpu_id> (str)          e.g. "1", "2"
    Value: JSON-serialized cache_data dict

All Redis errors are swallowed and logged — the cache degrades gracefully:
reads return empty results, writes are no-ops.
"""

import json
from typing import Any, Dict, Optional

import redis

from src.utils.logger import global_logger

REDIS_HASH_KEY = "gpu:status"


class GPUCacheStore:
    """Redis Hash-backed GPU status cache with per-gpu_id field granularity."""

    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        try:
            self._redis: redis.Redis = redis.Redis.from_url(
                redis_url, decode_responses=True, socket_connect_timeout=2
            )
            self._redis.ping()
            self._healthy = True
            global_logger.info(f"✅ [GPU Cache] Redis connected | {redis_url}")
        except redis.RedisError as e:
            self._redis = None  # type: ignore[assignment]
            self._healthy = False
            global_logger.error(
                f"❌ [GPU Cache] Redis unreachable ({redis_url}): {e}. "
                "GPU status cache will return empty snapshots."
            )

    # ── full-snapshot read (replaces get_snapshot) ──────────────────

    def get_all(self) -> Dict[int, Dict[str, Any]]:
        """Return {gpu_id: cache_data} for every cached GPU."""
        if not self._healthy or self._redis is None:
            return {}
        try:
            raw = self._redis.hgetall(REDIS_HASH_KEY)
            result: Dict[int, Dict[str, Any]] = {}
            for k, v in raw.items():
                try:
                    result[int(k)] = json.loads(v)
                except (json.JSONDecodeError, ValueError):
                    global_logger.warning(f"[GPU Cache] Corrupted entry for gpu:{k}, skipping")
            return result
        except redis.RedisError as e:
            global_logger.warning(f"[GPU Cache] get_all failed: {e}")
            return {}

    # ── single-gpu reads ──────────────────────────────────────────

    def get(self, gpu_id: int) -> Optional[Dict[str, Any]]:
        """Return cache_data for a single GPU, or None if absent / error."""
        if not self._healthy or self._redis is None:
            return None
        try:
            raw = self._redis.hget(REDIS_HASH_KEY, str(gpu_id))
            return json.loads(raw) if raw else None
        except (redis.RedisError, json.JSONDecodeError) as e:
            global_logger.warning(f"[GPU Cache] get({gpu_id}) failed: {e}")
            return None

    # ── writes ────────────────────────────────────────────────────

    def set(self, gpu_id: int, data: Dict[str, Any]) -> None:
        """Write cache_data for a single GPU into the hash."""
        if not self._healthy or self._redis is None:
            return
        try:
            self._redis.hset(REDIS_HASH_KEY, str(gpu_id), json.dumps(data))
        except (redis.RedisError, TypeError) as e:
            global_logger.warning(f"[GPU Cache] set({gpu_id}) failed: {e}")

    def delete(self, gpu_id: int) -> None:
        """Remove a single GPU entry from the hash."""
        if not self._healthy or self._redis is None:
            return
        try:
            self._redis.hdel(REDIS_HASH_KEY, str(gpu_id))
        except redis.RedisError as e:
            global_logger.warning(f"[GPU Cache] delete({gpu_id}) failed: {e}")

    # ── maintenance ───────────────────────────────────────────────

    def delete_stale(self, valid_ids: set) -> None:
        """Remove hash fields for GPU IDs that no longer exist in the DB."""
        if not self._healthy or self._redis is None:
            return
        try:
            existing_keys = self._redis.hkeys(REDIS_HASH_KEY)
            existing_ids = {int(k) for k in existing_keys}
            stale_ids = existing_ids - valid_ids
            for sid in stale_ids:
                self._redis.hdel(REDIS_HASH_KEY, str(sid))
                global_logger.info(f"🧹 [GPU Cache] Cleaned stale entry gpu:{sid}")
        except redis.RedisError as e:
            global_logger.warning(f"[GPU Cache] delete_stale failed: {e}")

    def clear(self) -> None:
        """Drop the entire hash (used on shutdown or full reset)."""
        if not self._healthy or self._redis is None:
            return
        try:
            self._redis.delete(REDIS_HASH_KEY)
        except redis.RedisError as e:
            global_logger.warning(f"[GPU Cache] clear failed: {e}")

    @property
    def healthy(self) -> bool:
        return self._healthy
