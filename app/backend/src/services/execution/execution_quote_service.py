# backend/app/services/execution/execution_quote_service.py
"""Atelier QuoteRequest -> Capability 目录 -> 确定性 Quote。"""
from __future__ import annotations

import uuid
from typing import Any

from src.domain.execution.contracts import (
    ContractError,
    ExecutionPolicy,
    Quote,
    QuoteRequest,
    Stage,
)
from src.domain.execution.quote_engine import quote
from src.services.execution.capability_catalog_service import CapabilityCatalogService

_DEFAULT_STAGE = 'draft'
_DEFAULT_POLICY = 'cost_first'
_DEFAULT_QUALITY_FLOOR = 0.0
_DEFAULT_TOP_K = 3


class ExecutionQuoteService:
    @staticmethod
    def quote(payload: dict[str, Any]) -> Quote:
        request = ExecutionQuoteService.parse_request(payload)
        top_k = ExecutionQuoteService._parse_top_k(payload.get('top_k'))
        capabilities = CapabilityCatalogService.list_capabilities()
        return quote(request, capabilities, top_k=top_k)

    @staticmethod
    def parse_request(payload: dict[str, Any]) -> QuoteRequest:
        if not isinstance(payload, dict):
            raise ContractError('quote payload must be an object')
        request_id = str(payload.get('request_id') or uuid.uuid4())
        try:
            stage = Stage(str(payload.get('stage') or _DEFAULT_STAGE))
            policy = ExecutionPolicy(str(payload.get('policy') or _DEFAULT_POLICY))
        except ValueError as exc:
            raise ContractError(str(exc)) from exc

        return QuoteRequest(
            request_id=request_id,
            stage=stage,
            policy=policy,
            media_type=str(payload.get('media_type') or 'image'),
            task_type=str(payload.get('task_type') or 'txt2img'),
            width=ExecutionQuoteService._parse_int(payload.get('width'), 1024, 'width'),
            height=ExecutionQuoteService._parse_int(payload.get('height'), 1024, 'height'),
            batch_size=ExecutionQuoteService._parse_int(payload.get('batch_size'), 1, 'batch_size'),
            steps=ExecutionQuoteService._parse_int(payload.get('steps'), 20, 'steps'),
            budget_usd=ExecutionQuoteService._parse_optional_float(
                payload.get('budget_usd'), 'budget_usd'
            ),
            deadline_sec=ExecutionQuoteService._parse_optional_int(
                payload.get('deadline_sec'), 'deadline_sec'
            ),
            quality_floor=ExecutionQuoteService._parse_float(
                payload.get('quality_floor'), _DEFAULT_QUALITY_FLOOR, 'quality_floor'
            ),
            style_tags=ExecutionQuoteService._parse_str_tuple(payload.get('style_tags')),
            preferred_capability_ids=ExecutionQuoteService._parse_str_tuple(
                payload.get('preferred_capability_ids')
            ),
            excluded_capability_ids=ExecutionQuoteService._parse_str_tuple(
                payload.get('excluded_capability_ids')
            ),
        )

    @staticmethod
    def _parse_top_k(value: Any) -> int:
        if value is None:
            return _DEFAULT_TOP_K
        return ExecutionQuoteService._parse_int(value, _DEFAULT_TOP_K, 'top_k')

    @staticmethod
    def _parse_int(value: Any, default: int, field_name: str) -> int:
        if value is None:
            return default
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ContractError(f'{field_name} must be an integer') from exc

    @staticmethod
    def _parse_float(value: Any, default: float, field_name: str) -> float:
        if value is None:
            return default
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise ContractError(f'{field_name} must be a number') from exc

    @staticmethod
    def _parse_optional_int(value: Any, field_name: str) -> int | None:
        if value is None or value == '':
            return None
        return ExecutionQuoteService._parse_int(value, 0, field_name)

    @staticmethod
    def _parse_optional_float(value: Any, field_name: str) -> float | None:
        if value is None or value == '':
            return None
        return ExecutionQuoteService._parse_float(value, 0.0, field_name)

    @staticmethod
    def _parse_str_tuple(value: Any) -> tuple[str, ...]:
        if value is None:
            return ()
        if isinstance(value, str):
            return (value,)
        if not isinstance(value, (list, tuple)):
            raise ContractError('capability id filters must be a list of strings')
        return tuple(str(item) for item in value)
