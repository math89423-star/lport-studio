"""
Hello World Text 插件

接收一个输入文本，输出固定的 "hello world" 字符串
"""

import asyncio
import sys
from pathlib import Path

# 添加 plugins 目录到 sys.path
plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from plugin import HelloWorldTextPlugin


async def main():
    """独立运行插件"""
    plugin = HelloWorldTextPlugin()

    print(f"插件：{plugin.metadata.display_name}")
    print(f"版本：{plugin.metadata.version}")
    print(f"描述：{plugin.metadata.description}")
    print()

    # 测试输入
    inputs = {'text': input('请输入文本：')}
    context = {}

    print("\n处理中...")
    outputs = await plugin.execute(inputs, context)

    print(f"\n输出结果：{outputs['text']}")


if __name__ == '__main__':
    asyncio.run(main())
