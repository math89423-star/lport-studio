"""Plugin registry 同步状态健康度跟踪"""
from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import List, Dict

_failures: deque = deque(maxlen=100)
_lock = Lock()


def record_sync_failure(schema_id: str, reason: str) -> None:
    with _lock:
        _failures.append({
            "schema_id": schema_id,
            "reason": reason,
            "ts": datetime.now(timezone.utc).isoformat(),
        })


def get_recent_failures() -> List[Dict]:
    with _lock:
        return list(_failures)


def reconcile_registry_with_db() -> Dict:
    """启动时和定时巡检调用：对比 DB 与 registry，返回差异报告"""
    from src.models.param_schema import ParamSchema
    from src.infrastructure.plugin_loader import get_plugin_repository

    db_published = {
        s.id: s for s in ParamSchema.query.filter_by(is_published=True).all()
    }
    registry = get_plugin_repository()
    registry_schemas = {
        p.metadata.name.replace("param_schema:", ""): p
        for p in registry.find_all()
        if p.metadata.name.startswith("param_schema:")
    }

    missing_in_registry = set(db_published) - set(registry_schemas)
    extra_in_registry = set(registry_schemas) - set(db_published)
    return {
        "db_published_count": len(db_published),
        "registry_count": len(registry_schemas),
        "missing_in_registry": list(missing_in_registry),
        "extra_in_registry": list(extra_in_registry),
        "recent_failures": get_recent_failures(),
    }
