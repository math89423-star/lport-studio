# backend/tests/test_api_system.py
# API 层集成测试 — 验证所有重构端点返回统一 message: success 格式


class TestSystemAPIs:
    """api/system/ 端点"""

    def test_assets_list(self, client):
        resp = client.get('/api/system/assets/')
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["message"] == "success"
        assert "data" in body

    def test_assets_models(self, client):
        resp = client.get('/api/system/assets/models')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_assets_custom_nodes(self, client):
        resp = client.get('/api/system/assets/custom_nodes')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_probes_list(self, client):
        resp = client.get('/api/probes/')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"


class TestSettingsAPIs:
    """api/settings/ 端点"""

    def test_gpu_configs(self, client):
        resp = client.get('/api/settings/gpu/')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_llm_configs(self, client):
        resp = client.get('/api/settings/llm/')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_cloud_engine_configs(self, client):
        resp = client.get('/api/settings/cloud-engine/')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"


class TestCoreAPIs:
    """api/core/ 端点"""

    def test_copilot_sessions(self, client):
        resp = client.get('/api/copilot/sessions?page=1&page_size=5')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_workflow_runs(self, client):
        resp = client.get('/api/workflow-runs/?limit=5')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"

    def test_gpu_status(self, client):
        resp = client.get('/api/system/gpus/')
        assert resp.status_code == 200

    def test_asset_metadata(self, client):
        resp = client.get('/api/assets/metadata')
        assert resp.status_code == 200

    def test_logs(self, client):
        resp = client.get('/api/system/logs/?limit=5')
        assert resp.status_code == 200
        assert resp.get_json()["message"] == "success"
