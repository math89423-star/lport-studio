# backend/app/src/services/production/a2a_callback.py
"""L-Port → Atelier 的完成事件回调（尽力而为，失败不阻塞队列）。

只对带 ``a2a_job_id`` 的任务发送。Atelier 收到后仍会回查一次 L-Port 状态，
由 Atelier 完成成图下载与回执登记；因此这里只送“发生了状态变化”的信号，
不把回调当作唯一信源。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request

from src.utils.logger import global_logger

CALLBACK_URL = os.getenv("ATELIER_A2A_CALLBACK_URL", "").rstrip("/")
SERVICE_TOKEN = os.getenv("A2A_SERVICE_TOKEN", "")
SHARED_SECRET = os.getenv("A2A_SHARED_SECRET", "")
TIMEOUT = max(2, int(os.getenv("ATELIER_A2A_CALLBACK_TIMEOUT_S", "8")))


def _sign(raw: bytes) -> str:
    return hmac.new(SHARED_SECRET.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def notify_task(job_id: str, task_id: str, status: str,
                image_url: str = "", error: str = "") -> bool:
    """发送一条任务终态事件；未配置回调地址时静默跳过。"""
    if not (CALLBACK_URL and SERVICE_TOKEN and SHARED_SECRET and job_id):
        return False
    payload = {
        "job_id": job_id,
        "task_id": task_id or "",
        "status": status or "",
        "image_url": image_url or "",
        "error": (error or "")[:500],
        "sent_at": int(time.time()),
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(
        CALLBACK_URL,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-A2A-Token": SERVICE_TOKEN,
            "X-A2A-Signature": _sign(raw),
        },
        method="POST",
    )
    try:
        # 内网回调必须绕过 HTTP_PROXY：部分代理会吞掉 X-A2A-* 头。
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=TIMEOUT) as resp:
            ok = 200 <= int(resp.status) < 300
            if not ok:
                global_logger.warning("[a2a] 回调非 2xx: job=%s status=%s", job_id, resp.status)
            return ok
    except urllib.error.HTTPError as exc:
        global_logger.warning("[a2a] 回调被拒绝: job=%s http=%s", job_id, exc.code)
    except Exception as exc:
        global_logger.warning("[a2a] 回调失败: job=%s err=%s", job_id, exc)
    return False
