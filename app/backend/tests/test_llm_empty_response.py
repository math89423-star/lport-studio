# backend/tests/test_llm_empty_response.py
"""
测试 LLM 空响应处理
"""

from unittest.mock import Mock, patch
import pytest
from src.services.ai.llm_service import LLMService
from pydantic import BaseModel


class TestSchema(BaseModel):
    """测试用的简单 Schema"""
    message: str


def test_call_with_schema_empty_response():
    """测试空响应的处理 - 应该重试并最终抛出 ValueError"""

    # Mock llm.invoke() 返回空响应
    mock_response = Mock()
    mock_response.content = ""

    with patch.object(LLMService, 'get_llm') as mock_get_llm:
        mock_llm = Mock()
        mock_llm.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_llm

        # 应该抛出 ValueError（空响应）
        with pytest.raises(ValueError, match="LLM 返回空响应"):
            LLMService.call_with_schema(
                system_prompt="test",
                user_message="test",
                output_schema=TestSchema,
                max_retries=2
            )

        # 验证重试了 3 次（初始 + 2 次重试）
        assert mock_llm.invoke.call_count == 3


def test_call_with_schema_empty_then_success():
    """测试第一次空响应，第二次成功"""

    # Mock llm.invoke() 第一次返回空，第二次返回有效 JSON
    mock_response_empty = Mock()
    mock_response_empty.content = ""

    mock_response_valid = Mock()
    mock_response_valid.content = '{"message": "success"}'

    with patch.object(LLMService, 'get_llm') as mock_get_llm:
        mock_llm = Mock()
        mock_llm.invoke.side_effect = [mock_response_empty, mock_response_valid]
        mock_get_llm.return_value = mock_llm

        # 应该成功（第二次重试成功）
        result = LLMService.call_with_schema(
            system_prompt="test",
            user_message="test",
            output_schema=TestSchema,
            max_retries=2
        )

        assert result.message == "success"
        assert mock_llm.invoke.call_count == 2


def test_call_with_schema_invalid_json():
    """测试无效 JSON 的处理"""

    # Mock llm.invoke() 返回无效 JSON
    mock_response = Mock()
    mock_response.content = "This is not JSON"

    with patch.object(LLMService, 'get_llm') as mock_get_llm:
        mock_llm = Mock()
        mock_llm.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_llm

        # 应该抛出 JSONDecodeError 或 ValidationError
        with pytest.raises(Exception):
            LLMService.call_with_schema(
                system_prompt="test",
                user_message="test",
                output_schema=TestSchema,
                max_retries=2
            )


def test_call_with_schema_valid_json_with_markdown():
    """测试带 markdown 代码块的有效 JSON"""

    # Mock llm.invoke() 返回带 markdown 的 JSON
    mock_response = Mock()
    mock_response.content = '```json\n{"message": "success"}\n```'

    with patch.object(LLMService, 'get_llm') as mock_get_llm:
        mock_llm = Mock()
        mock_llm.invoke.return_value = mock_response
        mock_get_llm.return_value = mock_llm

        # 应该成功（自动清理 markdown）
        result = LLMService.call_with_schema(
            system_prompt="test",
            user_message="test",
            output_schema=TestSchema,
            max_retries=2
        )

        assert result.message == "success"
        assert mock_llm.invoke.call_count == 1


if __name__ == "__main__":
    # 手动运行测试（不依赖 pytest）
    print("Running test_call_with_schema_empty_response...")
    try:
        test_call_with_schema_empty_response()
        print("✅ PASSED")
    except AssertionError as e:
        print(f"❌ FAILED: {e}")

    print("\nRunning test_call_with_schema_empty_then_success...")
    try:
        test_call_with_schema_empty_then_success()
        print("✅ PASSED")
    except AssertionError as e:
        print(f"❌ FAILED: {e}")

    print("\nRunning test_call_with_schema_valid_json_with_markdown...")
    try:
        test_call_with_schema_valid_json_with_markdown()
        print("✅ PASSED")
    except AssertionError as e:
        print(f"❌ FAILED: {e}")
