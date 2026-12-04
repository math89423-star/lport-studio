"""
插件模板单元测试

演示如何为插件编写单元测试，覆盖"单跑"和"execute 调用"两条路径。
"""

import pytest
import asyncio
import sys
from pathlib import Path

# 添加 plugins 目录到 sys.path
plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from PLUGIN_TEMPLATE.plugin import MyPlugin, MyInput, MyOutput


class TestMyPlugin:
    """插件测试类"""

    @pytest.fixture
    def plugin(self):
        """创建插件实例"""
        return MyPlugin()

    def test_metadata(self, plugin):
        """测试插件元数据"""
        metadata = plugin.metadata
        assert metadata.name == "my_plugin"
        assert metadata.display_name == "我的插件"
        assert metadata.version == "1.0.0"
        assert metadata.category == "plugin"
        assert "template" in metadata.tags

    def test_input_schema(self, plugin):
        """测试输入 Schema"""
        schema = plugin.get_input_schema()
        assert schema == MyInput

        # 测试 Schema 验证
        valid_input = MyInput(
            text_input="test",
            number_input=50,
            select_input="option1"
        )
        assert valid_input.text_input == "test"
        assert valid_input.number_input == 50

    def test_output_schema(self, plugin):
        """测试输出 Schema"""
        schema = plugin.get_output_schema()
        assert schema == MyOutput

    def test_parameter_config(self, plugin):
        """测试参数配置"""
        config = plugin.get_parameter_config()
        assert 'text_input' in config
        assert config['text_input'].pinnable is True
        assert config['text_input'].default_pinned is True
        assert config['text_input'].importance == 10

    @pytest.mark.asyncio
    async def test_execute_success(self, plugin):
        """测试正常执行"""
        inputs = {
            'text_input': 'Hello World',
            'number_input': 42,
            'select_input': 'option2'
        }
        context = {
            'session_id': 'test-session-123'
        }

        result = await plugin.execute(inputs, context)

        assert 'result' in result
        assert 'status' in result
        assert result['status'] == 'success'
        assert 'Hello World' in result['result']
        assert '42' in result['result']

    @pytest.mark.asyncio
    async def test_execute_with_defaults(self, plugin):
        """测试使用默认值执行"""
        inputs = {
            'text_input': 'Test',
            'number_input': 1,  # 默认值
            'select_input': 'option1'  # 默认值
        }
        context = {}

        result = await plugin.execute(inputs, context)

        assert result['status'] == 'success'
        assert 'Test' in result['result']

    @pytest.mark.asyncio
    async def test_execute_different_options(self, plugin):
        """测试不同选项"""
        for option in ['option1', 'option2', 'option3']:
            inputs = {
                'text_input': 'Test',
                'number_input': 10,
                'select_input': option
            }
            context = {}

            result = await plugin.execute(inputs, context)

            assert result['status'] == 'success'
            assert option in result['result']


# 如果需要直接运行测试
if __name__ == '__main__':
    pytest.main([__file__, '-v'])
