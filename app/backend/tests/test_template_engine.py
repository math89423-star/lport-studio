# backend/tests/test_template_engine.py

import pytest
import json
from src.services.workflow.template_engine import TemplateEngine


class TestTemplateEngine:
    """测试 TemplateEngine 的 value_type 类型转换"""

    def test_cast_type_int(self):
        """测试 int 类型转换"""
        result = TemplateEngine._cast_type("42", "int")
        assert result == 42
        assert isinstance(result, int)

        result = TemplateEngine._cast_type("7.0", "int")
        assert result == 7
        assert isinstance(result, int)

    def test_cast_type_float(self):
        """测试 float 类型转换"""
        result = TemplateEngine._cast_type("7.5", "float")
        assert result == 7.5
        assert isinstance(result, float)

        result = TemplateEngine._cast_type("7", "float")
        assert result == 7.0
        assert isinstance(result, float)

    def test_cast_type_string(self):
        """测试 string 类型转换"""
        result = TemplateEngine._cast_type(123, "string")
        assert result == "123"
        assert isinstance(result, str)

    def test_cast_type_bool(self):
        """测试 bool 类型转换"""
        result = TemplateEngine._cast_type("true", "bool")
        assert result is True

        result = TemplateEngine._cast_type("false", "bool")
        assert result is False

        result = TemplateEngine._cast_type("1", "bool")
        assert result is True

        result = TemplateEngine._cast_type("0", "bool")
        assert result is False

    def test_cfg_float_precision(self):
        """测试 BUG-105 修复：cfg=7.0 应该保持为 float"""
        # 使用 value_type="float"
        result = TemplateEngine._cast_type("7.0", "float")
        assert result == 7.0
        assert isinstance(result, float)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
