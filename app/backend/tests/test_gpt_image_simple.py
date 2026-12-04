"""
简化版 GPT-Image API 测试
用于快速诊断 API 调用问题
"""
import os
import json
import http.client
import time
from pathlib import Path
from datetime import datetime


def test_api_simple():
    """简单的 API 测试，带详细日志"""

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")
    HOST = "api.vectorengine.ai"

    print("=" * 80)
    print("Simple GPT-Image API Test")
    print("=" * 80)
    print(f"Host: {HOST}")
    print(f"API Key: {API_KEY[:20]}...")
    print()

    # 构建请求
    request_body = {
        "model": "gpt-image-2",
        "prompt": "a red apple",
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "jpeg"
    }

    print("[STEP 1] Request body:")
    print(json.dumps(request_body, indent=2))
    print()

    # 创建连接
    print("[STEP 2] Creating HTTPS connection...")
    conn = http.client.HTTPSConnection(HOST, timeout=30)
    print("[SUCCESS] Connection created")
    print()

    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

    print("[STEP 3] Sending POST request to /v1/images/generations...")
    start_time = time.time()

    try:
        body = json.dumps(request_body).encode('utf-8')
        conn.request("POST", "/v1/images/generations", body, headers)
        print("[SUCCESS] Request sent")
        print()

        print("[STEP 4] Waiting for response (timeout: 30s)...")
        res = conn.getresponse()
        elapsed = time.time() - start_time

        print(f"[SUCCESS] Response received in {elapsed:.2f}s")
        print(f"[INFO] HTTP Status: {res.status}")
        print(f"[INFO] Headers: {dict(res.headers)}")
        print()

        print("[STEP 5] Reading response body...")
        data = res.read()
        print(f"[SUCCESS] Body read, size: {len(data)} bytes")
        print()

        if res.status != 200:
            print("[ERROR] Non-200 status code!")
            print("Response body:")
            print(data.decode('utf-8', errors='replace'))
            return False

        print("[STEP 6] Parsing JSON response...")
        result = json.loads(data.decode('utf-8'))
        print("[SUCCESS] JSON parsed")
        print()

        print("[RESULT] Full response:")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print()

        # 检查数据结构
        if 'data' not in result:
            print("[ERROR] No 'data' field in response")
            return False

        images = result['data']
        print(f"[INFO] Found {len(images)} image(s)")

        for i, img in enumerate(images):
            print(f"\n[IMAGE {i+1}]")
            if 'url' in img:
                print(f"  URL: {img['url']}")
            if 'b64_json' in img:
                print(f"  b64_json: {len(img['b64_json'])} chars")
            if 'revised_prompt' in img:
                print(f"  Revised prompt: {img['revised_prompt']}")

        # 保存图片
        if images and 'url' in images[0]:
            print("\n[STEP 7] Downloading image from URL...")
            url = images[0]['url']

            import urllib.request
            img_response = urllib.request.urlopen(url, timeout=30)
            img_bytes = img_response.read()

            output_dir = Path(__file__).parent / "outputs"
            output_dir.mkdir(exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = output_dir / f"simple_test_{timestamp}.jpeg"

            with open(output_path, "wb") as f:
                f.write(img_bytes)

            print(f"[SUCCESS] Image saved: {output_path}")
            print(f"[INFO] Image size: {len(img_bytes) / 1024:.2f} KB")

        print("\n" + "=" * 80)
        print("[FINAL] Test PASSED")
        print("=" * 80)
        return True

    except http.client.HTTPException as e:
        print(f"[ERROR] HTTP Exception: {e}")
        import traceback
        traceback.print_exc()
        return False
    except Exception as e:
        elapsed = time.time() - start_time
        print(f"[ERROR] Exception after {elapsed:.2f}s: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()
        print("\n[INFO] Connection closed")


if __name__ == "__main__":
    test_api_simple()
