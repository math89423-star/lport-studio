# backend/app/services/execution/execution_job_service.py
"""JobSpec 入队：把 Atelier 的冻结执行输入落到执行表与 TaskLog。"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError

from src.core.extensions import db
from src.core import extensions as _ext
from src.domain.execution.contracts import (
    AssetRef,
    Capability,
    ContractError,
    EngineType,
    JobSpec,
)
from src.models.execution_job import ExecutionJob, ExecutionReceipt
from src.models.task_log import TaskLog
from src.services.execution.capability_catalog_service import CapabilityCatalogService

_LOCAL_ENGINE_TYPE = 'comfyui'
_CLOUD_ENGINE_TYPE = 'cloud'
_DEFAULT_PRIORITY = 100
_DEFAULT_PROJECT_ID = 'default'


class ExecutionJobService:
    @staticmethod
    def create_job(payload: dict[str, Any], required_project_id: str | None = None) -> dict[str, Any]:
        spec = ExecutionJobService.parse_spec(payload)
        if required_project_id and spec.project_id != required_project_id:
            raise PermissionError('project_id does not match this execution key')

        existing = ExecutionJobService._find_idempotent(spec.idempotency_key)
        if existing is not None:
            return ExecutionJobService._job_payload(existing)

        existing_job = db.session.get(ExecutionJob, spec.job_id)
        if existing_job is not None:
            raise ContractError(f'job_id already exists: {spec.job_id}')

        capability = CapabilityCatalogService.get_capability(spec.capability_id)
        if capability is None:
            raise ContractError(f'unknown capability_id: {spec.capability_id}')
        if not capability.available:
            raise ContractError(f'capability is offline: {spec.capability_id}')

        job, task = ExecutionJobService._build_records(spec, capability)
        try:
            db.session.add(job)
            db.session.add(task)
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            existing = ExecutionJobService._find_idempotent(spec.idempotency_key)
            if existing is not None:
                return ExecutionJobService._job_payload(existing)
            raise ContractError('job_id or idempotency_key already exists') from exc

        _ext.task_queue.submit(task.id, priority=spec.priority)
        job.status = 'queued'
        db.session.commit()
        return ExecutionJobService._job_payload(job)

    @staticmethod
    def parse_spec(payload: dict[str, Any]) -> JobSpec:
        if not isinstance(payload, dict):
            raise ContractError('job payload must be an object')
        job_id = str(payload.get('job_id') or uuid.uuid4())
        request_id = str(payload.get('request_id') or job_id)
        asset_refs = ExecutionJobService._parse_asset_refs(payload.get('asset_refs'))
        try:
            return JobSpec(
                job_id=job_id,
                request_id=request_id,
                plan_id=str(payload.get('plan_id') or ''),
                capability_id=str(payload.get('capability_id') or ''),
                workflow_version=str(payload.get('workflow_version') or ''),
                param_schema_version=str(payload.get('param_schema_version') or ''),
                params=payload.get('params') if isinstance(payload.get('params'), dict) else {},
                priority=ExecutionJobService._parse_int(
                    payload.get('priority'), _DEFAULT_PRIORITY, 'priority'
                ),
                project_id=str(payload.get('project_id') or _DEFAULT_PROJECT_ID),
                deadline_sec=ExecutionJobService._parse_optional_int(
                    payload.get('deadline_sec'), 'deadline_sec'
                ),
                idempotency_key=(
                    str(payload['idempotency_key'])
                    if payload.get('idempotency_key')
                    else None
                ),
                seed=ExecutionJobService._parse_optional_int(payload.get('seed'), 'seed'),
                asset_refs=asset_refs,
                created_at=ExecutionJobService._parse_datetime(payload.get('created_at')),
            )
        except (TypeError, ValueError) as exc:
            raise ContractError(str(exc)) from exc

    @staticmethod
    def get_job(job_id: str, required_project_id: str | None = None) -> dict[str, Any]:
        job = db.session.get(ExecutionJob, job_id)
        if job is None or (
            required_project_id and job.project_id != required_project_id
        ):
            raise LookupError('execution job not found')
        return ExecutionJobService._job_payload(job)

    @staticmethod
    def list_jobs(
        status: str | None = None,
        required_project_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        query = db.session.query(ExecutionJob, TaskLog).outerjoin(
            TaskLog, TaskLog.id == ExecutionJob.task_id
        )
        if required_project_id:
            query = query.filter(ExecutionJob.project_id == required_project_id)
        if status:
            query = query.filter(TaskLog.status == status)
        rows = (
            query.order_by(ExecutionJob.created_at.desc(), ExecutionJob.job_id.desc())
            .limit(max(1, min(limit, 200)))
            .all()
        )
        return [
            ExecutionJobService._job_payload(job, task.status if task else None)
            for job, task in rows
        ]

    @staticmethod
    def _build_records(spec: JobSpec, capability: Capability) -> tuple[ExecutionJob, TaskLog]:
        task_id = str(uuid.uuid4())
        params = dict(spec.params)
        if capability.engine_type is EngineType.COMFYUI:
            workflow = params.get('custom_workflow_data') or params.get('workflow')
            if not isinstance(workflow, dict) or not workflow:
                raise ContractError('params.custom_workflow_data is required for ComfyUI jobs')
            task_type = 'custom_workflow'
            task_params = {
                key: value
                for key, value in params.items()
                if key not in ('custom_workflow_data', 'workflow')
            }
            gpu_id = int(capability.gpu_node_id) if capability.gpu_node_id else -1
            task_params.update(
                {
                    'task_type': task_type,
                    'gpu_id': gpu_id,
                    'execution_job_id': spec.job_id,
                    'plan_id': spec.plan_id,
                    'capability_id': spec.capability_id,
                }
            )
            workflow_data = json.dumps(workflow, ensure_ascii=False)
            engine_type = _LOCAL_ENGINE_TYPE
        else:
            if not str(params.get('prompt') or '').strip():
                raise ContractError('params.prompt is required for cloud jobs')
            task_type = _CLOUD_ENGINE_TYPE
            task_params = params
            task_params.setdefault('provider', capability.provider)
            task_params.setdefault('model', capability.model_family)
            task_params.update(
                {
                    'execution_job_id': spec.job_id,
                    'plan_id': spec.plan_id,
                    'capability_id': spec.capability_id,
                }
            )
            workflow_data = '{}'
            engine_type = _CLOUD_ENGINE_TYPE
            gpu_id = -1

        prompt = str(params.get('prompt') or '')
        original_prompt = (
            f'[{spec.capability_id}] {prompt[:30]}...'
            if prompt
            else f'[{spec.capability_id}] {spec.job_id}'
        )
        task = TaskLog(
            id=task_id,
            task_type=task_type,
            engine_type=engine_type,
            original_prompt=original_prompt,
            prompt=prompt or None,
            negative_prompt=str(params.get('negative_prompt') or '') or None,
            params=json.dumps(task_params, ensure_ascii=False),
            workflow_data=workflow_data,
            status='pending',
            gpu_id=gpu_id,
            is_deleted=False,
            display_name=str(params.get('display_name') or '') or None,
        )
        job = ExecutionJob(
            job_id=spec.job_id,
            task_id=task_id,
            request_id=spec.request_id,
            plan_id=spec.plan_id,
            capability_id=spec.capability_id,
            project_id=spec.project_id,
            idempotency_key=spec.idempotency_key,
            workflow_version=spec.workflow_version,
            param_schema_version=spec.param_schema_version,
            params_hash=spec.params_hash,
            priority=spec.priority,
            attempt=1,
            status='pending',
            engine_type=engine_type,
            provider=capability.provider,
            gpu_node_id=capability.gpu_node_id,
            slot_id=capability.slot_id,
            actual_cost_usd=0.0,
            spec_json=json.dumps(spec.to_dict(), ensure_ascii=False),
        )
        return job, task

    @staticmethod
    def _job_payload(job: ExecutionJob, task_status: str | None = None) -> dict[str, Any]:
        task = db.session.get(TaskLog, job.task_id) if job.task_id else None
        status = task_status or (task.status if task else job.status)
        receipt = (
            db.session.query(ExecutionReceipt)
            .filter_by(job_id=job.job_id)
            .first()
        )
        return {
            'job': job.to_dict(task_status=status),
            'task': task.to_dict() if task else None,
            'receipt': receipt.to_dict() if receipt else None,
        }

    @staticmethod
    def _find_idempotent(idempotency_key: str | None) -> ExecutionJob | None:
        if not idempotency_key:
            return None
        return ExecutionJob.query.filter_by(idempotency_key=idempotency_key).first()

    @staticmethod
    def _parse_asset_refs(value: Any) -> tuple[AssetRef, ...]:
        if value is None:
            return ()
        if not isinstance(value, list):
            raise ContractError('asset_refs must be a list')
        refs: list[AssetRef] = []
        for item in value:
            if not isinstance(item, dict):
                raise ContractError('asset_refs must contain objects')
            refs.append(
                AssetRef(
                    kind=str(item.get('kind') or ''),
                    name=str(item.get('name') or ''),
                    asset_id=item.get('asset_id'),
                    digest=item.get('digest'),
                )
            )
        return tuple(refs)

    @staticmethod
    def _parse_int(value: Any, default: int, field_name: str) -> int:
        if value is None:
            return default
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ContractError(f'{field_name} must be an integer') from exc

    @staticmethod
    def _parse_optional_int(value: Any, field_name: str) -> int | None:
        if value is None or value == '':
            return None
        return ExecutionJobService._parse_int(value, 0, field_name)

    @staticmethod
    def _parse_datetime(value: Any) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        if isinstance(value, datetime):
            return value
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
            return parsed
        except ValueError as exc:
            raise ContractError('created_at must be an ISO datetime') from exc
