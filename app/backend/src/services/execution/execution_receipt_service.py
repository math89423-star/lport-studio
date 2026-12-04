# backend/app/services/execution/execution_receipt_service.py
"""终态回执：把 TaskLog 事实转换成 Atelier 可审计的 Receipt。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.core.extensions import db
from src.domain.execution.contracts import (
    AssetRef,
    EngineType,
    JobStatus,
    Receipt,
)
from src.models.execution_job import ExecutionJob, ExecutionReceipt
from src.models.task_log import TaskLog
from src.utils.logger import global_logger

_TERMINAL_STATUSES = frozenset({'completed', 'failed', 'cancelled'})


class ExecutionReceiptService:
    @staticmethod
    def persist_for_task(task_id: str, status: str | None = None) -> ExecutionReceipt | None:
        job = ExecutionJob.query.filter_by(task_id=task_id).first()
        if job is None:
            return None
        task = db.session.get(TaskLog, task_id)
        if task is None:
            return None

        receipt_status = status or task.status
        if receipt_status not in _TERMINAL_STATUSES:
            return None

        receipt = ExecutionReceiptService._build_receipt(job, task, receipt_status)
        record = (
            db.session.query(ExecutionReceipt)
            .filter_by(job_id=job.job_id)
            .first()
        )
        if record is None:
            record = ExecutionReceipt(
                job_id=job.job_id,
                status=receipt_status,
                receipt_json=json.dumps(receipt.to_dict(), ensure_ascii=False),
            )
            db.session.add(record)
        else:
            record.status = receipt_status
            record.receipt_json = json.dumps(receipt.to_dict(), ensure_ascii=False)

        job.status = receipt_status
        db.session.commit()
        global_logger.info(
            f'Execution receipt persisted: job={job.job_id} task={task_id} status={receipt_status}'
        )
        return record

    @staticmethod
    def get_receipt(job_id: str, required_project_id: str | None = None) -> dict[str, Any]:
        job = db.session.get(ExecutionJob, job_id)
        if job is None or (
            required_project_id and job.project_id != required_project_id
        ):
            raise LookupError('execution receipt not found')
        record = (
            db.session.query(ExecutionReceipt)
            .filter_by(job_id=job_id)
            .first()
        )
        if record is None:
            raise LookupError('execution receipt not found')
        return record.to_dict()

    @staticmethod
    def _build_receipt(job: ExecutionJob, task: TaskLog, status: str) -> Receipt:
        spec = job.spec()
        engine_type = (
            EngineType.CLOUD
            if job.engine_type == 'cloud'
            else EngineType.COMFYUI
        )
        started_at = ExecutionReceiptService._as_utc(task.started_at)
        finished_at = ExecutionReceiptService._as_utc(task.completed_at)
        return Receipt(
            job_id=job.job_id,
            plan_id=job.plan_id,
            capability_id=job.capability_id,
            status=JobStatus(status),
            engine_type=engine_type,
            provider=job.provider,
            gpu_node_id=job.gpu_node_id or (
                str(task.gpu_id) if task.gpu_id and task.gpu_id > 0 else None
            ),
            workflow_version=job.workflow_version,
            param_schema_version=job.param_schema_version,
            params_hash=job.params_hash,
            attempt=job.attempt,
            actual_cost_usd=float(job.actual_cost_usd or 0.0),
            actual_time_sec=ExecutionReceiptService._actual_time_sec(task, started_at, finished_at),
            seed=ExecutionReceiptService._optional_int(spec.get('seed')),
            asset_refs=ExecutionReceiptService._asset_refs(spec.get('asset_refs')),
            started_at=started_at,
            finished_at=finished_at,
            output_refs=ExecutionReceiptService._output_refs(task),
            error=task.error_message,
        )

    @staticmethod
    def _output_refs(task: TaskLog) -> tuple[str, ...]:
        refs: list[str] = []
        if task.image_url:
            for value in str(task.image_url).split(','):
                if value.strip():
                    refs.append(value.strip())
        if task.output_data:
            try:
                payload = json.loads(task.output_data)
            except (json.JSONDecodeError, TypeError):
                payload = {}
            images = payload.get('images') if isinstance(payload, dict) else None
            if isinstance(images, list):
                refs.extend(str(image) for image in images if image)
        return tuple(dict.fromkeys(refs))

    @staticmethod
    def _asset_refs(value: Any) -> tuple[AssetRef, ...]:
        if not isinstance(value, list):
            return ()
        refs: list[AssetRef] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            kind = str(item.get('kind') or '')
            name = str(item.get('name') or '')
            if not kind or not name:
                continue
            refs.append(
                AssetRef(
                    kind=kind,
                    name=name,
                    asset_id=item.get('asset_id'),
                    digest=item.get('digest'),
                )
            )
        return tuple(refs)

    @staticmethod
    def _actual_time_sec(
        task: TaskLog,
        started_at: datetime | None,
        finished_at: datetime | None,
    ) -> int:
        if task.execution_time_ms and task.execution_time_ms > 0:
            return int(task.execution_time_ms // 1000)
        if started_at and finished_at:
            return max(0, int((finished_at - started_at).total_seconds()))
        return 0

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
