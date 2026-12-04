#!/usr/bin/env python3
"""
测试 Nano-Banana-2 VLM API
"""

import os
import asyncio
import pytest
import httpx
import base64
from pathlib import Path

# API 配置
API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")
BASE_URL = "https://api.devdove.cc/v1"
MODEL_NAME = "Nano-Banana-2"

# 测试图片
LOCAL_IMAGE_PATH = os.environ.get("LPORT_TEST_VLM_IMAGE", "")

pytestmark = pytest.mark.skipif(
    not API_KEY or not LOCAL_IMAGE_PATH,
    reason="需要 LPORT_TEST_API_KEY 与 LPORT_TEST_VLM_IMAGE",
)


def encode_image_to_base64(image_path: str) -> str:
    """将本地图片编码为 base64"""
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')


async def test_vlm_with_base64():
    """测试使用 base64 编码的图片"""
    print("=" * 60)
    print("测试: 使用 base64 编码的本地图片")
    print("=" * 60)

    try:
        # 读取并编码图片
        print(f"[*] 读取图片: {LOCAL_IMAGE_PATH}")
        base64_image = encode_image_to_base64(LOCAL_IMAGE_PATH)
        print(f"[OK] 图片编码成功 (长度: {len(base64_image)} 字符)")

        async with httpx.AsyncClient(timeout=30.0) as client:
            payload = {
                "model": MODEL_NAME,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "请详细描述这张图片的内容，包括人物、场景、氛围等。用中文回答。"
                            },
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                "max_tokens": 500
            }

            print(f"\n[*] 发送请求到 API...")
            print(f"   URL: {BASE_URL}/chat/completions")
            print(f"   模型: {MODEL_NAME}")

            response = await client.post(
                f"{BASE_URL}/chat/completions",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {API_KEY}"
                },
                json=payload
            )

            print(f"\n[*] 响应状态: {response.status_code}")

            if response.status_code == 200:
                data = response.json()

                # 打印完整响应以便调试
                print(f"\n[DEBUG] 完整响应:")
                import json
                print(json.dumps(data, indent=2, ensure_ascii=False))

                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")

                print(f"\n[OK] 成功!")
                print(f"\n[VLM 描述]")
                print("-" * 60)
                if content:
                    print(content)
                else:
                    print("[WARNING] 返回内容为空")
                print("-" * 60)

                return True
            else:
                print(f"\n[ERROR] 失败!")
                print(f"响应内容: {response.text}")
                return False

    except FileNotFoundError:
        print(f"\n[ERROR] 图片文件不存在: {LOCAL_IMAGE_PATH}")
        return False
    except Exception as e:
        print(f"\n[ERROR] 失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    print("\n开始测试 Nano-Banana-2 VLM API\n")

    result = await test_vlm_with_base64()

    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)

    if result:
        print("[OK] VLM API 工作正常!")
    else:
        print("[ERROR] VLM API 测试失败，请检查:")
        print("   1. API Key 是否正确")
        print("   2. Base URL 是否正确")
        print("   3. 模型名称是否正确")
        print("   4. 图片路径是否存在")


if __name__ == "__main__":
    asyncio.run(main())
