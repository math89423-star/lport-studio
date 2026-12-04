"""CloudEngineError 单元测试

覆盖 ErrorCode 枚举、CloudEngineError 构造/序列化、retryable 默认值。
"""

import pytest

from src.infrastructure.http import CloudEngineError, ErrorCode


class TestCloudEngineError:
    """CloudEngineError 基本构造与序列化"""

    def test_basic_construction(self):
        err = CloudEngineError("TestProvider", ErrorCode.AUTH_ERROR, "bad key")
        assert err.provider == "TestProvider"
        assert err.code == ErrorCode.AUTH_ERROR
        assert err.retryable is False
        assert err.status_code is None

    def test_with_status_code(self):
        err = CloudEngineError(
            "Test", ErrorCode.RATE_LIMITED, "too fast",
            status_code=429,
        )
        assert err.retryable is True  # RATE_LIMITED is retryable by default
        assert err.status_code == 429

    def test_explicit_retryable_override(self):
        err = CloudEngineError(
            "Test", ErrorCode.AUTH_ERROR, "bad",
            retryable=True,
        )
        assert err.retryable is True

    def test_string_representation(self):
        err = CloudEngineError("GPT", ErrorCode.TIMEOUT, "timed out")
        s = str(err)
        assert "[GPT]" in s
        assert "[TIMEOUT]" in s
        assert "timed out" in s

    def test_repr(self):
        err = CloudEngineError(
            "Flux", ErrorCode.PROVIDER_5XX, "server error",
            status_code=502,
        )
        r = repr(err)
        assert "CloudEngineError" in r
        assert "Flux" in r
        assert "PROVIDER_5XX" in r
        assert "502" in r

    def test_to_dict(self):
        err = CloudEngineError(
            "FP", ErrorCode.PROVIDER_5XX, "server error",
            status_code=502,
        )
        d = err.to_dict()
        assert d["provider"] == "FP"
        assert d["code"] == "PROVIDER_5XX"
        assert d["retryable"] is True
        assert d["status_code"] == 502

    def test_raw_detail_stored(self):
        err = CloudEngineError(
            "Test", ErrorCode.NETWORK_ERROR, "connection refused",
            raw_detail="Connection reset by peer",
        )
        assert err.raw_detail == "Connection reset by peer"

    def test_is_exception(self):
        err = CloudEngineError("X", ErrorCode.UNKNOWN, "something went wrong")
        assert isinstance(err, Exception)
        with pytest.raises(CloudEngineError):
            raise err

    @pytest.mark.parametrize("code,expected_retryable", [
        (ErrorCode.NETWORK_ERROR, True),
        (ErrorCode.TIMEOUT, True),
        (ErrorCode.RATE_LIMITED, True),
        (ErrorCode.SSL_ERROR, True),
        (ErrorCode.PROVIDER_5XX, True),
        (ErrorCode.IMAGE_DOWNLOAD_FAILED, True),
        (ErrorCode.AUTH_ERROR, False),
        (ErrorCode.CDN_HTML_RESPONSE, False),
        (ErrorCode.BAD_RESPONSE, False),
        (ErrorCode.PROVIDER_4XX, False),
        (ErrorCode.POLLING_TIMEOUT, False),
        (ErrorCode.UNKNOWN, False),
    ])
    def test_retryable_defaults(self, code, expected_retryable):
        err = CloudEngineError("Test", code, "test message")
        assert err.retryable == expected_retryable, (
            f"Expected {code.value} retryable={expected_retryable}, got {err.retryable}"
        )


class TestErrorCode:
    """ErrorCode 枚举基本属性"""

    def test_all_codes_are_strings(self):
        for code in ErrorCode:
            assert isinstance(code.value, str)

    def test_known_codes_exist(self):
        required = {
            "AUTH_ERROR", "RATE_LIMITED", "TIMEOUT", "SSL_ERROR",
            "NETWORK_ERROR", "CDN_HTML_RESPONSE", "BAD_RESPONSE",
            "PROVIDER_4XX", "PROVIDER_5XX", "IMAGE_DOWNLOAD_FAILED",
            "POLLING_TIMEOUT", "UNKNOWN",
        }
        actual = {c.value for c in ErrorCode}
        assert required == actual
