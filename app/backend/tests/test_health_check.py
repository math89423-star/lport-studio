"""
测试健康检查修复
验证：ComfyUI 离线时，is_healthy 应该返回 False
"""
from src import create_app, db
from src.models.config_model import GPUConfig
from datetime import datetime, timezone, timedelta

app = create_app()
app.app_context().push()

print("=" * 60)
print("健康检查状态测试")
print("=" * 60)

gpus = GPUConfig.query.all()
for gpu in gpus:
    print(f"\n探针: {gpu.name}")
    print(f"  URL: {gpu.url}")
    print(f"  last_seen: {gpu.last_seen}")
    print(f"  is_healthy: {gpu.is_healthy}")

    if gpu.last_seen:
        last_seen_aware = gpu.last_seen.replace(tzinfo=timezone.utc) if gpu.last_seen.tzinfo is None else gpu.last_seen
        now_utc = datetime.now(timezone.utc)
        diff = now_utc - last_seen_aware
        print(f"  时间差: {diff}")
        print(f"  是否在 60 秒内: {diff < timedelta(seconds=60)}")

print("\n" + "=" * 60)
print("等待 10 秒后再次检查...")
print("=" * 60)

import time
time.sleep(10)

db.session.expire_all()
gpus = GPUConfig.query.all()
for gpu in gpus:
    print(f"\n探针: {gpu.name}")
    print(f"  last_seen: {gpu.last_seen}")
    print(f"  is_healthy: {gpu.is_healthy}")
