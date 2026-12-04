"""
Hello World Image 插件

接收一个图片输入，输出固定的图片路径
"""

import asyncio
import sys
from pathlib import Path

# 添加 plugins 目录到 sys.path
plugins_path = Path(__file__).parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from plugin import HelloWorldImagePlugin


async def main():
    """独立运行插件"""
    plugin = HelloWorldImagePlugin()

    print(f"插件：{plugin.metadata.display_name}")
    print(f"版本：{plugin.metadata.version}")
    print(f"描述：{plugin.metadata.description}")
    print()

    # 测试输入
    inputs = {'image_path': input('请输入图片路径：')}
    context = {}

    print("\n处理中...")
    outputs = await plugin.execute(inputs, context)

    print(f"\n输出图片路径：{outputs['image_path']}")


if __name__ == '__main__':
    asyncio.run(main())
