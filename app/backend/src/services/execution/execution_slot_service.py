# backend/app/services/execution/execution_slot_service.py
"""执行槽位：每张活跃 GPU 至少有一个可报价、可分配的 slot。"""
from __future__ import annotations

from typing import Iterable

from sqlalchemy.exc import IntegrityError

from src.core.extensions import db
from src.models.config_model import GPUConfig
from src.models.execution_job import ExecutionSlot

_SLOT_CAPACITY = 1
_SLOT_INDEX = 0


class ExecutionSlotService:
    @staticmethod
    def slot_id_for_gpu(gpu_node_id: str) -> str:
        return f'gpu:{gpu_node_id}:slot:{_SLOT_INDEX}'

    @staticmethod
    def ensure_slot(gpu_node_id: str) -> ExecutionSlot:
        slot_id = ExecutionSlotService.slot_id_for_gpu(gpu_node_id)
        slot = db.session.get(ExecutionSlot, slot_id)
        if slot is not None:
            return slot

        slot = ExecutionSlot(
            id=slot_id,
            gpu_node_id=gpu_node_id,
            slot_index=_SLOT_INDEX,
            capacity=_SLOT_CAPACITY,
            is_active=True,
        )
        try:
            db.session.add(slot)
            db.session.commit()
            return slot
        except IntegrityError:
            db.session.rollback()
            existing = db.session.get(ExecutionSlot, slot_id)
            if existing is None:
                raise
            return existing

    @staticmethod
    def ensure_active_slots() -> list[ExecutionSlot]:
        gpus: Iterable[GPUConfig] = (
            GPUConfig.query.filter(
                GPUConfig.is_active.is_(True),
                GPUConfig.engine_type != 'cloud',
            )
            .order_by(GPUConfig.id.asc())
            .all()
        )
        slots: list[ExecutionSlot] = []
        for gpu in gpus:
            slots.append(ExecutionSlotService.ensure_slot(str(gpu.id)))
        local_ids = {str(gpu.id) for gpu in gpus}
        for slot in ExecutionSlot.query.all():
            if slot.gpu_node_id not in local_ids and slot.is_active:
                slot.is_active = False
        db.session.commit()
        return [slot for slot in slots if slot.is_active]

    @staticmethod
    def list_slots(active_only: bool = True) -> list[ExecutionSlot]:
        query = ExecutionSlot.query
        if active_only:
            query = query.filter_by(is_active=True)
        return query.order_by(ExecutionSlot.gpu_node_id.asc(), ExecutionSlot.slot_index.asc()).all()
