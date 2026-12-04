# backend/tests/test_response.py
# 统一响应格式单元测试

import pytest
from src.api.api_response import ok, fail, bad_request, not_found, created


@pytest.mark.usefixtures('app_context')
class TestResponseHelpers:
    """ok / fail / bad_request / not_found / created"""

    def test_ok_with_data(self):
        resp, status = ok({"name": "test"})
        assert status == 200
        body = resp.get_json()
        assert body["message"] == "success"
        assert body["data"] == {"name": "test"}

    def test_ok_no_data(self):
        resp, status = ok()
        assert status == 200
        body = resp.get_json()
        assert body["message"] == "success"
        assert "data" not in body

    def test_ok_with_extra_keys(self):
        resp, status = ok({"items": [1, 2]}, total=2)
        assert status == 200
        body = resp.get_json()
        assert body["message"] == "success"
        assert body["data"] == {"items": [1, 2]}
        assert body["total"] == 2

    def test_fail_default_500(self):
        resp, status = fail("internal error")
        assert status == 500
        body = resp.get_json()
        assert body["message"] == "error"
        assert body["error"] == "internal error"

    def test_fail_custom_status(self):
        resp, status = fail("service unavailable", 503)
        assert status == 503
        body = resp.get_json()
        assert body["message"] == "error"
        assert body["error"] == "service unavailable"

    def test_bad_request(self):
        resp, status = bad_request("missing field")
        assert status == 400
        body = resp.get_json()
        assert body["message"] == "error"
        assert "missing field" in body["error"]

    def test_not_found(self):
        resp, status = not_found("User")
        assert status == 404
        body = resp.get_json()
        assert "not found" in body["error"].lower()

    def test_created(self):
        resp, status = created({"id": 1})
        assert status == 201
        body = resp.get_json()
        assert body["message"] == "success"
        assert body["data"] == {"id": 1}
