"""Cloud Provider 单元测试（mock HTTP）

覆盖 GptImageProvider 和 FluxProvider 的错误场景和正常流程。
所有 HTTP 调用通过 unittest.mock 模拟，不依赖真实网络。
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from src.infrastructure.adapters.engine.providers.gpt_image_provider import GptImageProvider
from src.infrastructure.adapters.engine.providers.flux_provider import FluxProvider
from src.infrastructure.http import CloudEngineError, ErrorCode


class MockConfig:
    """CloudEngineConfig 的最小 mock。"""

    def __init__(self, api_key="test-key", base_url="https://api.example.com",
                 model_name="test-model"):
        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name


def _mock_response(status_code=200, json_data=None, content_type="application/json",
                   text_override=None, content=b"fake-image-bytes"):
    """构建一个模拟的 httpx.Response。"""
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = {"content-type": content_type}
    resp.text = text_override or json.dumps(json_data or {})
    resp.json.return_value = json_data or {}
    resp.content = content

    def raise_for_status():
        if status_code >= 400:
            raise Exception(f"HTTP {status_code}")
    resp.raise_for_status = raise_for_status
    return resp


# =============================================================================
# GptImageProvider
# =============================================================================

class TestGptImageProvider:
    """GptImageProvider mock 测试。"""

    @pytest.fixture
    def provider(self):
        return GptImageProvider()

    @pytest.fixture
    def config(self):
        return MockConfig()

    def test_auth_error_401(self, provider, config):
        """401 → CloudEngineError(AUTH_ERROR)"""
        result = {"error": {"code": "invalid_api_key", "message": "bad key"}}
        patched = [(401, result)]
        with patch.object(provider, '_request_json', return_value=patched[0]):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.AUTH_ERROR
            assert exc_info.value.status_code == 401

    def test_auth_error_403(self, provider, config):
        """403 → CloudEngineError(AUTH_ERROR)"""
        result = {"error": {"code": "forbidden", "message": "access denied"}}
        with patch.object(provider, '_request_json', return_value=(403, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.AUTH_ERROR
            assert exc_info.value.status_code == 403

    def test_rate_limited_429(self, provider, config):
        """429 → CloudEngineError(RATE_LIMITED, retryable=True)"""
        result = {"error": {"message": "too many requests"}}
        with patch.object(provider, '_request_json', return_value=(429, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.RATE_LIMITED
            assert exc_info.value.retryable is True
            assert exc_info.value.status_code == 429

    def test_server_error_500(self, provider, config):
        """5xx → CloudEngineError(PROVIDER_5XX, retryable=True)"""
        result = {"error": {"message": "internal error"}}
        with patch.object(provider, '_request_json', return_value=(500, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.PROVIDER_5XX
            assert exc_info.value.retryable is True

    def test_provider_4xx(self, provider, config):
        """Other 4xx → CloudEngineError(PROVIDER_4XX)"""
        result = {"error": {"message": "bad request"}}
        with patch.object(provider, '_request_json', return_value=(400, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.PROVIDER_4XX
            assert exc_info.value.status_code == 400

    def test_content_moderation_blocked(self, provider, config):
        """moderation_blocked → CloudEngineError(BAD_RESPONSE) with Chinese message"""
        result = {
            "error": {
                "code": "moderation_blocked",
                "message": "Content blocked: safety_violations=sexual_content.harm_level_3.Detail here.",
            }
        }
        with patch.object(provider, '_request_json', return_value=(400, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.BAD_RESPONSE
            assert "sexual_content" in str(exc_info.value)

    def test_json_missing_data_field(self, provider, config):
        """Response missing 'data' key → CloudEngineError(BAD_RESPONSE)"""
        with patch.object(provider, '_request_json', return_value=(200, {})):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.BAD_RESPONSE

    def test_json_empty_data(self, provider, config):
        """Response with empty 'data' → CloudEngineError(BAD_RESPONSE)"""
        with patch.object(provider, '_request_json', return_value=(200, {"data": []})):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.BAD_RESPONSE

    def test_successful_generation_b64(self, provider, config):
        """Normal generation with b64_json → returns bytes"""
        fake_bytes = b"\x89PNG fake image data"
        import base64
        with patch.object(provider, '_request_json', return_value=(
            200,
            {"data": [{"b64_json": base64.b64encode(fake_bytes).decode()}]},
        )):
            result = provider.execute({"prompt": "test"}, config)
            assert isinstance(result, bytes)
            assert result == fake_bytes

    def test_successful_generation_url(self, provider, config):
        """Generation with url → returns bytes (via mocked _download_bytes)"""
        fake_bytes = b"\x89PNG url image"
        with patch.object(provider, '_request_json', return_value=(
            200,
            {"data": [{"url": "https://example.com/image.png"}]},
        )):
            with patch.object(provider, '_download_bytes', return_value=fake_bytes):
                result = provider.execute({"prompt": "test"}, config)
                assert result == fake_bytes

    def test_successful_multi_get_all(self, provider, config):
        """Multi-image with get_all=True → returns List[bytes]"""
        import base64
        b1 = b"\x89PNG img1"
        b2 = b"\x89PNG img2"
        with patch.object(provider, '_request_json', return_value=(
            200,
            {"data": [
                {"b64_json": base64.b64encode(b1).decode()},
                {"b64_json": base64.b64encode(b2).decode()},
            ]},
        )):
            result = provider.execute({"prompt": "test"}, config, get_all=True)
            assert isinstance(result, list)
            assert len(result) == 2
            assert result[0] == b1
            assert result[1] == b2

    def test_b64_and_url_in_same_response(self, provider, config):
        """Mixed b64_json and url in multi-image response"""
        import base64
        b1 = b"\x89PNG b64"
        b2 = b"\x89PNG url"
        with patch.object(provider, '_request_json', return_value=(
            200,
            {"data": [
                {"b64_json": base64.b64encode(b1).decode()},
                {"url": "https://example.com/img2.png"},
            ]},
        )):
            with patch.object(provider, '_download_bytes', return_value=b2):
                result = provider.execute({"prompt": "test"}, config, get_all=True)
                assert len(result) == 2
                assert result[0] == b1
                assert result[1] == b2


# =============================================================================
# FluxProvider
# =============================================================================

class TestFluxProvider:
    """FluxProvider mock 测试。"""

    @pytest.fixture
    def provider(self):
        return FluxProvider()

    @pytest.fixture
    def config(self):
        return MockConfig()

    def test_create_prediction_401(self, provider, config):
        """Create prediction 401 → CloudEngineError"""
        result = {"error": "unauthorized"}
        with patch.object(provider, '_request_json', return_value=(401, result)):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code in (ErrorCode.AUTH_ERROR, ErrorCode.PROVIDER_4XX)

    def test_create_prediction_no_id(self, provider, config):
        """Create prediction without id → CloudEngineError(BAD_RESPONSE)"""
        with patch.object(provider, '_request_json', return_value=(200, {})):
            with pytest.raises(CloudEngineError) as exc_info:
                provider.execute({"prompt": "test"}, config)
            assert exc_info.value.code == ErrorCode.BAD_RESPONSE

    def test_polling_timeout(self, provider, config):
        """Polling timeout → CloudEngineError(POLLING_TIMEOUT)"""
        # First call succeeds (create), then poll_until_done times out
        create_response = (201, {"id": "pred-123"})
        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(
                provider, '_poll_until_done',
                side_effect=CloudEngineError(
                    'FluxProvider', ErrorCode.POLLING_TIMEOUT, "timed out",
                ),
            ):
                with pytest.raises(CloudEngineError) as exc_info:
                    provider.execute({"prompt": "test"}, config)
                assert exc_info.value.code == ErrorCode.POLLING_TIMEOUT

    def test_prediction_failed(self, provider, config):
        """Status 'failed' → CloudEngineError via _poll_until_done callback"""
        create_response = (201, {"id": "pred-123"})

        def _fake_poll(client, request_fn, is_done, **kwargs):
            # Simulate calling is_done with a failed response
            is_done({"status": "failed", "error": "GPU out of memory"})

        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(provider, '_poll_until_done', side_effect=_fake_poll):
                with pytest.raises(CloudEngineError) as exc_info:
                    provider.execute({"prompt": "test"}, config)
                assert "failed" in str(exc_info.value).lower()

    def test_prediction_canceled(self, provider, config):
        """Status 'canceled' → CloudEngineError"""
        create_response = (201, {"id": "pred-123"})

        def _fake_poll(client, request_fn, is_done, **kwargs):
            is_done({"status": "canceled"})

        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(provider, '_poll_until_done', side_effect=_fake_poll):
                with pytest.raises(CloudEngineError) as exc_info:
                    provider.execute({"prompt": "test"}, config)
                assert exc_info.value.code == ErrorCode.UNKNOWN

    def test_successful_prediction(self, provider, config):
        """Normal flow: create → poll → download → bytes"""
        create_response = (201, {"id": "pred-123"})
        poll_result = {"status": "succeeded", "output": "https://replicate.com/output.png"}
        fake_image = b"\x89PNG flux output"

        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(provider, '_poll_until_done', return_value=poll_result):
                with patch.object(provider, '_download_bytes', return_value=fake_image):
                    result = provider.execute({"prompt": "test"}, config)
                    assert result == fake_image

    def test_successful_prediction_list_output(self, provider, config):
        """Output as list → first element used"""
        create_response = (201, {"id": "pred-123"})
        poll_result = {
            "status": "succeeded",
            "output": ["https://replicate.com/output.png", "https://replicate.com/output2.png"],
        }
        fake_image = b"\x89PNG flux list output"

        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(provider, '_poll_until_done', return_value=poll_result):
                with patch.object(provider, '_download_bytes', return_value=fake_image):
                    result = provider.execute({"prompt": "test"}, config)
                    assert result == fake_image

    def test_unexpected_output_format(self, provider, config):
        """Unexpected output type → CloudEngineError(BAD_RESPONSE)"""
        create_response = (201, {"id": "pred-123"})
        poll_result = {"status": "succeeded", "output": 12345}  # int, not str/list

        with patch.object(provider, '_request_json', return_value=create_response):
            with patch.object(provider, '_poll_until_done', return_value=poll_result):
                with pytest.raises(CloudEngineError) as exc_info:
                    provider.execute({"prompt": "test"}, config)
                assert exc_info.value.code == ErrorCode.BAD_RESPONSE


# =============================================================================
# SSL detection
# =============================================================================

class TestSslDetection:
    """is_ssl_error 和 check_api_response 测试。"""

    def test_is_ssl_error_direct(self):
        from src.infrastructure.http import is_ssl_error
        import ssl
        try:
            raise ssl.SSLError("handshake failure")
        except ssl.SSLError as e:
            assert is_ssl_error(e) is True

    def test_is_ssl_error_name_contains_ssl(self):
        from src.infrastructure.http import is_ssl_error
        # Simulate an exception class with SSL in the name
        class SSLHandshakeError(Exception):
            pass
        assert is_ssl_error(SSLHandshakeError("test")) is True

    def test_is_ssl_error_non_ssl(self):
        from src.infrastructure.http import is_ssl_error
        assert is_ssl_error(ValueError("something else")) is False
        assert is_ssl_error(ConnectionError("network down")) is False

    def test_check_api_response_cdn_html_200(self):
        """HTTP 200 with text/html containing CDN keywords → CloudEngineError"""
        from src.infrastructure.http import check_api_response
        resp = _mock_response(
            status_code=200,
            content_type="text/html",
            text_override="<html><body>CDN error: origin unreachable</body></html>",
        )
        with pytest.raises(CloudEngineError) as exc_info:
            check_api_response(resp, "https://api.example.com/test")
        assert exc_info.value.code == ErrorCode.CDN_HTML_RESPONSE

    def test_check_api_response_cdn_html_non_200(self):
        """Non-200 with text/html → CloudEngineError(CDN_HTML_RESPONSE)"""
        from src.infrastructure.http import check_api_response
        resp = _mock_response(
            status_code=502,
            content_type="text/html",
            text_override="<html>502 Bad Gateway</html>",
        )
        with pytest.raises(CloudEngineError) as exc_info:
            check_api_response(resp, "https://api.example.com/test")
        assert exc_info.value.code == ErrorCode.CDN_HTML_RESPONSE

    def test_check_api_response_normal_json(self):
        """Normal JSON response → no exception"""
        from src.infrastructure.http import check_api_response
        resp = _mock_response(status_code=200, json_data={"result": "ok"})
        # Should not raise
        check_api_response(resp, "https://api.example.com/test")


# =============================================================================
# Provider 不直接 import http.client / urllib.request
# =============================================================================

class TestConnectionMigration:
    """验收：Provider 源码不含原始 http.client / urllib.request import。"""

    def test_gpt_provider_no_http_client_import(self):
        import inspect
        from src.infrastructure.adapters.engine.providers import gpt_image_provider as mod
        source = inspect.getsource(mod)
        assert 'import http.client' not in source, (
            "GptImageProvider must not import http.client"
        )
        assert 'from http.client' not in source
        assert 'import urllib.request' not in source, (
            "GptImageProvider must not import urllib.request"
        )
        assert 'from urllib.request' not in source

    def test_flux_provider_no_http_client_import(self):
        import inspect
        from src.infrastructure.adapters.engine.providers import flux_provider as mod
        source = inspect.getsource(mod)
        assert 'import http.client' not in source, (
            "FluxProvider must not import http.client"
        )
        assert 'from http.client' not in source
        assert 'import urllib.request' not in source, (
            "FluxProvider must not import urllib.request"
        )
        assert 'from urllib.request' not in source
