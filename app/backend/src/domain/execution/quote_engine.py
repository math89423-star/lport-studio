# domain/execution/quote_engine.py
"""确定性报价器。

输入是已归一化的 Capability 列表；不读数据库、不调用 LLM、不发网络请求。
同一请求与同一能力目录必须得到同一 quote_id / plan_id。
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from .contracts import (
    Capability,
    ContractError,
    EngineType,
    ExecutionPlan,
    ExecutionPolicy,
    Quote,
    QuoteRequest,
    Rejection,
    RejectionCode,
    Stage,
    contract_to_dict,
)

_DEFAULT_TOP_K = 3
_MAX_TOP_K = 10
_QUALITY_CEILING = 10.0
_PREFERRED_BONUS = 0.15
_STYLE_BONUS_PER_TAG = 0.05
_STYLE_BONUS_CAP = 0.15
_EPSILON = 1e-9

_STAGE_WEIGHTS: dict[Stage, tuple[float, float, float]] = {
    Stage.DRAFT: (0.45, 0.35, 0.20),
    Stage.FINAL: (0.20, 0.25, 0.55),
    Stage.BATCH: (0.50, 0.30, 0.20),
}

_POLICY_WEIGHTS: dict[ExecutionPolicy, tuple[float, float, float]] = {
    ExecutionPolicy.COST_FIRST: (0.60, 0.25, 0.15),
    ExecutionPolicy.QUALITY_FIRST: (0.10, 0.20, 0.70),
}


@dataclass(frozen=True, slots=True)
class _Candidate:
    capability: Capability
    elapsed_sec: int
    cost_usd: float
    score: float
    base_reasons: tuple[str, ...]


def quote(
    request: QuoteRequest,
    capabilities: Iterable[Capability],
    *,
    top_k: int = _DEFAULT_TOP_K,
    now: datetime | None = None,
) -> Quote:
    """按请求约束返回按分数排序的执行方案。"""
    if not isinstance(request, QuoteRequest):
        raise ContractError("request must be a QuoteRequest")
    if not isinstance(top_k, int) or top_k < 1 or top_k > _MAX_TOP_K:
        raise ContractError(f"top_k must be between 1 and {_MAX_TOP_K}")

    catalog = _dedupe_capabilities(capabilities)
    quote_id = _stable_id(
        "q",
        _request_fingerprint(request) + "|" + _catalog_fingerprint(catalog),
    )
    generated_at = now or datetime.now(timezone.utc)

    rejected: list[Rejection] = []
    eligible: list[tuple[Capability, int, float]] = []
    for capability in catalog:
        rejection, elapsed_sec, cost_usd = _evaluate_capability(capability, request)
        if rejection is not None:
            rejected.append(rejection)
            continue
        eligible.append((capability, elapsed_sec, cost_usd))

    if not eligible:
        return Quote(
            quote_id=quote_id,
            request_id=request.request_id,
            plans=(),
            rejected=_sorted_rejections(rejected),
            generated_at=generated_at,
            notes=("read_only", "deterministic"),
        )

    max_cost = max(item[2] for item in eligible)
    max_time = max(item[1] for item in eligible)
    min_cost = min(item[2] for item in eligible)
    min_time = min(item[1] for item in eligible)
    max_quality = max(item[0].quality_score for item in eligible)

    candidates = [
        _Candidate(
            capability=capability,
            elapsed_sec=elapsed_sec,
            cost_usd=cost_usd,
            score=_score(capability, request, cost_usd, elapsed_sec, max_cost, max_time),
            base_reasons=_base_reasons(capability, request),
        )
        for capability, elapsed_sec, cost_usd in eligible
    ]
    candidates.sort(
        key=lambda item: (
            -item.score,
            item.cost_usd,
            item.elapsed_sec,
            item.capability.capability_id,
        )
    )
    selected = candidates[:top_k]
    plan_ids = [
        _stable_id("p", f"{quote_id}:{candidate.capability.capability_id}")
        for candidate in selected
    ]

    plans: list[ExecutionPlan] = []
    for index, candidate in enumerate(selected):
        plans.append(
            ExecutionPlan(
                plan_id=plan_ids[index],
                capability_id=candidate.capability.capability_id,
                engine_type=candidate.capability.engine_type,
                provider=candidate.capability.provider,
                template_id=candidate.capability.template_id,
                param_schema_id=candidate.capability.param_schema_id,
                model_family=candidate.capability.model_family,
                estimated_cost_usd=candidate.cost_usd,
                estimated_time_sec=candidate.elapsed_sec,
                quality_score=candidate.capability.quality_score,
                score=round(candidate.score, 6),
                stage=request.stage,
                policy=request.policy,
                reason_codes=_final_reasons(candidate, min_cost, min_time, max_quality),
                gpu_node_id=candidate.capability.gpu_node_id,
                slot_id=candidate.capability.slot_id,
                fallback_plan_ids=tuple(plan_ids[index + 1:]),
            )
        )

    return Quote(
        quote_id=quote_id,
        request_id=request.request_id,
        plans=tuple(plans),
        rejected=_sorted_rejections(rejected),
        generated_at=generated_at,
        notes=("read_only", "deterministic"),
    )


def _dedupe_capabilities(capabilities: Iterable[Capability]) -> tuple[Capability, ...]:
    unique: dict[str, Capability] = {}
    for capability in capabilities:
        if not isinstance(capability, Capability):
            raise ContractError("capabilities must contain Capability objects")
        if capability.capability_id in unique:
            raise ContractError(f"duplicate capability_id: {capability.capability_id}")
        unique[capability.capability_id] = capability
    return tuple(unique[key] for key in sorted(unique))


def _evaluate_capability(
    capability: Capability,
    request: QuoteRequest,
) -> tuple[Rejection | None, int, float]:
    elapsed_sec = _estimate_time(capability, request)
    cost_usd = capability.cost_model.estimate(
        batch_size=request.batch_size,
        elapsed_sec=elapsed_sec,
    )

    if capability.capability_id in request.excluded_capability_ids:
        return _rejection(capability, RejectionCode.EXCLUDED, "excluded by request"), elapsed_sec, cost_usd
    if not capability.available:
        return _rejection(capability, RejectionCode.UNAVAILABLE, "capability is offline"), elapsed_sec, cost_usd
    if request.policy is ExecutionPolicy.LOCAL_ONLY and capability.engine_type is EngineType.CLOUD:
        return _rejection(capability, RejectionCode.ENGINE_POLICY, "local_only rejects cloud"), elapsed_sec, cost_usd
    if request.policy is ExecutionPolicy.CLOUD_ONLY and capability.engine_type is EngineType.COMFYUI:
        return _rejection(capability, RejectionCode.ENGINE_POLICY, "cloud_only rejects local"), elapsed_sec, cost_usd
    if request.media_type != capability.media_type or request.task_type != capability.task_type:
        return _rejection(capability, RejectionCode.TASK_MISMATCH, "media/task mismatch"), elapsed_sec, cost_usd
    if request.batch_size > capability.max_batch:
        return _rejection(capability, RejectionCode.BATCH_LIMIT, "batch exceeds capability limit"), elapsed_sec, cost_usd
    if request.width > capability.max_width or request.height > capability.max_height:
        return _rejection(capability, RejectionCode.RESOLUTION_LIMIT, "resolution exceeds capability limit"), elapsed_sec, cost_usd
    if capability.quality_score < request.quality_floor:
        return _rejection(capability, RejectionCode.QUALITY_FLOOR, "quality below floor"), elapsed_sec, cost_usd
    if request.budget_usd is not None and cost_usd > request.budget_usd:
        return _rejection(capability, RejectionCode.BUDGET, "estimated cost exceeds budget"), elapsed_sec, cost_usd
    if request.deadline_sec is not None and elapsed_sec > request.deadline_sec:
        return _rejection(capability, RejectionCode.DEADLINE, "estimated time exceeds deadline"), elapsed_sec, cost_usd

    return None, elapsed_sec, cost_usd


def _estimate_time(capability: Capability, request: QuoteRequest) -> int:
    rounds = math.ceil(request.batch_size / capability.parallel_batch)
    elapsed = capability.estimated_time_sec * rounds
    if not capability.warm:
        elapsed += capability.cold_start_sec
    return elapsed


def _score(
    capability: Capability,
    request: QuoteRequest,
    cost_usd: float,
    elapsed_sec: int,
    max_cost: float,
    max_time: int,
) -> float:
    cost_weight, time_weight, quality_weight = _weights(request.stage, request.policy)
    cost_score = 1.0 if max_cost <= _EPSILON else max(0.0, 1.0 - cost_usd / max_cost)
    time_score = 1.0 if max_time <= 0 else max(0.0, 1.0 - elapsed_sec / max_time)
    quality_score = min(1.0, max(0.0, capability.quality_score / _QUALITY_CEILING))
    base = cost_weight * cost_score + time_weight * time_score + quality_weight * quality_score

    bonus = 0.0
    if capability.capability_id in request.preferred_capability_ids:
        bonus += _PREFERRED_BONUS
    overlap = len(set(request.style_tags) & set(capability.tags))
    if overlap:
        bonus += min(_STYLE_BONUS_CAP, _STYLE_BONUS_PER_TAG * overlap)
    return min(1.0, base + bonus)


def _weights(stage: Stage, policy: ExecutionPolicy) -> tuple[float, float, float]:
    policy_weights = _POLICY_WEIGHTS.get(policy)
    if policy_weights is not None:
        return policy_weights
    return _STAGE_WEIGHTS[stage]


def _base_reasons(capability: Capability, request: QuoteRequest) -> tuple[str, ...]:
    reasons: list[str] = []
    if capability.capability_id in request.preferred_capability_ids:
        reasons.append("PREFERRED")
    if set(request.style_tags) & set(capability.tags):
        reasons.append("STYLE_MATCH")
    return tuple(reasons)


def _final_reasons(
    candidate: _Candidate,
    min_cost: float,
    min_time: int,
    max_quality: float,
) -> tuple[str, ...]:
    reasons = list(candidate.base_reasons)
    if candidate.capability.warm:
        reasons.append("WARM")
    else:
        reasons.append("COLD_START")
    reasons.append("LOCAL_EXECUTION" if candidate.capability.engine_type is EngineType.COMFYUI else "CLOUD_EXECUTION")
    if abs(candidate.cost_usd - min_cost) <= _EPSILON:
        reasons.append("LOWEST_COST")
    if candidate.elapsed_sec == min_time:
        reasons.append("FASTEST")
    if abs(candidate.capability.quality_score - max_quality) <= _EPSILON:
        reasons.append("HIGHEST_QUALITY")
    return tuple(_dedupe(reasons))


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _rejection(capability: Capability, code: RejectionCode, detail: str) -> Rejection:
    return Rejection(
        capability_id=capability.capability_id,
        code=code,
        detail=detail,
    )


def _sorted_rejections(rejections: list[Rejection]) -> tuple[Rejection, ...]:
    return tuple(sorted(rejections, key=lambda item: (item.capability_id, item.code.value)))


def _stable_id(prefix: str, payload: str) -> str:
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _request_fingerprint(request: QuoteRequest) -> str:
    return json.dumps(
        contract_to_dict(request),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _catalog_fingerprint(capabilities: tuple[Capability, ...]) -> str:
    return json.dumps(
        [contract_to_dict(capability) for capability in capabilities],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
