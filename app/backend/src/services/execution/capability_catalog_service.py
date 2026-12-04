# backend/app/services/execution/capability_catalog_service.py
"""把当前资源（GPU + 云端 Provider）投影成 Atelier 可报价的 Capability 目录。"""
from __future__ import annotations

from src.domain.execution.contracts import (
    BillingUnit,
    Capability,
    CostModel,
    EngineType,
)
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.models.config_model import GPUConfig
from src.services.cluster.health_watchdog import GPUWatchdog
from src.services.execution.execution_slot_service import ExecutionSlotService

_LOCAL_TASK_TYPES: tuple[tuple[str, int], ...] = (
    ('txt2img', 30),
    ('img2img', 35),
    ('inpaint', 40),
    ('upscale', 25),
    ('custom_workflow', 30),
)
_CLOUD_TASK_TYPES: tuple[tuple[str, int], ...] = (
    ('txt2img', 20),
    ('img2img', 25),
    ('inpaint', 30),
)
_EXECUTABLE_CLOUD_PROVIDERS = frozenset({'gpt_image', 'flux', 'novelai'})
_IMAGE_MEDIA_TYPE = 'image'
_DEFAULT_QUALITY_SCORE = 7.0
_LOCAL_MAX_BATCH = 1
_CLOUD_MAX_BATCH = 4
_MAX_IMAGE_DIMENSION = 2048
_LOCAL_UNIT_PRICE_USD = 0.0
_CLOUD_UNIT_PRICE_USD = 0.0
_LOCAL_CAPABILITY_PREFIX = 'comfyui:gpu'
_CLOUD_CAPABILITY_PREFIX = 'cloud:config'
_LOCAL_MODEL_FAMILY = 'comfyui'
_LOCAL_NOTES = '本地 ComfyUI 执行；模板与参数面单未绑定，需由 Atelier 提供工作流'
_CLOUD_NOTES = '云端 Provider 执行；单价未配置，报价仅作路由参考'


class CapabilityCatalogService:
    @staticmethod
    def list_capabilities() -> list[Capability]:
        capabilities: list[Capability] = []
        capabilities.extend(CapabilityCatalogService._local_capabilities())
        capabilities.extend(CapabilityCatalogService._cloud_capabilities())
        return sorted(capabilities, key=lambda item: item.capability_id)

    @staticmethod
    def get_capability(capability_id: str) -> Capability | None:
        for capability in CapabilityCatalogService.list_capabilities():
            if capability.capability_id == capability_id:
                return capability
        return None

    @staticmethod
    def _local_capabilities() -> list[Capability]:
        gpus: list[GPUConfig] = (
            GPUConfig.query.filter(
                GPUConfig.is_active.is_(True),
                GPUConfig.engine_type != 'cloud',
            )
            .order_by(GPUConfig.id.asc())
            .all()
        )
        snapshot = GPUWatchdog.get_snapshot()
        capabilities: list[Capability] = []
        for gpu in gpus:
            gpu_state = snapshot.get(gpu.id, {})
            slot = ExecutionSlotService.ensure_slot(str(gpu.id))
            available = gpu.is_active and gpu_state.get('status') != 'offline' and slot.is_active
            warm = gpu_state.get('status') == 'online'
            for task_type, estimated_time_sec in _LOCAL_TASK_TYPES:
                capabilities.append(
                    Capability(
                        capability_id=(
                            f'{_LOCAL_CAPABILITY_PREFIX}:{gpu.id}:{task_type}'
                        ),
                        engine_type=EngineType.COMFYUI,
                        provider=None,
                        template_id=None,
                        param_schema_id=None,
                        media_type=_IMAGE_MEDIA_TYPE,
                        task_type=task_type,
                        model_family=_LOCAL_MODEL_FAMILY,
                        min_vram_mb=0,
                        estimated_time_sec=estimated_time_sec,
                        quality_score=_DEFAULT_QUALITY_SCORE,
                        max_batch=_LOCAL_MAX_BATCH,
                        max_width=_MAX_IMAGE_DIMENSION,
                        max_height=_MAX_IMAGE_DIMENSION,
                        cost_model=CostModel(BillingUnit.JOB, _LOCAL_UNIT_PRICE_USD),
                        warm=warm,
                        available=available,
                        parallel_batch=1,
                        cold_start_sec=0,
                        tags=(_IMAGE_MEDIA_TYPE, 'local', 'comfyui', task_type),
                        asset_refs=(),
                        deterministic=True,
                        gpu_node_id=str(gpu.id),
                        slot_id=slot.id,
                        notes=_LOCAL_NOTES,
                    )
                )
        return capabilities

    @staticmethod
    def _cloud_capabilities() -> list[Capability]:
        configs: list[CloudEngineConfig] = (
            CloudEngineConfig.query.filter_by(is_active=True)
            .order_by(CloudEngineConfig.id.asc())
            .all()
        )
        capabilities: list[Capability] = []
        for config in configs:
            if config.provider not in _EXECUTABLE_CLOUD_PROVIDERS:
                continue
            for task_type, estimated_time_sec in _CLOUD_TASK_TYPES:
                capabilities.append(
                    Capability(
                        capability_id=(
                            f'{_CLOUD_CAPABILITY_PREFIX}:{config.id}:'
                            f'{config.provider}:{task_type}'
                        ),
                        engine_type=EngineType.CLOUD,
                        provider=config.provider,
                        template_id=None,
                        param_schema_id=None,
                        media_type=_IMAGE_MEDIA_TYPE,
                        task_type=task_type,
                        model_family=config.model_name or config.provider,
                        min_vram_mb=0,
                        estimated_time_sec=estimated_time_sec,
                        quality_score=_DEFAULT_QUALITY_SCORE,
                        max_batch=_CLOUD_MAX_BATCH,
                        max_width=_MAX_IMAGE_DIMENSION,
                        max_height=_MAX_IMAGE_DIMENSION,
                        cost_model=CostModel(BillingUnit.IMAGE, _CLOUD_UNIT_PRICE_USD),
                        warm=True,
                        available=True,
                        parallel_batch=1,
                        cold_start_sec=0,
                        tags=(_IMAGE_MEDIA_TYPE, 'cloud', config.provider, task_type),
                        asset_refs=(),
                        deterministic=False,
                        gpu_node_id=None,
                        slot_id=None,
                        notes=_CLOUD_NOTES,
                    )
                )
        return capabilities
