# backend/tests/test_opencode_auth_headers.py
# opencode Go 网关鉴权头按端点分流（2026-10-21 实测）：
#   /messages          → 只认 x-api-key（Bearer 必 401 "Go requires a credential"）
#   /chat/completions  → 只认 Authorization: Bearer
#   /responses         → 只认 Authorization: Bearer
# 同一个 key 在两条路上一条通一条不通 —— 不是凭证失效，是网关按端点认不同的头。
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # app/backend → src.*

from src.services.ai.llm_provider_catalog import (
    opencode_auth_headers,
    opencode_test_path,
)


class TestPathMapping:
    def test_minimax_and_qwen_use_messages(self):
        assert opencode_test_path("minimax-m3.1-flash-free") == "/messages"
        assert opencode_test_path("qwen-max") == "/messages"

    def test_responses_family(self):
        assert opencode_test_path("gpt-5") == "/responses"
        assert opencode_test_path("muse-spark-x") == "/responses"

    def test_default_is_chat_completions(self):
        assert opencode_test_path("some-other-model") == "/chat/completions"

    def test_opencode_go_prefix_stripped(self):
        assert opencode_test_path("opencode-go/minimax-m3.1") == "/messages"


class TestAuthHeaders:
    KEY = "oc_sk_test"

    def test_messages_uses_x_api_key(self):
        h = opencode_auth_headers("/messages", self.KEY)
        assert h == {"x-api-key": self.KEY}
        assert "Authorization" not in h

    def test_chat_completions_uses_bearer(self):
        h = opencode_auth_headers("/chat/completions", self.KEY)
        assert h == {"Authorization": f"Bearer {self.KEY}"}
        assert "x-api-key" not in h

    def test_responses_uses_bearer(self):
        h = opencode_auth_headers("/responses", self.KEY)
        assert h == {"Authorization": f"Bearer {self.KEY}"}

    def test_empty_key_yields_no_headers(self):
        assert opencode_auth_headers("/messages", "") == {}
        assert opencode_auth_headers("/responses", "   ") == {}

    def test_key_is_stripped(self):
        assert opencode_auth_headers("/messages", "  oc_sk_x  ") == {"x-api-key": "oc_sk_x"}


class TestPluginClientUsesSharedRule:
    """插件 llm_client 必须走同一套规则（历史上两处各写各的 → /messages 401）。"""

    def test_plugin_helper_matches_catalog(self):
        plugin_path = Path(__file__).parent.parent.parent / "plugins" / "functional" / "common" / "llm" / "llm_client.py"
        if not plugin_path.exists():
            return  # 插件树不在本仓时跳过
        src = plugin_path.read_text(encoding="utf-8")
        assert "from src.services.ai.llm_provider_catalog import opencode_auth_headers" in src
        # opencode 分支不得再硬写 Bearer
        assert 'req_headers["Authorization"] = f"Bearer {api_key}"' not in src.split("def _opencode_auth")[1].split("def ")[0]
