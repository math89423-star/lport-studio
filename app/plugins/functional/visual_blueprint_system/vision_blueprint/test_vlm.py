"""VLM 直连测试脚本 — 输入图片 + LLM 配置，输出模型对图片的描述。

用法:
  # 方式 A: 直接传 API 参数
  python test_vlm.py --image D:/path/to/img.jpg \
    --api-key sk-xxx --base-url https://api.openai.com --model gpt-4o

  # 方式 B: 从 JSON 配置文件读取
  python test_vlm.py --image D:/path/to/img.jpg --config llm_config.json

  # 方式 C: 使用数据库中的 LLM 配置（需要 Flask app context）
  python test_vlm.py --image D:/path/to/img.jpg --llm-config-id 1

  # 可选: --skill 加载 vision_core skill 复现管线同等 prompt
  python test_vlm.py --image D:/path/to/img.jpg --llm-config-id 2 --skill --resize

  # 可选: --resize 启用压缩, --max-tokens 控制输出长度
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

# 确保 visual_blueprint_system / functional 在 sys.path 中（用于 ssl_utils / common / vision_blueprint 导入）
_vbs_dir = Path(__file__).parent.parent  # visual_blueprint_system/
if str(_vbs_dir) not in sys.path:
    sys.path.insert(0, str(_vbs_dir))
_func_dir = Path(__file__).parent.parent.parent  # functional/
if str(_func_dir) not in sys.path:
    sys.path.insert(0, str(_func_dir))

from vision_blueprint.core.image_processor import ImageProcessor  # noqa: E402
from common.llm.llm_client import LLMClient  # noqa: E402
from vision_blueprint.core.skill_loader import SkillLoader  # noqa: E402


def load_skill_prompt(task_mode: str = "general", language: str = "zh",
                      allow_style_abstraction: bool = True) -> str:
    """加载 vision_core skill 并构造与管线完全相同的 system_prompt。"""
    loader = SkillLoader()
    skill_content = loader.load_skill("vision_core", language)
    if skill_content is None:
        print("❌ vision_core.zh.md skill 文件未找到")
        sys.exit(1)

    system_prompt = skill_content.replace("{task_mode}", task_mode).replace(
        "{language}", language
    )
    if allow_style_abstraction:
        system_prompt += "\n\n## 风格描述策略\n你可以对画风进行概括性描述（如\"日系二次元\"、\"写实油画\"），无需逐像素展开。"
    else:
        system_prompt += "\n\n## 风格描述策略\n请对画风进行精确、具体的描述，避免使用概括性术语。详细列出线稿风格、上色方式、阴影处理、材质表现等。"

    return system_prompt


def load_config_from_db(config_id: str) -> dict:
    """从数据库加载 LLM 配置。"""
    llm_client = LLMClient()
    return llm_client.get_llm_config_from_db(config_id)


def load_config_from_file(path: str) -> dict:
    """从 JSON 文件加载 LLM 配置。"""
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return {
        "api_key": cfg["api_key"],
        "base_url": cfg["base_url"],
        "model": cfg["model"],
    }


def print_image_info(image_path: str, enable_resize: bool):
    """打印图片信息。"""
    from PIL import Image
    import os

    size_bytes = os.path.getsize(image_path)
    with Image.open(image_path) as im:
        w, h = im.size
    import base64
    with open(image_path, "rb") as f:
        raw = f.read()
    b64_len = len(base64.b64encode(raw))

    print(f"  文件大小: {size_bytes / 1024:.0f} KB ({size_bytes / 1024 / 1024:.1f} MB)")
    print(f"  图片尺寸: {w} × {h} px")
    print(f"  Base64:   {b64_len / 1024:.0f} KB ({b64_len / 1024 / 1024:.1f} MB)")
    if enable_resize:
        from PIL import Image
        processor = ImageProcessor()
        resized, new_mime = processor.normalize_image_payload(raw, "image/jpeg", True)
        resized_b64 = base64.b64encode(resized)
        with Image.open(__import__('io').BytesIO(resized)) as rim:
            rw, rh = rim.size
        print(f"  压缩后:   {len(resized) / 1024:.0f} KB, {rw}×{rh} px")
        print(f"  Base64:   {len(resized_b64) / 1024:.0f} KB")
    print()


async def main():
    parser = argparse.ArgumentParser(description="VLM 直连测试")
    parser.add_argument("--image", required=True, help="图片路径")
    parser.add_argument("--api-key", help="API Key")
    parser.add_argument("--base-url", help="API Base URL")
    parser.add_argument("--model", help="模型名称")
    parser.add_argument("--config", help="JSON 配置文件路径")
    parser.add_argument("--llm-config-id", help="数据库中的 LLM 配置 ID")
    parser.add_argument("--resize", action="store_true", help="启用图片压缩")
    parser.add_argument("--skill", action="store_true", help="加载 vision_core skill，复现管线同等 system_prompt")
    parser.add_argument("--task-mode", default="general", help="任务模式 (需 --skill)")
    parser.add_argument("--language", default="zh", help="输出语言 (需 --skill)")
    parser.add_argument("--no-style-abstraction", action="store_true", help="禁用审美概括 (需 --skill)")
    parser.add_argument("--max-tokens", type=int, default=1200, help="最大输出 token (默认 1200)")
    parser.add_argument("--prompt", default="请详细描述这张图片的内容。", help="用户提示词")
    args = parser.parse_args()

    # ---- 解析 LLM 配置 ----
    if args.config:
        llm_config = load_config_from_file(args.config)
        print(f"📋 配置来源: {args.config}")
    elif args.llm_config_id:
        llm_config = load_config_from_db(args.llm_config_id)
        print(f"📋 配置来源: DB (id={args.llm_config_id})")
    elif args.api_key and args.base_url and args.model:
        llm_config = {
            "api_key": args.api_key,
            "base_url": args.base_url,
            "model": args.model,
        }
        print(f"📋 配置来源: CLI 参数")
    else:
        print("❌ 请提供 LLM 配置: --api-key/--base-url/--model 或 --config 或 --llm-config-id")
        sys.exit(1)

    print(f"  API:  {llm_config['base_url']}")
    print(f"  Model: {llm_config['model']}")
    print()

    # ---- 图片信息 ----
    print(f"🖼️  图片: {args.image}")
    print_image_info(args.image, args.resize)

    # ---- 编码图片 ----
    processor = ImageProcessor()
    t0 = time.time()
    image_base64, image_mime = processor.encode_image(args.image, enable_resize=args.resize)
    encode_time = time.time() - t0
    print(f"⏱️  编码耗时: {encode_time:.1f}s | base64 长度: {len(image_base64) / 1024:.0f} KB")
    print()

    # ---- 调用 VLM ----
    client = LLMClient()

    if args.skill:
        system_prompt = load_skill_prompt(
            task_mode=args.task_mode,
            language=args.language,
            allow_style_abstraction=not args.no_style_abstraction,
        )
        user_prompt = args.prompt if args.prompt != parser.get_default("prompt") else (
            "请分析这张图片，按 skill 要求输出完整 JSON（必须是纯 json 格式，不要 markdown 代码块）。"
            if args.language == "zh" else
            "Analyze this image and output the complete JSON as specified. Must be pure json format, no markdown fences."
        )
        print(f"📜 Skill 已加载 | system_prompt: {len(system_prompt)} 字符 (~{len(system_prompt)//3} tokens)")
    else:
        system_prompt = "你是一个图片分析助手。请仔细观察图片并用中文详细描述。"
        user_prompt = args.prompt

    print(f"🚀 调用 VLM (max_tokens={args.max_tokens})...")
    t0 = time.time()
    try:
        result, trunc_info = await client.call_api(
            llm_config=llm_config,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            image_base64=image_base64,
            image_mime=image_mime,
            requested_max_tokens=args.max_tokens,
        )
        elapsed = time.time() - t0
        print(f"✅ 成功 | 耗时: {elapsed:.1f}s | 响应长度: {len(result)} 字符")
        if trunc_info:
            print(f"⚠️  输出被截断 (cause={trunc_info['cause']}): {trunc_info['hint']}")
        print()
        print("=" * 60)
        print("📝 模型输出:")
        print("=" * 60)
        print(result)
        print("=" * 60)
    except Exception as e:
        elapsed = time.time() - t0
        print(f"❌ 失败 | 耗时: {elapsed:.1f}s")
        print(f"   错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
