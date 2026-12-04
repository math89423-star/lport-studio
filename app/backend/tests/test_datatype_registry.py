"""
测试 DataType 字典
"""

import pytest
import sys
from pathlib import Path

# 添加 src 到路径
backend_src = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(backend_src))

from domain.plugin.datatypes import (
    get_datatype,
    get_all_datatypes,
    is_compatible,
    resolve_type_alias,
)


class TestDataTypeRegistry:
    """测试 DataType 注册表"""

    def test_get_all_datatypes(self):
        """测试获取所有数据类型"""
        datatypes = get_all_datatypes()
        assert len(datatypes) > 0
        assert "text" in datatypes
        assert "int" in datatypes
        assert "image" in datatypes
        assert "any" in datatypes

    def test_get_datatype(self):
        """测试获取单个数据类型"""
        text_type = get_datatype("text")
        assert text_type is not None
        assert text_type.name == "text"
        assert text_type.category == "primitive"
        assert text_type.port_color.startswith("#")

        image_type = get_datatype("image")
        assert image_type is not None
        assert image_type.name == "image"
        assert image_type.category == "media"

    def test_get_nonexistent_datatype(self):
        """测试获取不存在的数据类型"""
        result = get_datatype("nonexistent_type")
        assert result is None

    def test_resolve_type_alias(self):
        """测试类型别名解析"""
        assert resolve_type_alias("str") == "text"
        assert resolve_type_alias("string") == "text"
        assert resolve_type_alias("integer") == "int"
        assert resolve_type_alias("bool") == "boolean"
        assert resolve_type_alias("text") == "text"  # 已经是规范名称
        assert resolve_type_alias("unknown") == "unknown"  # 未知类型保持不变

    def test_is_compatible_same_type(self):
        """测试相同类型兼容"""
        assert is_compatible("text", "text")
        assert is_compatible("int", "int")
        assert is_compatible("image", "image")

    def test_is_compatible_any(self):
        """测试 any 类型兼容"""
        assert is_compatible("any", "text")
        assert is_compatible("text", "any")
        assert is_compatible("any", "any")

    def test_is_compatible_number_types(self):
        """测试数字类型兼容"""
        assert is_compatible("int", "float")
        assert is_compatible("int", "number")
        assert is_compatible("float", "number")
        assert is_compatible("number", "int")
        assert is_compatible("number", "float")

    def test_is_compatible_text_types(self):
        """测试文本类型兼容"""
        assert is_compatible("text", "textarea")
        assert is_compatible("textarea", "text")

    def test_is_compatible_image_types(self):
        """测试图像类型兼容"""
        assert is_compatible("image", "image_path")
        assert is_compatible("image_path", "image")

    def test_is_not_compatible(self):
        """测试不兼容的类型"""
        assert not is_compatible("text", "int")
        assert not is_compatible("image", "text")
        assert not is_compatible("boolean", "number")

    def test_datatype_properties(self):
        """测试 DataType 属性完整性"""
        text_type = get_datatype("text")
        assert text_type.name == "text"
        assert text_type.display_name == "文本"
        assert text_type.python_type == str
        assert text_type.json_schema_type == "string"
        assert text_type.port_color == "#10b981"
        assert text_type.widget.value == "text"
        assert text_type.transport.value == "inline"
        assert text_type.description != ""
        assert text_type.category == "primitive"

    def test_all_datatypes_have_required_fields(self):
        """测试所有数据类型都有必需字段"""
        datatypes = get_all_datatypes()
        for name, dt in datatypes.items():
            assert dt.name == name
            assert dt.display_name != ""
            assert dt.python_type is not None
            assert dt.json_schema_type != ""
            assert dt.port_color.startswith("#")
            assert dt.widget is not None
            assert dt.transport is not None
            assert dt.category in ("primitive", "media", "structured", "system", "universal")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
