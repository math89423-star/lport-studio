"""
测试 Plugin Manifest
"""

import pytest
import sys
from pathlib import Path

# 添加 src 到路径
backend_src = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(backend_src))

from domain.plugin.manifest import (
    PluginManifest,
    PluginMetadata,
    PortDefinition,
    build_manifest_from_pydantic,
)
from pydantic import BaseModel, Field


class TestPluginManifest:
    """测试 PluginManifest"""

    def test_manifest_creation(self):
        """测试 Manifest 创建"""
        metadata = PluginMetadata(
            name="test_plugin",
            display_name="测试插件",
            version="1.0.0",
            author="Test",
            description="测试描述",
            category="plugin",
        )

        inputs = [
            PortDefinition(
                key="text",
                label="文本",
                data_type="text",
                required=True,
                default="",
            )
        ]

        outputs = [
            PortDefinition(
                key="result",
                label="结果",
                data_type="text",
            )
        ]

        manifest = PluginManifest(metadata=metadata, inputs=inputs, outputs=outputs)

        assert manifest.metadata.name == "test_plugin"
        assert len(manifest.inputs) == 1
        assert len(manifest.outputs) == 1
        assert len(manifest.params) == 1  # inputs 中 pinnable=True 的

    def test_manifest_to_dict(self):
        """测试 Manifest 序列化"""
        metadata = PluginMetadata(
            name="test_plugin",
            display_name="测试插件",
            version="1.0.0",
            author="Test",
            description="测试描述",
            category="plugin",
        )

        inputs = [
            PortDefinition(
                key="text",
                label="文本",
                data_type="text",
                required=True,
                default="hello",
                pinnable=True,
                importance=8,
                default_pinned=True,
            )
        ]

        outputs = [
            PortDefinition(
                key="result",
                label="结果",
                data_type="text",
            )
        ]

        manifest = PluginManifest(metadata=metadata, inputs=inputs, outputs=outputs)
        data = manifest.to_dict()

        assert data["metadata"]["name"] == "test_plugin"
        assert data["metadata"]["display_name"] == "测试插件"
        assert len(data["inputs"]) == 1
        assert data["inputs"][0]["key"] == "text"
        assert data["inputs"][0]["dataType"] == "text"
        assert data["inputs"][0]["required"] is True
        assert data["inputs"][0]["default"] == "hello"
        assert data["inputs"][0]["pinnable"] is True
        assert data["inputs"][0]["importance"] == 8
        assert data["inputs"][0]["defaultPinned"] is True
        assert len(data["outputs"]) == 1
        assert data["outputs"][0]["key"] == "result"

    def test_manifest_params_property(self):
        """测试 params 派生属性"""
        metadata = PluginMetadata(
            name="test_plugin",
            display_name="测试插件",
            version="1.0.0",
            author="Test",
            description="测试描述",
            category="plugin",
        )

        inputs = [
            PortDefinition(key="param1", label="参数1", data_type="text", pinnable=True),
            PortDefinition(key="param2", label="参数2", data_type="int", pinnable=False),
            PortDefinition(key="param3", label="参数3", data_type="boolean", pinnable=True),
        ]

        manifest = PluginManifest(metadata=metadata, inputs=inputs, outputs=[])

        # params 应该只包含 pinnable=True 的输入
        assert len(manifest.params) == 2
        assert manifest.params[0].key == "param1"
        assert manifest.params[1].key == "param3"


class TestPluginBaseIntegration:
    """测试 PluginBase 集成"""

    def test_plugin_get_manifest(self):
        """测试插件的 get_manifest() 方法"""
        # 添加 plugins 到路径
        plugins_path = Path(__file__).parent.parent.parent / "plugins"
        if str(plugins_path) not in sys.path:
            sys.path.insert(0, str(plugins_path))

        from text_input.plugin import TextInputPlugin

        plugin = TextInputPlugin()
        manifest = plugin.get_manifest()

        assert manifest.metadata.name == "text_input"
        assert manifest.metadata.display_name == "文本输入"
        assert len(manifest.inputs) >= 1
        assert len(manifest.outputs) >= 1
        assert manifest.inputs[0].key == "text"
        assert manifest.outputs[0].key == "text"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
