"""云端 API 额度只读探测。

只做两件事：
1. NovelAI：读取订阅信息（由调用方传入已解析的 subscription payload）。
2. OpenAI 兼容计费接口：读取 subscription / credit_grants。

绝不调用任何生成、编码或扣费端点。探测失败只返回 unavailable，不阻塞配置保存。
"""

from typing import Any

from src.infrastructure.http.client import create_sync_client
from src.utils.logger import global_logger

QUOTA_TIMEOUT_SEC = 5
HTTP_OK = 200
OPENAI_BILLING_SUBSCRIPTION_PATH = "/v1/dashboard/billing/subscription"
OPENAI_BILLING_GRANTS_PATH = "/v1/dashboard/billing/credit_grants"
OPENAI_COMPATIBLE_PROVIDERS = frozenset({"gpt_image", "openai", "vectorengine"})


def unavailable_quota(note: str) -> dict[str, Any]:
    """返回统一的“额度不可查”结构。"""
    return {"kind": "unavailable", "note": note}


def build_novelai_quota(subscription: dict[str, Any]) -> dict[str, Any]:
    """把 NovelAI /user/subscription 的安全字段归一化为额度结构。"""
    return {
        "kind": "subscription",
        "tier": subscription.get("tier"),
        "active": subscription.get("active"),
        "training_steps_left": subscription.get("trainingStepsLeft"),
        "note": "只读订阅信息，不触发扣费",
    }


def probe_openai_compatible_quota(api_key: str, base_url: str) -> dict[str, Any]:
    """探测 OpenAI 兼容计费接口；失败时返回 unavailable，不抛异常。"""
    base = (base_url or "").rstrip("/")
    if not base or not api_key:
        return unavailable_quota("缺少 API Base 或 API Key")

    headers = {"Accept": "application/json", "Authorization": f"Bearer {api_key}"}
    with create_sync_client(timeout=QUOTA_TIMEOUT_SEC) as client:
        subscription = _read_json(
            client, f"{base}{OPENAI_BILLING_SUBSCRIPTION_PATH}", headers
        )
        grants = _read_json(client, f"{base}{OPENAI_BILLING_GRANTS_PATH}", headers)

    if not subscription and not grants:
        return unavailable_quota("提供方未开放余额查询接口")

    quota: dict[str, Any] = {"kind": "billing", "note": "只读探测，不触发扣费"}
    if grants:
        quota.update(
            {
                "total_granted_usd": _as_float(grants.get("total_granted")),
                "total_used_usd": _as_float(grants.get("total_used")),
                "total_available_usd": _as_float(grants.get("total_available")),
            }
        )
    if subscription:
        quota.update(
            {
                "hard_limit_usd": _as_float(subscription.get("hard_limit_usd")),
                "soft_limit_usd": _as_float(subscription.get("soft_limit_usd")),
            }
        )
    return quota


def probe_quota(provider: str, api_key: str, base_url: str) -> dict[str, Any]:
    """按 provider 选择只读额度探测方式。"""
    normalized = (provider or "").strip().lower()
    if normalized in OPENAI_COMPATIBLE_PROVIDERS:
        return probe_openai_compatible_quota(api_key, base_url)
    if normalized == "novelai":
        return unavailable_quota("NovelAI 额度请在测试连接时读取订阅信息")
    return unavailable_quota("该平台未提供余额查询接口")


def _read_json(client: Any, url: str, headers: dict[str, str]) -> dict[str, Any] | None:
    try:
        response = client.get(url, headers=headers)
    except Exception as exc:  # 网络/超时/证书异常统一降级为不可查
        global_logger.warning("云端额度探测失败: %s", exc, exc_info=True)
        return None
    if response.status_code != HTTP_OK:
        return None
    try:
        payload = response.json() if response.text else {}
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _as_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None
