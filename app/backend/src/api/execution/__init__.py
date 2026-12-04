# backend/app/api/execution/__init__.py
"""Atelier 执行契约 HTTP 面。"""
from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import Blueprint, Response, g, request

from src.api.api_response import bad_request, created, fail, not_found, ok
from src.domain.execution.contracts import ContractError, capabilities_to_dict
from src.services.execution.capability_catalog_service import CapabilityCatalogService
from src.services.execution.execution_job_service import ExecutionJobService
from src.services.execution.execution_quote_service import ExecutionQuoteService
from src.services.execution.execution_receipt_service import ExecutionReceiptService
from src.utils.logger import global_logger
from .auth import authorize_execution_request

execution_bp = Blueprint('execution', __name__, url_prefix='/api/execution')
_DEFAULT_LIMIT = 100


def _handle_errors(route: Callable[..., tuple[Response, int]]) -> Callable[..., tuple[Response, int]]:
    @wraps(route)
    def wrapper(*args: Any, **kwargs: Any) -> tuple[Response, int]:
        try:
            return route(*args, **kwargs)
        except PermissionError as exc:
            return fail(str(exc) or 'forbidden', 403)
        except LookupError as exc:
            return not_found(str(exc) or 'not found')
        except (ContractError, ValueError, TypeError) as exc:
            return bad_request(str(exc))
        except Exception as exc:
            global_logger.error(f'execution API failed: {exc}', exc_info=True)
            return fail('internal error', 500)

    return wrapper


@execution_bp.before_request
def _check_execution_auth() -> tuple | None:
    return authorize_execution_request()


@execution_bp.route('/capabilities', methods=['GET'])
@_handle_errors
def list_capabilities() -> tuple[Response, int]:
    capabilities = CapabilityCatalogService.list_capabilities()
    return ok({'capabilities': capabilities_to_dict(capabilities), 'count': len(capabilities)})


@execution_bp.route('/quote', methods=['POST'])
@_handle_errors
def create_quote() -> tuple[Response, int]:
    payload = request.get_json(silent=True) or {}
    result = ExecutionQuoteService.quote(payload)
    return ok(result.to_dict())


@execution_bp.route('/jobs', methods=['POST'])
@_handle_errors
def create_job() -> tuple[Response, int]:
    payload = request.get_json(silent=True) or {}
    result = ExecutionJobService.create_job(payload, g.execution_project_id)
    return created(result)


@execution_bp.route('/jobs', methods=['GET'])
@_handle_errors
def list_jobs() -> tuple[Response, int]:
    status = (request.args.get('status') or '').strip() or None
    limit = request.args.get('limit', default=_DEFAULT_LIMIT, type=int)
    jobs = ExecutionJobService.list_jobs(status, g.execution_project_id, limit)
    return ok({'jobs': jobs, 'count': len(jobs)})


@execution_bp.route('/jobs/<job_id>', methods=['GET'])
@_handle_errors
def get_job(job_id: str) -> tuple[Response, int]:
    return ok(ExecutionJobService.get_job(job_id, g.execution_project_id))


@execution_bp.route('/receipts/<job_id>', methods=['GET'])
@_handle_errors
def get_receipt(job_id: str) -> tuple[Response, int]:
    return ok(ExecutionReceiptService.get_receipt(job_id, g.execution_project_id))
