"""
Prompt Vision 插件简化测试脚本（适配多 Skill 架构）

使用方法：
1. 修改下面的配置
2. 运行脚本：python simple_test.py
3. 查看生成的提示词

架构说明：
- Core 层（vision_core.zh.md）：负责视觉事实抽取与防误判
- Prompt 层（prompt/{task_type}/{model_type}.zh.md）：负责转写为目标格式
"""

import os
import asyncio
import sys
from pathlib import Path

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
# 配置区域 - 在这里修改你的配置
# ============================================================

# API 配置
API_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.vectorengine.ai",
    "model": "gpt-5.5"
}

# API_CONFIG = {
#     "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
#     "base_url": "https://api.xxdlzs.top",
#     "model": "claude-opus-4-7"
# }


# 测试图片路径（支持相对路径和绝对路径）
IMAGE_PATH = r"C:\Users\Administrator\Desktop\141933683_p0.jpg"  # 修改为你的图片路径

# 任务类型（task_type）- 选择一个
# - general: 通用描述（原 panoramic 全景叙事）- 兼顾主体、构图、服装、道具、背景、光影
# - composition_pose: 构图与姿态突出 - 强调画幅、机位、身体重心、空间纵深
# - style_reference: 画风参考 - 强调线稿、上色、材质、色彩、渲染
# - character_design: 角色设计 - 强调发型、服装、饰品、配色
# - scene_environment: 场景环境 - 强调前景、中景、背景、光源路径、空气感
TASK_TYPE = "general"

# 目标模型类型（model_type）- 选择一个
# - flux: FLUX 模型 - 中文自然语言单段（250-500字）
# - sdxl: SDXL 模型 - 英文标签逗号分隔（120-260词）
# - cloud: 云端图像模型 - 中文导演式长提示词（400-700字）
MODEL_TYPE = "cloud"

# 输出语言（language）- 选择一个
# - zh: 中文
# - en: English
LANGUAGE = "zh"

# ============================================================
# 测试代码 - 无需修改
# ============================================================

async def test_plugin():
    """运行测试"""
    print("=" * 80)
    print("Prompt Vision 插件测试（多 Skill 架构）")
    print("=" * 80)

    # 检查图片是否存在
    image_path = Path(IMAGE_PATH)
    if not image_path.exists():
        print(f"\n❌ 错误: 图片不存在: {IMAGE_PATH}")
        print("\n请修改脚本中的 IMAGE_PATH 为有效的图片路径")
        return

    # 任务类型说明
    task_descriptions = {
        "general": "通用描述（原全景叙事）",
        "composition_pose": "构图与姿态突出",
        "style_reference": "画风参考",
        "character_design": "角色设计",
        "scene_environment": "场景环境"
    }

    # 模型类型说明
    model_descriptions = {
        "flux": "FLUX - 中文自然语言（250-500字）",
        "sdxl": "SDXL - 英文标签（120-260词）",
        "cloud": "Cloud - 中文导演式（400-700字）"
    }

    print(f"\n📝 配置信息:")
    print(f"  - API Base URL: {API_CONFIG['base_url']}")
    print(f"  - LLM Model: {API_CONFIG['model']}")
    print(f"  - 图片路径: {IMAGE_PATH}")
    print(f"  - 任务类型: {TASK_TYPE} ({task_descriptions.get(TASK_TYPE, '未知')})")
    print(f"  - 目标模型: {MODEL_TYPE} ({model_descriptions.get(MODEL_TYPE, '未知')})")
    print(f"  - 输出语言: {LANGUAGE}")

    # 显示加载的 Skill 文件
    print(f"\n📚 将加载的 Skill 文件:")
    print(f"  - Core: skills/core/vision_core.{LANGUAGE}.md")
    print(f"  - Prompt: skills/prompt/{TASK_TYPE}/{MODEL_TYPE}.{LANGUAGE}.md")
    print(f"  （如果文件不存在，会自动回退到默认或旧版 skill.md）")

    # 创建插件实例
    plugin = PromptVisionPlugin()

    # 准备输入
    inputs = {
        'image_path': str(image_path),
        'llm_config_id': 'test-config',  # 占位符，会被覆盖
        'prompt_style': TASK_TYPE,  # 使用新的 task_type 参数名
        'model_type': MODEL_TYPE,
        'language': LANGUAGE
    }

    context = {
        'session_id': 'simple-test-session'
    }

    print(f"\n🚀 开始生成提示词...")
    print(f"⏳ 请稍候，正在调用 LLM API...\n")

    try:
        # 使用 monkey patch 覆盖配置获取函数
        original_get_config = config_module.get_llm_config_from_db
        config_module.get_llm_config_from_db = lambda config_id: API_CONFIG

        # 执行插件
        result = await plugin.execute(inputs, context)

        # 恢复原函数
        config_module.get_llm_config_from_db = original_get_config

        # 显示结果
        print("=" * 80)
        print("✅ 生成成功！")
        print("=" * 80)
        print(f"\n生成的提示词:\n")
        print(result['prompt'])
        print("\n" + "=" * 80)

        # 保存到文件
        output_file = Path(__file__).parent / "test_output.txt"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(f"Prompt Vision 测试结果（多 Skill 架构）\n")
            f.write(f"{'=' * 80}\n\n")
            f.write(f"配置信息:\n")
            f.write(f"  - API: {API_CONFIG['base_url']}\n")
            f.write(f"  - LLM Model: {API_CONFIG['model']}\n")
            f.write(f"  - 图片: {IMAGE_PATH}\n")
            f.write(f"  - 任务类型: {TASK_TYPE} ({task_descriptions.get(TASK_TYPE, '未知')})\n")
            f.write(f"  - 目标模型: {MODEL_TYPE} ({model_descriptions.get(MODEL_TYPE, '未知')})\n")
            f.write(f"  - 输出语言: {LANGUAGE}\n")
            f.write(f"\nSkill 文件:\n")
            f.write(f"  - Core: skills/core/vision_core.{LANGUAGE}.md\n")
            f.write(f"  - Prompt: skills/prompt/{TASK_TYPE}/{MODEL_TYPE}.{LANGUAGE}.md\n")
            f.write(f"\n{'=' * 80}\n\n")
            f.write(f"生成的提示词:\n\n")
            f.write(result['prompt'])
            f.write(f"\n\n{'=' * 80}\n")
            f.write(f"提示词长度: {len(result['prompt'])} 字符\n")

        print(f"\n💾 结果已保存到: {output_file}")
        print(f"\n📊 统计信息:")
        print(f"  - 提示词长度: {len(result['prompt'])} 字符")

        # 根据模型类型给出长度评估
        if MODEL_TYPE == "flux":
            expected = "250-500字"
            status = "✓" if 200 <= len(result['prompt']) <= 550 else "⚠"
        elif MODEL_TYPE == "cloud":
            expected = "400-700字"
            status = "✓" if 350 <= len(result['prompt']) <= 750 else "⚠"
        elif MODEL_TYPE == "sdxl":
            expected = "120-260词"
            status = "✓" if 100 <= len(result['prompt']) <= 300 else "⚠"
        else:
            expected = "未知"
            status = "?"

        print(f"  - 预期长度: {expected}")
        print(f"  - 长度评估: {status}")

    except Exception as e:
        print("=" * 80)
        print("❌ 生成失败！")
        print("=" * 80)
        print(f"\n错误信息: {str(e)}")
        print("\n请检查:")
        print("  1. API 配置是否正确")
        print("  2. 网络连接是否正常")
        print("  3. API Key 是否有效")
        print("  4. 图片路径是否正确")
        print("  5. Skill 文件是否存在（skills/core/ 和 skills/prompt/）")

        import traceback
        print("\n详细错误堆栈:")
        traceback.print_exc()


if __name__ == '__main__':
    # 运行测试
    asyncio.run(test_plugin())
