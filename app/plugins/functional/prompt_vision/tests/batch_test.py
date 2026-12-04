"""
Prompt Vision 插件批量测试脚本（多 Skill 架构对比测试）

使用方法：
1. 修改下面的 API_CONFIG 和 IMAGE_PATH
2. 运行脚本：python batch_test.py
3. 查看生成的对比结果

功能：
- 测试多种 task_type × model_type 组合
- 生成对比报告
- 验证新架构的输出差异
"""

import os
import asyncio
import sys
from pathlib import Path
from datetime import datetime

# Windows 控制台默认 GBK，emoji 会 UnicodeEncodeError，统一切到 UTF-8
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 添加 functional 目录到路径，以便将 prompt_vision 作为包导入
functional_dir = Path(__file__).parent.parent.parent
if str(functional_dir) not in sys.path:
    sys.path.insert(0, str(functional_dir))

from prompt_vision.plugin import PromptVisionPlugin
import prompt_vision.core.config as config_module


# ============================================================
# 配置区域
# ============================================================

# API 配置
API_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.vectorengine.ai",
    "model": "gpt-5.5"
}

# 测试图片路径
IMAGE_PATH = r"C:\Users\Administrator\Desktop\137209796_p0.jpg"

# 是否在控制台打印完整提示词（True=打印，False=只保存到文件）
PRINT_PROMPTS = True  # 改为 True 可以在控制台看到完整提示词

# 测试配置组合（可以根据需要调整）
TEST_CONFIGS = [
    # 通用描述（原全景叙事）
    {"task_type": "general", "model_type": "flux", "language": "zh"},
    {"task_type": "general", "model_type": "cloud", "language": "zh"},
    {"task_type": "general", "model_type": "sdxl", "language": "zh"},

    # 构图与姿态
    {"task_type": "composition_pose", "model_type": "cloud", "language": "zh"},

    # 画风参考
    {"task_type": "style_reference", "model_type": "cloud", "language": "zh"},

    # 角色设计
    {"task_type": "character_design", "model_type": "cloud", "language": "zh"},

    # 场景环境
    {"task_type": "scene_environment", "model_type": "cloud", "language": "zh"},
]

# ============================================================
# 测试代码
# ============================================================

async def test_single_config(plugin, image_path, config, index, total):
    """测试单个配置"""
    task_type = config["task_type"]
    model_type = config["model_type"]
    language = config["language"]

    print(f"\n{'=' * 80}")
    print(f"测试 [{index}/{total}]: {task_type} × {model_type} × {language}")
    print(f"{'=' * 80}")

    inputs = {
        'image_path': str(image_path),
        'llm_config_id': 'test-config',
        'prompt_style': task_type,
        'model_type': model_type,
        'language': language
    }

    context = {'session_id': f'batch-test-{index}'}

    try:
        start_time = datetime.now()
        result = await plugin.execute(inputs, context)
        end_time = datetime.now()

        duration = (end_time - start_time).total_seconds()
        prompt = result['prompt']
        length = len(prompt)

        print(f"✅ 成功 - 耗时: {duration:.2f}秒 - 长度: {length}字符")

        # 如果启用了打印选项，显示完整提示词
        if PRINT_PROMPTS:
            print(f"\n生成的提示词:\n{'-' * 80}")
            print(prompt)
            print(f"{'-' * 80}\n")

        return {
            "success": True,
            "config": config,
            "prompt": prompt,
            "length": length,
            "duration": duration,
            "error": None
        }

    except Exception as e:
        print(f"❌ 失败 - 错误: {str(e)}")
        return {
            "success": False,
            "config": config,
            "prompt": None,
            "length": 0,
            "duration": 0,
            "error": str(e)
        }


async def run_batch_test():
    """运行批量测试"""
    print("=" * 80)
    print("Prompt Vision 批量测试（多 Skill 架构对比）")
    print("=" * 80)

    # 检查图片
    image_path = Path(IMAGE_PATH)
    if not image_path.exists():
        print(f"\n❌ 错误: 图片不存在: {IMAGE_PATH}")
        return

    print(f"\n📝 测试配置:")
    print(f"  - API: {API_CONFIG['base_url']}")
    print(f"  - Model: {API_CONFIG['model']}")
    print(f"  - 图片: {IMAGE_PATH}")
    print(f"  - 测试数量: {len(TEST_CONFIGS)} 个配置组合")

    # 创建插件实例
    plugin = PromptVisionPlugin()

    # 使用 monkey patch 覆盖配置获取函数
    original_get_config = config_module.get_llm_config_from_db
    config_module.get_llm_config_from_db = lambda config_id: API_CONFIG

    # 运行测试
    results = []
    for i, config in enumerate(TEST_CONFIGS, 1):
        result = await test_single_config(plugin, image_path, config, i, len(TEST_CONFIGS))
        results.append(result)

        # 避免 API 限流和 SSL 连接问题 - 增加延迟到 10 秒
        if i < len(TEST_CONFIGS):
            print(f"⏳ 等待 10 秒后继续下一个测试...")
            await asyncio.sleep(10)

    # 恢复原函数
    config_module.get_llm_config_from_db = original_get_config

    # 生成报告
    print("\n" + "=" * 80)
    print("测试完成 - 生成报告")
    print("=" * 80)

    success_count = sum(1 for r in results if r["success"])
    fail_count = len(results) - success_count

    print(f"\n📊 总体统计:")
    print(f"  - 总测试数: {len(results)}")
    print(f"  - 成功: {success_count}")
    print(f"  - 失败: {fail_count}")

    if success_count > 0:
        avg_duration = sum(r["duration"] for r in results if r["success"]) / success_count
        print(f"  - 平均耗时: {avg_duration:.2f}秒")

    # 保存详细报告
    output_file = Path(__file__).parent / f"batch_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("Prompt Vision 批量测试报告（多 Skill 架构）\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"API: {API_CONFIG['base_url']}\n")
        f.write(f"Model: {API_CONFIG['model']}\n")
        f.write(f"图片: {IMAGE_PATH}\n\n")
        f.write(f"总测试数: {len(results)}\n")
        f.write(f"成功: {success_count}\n")
        f.write(f"失败: {fail_count}\n\n")
        f.write("=" * 80 + "\n\n")

        for i, result in enumerate(results, 1):
            config = result["config"]
            f.write(f"测试 [{i}]: {config['task_type']} × {config['model_type']} × {config['language']}\n")
            f.write("-" * 80 + "\n")

            if result["success"]:
                f.write(f"状态: ✅ 成功\n")
                f.write(f"耗时: {result['duration']:.2f}秒\n")
                f.write(f"长度: {result['length']}字符\n")
                f.write(f"Skill 文件:\n")
                f.write(f"  - Core: skills/core/vision_core.{config['language']}.md\n")
                f.write(f"  - Prompt: skills/prompt/{config['task_type']}/{config['model_type']}.{config['language']}.md\n")
                f.write(f"\n生成的提示词:\n\n")
                f.write(result['prompt'])
                f.write("\n\n")
            else:
                f.write(f"状态: ❌ 失败\n")
                f.write(f"错误: {result['error']}\n\n")

            f.write("=" * 80 + "\n\n")

    print(f"\n💾 详细报告已保存到: {output_file}")
    print(f"   （包含所有测试的完整提示词内容）")

    # 显示成功的测试摘要
    if success_count > 0:
        print(f"\n📋 成功测试摘要:")
        for i, result in enumerate(results, 1):
            if result["success"]:
                config = result["config"]
                print(f"  [{i}] {config['task_type']:20s} × {config['model_type']:6s} - {result['length']:4d}字符 - {result['duration']:.2f}秒")

    # 显示失败的测试
    if fail_count > 0:
        print(f"\n❌ 失败测试:")
        for i, result in enumerate(results, 1):
            if not result["success"]:
                config = result["config"]
                print(f"  [{i}] {config['task_type']:20s} × {config['model_type']:6s} - {result['error']}")


if __name__ == '__main__':
    asyncio.run(run_batch_test())
