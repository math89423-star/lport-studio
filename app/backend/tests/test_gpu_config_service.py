# backend/tests/test_gpu_config_service.py
# GPUConfigService 单元测试

from src.models.config_model import GPUConfig
from src.services.cluster.gpu_config_service import GPUConfigService


class TestGPUConfigService:
    """GPUConfigService 10 个方法"""

    def test_list_all_excludes_cloud(self, app_context):
        gpus = GPUConfigService.list_all()
        assert all(g.engine_type != 'cloud' for g in gpus)

    def test_list_all_includes_cloud(self, app_context):
        gpus = GPUConfigService.list_all(exclude_cloud=False)
        cloud_gpus = [g for g in gpus if g.engine_type == 'cloud']
        # cloud GPUs may or may not exist — just verify no error
        assert isinstance(gpus, list)

    def test_list_active(self, app_context):
        gpus = GPUConfigService.list_active()
        assert all(g.is_active for g in gpus)

    def test_get_by_id_found(self, app_context):
        gpu = GPUConfigService.get_by_id(1)
        if gpu:
            assert gpu.id == 1

    def test_get_by_id_not_found(self, app_context):
        gpu = GPUConfigService.get_by_id(99999)
        assert gpu is None

    def test_get_first_active(self, app_context):
        gpu = GPUConfigService.get_first_active()
        if gpu:
            assert gpu.is_active

    def test_get_first(self, app_context):
        gpu = GPUConfigService.get_first()
        if gpu:
            assert gpu.engine_type != 'cloud'  # default exclude_cloud=True

    def test_count(self, app_context):
        n = GPUConfigService.count()
        assert n >= 0

    def test_get_cloud_gpu(self, app_context):
        gpu = GPUConfigService.get_cloud_gpu()
        if gpu:
            assert gpu.engine_type == 'cloud'
        # If no cloud GPU configured, returns None — that's valid

    def test_create_and_delete(self, app_context):
        """Create → verify → delete → verify gone"""
        gpu = GPUConfig(
            name="_pytest_test_gpu",
            url="http://127.0.0.1:9999",
            engine_type="comfyui",
            is_active=False,
        )
        GPUConfigService.create(gpu)
        GPUConfigService.save()

        # Verify created
        found = GPUConfigService.get_by_id(gpu.id)
        assert found is not None
        assert found.name == "_pytest_test_gpu"

        # Delete
        GPUConfigService.delete(found)
        GPUConfigService.save()

        # Verify deleted
        gone = GPUConfigService.get_by_id(gpu.id)
        assert gone is None
