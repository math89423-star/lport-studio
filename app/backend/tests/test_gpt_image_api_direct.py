"""
GPT-Image API 直接测试脚本

用于验证 OpenAI/VectorEngine gpt-image API 是否正常工作。
不依赖任何业务逻辑，直接调用 API 并保存图片到 outputs 目录。
"""
import os
import json
import http.client
import urllib.parse
import base64
import time
from pathlib import Path
from datetime import datetime


class GptImageAPITester:
    """GPT-Image API 测试器"""

    def __init__(self, api_key: str, base_url: str = "https://api.vectorengine.ai"):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.output_dir = Path(__file__).parent / "outputs"
        self.output_dir.mkdir(exist_ok=True)

    def test_text_to_image(
        self,
        prompt: str,
        model: str = "gpt-image-2",
        size: str = "1024x1024",
        quality: str = "medium",
        output_format: str = "png",
        n: int = 1
    ) -> bool:
        """
        测试文生图 API

        Args:
            prompt: 图像描述
            model: 模型名称
            size: 图片尺寸 (1024x1024, 1536x1024, 1024x1536, 2048x2048, etc.)
            quality: 画质 (low, medium, high, auto)
            output_format: 输出格式 (png, jpeg, webp)
            n: 生成数量

        Returns:
            是否成功
        """
        print("=" * 80)
        print(f"[TEST] Text-to-Image API")
        print("=" * 80)
        print(f"Prompt: {prompt}")
        print(f"Model: {model}")
        print(f"Size: {size}")
        print(f"Quality: {quality}")
        print(f"Format: {output_format}")
        print(f"Count: {n}")
        print()

        # 解析 URL
        parsed = urllib.parse.urlparse(self.base_url)
        host = parsed.hostname
        port = parsed.port

        # 创建连接
        if parsed.scheme == 'https':
            conn = http.client.HTTPSConnection(host, port, timeout=600)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=600)

        # 构建请求体
        request_body = {
            "model": model,
            "prompt": prompt,
            "n": n,
            "size": size,
            "quality": quality,
            "output_format": output_format
        }

        headers = {
            'Accept': 'application/json',
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }

        try:
            print(f"[INFO] Sending request to {self.base_url}/v1/images/generations ...")
            start_time = time.time()

            body = json.dumps(request_body).encode('utf-8')
            conn.request("POST", "/v1/images/generations", body, headers)

            print(f"[INFO] Waiting for response...")
            res = conn.getresponse()
            data = res.read()

            elapsed = time.time() - start_time
            print(f"[INFO] Response time: {elapsed:.2f} seconds")
            print(f"[INFO] HTTP status: {res.status}")

            if res.status != 200:
                error_text = data.decode('utf-8', errors='replace')
                print(f"[ERROR] API returned error:")
                print(error_text)
                return False

            # 解析响应
            result = json.loads(data.decode('utf-8'))
            print(f"[SUCCESS] API request successful!")
            print(f"[INFO] Response data structure:")
            print(json.dumps(result, indent=2, ensure_ascii=False))

            # 保存图片
            images_data = result.get('data', [])
            if not images_data:
                print(f"[WARNING] No image data in response")
                return False

            print(f"\n[INFO] Saving images (total: {len(images_data)})...")
            for i, item in enumerate(images_data):
                success = self._save_image(item, i, output_format)
                if not success:
                    print(f"[WARNING] Failed to save image {i+1}")

            return True

        except Exception as e:
            print(f"❌ 异常: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            conn.close()

    def _save_image(self, image_data: dict, index: int, format: str) -> bool:
        """保存单张图片"""
        try:
            img_bytes = None

            # 尝试从 b64_json 获取
            if 'b64_json' in image_data:
                print(f"  [INFO] Image {index+1}: Decoding from b64_json...")
                img_bytes = base64.b64decode(image_data['b64_json'])

            # 尝试从 url 下载
            elif 'url' in image_data:
                url = image_data['url']
                print(f"  [INFO] Image {index+1}: Downloading from URL...")
                print(f"     URL: {url}")

                import urllib.request
                response = urllib.request.urlopen(url, timeout=60)
                img_bytes = response.read()

            else:
                print(f"  [WARNING] Image {index+1}: No data source (neither url nor b64_json)")
                return False

            if not img_bytes:
                print(f"  [WARNING] Image {index+1}: Empty data")
                return False

            # 保存到文件
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"gpt_image_{timestamp}_{index}.{format}"
            output_path = self.output_dir / filename

            with open(output_path, "wb") as f:
                f.write(img_bytes)

            file_size_kb = len(img_bytes) / 1024
            print(f"  [SUCCESS] Image {index+1} saved: {output_path}")
            print(f"     Size: {file_size_kb:.2f} KB")

            return True

        except Exception as e:
            print(f"  [ERROR] Failed to save image {index+1}: {e}")
            import traceback
            traceback.print_exc()
            return False


def main():
    """主测试函数"""
    print("\n" + "=" * 80)
    print("GPT-Image API Direct Test")
    print("=" * 80)
    print()

    # 配置 API 密钥和基础 URL
    # 请根据实际情况修改
    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")
    BASE_URL = "https://api.vectorengine.ai"

    tester = GptImageAPITester(api_key=API_KEY, base_url=BASE_URL)

    # 测试 1: 快速测试 (低画质，小尺寸)
    print("\n[TEST 1] Quick test (low quality)")
    success1 = tester.test_text_to_image(
        prompt="a cute cat sitting on a chair",
        model="gpt-image-2",
        size="1024x1024",
        quality="low",
        output_format="jpeg",
        n=1
    )

    if not success1:
        print("\n[FAILED] Quick test failed, stopping further tests")
        return

    print("\n" + "=" * 80)
    print("[SUCCESS] Quick test passed!")
    print("=" * 80)

    # 测试 2: 标准测试 (中等画质，1024x1024)
    print("\n[TEST 2] Standard test (medium quality, 1024x1024)")
    success2 = tester.test_text_to_image(
        prompt="a beautiful landscape with mountains and lake at sunset",
        model="gpt-image-2",
        size="1024x1024",
        quality="medium",
        output_format="png",
        n=1
    )

    if success2:
        print("\n[SUCCESS] Standard test passed!")
    else:
        print("\n[WARNING] Standard test failed")

    # 总结
    print("\n" + "=" * 80)
    print("Test Summary")
    print("=" * 80)
    print(f"Quick test (low quality): {'PASS' if success1 else 'FAIL'}")
    print(f"Standard test (medium quality): {'PASS' if success2 else 'FAIL'}")
    print(f"\nImages saved to: {tester.output_dir.absolute()}")
    print("=" * 80)


if __name__ == "__main__":
    main()
