"""搜索代理设置 API 单元测试

覆盖:
- _get_setting: DB 读取 / 默认值
- _set_setting: 新建 / 更新
- _update_searxng_proxy: YAML 写入 / 文件不存在 / 容器重启
- GET /api/settings/search: 返回配置
- POST /api/settings/search: 更新开关 / 更新地址 / 两者同时
"""
import os
import pytest
from unittest.mock import patch, MagicMock, mock_open

from src.core.extensions import db
from src.models.system_setting import SystemSetting


@pytest.fixture(autouse=True)
def _cleanup(app_context):
    """每测后清理 search_proxy_* 设置。"""
    yield
    try:
        SystemSetting.query.filter(
            SystemSetting.key.in_(["search_proxy_enabled", "search_proxy_url"])
        ).delete()
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── _get_setting / _set_setting ──────────────────────────────────────────

class TestGetSetSetting:

    def test_get_existing_value(self, app_context):
        """已存在的 key → 返回 DB 值"""
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.commit()

        from src.api.settings.settings_search import _get_setting
        assert _get_setting("search_proxy_enabled") == "true"

    def test_get_missing_returns_default(self, app_context):
        """不存在的 key → 返回 DEFAULTS 中的值"""
        from src.api.settings.settings_search import _get_setting
        assert _get_setting("search_proxy_url") == ""

    def test_get_unknown_returns_empty(self, app_context):
        """不在 DEFAULTS 中的 key → 返回 '' """
        from src.api.settings.settings_search import _get_setting
        assert _get_setting("nonexistent_key") == ""

    def test_set_new_key(self, app_context):
        """新 key → INSERT"""
        from src.api.settings.settings_search import _set_setting

        _set_setting("search_proxy_enabled", "true")

        row = SystemSetting.query.filter_by(key="search_proxy_enabled").first()
        assert row is not None
        assert row.value == "true"

    def test_set_existing_key(self, app_context):
        """已存在的 key → UPDATE"""
        db.session.add(SystemSetting(key="search_proxy_enabled", value="false"))
        db.session.commit()

        from src.api.settings.settings_search import _set_setting
        _set_setting("search_proxy_enabled", "true")

        row = SystemSetting.query.filter_by(key="search_proxy_enabled").first()
        assert row.value == "true"


# ── _update_searxng_proxy ────────────────────────────────────────────────

class TestUpdateSearxngProxy:

    def test_file_not_found_returns_false(self, app_context):
        """YAML 文件不存在 → 返回 False"""
        from src.api.settings.settings_search import _update_searxng_proxy
        result = _update_searxng_proxy("http://proxy:7897")
        assert result is False

    @patch("os.path.exists", return_value=True)
    @patch("builtins.open", new_callable=mock_open, read_data="outgoing:\n  proxies:\n    all://: []\n")
    @patch("subprocess.run")
    def test_writes_proxy_and_restarts(self, mock_run, mock_file, mock_exists, app_context):
        """正常流程: YAML 写入 + 容器重启成功 → True"""
        mock_run.return_value = MagicMock(returncode=0)

        # 路径改由 LPORT_SEARXNG_SETTINGS 注入，测试里直接打桩模块常量
        import src.api.settings.settings_search as ss
        ss._SEARXNG_SETTINGS = "/tmp/searxng-settings.yml"

        from src.api.settings.settings_search import _update_searxng_proxy
        result = _update_searxng_proxy("http://new-proxy:7897")

        assert result is True
        mock_run.assert_called_once()
        # 验证写入内容包含代理地址
        written = mock_file().write.call_args[0][0]
        assert "http://new-proxy:7897" in written or any(
            "http://new-proxy:7897" in str(call) for call in mock_file().write.call_args_list
        )

    @patch("os.path.exists", return_value=True)
    @patch("builtins.open", new_callable=mock_open, read_data="outgoing:\n  proxies:\n    all://: []\n")
    @patch("subprocess.run")
    def test_restart_failure_returns_false(self, mock_run, mock_file, mock_exists, app_context):
        """容器重启失败 → 返回 False"""
        mock_run.return_value = MagicMock(returncode=1, stderr="error")

        from src.api.settings.settings_search import _update_searxng_proxy
        result = _update_searxng_proxy("http://proxy:7897")

        assert result is False

    @patch("os.path.exists", return_value=True)
    @patch("builtins.open", new_callable=mock_open, read_data="outgoing:\n  proxies:\n    all://: []\n")
    @patch("subprocess.run", side_effect=Exception("docker not found"))
    def test_subprocess_exception_returns_false(self, mock_run, mock_file, mock_exists, app_context):
        """docker 命令异常 → 返回 False"""
        from src.api.settings.settings_search import _update_searxng_proxy
        result = _update_searxng_proxy("http://proxy:7897")
        assert result is False


# ── API 端点 ─────────────────────────────────────────────────────────────

class TestGetSearchProxy:

    def test_returns_defaults_when_no_settings(self, client, app_context):
        """无配置 → 返回默认值"""
        res = client.get("/api/settings/search/")
        assert res.status_code == 200
        data = res.get_json()["data"]
        assert data["search_proxy_enabled"] == "false"
        assert data["search_proxy_url"] == ""

    def test_returns_saved_values(self, client, app_context):
        """有配置 → 返回已保存值"""
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.add(SystemSetting(key="search_proxy_url", value="http://custom:9999"))
        db.session.commit()

        res = client.get("/api/settings/search/")
        data = res.get_json()["data"]
        assert data["search_proxy_enabled"] == "true"
        assert data["search_proxy_url"] == "http://custom:9999"


class TestPostSearchProxy:

    def test_update_enabled_only(self, client, app_context):
        """仅更新开关"""
        res = client.post(
            "/api/settings/search/",
            json={"search_proxy_enabled": True},
        )
        assert res.status_code == 200
        row = SystemSetting.query.filter_by(key="search_proxy_enabled").first()
        assert row.value == "true"

    @patch("src.api.settings.settings_search._update_searxng_proxy", return_value=True)
    def test_update_url_syncs_to_searxng(self, mock_update, client, app_context):
        """更新代理地址 → 同步 YAML + 返回 proxy_restarted=True"""
        res = client.post(
            "/api/settings/search/",
            json={"search_proxy_url": "http://new-proxy:7897"},
        )
        assert res.status_code == 200
        data = res.get_json()
        assert data["proxy_restarted"] is True
        mock_update.assert_called_once_with("http://new-proxy:7897")

        # 验证 DB 已更新
        row = SystemSetting.query.filter_by(key="search_proxy_url").first()
        assert row.value == "http://new-proxy:7897"

    @patch("src.api.settings.settings_search._update_searxng_proxy", return_value=False)
    def test_update_url_sync_failure_still_saves_db(self, mock_update, client, app_context):
        """YAML 同步失败 → 仍保存到 DB，返回 proxy_restarted=False"""
        res = client.post(
            "/api/settings/search/",
            json={"search_proxy_url": "http://bad-proxy:7897"},
        )
        assert res.status_code == 200
        assert res.get_json()["proxy_restarted"] is False

        # DB 应已保存
        row = SystemSetting.query.filter_by(key="search_proxy_url").first()
        assert row.value == "http://bad-proxy:7897"

    def test_empty_body_does_not_crash(self, client, app_context):
        """空 body → 200 ok"""
        res = client.post("/api/settings/search/", json={})
        assert res.status_code == 200
