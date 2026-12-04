# backend/tests/test_services_cluster.py
# 集群 Service 集成测试: AssetService / ProbeService / TelemetryService

import pytest

from src.services.cluster.gpu_config_service import GPUConfigService
from src.services.cluster.asset_service import AssetService
from src.services.cluster.probe_service import ProbeService
from src.services.cluster.telemetry_service import TelemetryService
from src.services.cluster.health_watchdog import GPUWatchdog


@pytest.mark.usefixtures('app_context')
class TestAssetService:
    """联合资产查询"""

    def test_build_federated_assets(self):
        gpus = GPUConfigService.list_all()
        snapshot = GPUWatchdog.get_snapshot()
        result = AssetService.build_federated_assets(gpus, snapshot)
        assert "nodes" in result
        assert "assets" in result
        assert "object_info" in result
        # nodes should have expected fields
        if result["nodes"]:
            node = result["nodes"][0]
            assert "id" in node
            assert "name" in node
            assert "status" in node

    def test_build_probe_assets(self):
        gpus = GPUConfigService.list_active()
        snapshot = GPUWatchdog.get_snapshot()
        probes = AssetService.build_probe_assets(gpus, snapshot)
        assert isinstance(probes, list)
        if probes:
            p = probes[0]
            assert "probe_id" in p
            assert "assets" in p

    def test_get_federated_models(self):
        result = AssetService.get_federated_models()
        assert "data" in result
        assert "gpu_map" in result

    def test_get_federated_custom_nodes(self):
        nodes = AssetService.get_federated_custom_nodes()
        assert isinstance(nodes, list)


@pytest.mark.usefixtures('app_context')
class TestProbeService:
    """探针数据组装"""

    def test_build_probes_list(self):
        gpus = GPUConfigService.list_all()
        snapshot = GPUWatchdog.get_snapshot()
        probes = ProbeService.build_probes_list(gpus, snapshot)
        assert isinstance(probes, list)
        if probes:
            p = probes[0]
            assert "id" in p
            assert "name" in p
            assert "gpu_info" in p

    def test_build_probe_detail(self):
        gpus = GPUConfigService.list_all()
        snapshot = GPUWatchdog.get_snapshot()
        if gpus:
            detail = ProbeService.build_probe_detail(gpus[0], snapshot)
            assert "id" in detail
            assert "assets" in detail  # detail includes assets


@pytest.mark.usefixtures('app_context')
class TestTelemetryService:
    """遥测查询"""

    def test_get_recent_tasks(self):
        tasks = TelemetryService.get_recent_tasks(limit=5)
        assert isinstance(tasks, list)
        assert len(tasks) <= 5
        if tasks:
            t = tasks[0]
            assert "type" in t
            assert "status" in t

    def test_get_failed_tasks(self):
        tasks = TelemetryService.get_failed_tasks(limit=10)
        assert isinstance(tasks, list)
        # All returned tasks should have status='failed'
        # (Note: tasks are ORM objects, not dicts)
        for t in tasks:
            assert t.status == 'failed'

    def test_get_task_not_found(self):
        task = TelemetryService.get_task('nonexistent-task-id-99999')
        assert task is None
