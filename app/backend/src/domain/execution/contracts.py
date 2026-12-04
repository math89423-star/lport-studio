# domain/execution/contracts.py
"""L-Port 执行侧只读契约。

这些对象只描述“用什么资源、花多少钱、多久、产出什么证据”，
不承载创作语义，也不依赖 ORM、Flask 或外部服务。
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable

_MIN_QUALITY = 0.0
_MAX_QUALITY = 10.0
_MIN_BATCH = 1
_MAX_BATCH = 64
_MIN_STEPS = 1
_MAX_STEPS = 200
_MIN_DIMENSION = 1
_MAX_DIMENSION = 8192
_MAX_VRAM_MB = 262144
_MAX_TIME_SEC = 86400
_MAX_USD = 1_000_000.0
_MAX_PRIORITY = 1000
_MAX_ATTEMPTS = 100
_SECONDS_PER_HOUR = 3600
_ROUND_DIGITS = 6


class ContractError(ValueError):
    """契约字段不合法。"""


class Stage(str, Enum):
    DRAFT = "draft"
    FINAL = "final"
    BATCH = "batch"


class ExecutionPolicy(str, Enum):
    LOCAL_ONLY = "local_only"
    COST_FIRST = "cost_first"
    QUALITY_FIRST = "quality_first"
    CLOUD_ONLY = "cloud_only"


class EngineType(str, Enum):
    COMFYUI = "comfyui"
    CLOUD = "cloud"


class BillingUnit(str, Enum):
    IMAGE = "image"
    SECOND = "second"
    HOUR = "hour"
    JOB = "job"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RejectionCode(str, Enum):
    UNAVAILABLE = "unavailable"
    ENGINE_POLICY = "engine_policy"
    PRIVACY = "privacy"
    TASK_MISMATCH = "task_mismatch"
    BATCH_LIMIT = "batch_limit"
    RESOLUTION_LIMIT = "resolution_limit"
    BUDGET = "budget"
    DEADLINE = "deadline"
    QUALITY_FLOOR = "quality_floor"
    EXCLUDED = "excluded"


def _require_text(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{field_name} must be a non-empty string")


def _require_int(value: int, field_name: str, minimum: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or value > maximum:
        raise ContractError(f"{field_name} must be between {minimum} and {maximum}")


def _require_number(value: float, field_name: str, minimum: float, maximum: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < minimum or value > maximum:
        raise ContractError(f"{field_name} must be between {minimum} and {maximum}")


@dataclass(frozen=True, slots=True)
class CostModel:
    """一次执行的成本模型；单位价格由能力目录提供，不在报价器里硬编码。"""

    billing_unit: BillingUnit
    unit_price_usd: float
    minimum_usd: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.billing_unit, BillingUnit):
            raise ContractError("billing_unit must be a BillingUnit")
        if not isinstance(self.unit_price_usd, (int, float)) or self.unit_price_usd < 0:
            raise ContractError("unit_price_usd must be >= 0")
        if not isinstance(self.minimum_usd, (int, float)) or self.minimum_usd < 0:
            raise ContractError("minimum_usd must be >= 0")

    def estimate(self, *, batch_size: int, elapsed_sec: int) -> float:
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < _MIN_BATCH:
            raise ContractError("batch_size must be >= 1")
        if isinstance(elapsed_sec, bool) or not isinstance(elapsed_sec, int) or elapsed_sec < 0:
            raise ContractError("elapsed_sec must be >= 0")
        if self.billing_unit is BillingUnit.IMAGE:
            raw = self.unit_price_usd * batch_size
        elif self.billing_unit is BillingUnit.SECOND:
            raw = self.unit_price_usd * elapsed_sec
        elif self.billing_unit is BillingUnit.HOUR:
            raw = self.unit_price_usd * elapsed_sec / _SECONDS_PER_HOUR
        else:
            raw = self.unit_price_usd
        return round(max(self.minimum_usd, raw), _ROUND_DIGITS)


@dataclass(frozen=True, slots=True)
class AssetRef:
    kind: str
    name: str
    asset_id: str | None = None
    digest: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.kind, "kind")
        _require_text(self.name, "name")


@dataclass(frozen=True, slots=True)
class Capability:
    """一个可执行的“工作流 + 参数单 + 资源槽”组合。"""

    capability_id: str
    engine_type: EngineType
    provider: str | None
    template_id: str | None
    param_schema_id: str | None
    media_type: str
    task_type: str
    model_family: str
    min_vram_mb: int
    estimated_time_sec: int
    quality_score: float
    max_batch: int
    max_width: int
    max_height: int
    cost_model: CostModel
    warm: bool = False
    available: bool = True
    parallel_batch: int = 1
    cold_start_sec: int = 0
    tags: tuple[str, ...] = ()
    asset_refs: tuple[AssetRef, ...] = ()
    deterministic: bool = True
    gpu_node_id: str | None = None
    slot_id: str | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        _require_text(self.capability_id, "capability_id")
        if not isinstance(self.engine_type, EngineType):
            raise ContractError("engine_type must be an EngineType")
        if self.engine_type is EngineType.CLOUD and not self.provider:
            raise ContractError("cloud capability requires provider")
        _require_text(self.media_type, "media_type")
        _require_text(self.task_type, "task_type")
        _require_text(self.model_family, "model_family")
        _require_int(self.min_vram_mb, "min_vram_mb", 0, _MAX_VRAM_MB)
        _require_int(self.estimated_time_sec, "estimated_time_sec", 1, _MAX_TIME_SEC)
        _require_number(self.quality_score, "quality_score", _MIN_QUALITY, _MAX_QUALITY)
        _require_int(self.max_batch, "max_batch", _MIN_BATCH, _MAX_BATCH)
        _require_int(self.max_width, "max_width", _MIN_DIMENSION, _MAX_DIMENSION)
        _require_int(self.max_height, "max_height", _MIN_DIMENSION, _MAX_DIMENSION)
        _require_int(self.parallel_batch, "parallel_batch", _MIN_BATCH, _MAX_BATCH)
        _require_int(self.cold_start_sec, "cold_start_sec", 0, _MAX_TIME_SEC)
        if not isinstance(self.cost_model, CostModel):
            raise ContractError("cost_model must be a CostModel")

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


@dataclass(frozen=True, slots=True)
class QuoteRequest:
    """报价输入。只描述执行约束，不解析 prompt 的创作语义。"""

    request_id: str
    stage: Stage
    policy: ExecutionPolicy
    media_type: str = "image"
    task_type: str = "txt2img"
    width: int = 1024
    height: int = 1024
    batch_size: int = 1
    steps: int = 20
    budget_usd: float | None = None
    deadline_sec: int | None = None
    quality_floor: float = _MIN_QUALITY
    style_tags: tuple[str, ...] = ()
    preferred_capability_ids: tuple[str, ...] = ()
    excluded_capability_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text(self.request_id, "request_id")
        if not isinstance(self.stage, Stage):
            raise ContractError("stage must be a Stage")
        if not isinstance(self.policy, ExecutionPolicy):
            raise ContractError("policy must be an ExecutionPolicy")
        _require_text(self.media_type, "media_type")
        _require_text(self.task_type, "task_type")
        _require_int(self.width, "width", _MIN_DIMENSION, _MAX_DIMENSION)
        _require_int(self.height, "height", _MIN_DIMENSION, _MAX_DIMENSION)
        _require_int(self.batch_size, "batch_size", _MIN_BATCH, _MAX_BATCH)
        _require_int(self.steps, "steps", _MIN_STEPS, _MAX_STEPS)
        if self.budget_usd is not None:
            _require_number(self.budget_usd, "budget_usd", 0.0, _MAX_USD)
        if self.deadline_sec is not None:
            _require_int(self.deadline_sec, "deadline_sec", 1, _MAX_TIME_SEC)
        _require_number(self.quality_floor, "quality_floor", _MIN_QUALITY, _MAX_QUALITY)

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    """一份可执行的候选方案；同一次报价内 plan_id 稳定可复算。"""

    plan_id: str
    capability_id: str
    engine_type: EngineType
    provider: str | None
    template_id: str | None
    param_schema_id: str | None
    model_family: str
    estimated_cost_usd: float
    estimated_time_sec: int
    quality_score: float
    score: float
    stage: Stage
    policy: ExecutionPolicy
    reason_codes: tuple[str, ...]
    gpu_node_id: str | None = None
    slot_id: str | None = None
    fallback_plan_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text(self.plan_id, "plan_id")
        _require_text(self.capability_id, "capability_id")
        if not isinstance(self.engine_type, EngineType):
            raise ContractError("engine_type must be an EngineType")
        _require_text(self.model_family, "model_family")
        _require_number(self.estimated_cost_usd, "estimated_cost_usd", 0.0, _MAX_USD)
        _require_int(self.estimated_time_sec, "estimated_time_sec", 0, _MAX_TIME_SEC)
        _require_number(self.quality_score, "quality_score", _MIN_QUALITY, _MAX_QUALITY)
        _require_number(self.score, "score", 0.0, 1.0)
        if not isinstance(self.stage, Stage):
            raise ContractError("stage must be a Stage")
        if not isinstance(self.policy, ExecutionPolicy):
            raise ContractError("policy must be an ExecutionPolicy")

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


@dataclass(frozen=True, slots=True)
class Rejection:
    capability_id: str
    code: RejectionCode
    detail: str

    def __post_init__(self) -> None:
        _require_text(self.capability_id, "capability_id")
        if not isinstance(self.code, RejectionCode):
            raise ContractError("code must be a RejectionCode")
        _require_text(self.detail, "detail")


@dataclass(frozen=True, slots=True)
class Quote:
    quote_id: str
    request_id: str
    plans: tuple[ExecutionPlan, ...]
    rejected: tuple[Rejection, ...]
    generated_at: datetime
    currency: str = "USD"
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text(self.quote_id, "quote_id")
        _require_text(self.request_id, "request_id")
        if not isinstance(self.generated_at, datetime):
            raise ContractError("generated_at must be a datetime")
        _require_text(self.currency, "currency")

    @property
    def recommended_plan_id(self) -> str | None:
        return self.plans[0].plan_id if self.plans else None

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


@dataclass(frozen=True, slots=True)
class JobSpec:
    """入队时冻结的执行输入；workflow/param 版本必须显式带入。"""

    job_id: str
    request_id: str
    plan_id: str
    capability_id: str
    workflow_version: str
    param_schema_version: str
    params: dict[str, Any]
    priority: int = 100
    project_id: str = "default"
    deadline_sec: int | None = None
    idempotency_key: str | None = None
    seed: int | None = None
    asset_refs: tuple[AssetRef, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        _require_text(self.job_id, "job_id")
        _require_text(self.request_id, "request_id")
        _require_text(self.plan_id, "plan_id")
        _require_text(self.capability_id, "capability_id")
        _require_text(self.workflow_version, "workflow_version")
        _require_text(self.param_schema_version, "param_schema_version")
        if not isinstance(self.params, dict):
            raise ContractError("params must be a dict")
        _require_int(self.priority, "priority", 0, _MAX_PRIORITY)
        _require_text(self.project_id, "project_id")
        if self.deadline_sec is not None:
            _require_int(self.deadline_sec, "deadline_sec", 1, _MAX_TIME_SEC)
        if self.idempotency_key is not None:
            _require_text(self.idempotency_key, "idempotency_key")
        if self.seed is not None and (not isinstance(self.seed, int) or self.seed < 0):
            raise ContractError("seed must be a non-negative int or None")
        object.__setattr__(self, "params", dict(self.params))

    @property
    def params_hash(self) -> str:
        return hash_params(self.params)

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


@dataclass(frozen=True, slots=True)
class Receipt:
    """执行回执：只存事实指针与可复现标识，不复制 prompt 正文。"""

    job_id: str
    plan_id: str
    capability_id: str
    status: JobStatus
    engine_type: EngineType
    provider: str | None
    gpu_node_id: str | None
    workflow_version: str
    param_schema_version: str
    params_hash: str
    attempt: int
    actual_cost_usd: float
    actual_time_sec: int
    seed: int | None = None
    asset_refs: tuple[AssetRef, ...] = ()
    started_at: datetime | None = None
    finished_at: datetime | None = None
    output_refs: tuple[str, ...] = ()
    error: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.job_id, "job_id")
        _require_text(self.plan_id, "plan_id")
        _require_text(self.capability_id, "capability_id")
        if not isinstance(self.status, JobStatus):
            raise ContractError("status must be a JobStatus")
        if not isinstance(self.engine_type, EngineType):
            raise ContractError("engine_type must be an EngineType")
        _require_text(self.workflow_version, "workflow_version")
        _require_text(self.param_schema_version, "param_schema_version")
        _require_text(self.params_hash, "params_hash")
        _require_int(self.attempt, "attempt", 1, _MAX_ATTEMPTS)
        _require_number(self.actual_cost_usd, "actual_cost_usd", 0.0, _MAX_USD)
        _require_int(self.actual_time_sec, "actual_time_sec", 0, _MAX_TIME_SEC)
        if self.seed is not None and (not isinstance(self.seed, int) or self.seed < 0):
            raise ContractError("seed must be a non-negative int or None")

    def to_dict(self) -> dict[str, Any]:
        return contract_to_dict(self)


def hash_params(params: Mapping[str, Any]) -> str:
    """对参数做稳定哈希；键序不敏感，列表顺序保留。"""
    canonical = json.dumps(
        dict(params),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def contract_to_dict(value: Any) -> Any:
    """把契约对象转成可 JSON 序列化的结构。"""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value):
        return {
            item.name: contract_to_dict(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, Mapping):
        return {str(key): contract_to_dict(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [contract_to_dict(item) for item in value]
    return value


def capabilities_to_dict(capabilities: Iterable[Capability]) -> list[dict[str, Any]]:
    return [contract_to_dict(capability) for capability in capabilities]
