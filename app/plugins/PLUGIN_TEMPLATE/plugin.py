"""
插件模板

使用说明：
1. 复制整个 PLUGIN_TEMPLATE 目录，重命名为你的插件名（snake_case）
2. 修改 MyInput/MyOutput 的字段定义
3. 修改 metadata 中的插件信息
4. 实现 execute() 方法
5. 编写单元测试
6. 运行测试验证功能
"""

from pydantic import BaseModel, Field
from typing import Dict, Any
import sys
from pathlib import Path

# 添加 plugins 目录到 sys.path
plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig


class MyInput(BaseModel):
    """
    输入 Schema - 每个字段对应一个输入端口/参数

    注意事项：
    - 所有字段必须有 description（用作前端 label）
    - 使用 portType 指定端口数据类型
    - select 字段用 options，不要写 "type": "select"
    - UI 控件提示用 format，不要污染 type
    """
    text_input: str = Field(
        description="文本输入",
        json_schema_extra={"portType": "text"}
    )

    number_input: int = Field(
        default=1,
        description="数字输入",
        json_schema_extra={
            "portType": "int",
            "minimum": 1,
            "maximum": 100
        }
    )

    select_input: str = Field(
        default="option1",
        description="选择输入",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "选项1", "value": "option1"},
                {"label": "选项2", "value": "option2"},
                {"label": "选项3", "value": "option3"}
            ]
        }
    )


class MyOutput(BaseModel):
    """
    输出 Schema - 每个字段对应一个输出端口

    注意事项：
    - 所有字段必须有 portType（影响端口色标和连线兼容性）
    - 输出字段也应该有 description
    """
    result: str = Field(
        description="处理结果",
        json_schema_extra={"portType": "text"}
    )

    status: str = Field(
        description="执行状态",
        json_schema_extra={"portType": "text"}
    )


class MyPlugin(PluginBase):
    """插件主类"""

    @property
    def metadata(self) -> PluginMetadata:
        """
        插件元数据

        注意事项：
        - name 必须是 snake_case，全局唯一
        - display_name 用中文，显示在前端
        - category 可选值：builtin / plugin / param_schema / workflow_template
        - tags 用于分类和搜索
        """
        return PluginMetadata(
            name="my_plugin",              # 修改为你的插件名
            display_name="我的插件",         # 修改为你的插件显示名
            version="1.0.0",
            author="Your Name",            # 修改为你的名字
            description="这是一个插件模板，描述插件的功能",  # 修改为你的插件描述
            tags=["template", "example"],  # 修改为合适的标签
            category="plugin"              # 根据实际情况选择分类
        )

    def get_input_schema(self) -> type[BaseModel]:
        """返回输入 Schema"""
        return MyInput

    def get_output_schema(self) -> type[BaseModel]:
        """返回输出 Schema"""
        return MyOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        """
        配置参数元数据

        注意事项：
        - pinnable 默认应该是 True（允许暴露为端口）
        - default_pinned=True 只给主输入
        - importance 范围 1-10，影响 UI 排序
        """
        return {
            'text_input': PluginParameterConfig(
                pinnable=True,
                importance=10,          # 主输入，最高优先级
                default_pinned=True     # 默认暴露为端口
            ),
            'number_input': PluginParameterConfig(
                pinnable=True,
                importance=7,           # 次要配置
                default_pinned=False    # 默认不暴露，但允许用户手动暴露
            ),
            'select_input': PluginParameterConfig(
                pinnable=True,
                importance=5,           # 可选参数
                default_pinned=False
            ),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行插件逻辑

        Args:
            inputs: 输入参数字典，已通过 input schema 校验
            context: 执行上下文，包含 session_id、user_id 等框架注入的字段

        Returns:
            输出字典，必须匹配 output schema

        注意事项：
        - inputs 已经过校验，字段必存在，默认值已填充
        - 不要依赖 context 中的具体 key，用 .get() 并处理 None
        - 返回值会被校验，key 和类型必须匹配 output schema
        - 业务异常直接抛出，让框架捕获
        - 不要静默吞异常
        """
        # 获取输入参数
        text_input = inputs['text_input']
        number_input = inputs['number_input']
        select_input = inputs['select_input']

        # 从 context 获取可选信息
        session_id = context.get('session_id', 'unknown')

        # TODO: 实现你的插件逻辑
        result = f"处理了输入: {text_input}, 数字: {number_input}, 选项: {select_input}"

        # 返回输出（必须匹配 output schema）
        return {
            'result': result,
            'status': 'success'
        }


# 如果需要支持命令行运行，可以添加以下代码
if __name__ == '__main__':
    import asyncio

    # 示例：直接运行插件
    plugin = MyPlugin()

    # 准备测试输入
    test_inputs = {
        'text_input': 'Hello World',
        'number_input': 42,
        'select_input': 'option2'
    }

    test_context = {
        'session_id': 'test-session'
    }

    # 执行插件
    result = asyncio.run(plugin.execute(test_inputs, test_context))
    print(f"执行结果: {result}")
