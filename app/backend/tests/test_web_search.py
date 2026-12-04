"""web_search 工具单元测试

覆盖:
- _is_proxy_enabled: true/false/无记录/DB异常
- _search_searxng: 正常解析 SearXNG JSON 响应
- _search_ddg_direct: 正常解析 DDG 结果
- _format_results: 空结果 / 有结果 markdown 格式
- web_search 工具路由: 代理 ON→SearXNG / OFF→DDG / SearXNG 失败→降级 DDG
"""
import pytest
from unittest.mock import patch, MagicMock

from src.core.extensions import db
from src.models.system_setting import SystemSetting


@pytest.fixture(autouse=True)
def _cleanup(app_context):
    """每测后清理 search_proxy_enabled 设置。"""
    yield
    try:
        SystemSetting.query.filter(
            SystemSetting.key == "search_proxy_enabled"
        ).delete()
        db.session.commit()
    except Exception:
        db.session.rollback()


# ── _is_proxy_enabled ────────────────────────────────────────────────────

class TestIsProxyEnabled:

    def test_true_when_db_says_true(self, app_context):
        """DB 值为 'true' → 返回 True"""
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.commit()
        from src.services.ai.tools.web_search import _is_proxy_enabled
        assert _is_proxy_enabled() is True

    def test_false_when_db_says_false(self, app_context):
        """DB 值为 'false' → 返回 False"""
        db.session.add(SystemSetting(key="search_proxy_enabled", value="false"))
        db.session.commit()
        from src.services.ai.tools.web_search import _is_proxy_enabled
        assert _is_proxy_enabled() is False

    def test_false_when_no_row(self, app_context):
        """DB 无记录 → 返回 False（默认关闭）"""
        from src.services.ai.tools.web_search import _is_proxy_enabled
        assert _is_proxy_enabled() is False

    @patch("src.services.ai.tools.web_search.SystemSetting")
    def test_false_on_db_error(self, mock_model):
        """DB 查询抛异常 → 返回 False（优雅降级）"""
        mock_model.query.filter_by.side_effect = Exception("DB down")
        from src.services.ai.tools.web_search import _is_proxy_enabled
        assert _is_proxy_enabled() is False


# ── _search_searxng ──────────────────────────────────────────────────────

class TestSearchSearxng:

    @patch("src.services.ai.tools.web_search.requests.get")
    def test_parses_results_correctly(self, mock_get):
        """SearXNG JSON 响应 → list[dict[str, str]]"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "results": [
                {"title": "T1", "url": "http://a.com", "content": "Snippet 1"},
                {"title": "T2", "url": "http://b.com", "content": "Snippet 2"},
            ]
        }
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        from src.services.ai.tools.web_search import _search_searxng
        results = _search_searxng("test query")

        assert len(results) == 2
        assert results[0] == {"title": "T1", "url": "http://a.com", "snippet": "Snippet 1"}
        assert results[1] == {"title": "T2", "url": "http://b.com", "snippet": "Snippet 2"}

    @patch("src.services.ai.tools.web_search.requests.get")
    def test_respects_max_results(self, mock_get):
        """结果数超过 MAX_RESULTS(5) → 截断为 5"""
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "results": [
                {"title": f"T{i}", "url": f"http://{i}", "content": f"S{i}"}
                for i in range(10)
            ]
        }
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp

        from src.services.ai.tools.web_search import _search_searxng
        results = _search_searxng("test")

        assert len(results) == 5  # MAX_RESULTS = 5


# ── _search_ddg_direct ───────────────────────────────────────────────────

class TestSearchDdgDirect:

    @patch("src.services.ai.tools.web_search.DDGS")
    def test_parses_results_correctly(self, mock_ddgs_cls):
        """DDG 结果 → list[dict[str, str]]"""
        mock_instance = MagicMock()
        mock_instance.text.return_value = [
            {"title": "DDG Result", "href": "http://ddg.com", "body": "Body text"},
        ]
        mock_ddgs_cls.return_value.__enter__.return_value = mock_instance

        from src.services.ai.tools.web_search import _search_ddg_direct
        results = _search_ddg_direct("test")

        assert len(results) == 1
        assert results[0]["title"] == "DDG Result"
        assert results[0]["url"] == "http://ddg.com"  # href → url
        assert results[0]["snippet"] == "Body text"   # body → snippet


# ── _format_results ──────────────────────────────────────────────────────

class TestFormatResults:

    def test_empty_results(self):
        """空结果 → 包含未找到提示"""
        from src.services.ai.tools.web_search import _format_results
        result = _format_results([], "TestBackend")
        assert "未找到" in result
        assert "TestBackend" in result

    def test_formats_markdown(self):
        """结果 → markdown 格式含标题/URL/snippet"""
        from src.services.ai.tools.web_search import _format_results
        results = [
            {"title": "My Title", "url": "http://example.com", "snippet": "A snippet here."}
        ]
        formatted = _format_results(results, "Backend")
        assert "**My Title**" in formatted
        assert "http://example.com" in formatted
        assert "A snippet here." in formatted

    def test_trims_long_snippets(self):
        """snippet > 300 字符 → 截断"""
        from src.services.ai.tools.web_search import _format_results
        long_snippet = "x" * 500
        results = [{"title": "T", "url": "http://u", "snippet": long_snippet}]
        formatted = _format_results(results, "B")
        # 截断后不应包含完整 500 字符
        assert "x" * 400 not in formatted


# ── web_search 工具路由 ──────────────────────────────────────────────────

class TestWebSearchRouting:

    @patch("src.services.ai.tools.web_search._search_searxng")
    @patch("src.services.ai.tools.web_search._search_ddg_direct")
    def test_proxy_on_routes_to_searxng(self, mock_ddg, mock_searxng, app_context):
        """代理 ON → 走 SearXNG，不走 DDG"""
        mock_searxng.return_value = [
            {"title": "T", "url": "http://u", "snippet": "S"}
        ]
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.commit()

        from src.services.ai.tools.web_search import web_search
        web_search.invoke({"query": "test"})

        mock_searxng.assert_called_once_with("test")
        mock_ddg.assert_not_called()

    @patch("src.services.ai.tools.web_search._search_ddg_direct")
    def test_proxy_off_routes_to_ddg(self, mock_ddg, app_context):
        """代理 OFF → 走 DDG 直连"""
        mock_ddg.return_value = [
            {"title": "T", "url": "http://u", "snippet": "S"}
        ]

        from src.services.ai.tools.web_search import web_search
        web_search.invoke({"query": "test"})

        mock_ddg.assert_called_once_with("test")

    @patch("src.services.ai.tools.web_search._search_searxng")
    @patch("src.services.ai.tools.web_search._search_ddg_direct")
    def test_searxng_failure_falls_back_to_ddg(
        self, mock_ddg, mock_searxng, app_context
    ):
        """SearXNG 挂了 → 降级到 DDG 直连"""
        mock_searxng.side_effect = Exception("Connection refused")
        mock_ddg.return_value = [
            {"title": "Fallback", "url": "http://f", "snippet": "ok"}
        ]
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.commit()

        from src.services.ai.tools.web_search import web_search
        result = web_search.invoke({"query": "critical info"})

        # 降级成功 → 结果来自 DDG
        assert "Fallback" in result
        assert "降级" in result

    @patch("src.services.ai.tools.web_search._search_searxng")
    @patch("src.services.ai.tools.web_search._search_ddg_direct")
    def test_both_backends_fail_returns_error(
        self, mock_ddg, mock_searxng, app_context
    ):
        """SearXNG 挂了 + DDG 也挂了 → 返回错误信息"""
        mock_searxng.side_effect = Exception("SearXNG error")
        mock_ddg.side_effect = Exception("DDG error")
        db.session.add(SystemSetting(key="search_proxy_enabled", value="true"))
        db.session.commit()

        from src.services.ai.tools.web_search import web_search
        result = web_search.invoke({"query": "test"})

        assert "搜索失败" in result
