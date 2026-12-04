"""
集成测试：验证工具改造后的管线系统

测试内容：
1. NetworkX 拓扑排序
2. 并行节点识别
3. 环检测
4. Pydantic 校验增强
5. 端到端管线执行
"""

import sys
import asyncio
from pathlib import Path

# 添加路径
backend_path = Path(__file__).parent.parent
sys.path.insert(0, str(backend_path / 'src'))
sys.path.insert(0, str(backend_path.parent / 'plugins'))

from domain.plugin.entities.pipeline import Pipeline, PipelineNode, PipelineEdge
from application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
from infrastructure.persistence.repositories.plugin_repository_impl import InMemoryPluginRepository


def test_networkx_integration():
    """测试 NetworkX 集成"""
    print("\n=== 测试 1: NetworkX 拓扑排序 ===")

    # 简单串行
    nodes = [
        PipelineNode('1', 'text_input', {}),
        PipelineNode('2', 'hello_world', {}),
        PipelineNode('3', 'text_output', {})
    ]
    edges = [
        PipelineEdge('1', '2'),
        PipelineEdge('2', '3')
    ]
    p = Pipeline('test', nodes, edges)

    order = p.get_execution_order()
    assert order == ['1', '2', '3'], f"Expected ['1', '2', '3'], got {order}"
    print(f"OK - Serial pipeline: {order}")

    # 并行节点
    print("\n=== 测试 2: 并行节点识别 ===")
    nodes = [
        PipelineNode('1', 'input1', {}),
        PipelineNode('2', 'input2', {}),
        PipelineNode('3', 'merge', {})
    ]
    edges = [
        PipelineEdge('1', '3'),
        PipelineEdge('2', '3')
    ]
    p = Pipeline('test', nodes, edges)

    levels = p.get_parallel_levels()
    assert len(levels) == 2, f"Expected 2 levels, got {len(levels)}"
    assert set(levels[0]) == {'1', '2'}, f"Expected {{'1', '2'}}, got {set(levels[0])}"
    assert levels[1] == ['3'], f"Expected ['3'], got {levels[1]}"
    print(f"OK - Parallel levels: {levels}")
    print(f"  - Level 0 (parallel): {levels[0]}")
    print(f"  - Level 1: {levels[1]}")

    # 关键路径
    critical = p.get_critical_path()
    print(f"OK - Critical path: {critical}")

    # 环检测
    print("\n=== 测试 3: 环检测 ===")
    nodes = [
        PipelineNode('1', 'a', {}),
        PipelineNode('2', 'b', {})
    ]
    edges = [
        PipelineEdge('1', '2'),
        PipelineEdge('2', '1')  # 形成环
    ]
    p = Pipeline('test', nodes, edges)

    try:
        p.get_execution_order()
        assert False, "Should detect cycle"
    except ValueError as e:
        print(f"OK - Cycle detected: {e}")


def test_pydantic_validation():
    """测试 Pydantic 校验增强"""
    print("\n=== 测试 4: Pydantic 字段校验 ===")

    from text_input.plugin import TextInputInput
    from image_output.plugin import ImageOutputInput

    # 测试文本长度校验
    try:
        large_text = "x" * (101 * 1024)  # 超过 100KB
        TextInputInput(text=large_text)
        assert False, "Should reject large text"
    except ValueError as e:
        print(f"OK - Text length validation: {e}")

    # 测试图像路径校验
    valid_paths = [
        "https://example.com/image.jpg",
        "data:image/png;base64,iVBORw0KGgo=",
        "/path/to/image.png"
    ]
    for path in valid_paths:
        img = ImageOutputInput(image_path=path)
        print(f"OK - Valid image path: {path[:50]}...")

    # 测试无效路径
    try:
        ImageOutputInput(image_path="invalid.txt")
        assert False, "Should reject invalid path"
    except ValueError as e:
        print(f"OK - Image path validation: {e}")


async def test_end_to_end():
    """测试端到端管线执行"""
    print("\n=== 测试 5: 端到端管线执行 ===")

    # 初始化插件仓储
    plugin_repository = InMemoryPluginRepository()

    # 手动注册测试插件
    from text_input.plugin import TextInputPlugin
    from text_output.plugin import TextOutputPlugin
    from hello_world_text.plugin import HelloWorldTextPlugin

    from domain.plugin.entities.plugin import Plugin

    # 注册插件
    for plugin_class in [TextInputPlugin, TextOutputPlugin, HelloWorldTextPlugin]:
        instance = plugin_class()
        plugin = Plugin(
            plugin_id=instance.metadata.name,
            metadata=instance.metadata,
            plugin_class=plugin_class
        )
        plugin_repository.save(plugin)

    loaded = plugin_repository.find_all()
    print(f"OK - Loaded {len(loaded)} plugins: {[p.id for p in loaded]}")

    # 构建测试管线：text_input -> hello_world_text -> text_output
    nodes = [
        {'id': '1', 'type': 'text_input', 'data': {'text': 'Hello'}},
        {'id': '2', 'type': 'hello_world_text', 'data': {}},
        {'id': '3', 'type': 'text_output', 'data': {}}
    ]
    edges = [
        {'from': '1', 'to': '2'},
        {'from': '2', 'to': '3'}
    ]
    context = {'session_id': 'test_session'}

    # 执行管线（两阶段：prepare → execute_nodes）
    from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
    exec_repo = ExecutionRepository()
    use_case = ExecutePipelineUseCase(plugin_repository, exec_repo)
    prepared = await use_case.prepare(nodes, edges, context)
    result = await use_case.execute_nodes(prepared)

    print(f"OK - Pipeline executed")
    print(f"  - Run ID: {result['run_id']}")
    print(f"  - Execution order: {result['execution_order']}")
    print(f"  - Final output: {result['final_output']}")

    assert result['execution_order'] == ['1', '2', '3']
    assert 'hello world' in str(result['final_output']).lower()
    print("OK - Output validated")


def main():
    """运行所有测试"""
    print("=" * 60)
    print("Integration Test - Tool Refactoring")
    print("=" * 60)

    try:
        # 测试 NetworkX
        test_networkx_integration()

        # 测试 Pydantic
        test_pydantic_validation()

        # 测试端到端
        asyncio.run(test_end_to_end())

        print("\n" + "=" * 60)
        print("ALL TESTS PASSED")
        print("=" * 60)

    except Exception as e:
        print(f"\nTEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
