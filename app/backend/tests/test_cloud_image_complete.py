"""
VectorEngine gpt-image-2 完整测试脚本

根据官方文档完善的测试脚本，支持所有参数
"""

import os
import http.client
import json
import base64
from pathlib import Path
from datetime import datetime

import pytest

# API 配置
API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")
MODEL = "gpt-image-2"

# 这是对外部云端出图 API 的手动验收脚本（签名里的 prompt 是业务参数不是 fixture），
# 默认不参与 pytest 收集。
pytestmark = pytest.mark.skipif(
    not API_KEY,
    reason="需要 LPORT_TEST_API_KEY 与外网，默认跳过",
)

def test_image_generation(
    prompt: str,
    size: str = "1024x1024",
    quality: str = "medium",
    format: str = "png",
    n: int = 1
):
    """
    测试图像生成

    Args:
        prompt: 图像描述文本（最大 1000 字符）
        size: 图片尺寸，可选值：
            - 1024x1024 (正方形)
            - 1536x1024 (横版)
            - 1024x1536 (竖版)
            - 2048x2048 (2K正方形)
            - 2048x1152 (2K横版)
            - 3840x2160 (4K横版)
            - 2160x3840 (4K竖版)
            - auto (默认)
        quality: 画质，可选值：low, medium, high, auto
        format: 图片格式，可选值：png, jpeg, webp
        n: 生成数量（1-10）
    """
    print("=" * 60)
    print(f"测试图像生成")
    print("=" * 60)
    print(f"Prompt: {prompt}")
    print(f"Size: {size}")
    print(f"Quality: {quality}")
    print(f"Format: {format}")
    print(f"Count: {n}")
    print()

    conn = http.client.HTTPSConnection("api.vectorengine.ai")

    payload = json.dumps({
        "model": MODEL,
        "prompt": prompt,
        "n": n,
        "size": size,
        "quality": quality,
        "format": format
    })

    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

    try:
        print("[INFO] 发送请求...")
        conn.request("POST", "/v1/images/generations", payload, headers)
        res = conn.getresponse()
        data = res.read()

        print(f"[INFO] 状态码: {res.status}")

        if res.status == 200:
            result = json.loads(data.decode("utf-8"))
            print(f"[SUCCESS] 请求成功！")
            print(f"[INFO] 响应数据:")
            print(json.dumps(result, indent=2, ensure_ascii=False))

            # 保存图片
            if "data" in result:
                for i, image_data in enumerate(result["data"]):
                    save_image(image_data, i, format)

            return True
        else:
            print(f"[ERROR] 请求失败")
            print(f"[ERROR] 响应: {data.decode('utf-8')}")
            return False

    except Exception as e:
        print(f"[ERROR] 异常: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

def save_image(image_data, index, format):
    """保存图片"""
    try:
        if "url" in image_data:
            url = image_data["url"]
            print(f"\n[INFO] 图片 {index + 1} URL: {url}")

            # 下载图片
            import urllib.request
            response = urllib.request.urlopen(url)
            img_bytes = response.read()

            output_dir = Path(__file__).resolve().parent
            output_dir.mkdir(exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = output_dir / f"test_image_{timestamp}_{index}.{format}"

            with open(output_path, "wb") as f:
                f.write(img_bytes)

            print(f"[SUCCESS] 图片已保存: {output_path}")
            print(f"[INFO] 图片大小: {len(img_bytes)} bytes")

        elif "b64_json" in image_data:
            b64_data = image_data["b64_json"]
            img_bytes = base64.b64decode(b64_data)

            output_dir = Path(__file__).resolve().parent
            output_dir.mkdir(exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = output_dir / f"test_image_{timestamp}_{index}.{format}"

            with open(output_path, "wb") as f:
                f.write(img_bytes)

            print(f"[SUCCESS] 图片已保存: {output_path}")
            print(f"[INFO] 图片大小: {len(img_bytes)} bytes")

    except Exception as e:
        print(f"[ERROR] 保存图片失败: {e}")

if __name__ == "__main__":
    print("\nVectorEngine gpt-image-2 完整测试\n")

    # 测试 1: 基础测试（低画质，快速）
    test_image_generation(
        prompt="a cute cat sitting on a chair",
        size="1024x1024",
        quality="low",
        format="jpeg",
        n=1
    )

    print("\n")

    # 测试 2: 高画质测试
    # test_image_generation(
    #     prompt="a beautiful landscape with mountains and lake at sunset",
    #     size="1536x1024",
    #     quality="high",
    #     format="png",
    #     n=1
    # )

    print("\n" + "=" * 60)
    print("[RESULT] 测试完成")
    print("=" * 60)
