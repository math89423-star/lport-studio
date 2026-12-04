# backend/app/api/core/a2a_routes.py
"""Atelier ↔ L-Port A2A 制作工单入口（v1 控制面）。

边界：
- quote 只报价 + 容量报告，不占 GPU、不创建 TaskLog；
- execute 必须同时带服务 token 和 Atelier 签发的 approval_token；
- 执行前重新读真实容量；容量变化返回 409 capacity_changed，附新报告；
- 真正的生成仍走 TaskService.create_generation_task → PersistentTaskQueue。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid

from flask import Blueprint, jsonify, request

from src.core.extensions import db
from src.models.workflow_template import WorkflowTemplate
from src.services.execution.task_history_service import TaskHistoryService
from src.services.execution.task_service import TaskService
from src.services.production import a2a_store
from src.services.production.capacity_service import build_report_with_idle_release
from src.utils.task_state_machine import TaskStateMachine

bp = Blueprint("a2a", __name__)

SERVICE_TOKEN = os.getenv("A2A_SERVICE_TOKEN", "local-dev-service-token")
SHARED_SECRET = os.getenv("A2A_SHARED_SECRET", "atelier-lport-dev-secret")
QUOTE_TTL_SEC = max(0, int(os.getenv("A2A_QUOTE_TTL_SEC", "0")))
RECOVERY_POLL_SEC = max(10, int(os.getenv("A2A_RECOVERY_POLL_SEC", "60")))
RECOVERY_POLL_INTERVAL_SEC = 2.0

DEV_TOKEN = "local-dev-service-token"
DEV_SECRET = "atelier-lport-dev-secret"


def _assert_secure_config():
    """生产 fail-closed：密钥缺失/仍是本地默认值时拒绝加载 A2A 蓝图。"""
    allow = str(os.getenv("A2A_ALLOW_DEV_DEFAULTS", "")).strip().lower() in ("1", "true", "yes", "on")
    if allow:
        return
    if not SERVICE_TOKEN or not SHARED_SECRET or SERVICE_TOKEN == DEV_TOKEN or SHARED_SECRET == DEV_SECRET:
        raise RuntimeError(
            "A2A 密钥未收口：请设置 A2A_SERVICE_TOKEN / A2A_SHARED_SECRET；"
            "仅本地调试可设 A2A_ALLOW_DEV_DEFAULTS=1"
        )


_assert_secure_config()


def ok(data):
    return jsonify({"code": 0, "data": data})


def err(msg, http_status=400, code=4001, data=None):
    payload = {"code": code, "msg": msg}
    if data:
        payload["data"] = data
    return jsonify(payload), http_status


def _body():
    return request.get_json(silent=True) or {}


def _require_service_token():
    if request.endpoint == "a2a.health":
        return None
    if request.headers.get("X-A2A-Token") != SERVICE_TOKEN:
        return err("服务身份校验失败", 401, 4010)
    return None


bp.before_request(_require_service_token)


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(value) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verify_approval(token: str):
    """校验 Atelier 签发的审批 token；返回 payload 或抛 ValueError。"""
    if not isinstance(token, str) or "." not in token:
        raise ValueError("approval_token 格式错误")
    payload_b64, sig_b64 = token.split(".", 1)
    expected = _b64e(hmac.new(SHARED_SECRET.encode("utf-8"), payload_b64.encode("ascii"),
                              hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig_b64):
        raise ValueError("approval_token 签名无效")
    payload = json.loads(_b64d(payload_b64).decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("approval_token 负载错误")
    if int(payload.get("expires_at") or 0) < int(time.time()):
        raise ValueError("approval_token 已过期")
    return payload


def _select_template(template_id: str | None):
    if template_id:
        return db.session.get(WorkflowTemplate, template_id)
    return (WorkflowTemplate.query
            .filter(WorkflowTemplate.media_type == "image",
                    WorkflowTemplate.is_published.is_(True),
                    WorkflowTemplate.engine_scope == "local")
            .order_by(WorkflowTemplate.sort_order.asc(), WorkflowTemplate.created_at.asc())
            .first())


def _aspect_size(aspect: str, default_w=1024, default_h=1024):
    map_ = {
        "1:1": (1024, 1024),
        "3:4": (768, 1024),
        "4:3": (1024, 768),
        "9:16": (768, 1344),
        "16:9": (1344, 768),
        "2:3": (832, 1216),
        "3:2": (1216, 832),
    }
    return map_.get(str(aspect or "").strip(), (default_w, default_h))


def _compile_params(template, brief):
    """把 ArtBrief 编译成模板参数；v1 用确定性适配，不在这里跑 LLM。"""
    visible = template.get_visible_params() or []
    params = {}
    roles = {}
    for p in visible:
        key = p.get("key")
        if not key:
            continue
        params[key] = p.get("default")
        role = p.get("semantic_role")
        if role:
            roles[role] = key

    positive = (brief.get("positive_prompt") or brief.get("prompt")
                or brief.get("intent_text") or "").strip()
    negative = (brief.get("negative_prompt") or "").strip()
    if positive and roles.get("positive_prompt_slot"):
        params[roles["positive_prompt_slot"]] = positive
    if negative and roles.get("negative_prompt_slot"):
        params[roles["negative_prompt_slot"]] = negative

    width_key = roles.get("width_slot")
    height_key = roles.get("height_slot")
    if width_key and height_key:
        default_w = int(params.get(width_key) or 1024)
        default_h = int(params.get(height_key) or 1024)
        width, height = _aspect_size(brief.get("aspect"), default_w, default_h)
        params[width_key] = width
        params[height_key] = height

    seed_key = roles.get("seed_slot")
    if seed_key and brief.get("seed") is not None:
        try:
            params[seed_key] = int(brief["seed"])
        except Exception:
            pass

    overrides = brief.get("params")
    if isinstance(overrides, dict):
        params.update(overrides)

    prompt_text = params.get(roles.get("positive_prompt_slot", ""), positive)
    prompt_hash = _hash({"positive": prompt_text, "negative": negative})
    return params, {
        "positive_prompt": prompt_text,
        "negative_prompt": negative,
        "prompt_hash": prompt_hash,
        "params_hash": _hash(params),
        "width": params.get(width_key) if width_key else None,
        "height": params.get(height_key) if height_key else None,
        "seed": params.get(seed_key) if seed_key else None,
    }


def _quote_plan(template, compiled, capacity, brief, policy):
    now = int(time.time())
    expires_epoch = now + QUOTE_TTL_SEC if QUOTE_TTL_SEC > 0 else 0
    gpu_minutes = round((template.estimated_time_sec or 30) / 60.0, 2)
    return {
        "schema_version": "1.0",
        "quote_id": "Q-%s" % uuid.uuid4().hex[:16],
        "engine": template.target_engine,
        "template_id": template.id,
        "workflow_name": template.name,
        "route": "local",
        "model_family": template.model_family,
        "params_hash": compiled["params_hash"],
        "prompt_hash": compiled["prompt_hash"],
        "prompt_preview": compiled["positive_prompt"][:240],
        "width": compiled["width"],
        "height": compiled["height"],
        "seed": compiled["seed"],
        "estimated_time_sec": template.estimated_time_sec,
        "estimated_cost": {
            "amount": 0,
            "currency": "CNY",
            "gpu_minutes": gpu_minutes,
            "note": "本地 GPU，不计平台费；电费/折旧未计",
        },
        "capacity": capacity,
        "policy": policy,
        "created_at": _now_iso(),
        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(expires_epoch)) if expires_epoch else "",
        "expires_at_epoch": expires_epoch,
        "brief_hash": _hash(brief),
    }


def _recover_offline_capacity(template, policy, capacity):
    """执行前自愈：ComfyUI 离线时先拉起节点，再轮询容量。

    只处理 COMFYUI_OFFLINE + prepare_model；其他不可用原因保持 fail-closed。
    启动走 L-Port 的宿主节点守护进程，不直接创建 ComfyUI 进程。
    """
    reasons = {str(x) for x in (capacity.get("reasons") or [])}
    action = capacity.get("recommended_action") or {}
    if "COMFYUI_OFFLINE" not in reasons or str(action.get("type") or "") != "prepare_model":
        return capacity, {}

    recovery = {"attempted": True, "reason": "COMFYUI_OFFLINE"}
    try:
        from src.services.steward.comfy_control_service import StewardComfyControlService
        StewardComfyControlService.execute(None, "start")
        recovery["started"] = True
    except Exception as exc:
        message = str(exc)[:300]
        recovery["error"] = message
        # 节点其实在跑、只是探针短暂失败时，继续轮询容量；其他启动错误直接返回。
        if "已经在运行" not in message:
            recovery["recovered"] = False
            return capacity, recovery

    deadline = time.time() + RECOVERY_POLL_SEC
    last = capacity
    while time.time() < deadline:
        time.sleep(RECOVERY_POLL_INTERVAL_SEC)
        last = build_report_with_idle_release(template=template, policy=policy or {})
        if last.get("state") != "unavailable":
            recovery["recovered"] = True
            recovery.pop("error", None)
            return last, recovery

    recovery["recovered"] = False
    recovery["error"] = "ComfyUI 启动后 %s 秒内未就绪" % RECOVERY_POLL_SEC
    return last, recovery


def _serialize_job(job, include_events=True):
    if not job:
        return None
    out = {
        "job_id": job.get("job_id"),
        "quote_id": job.get("quote_id"),
        "plan_id": job.get("plan_id"),
        "plan_revision": job.get("plan_revision"),
        "status": job.get("status"),
        "feasibility": job.get("feasibility"),
        "template_id": job.get("template_id"),
        "engine": job.get("engine"),
        "route": job.get("route"),
        "task_id": job.get("task_id") or "",
        "capacity": job.get("capacity") or {},
        "quote": job.get("quote") or {},
        "brief": job.get("brief") or {},
        "error": job.get("error") or "",
        "created_at": job.get("created_at"),
        "updated_at": job.get("updated_at"),
    }
    if include_events:
        out["events"] = a2a_store.list_events(job["job_id"])
    return out


@bp.get("/health")
def health():
    return ok({"service": "a2a", "status": "ok", "quote_ttl_sec": QUOTE_TTL_SEC,
               "store": a2a_store.DB_PATH})


@bp.post("/art-jobs/quote")
def quote():
    body = _body()
    plan_id = str(body.get("plan_id") or "").strip()
    if not plan_id:
        return err("plan_id 必填", 400, 4001)
    brief = body.get("brief") if isinstance(body.get("brief"), dict) else {}
    if not (brief.get("intent_text") or brief.get("positive_prompt") or brief.get("prompt")):
        return err("brief.intent_text / positive_prompt 至少一个必填", 400, 4001)

    policy = body.get("execution_policy") if isinstance(body.get("execution_policy"), dict) else {}
    template_id = (brief.get("template_id") or body.get("template_id")
                   or policy.get("template_id"))
    template = _select_template(template_id)
    if not template:
        return err("没有可用模板；请先在模板库发布一个本地图片模板", 422, 4220)

    capacity = build_report_with_idle_release(template=template, policy=policy)
    params, compiled = _compile_params(template, brief)
    quote_plan = _quote_plan(template, compiled, capacity, brief, policy)
    job_id = str(body.get("job_id") or ("JOB-%s" % uuid.uuid4().hex[:16]))
    plan_revision = str(body.get("plan_revision") or body.get("revision") or "")

    existing = a2a_store.get_job(job_id)
    if existing:
        return err("job_id 已存在", 409, 4090, {"job_id": job_id})

    job = a2a_store.create_job(
        job_id=job_id,
        quote_id=quote_plan["quote_id"],
        plan_id=plan_id,
        plan_revision=plan_revision,
        brief_hash=quote_plan["brief_hash"],
        status="quoted",
        feasibility=capacity["state"],
        template_id=template.id,
        engine=template.target_engine,
        route="local",
        capacity=capacity,
        quote=quote_plan,
        brief=brief,
        params=params,
    )
    a2a_store.append_event(job_id, "job.quoted", {
        "quote_id": quote_plan["quote_id"],
        "feasibility": capacity["state"],
        "recommended_action": capacity.get("recommended_action"),
    })
    return ok(_serialize_job(job))


@bp.post("/art-jobs/execute")
def execute():
    body = _body()
    job_id = str(body.get("job_id") or "").strip()
    if not job_id:
        return err("job_id 必填", 400, 4001)
    try:
        approval = verify_approval(str(body.get("approval_token") or ""))
    except ValueError as e:
        return err(str(e), 403, 4030)

    job = a2a_store.get_job(job_id)
    if not job:
        return err("job 不存在", 404, 4040)

    idem = str(body.get("idempotency_key") or "").strip()
    if idem and job.get("idempotency_key"):
        if job["idempotency_key"] != idem:
            return err("job 已被另一个幂等键占用", 409, 4090)
    if idem:
        other = a2a_store.find_by_idempotency(idem)
        if other and other["job_id"] != job_id:
            return err("幂等键已被其他工单使用", 409, 4090)

    if job["status"] in ("queued", "running", "completed", "failed", "cancelled"):
        return ok(_serialize_job(job))

    # 批文绑定：job / quote / plan / 摘要 / 路线，任何一项对不上都拒绝。
    checks = {
        "job_id": job_id,
        "quote_id": job["quote_id"],
        "plan_id": job["plan_id"],
        "plan_revision": job["plan_revision"],
        "brief_hash": job["brief_hash"],
        "engine": job["engine"],
        "route": job["route"],
    }
    for key, expected in checks.items():
        if str(approval.get(key) or "") != str(expected or ""):
            return err("批文与工单不一致：%s" % key, 409, 4091)
    if approval.get("prompt_hash") and approval["prompt_hash"] != job["quote"].get("prompt_hash"):
        return err("批文与提示词摘要不一致", 409, 4091)
    if approval.get("max_cost") is not None:
        try:
            if float(approval["max_cost"]) < float(job["quote"].get("estimated_cost", {}).get("amount") or 0):
                return err("批文成本上限低于报价", 409, 4091)
        except Exception:
            return err("批文 max_cost 非法", 409, 4091)

    nonce = str(approval.get("nonce") or "")
    if not nonce:
        return err("批文缺少 nonce", 403, 4030)
    owner = a2a_store.find_by_nonce(nonce)
    if owner and owner["job_id"] != job_id:
        return err("批文 nonce 已被其他工单使用", 409, 4090)

    template = db.session.get(WorkflowTemplate, job["template_id"])
    if not template:
        return err("模板已不存在", 409, 4092)
    capacity = build_report_with_idle_release(template=template, policy=job["quote"].get("policy") or {})
    recovery = {}
    if capacity["state"] == "unavailable":
        reasons = {str(x) for x in (capacity.get("reasons") or [])}
        action = capacity.get("recommended_action") or {}
        if "COMFYUI_OFFLINE" in reasons and str(action.get("type") or "") == "prepare_model":
            a2a_store.append_event(job_id, "job.recovery_started", {
                "capacity": capacity,
                "reason": "COMFYUI_OFFLINE",
            })
        capacity, recovery = _recover_offline_capacity(
            template, job["quote"].get("policy") or {}, capacity
        )
        if capacity.get("state") != "unavailable":
            a2a_store.append_event(job_id, "job.capacity_recovered", {
                "capacity": capacity,
                "recovery": recovery,
            })
    if capacity["state"] == "unavailable":
        a2a_store.append_event(job_id, "job.capacity_changed", {
            "capacity": capacity,
            "recovery": recovery,
        })
        message = "容量已变化，暂不能执行"
        if recovery.get("error"):
            message += "：%s" % str(recovery["error"])[:160]
        return err(message, 409, 4093, {
            "reason": "capacity_changed", "capacity": capacity,
            "recovery": recovery,
            "quote_id": job["quote_id"],
        })

    if job["status"] != "quoted":
        return err("工单状态不可执行：%s" % job["status"], 409, 4094)

    if not a2a_store.cas_status(job_id, "quoted", status="executing",
                                capacity_json=capacity, approval_nonce=nonce,
                                idempotency_key=idem,
                                error=""):
        current = a2a_store.get_job(job_id)
        return err("工单已被其他请求占用", 409, 4094,
                   {"status": (current or {}).get("status")})

    task_params = {
        "template_id": job["template_id"],
        "params": job["params"],
        "priority": int(body.get("priority") or 5),
        "gpu_id": "auto",
        "display_name": "Atelier %s" % job_id,
        "a2a_job_id": job_id,
    }
    try:
        task = TaskService.create_generation_task(task_params)
    except Exception as exc:
        a2a_store.update_job(job_id, status="failed", error=str(exc)[:500])
        a2a_store.append_event(job_id, "job.failed", {"error": str(exc)[:500]})
        return err("创建生成任务失败：%s" % exc, 500, 5000)

    a2a_store.update_job(job_id, status="queued", task_id=task.id, capacity_json=capacity)
    a2a_store.append_event(job_id, "job.queued", {
        "task_id": task.id,
        "capacity": capacity,
        "quote_id": job["quote_id"],
    })
    return ok(_serialize_job(a2a_store.get_job(job_id)))


@bp.get("/art-jobs/<job_id>")
def status(job_id):
    job = a2a_store.get_job(job_id)
    if not job:
        return err("job 不存在", 404, 4040)
    task_id = job.get("task_id")
    if not task_id:
        return ok(_serialize_job(job))

    task = TaskHistoryService.get_by_id_fresh(task_id)
    if not task:
        return ok(_serialize_job(job))

    status_map = {
        "pending": "queued",
        "queued": "queued",
        "running": "running",
        "completed": "completed",
        "failed": "failed",
        "cancelled": "cancelled",
    }
    next_status = status_map.get(task.status, task.status)
    if next_status != job["status"]:
        a2a_store.update_job(job_id, status=next_status,
                             error=(task.error_message or "")[:500])
        a2a_store.append_event(job_id, "job.%s" % next_status, {
            "task_id": task_id,
            "status": task.status,
            "image_url": task.image_url,
        })
        job = a2a_store.get_job(job_id)

    out = _serialize_job(job)
    out["task"] = {
        "task_id": task.id,
        "status": task.status,
        "progress": getattr(task, "progress", 0) or 0,
        "image_url": task.image_url or "",
        "error": task.error_message or "",
        "gpu_id": task.gpu_id,
        "created_at": str(task.created_at or ""),
        "completed_at": str(task.completed_at or ""),
    }
    return ok(out)


@bp.post("/art-jobs/<job_id>/cancel")
def cancel(job_id):
    job = a2a_store.get_job(job_id)
    if not job:
        return err("job 不存在", 404, 4040)
    if job["status"] in ("completed", "failed", "cancelled"):
        return ok(_serialize_job(job))

    task_id = job.get("task_id")
    if task_id:
        task = TaskHistoryService.get_by_id(task_id)
        if task and task.status in ("pending", "queued", "running"):
            TaskStateMachine.transition_to_cancelled(task_id, "Atelier 用户取消")
            if task.gpu_id and int(task.gpu_id) > 0:
                gpu = TaskHistoryService.get_gpu_by_id(task.gpu_id)
                if gpu:
                    try:
                        from src.services.cluster.comfy_service import ComfyService
                        ComfyService.interrupt_task(gpu.url)
                    except Exception:
                        pass
    a2a_store.update_job(job_id, status="cancelled", error="用户取消")
    a2a_store.append_event(job_id, "job.cancelled", {"task_id": task_id})
    return ok(_serialize_job(a2a_store.get_job(job_id)))
