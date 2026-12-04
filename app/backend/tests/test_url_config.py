"""
测试正确的 URL 配置
"""
import os
import http.client
import json
import time

import pytest

# 对外部第三方 API 的手动诊断脚本（单请求最长 120s），默认不参与 CI。
pytestmark = pytest.mark.skipif(
    not os.environ.get("LPORT_TEST_API_KEY"),
    reason="需要 LPORT_TEST_API_KEY 与外网，默认跳过",
)


def test_with_correct_url():
    """使用正确的 URL 测试"""

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    # 正确的配置
    BASE_URL_CORRECT = "https://api.vectorengine.ai"
    ENDPOINT = "/v1/images/generations"

    print("=" * 80)
    print("Testing with CORRECT URL")
    print("=" * 80)
    print(f"Base URL: {BASE_URL_CORRECT}")
    print(f"Endpoint: {ENDPOINT}")
    print(f"Full URL: {BASE_URL_CORRECT}{ENDPOINT}")
    print()

    conn = http.client.HTTPSConnection("api.vectorengine.ai", timeout=120)

    request_body = {
        "model": "gpt-image-2",
        "prompt": "a red apple",
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "jpeg"
    }

    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

    try:
        print("[INFO] Sending request...")
        start = time.time()

        body = json.dumps(request_body).encode('utf-8')
        conn.request("POST", ENDPOINT, body, headers)

        print("[INFO] Waiting for response...")
        res = conn.getresponse()
        elapsed = time.time() - start

        print(f"[SUCCESS] Response received in {elapsed:.2f}s")
        print(f"[INFO] Status: {res.status}")

        data = res.read()

        if res.status == 200:
            result = json.loads(data.decode('utf-8'))
            print("[SUCCESS] API call successful!")
            print(f"[INFO] Response keys: {list(result.keys())}")

            if 'data' in result and result['data']:
                print(f"[INFO] Number of images: {len(result['data'])}")
                if 'url' in result['data'][0]:
                    print(f"[INFO] Image URL: {result['data'][0]['url'][:80]}...")

                    # 下载并保存图片
                    print("\n[INFO] Downloading image...")
                    import urllib.request
                    from pathlib import Path
                    from datetime import datetime

                    img_response = urllib.request.urlopen(result['data'][0]['url'], timeout=30)
                    img_bytes = img_response.read()

                    output_dir = Path(__file__).parent / "outputs"
                    output_dir.mkdir(exist_ok=True)

                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    output_path = output_dir / f"correct_url_test_{timestamp}.jpeg"

                    with open(output_path, "wb") as f:
                        f.write(img_bytes)

                    print(f"[SUCCESS] Image saved: {output_path}")
                    print(f"[INFO] Image size: {len(img_bytes) / 1024:.2f} KB")

            return True
        else:
            print(f"[ERROR] HTTP {res.status}")
            print("Response:", data.decode('utf-8', errors='replace'))
            return False

    except TimeoutError:
        print("[ERROR] Request timed out")
        return False
    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()


def test_with_wrong_url():
    """使用错误的 URL 测试（重复 /v1）"""

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    # 错误的配置（你当前的配置）
    BASE_URL_WRONG = "https://api.vectorengine.ai/v1"
    ENDPOINT = "/v1/images/generations"

    print("\n" + "=" * 80)
    print("Testing with WRONG URL (current config)")
    print("=" * 80)
    print(f"Base URL: {BASE_URL_WRONG}")
    print(f"Endpoint: {ENDPOINT}")
    print(f"Full URL: {BASE_URL_WRONG}{ENDPOINT}")
    print("(Notice the duplicate /v1)")
    print()

    conn = http.client.HTTPSConnection("api.vectorengine.ai", timeout=30)

    request_body = {
        "model": "gpt-image-2",
        "prompt": "a red apple",
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "jpeg"
    }

    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

    try:
        print("[INFO] Sending request...")
        start = time.time()

        body = json.dumps(request_body).encode('utf-8')
        # 使用错误的路径
        conn.request("POST", "/v1/v1/images/generations", body, headers)

        print("[INFO] Waiting for response...")
        res = conn.getresponse()
        elapsed = time.time() - start

        print(f"[INFO] Response received in {elapsed:.2f}s")
        print(f"[INFO] Status: {res.status}")

        data = res.read()
        print("Response:", data.decode('utf-8', errors='replace')[:200])

        return res.status == 200

    except TimeoutError:
        print("[ERROR] Request timed out (as expected with wrong URL)")
        return False
    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    print("\n" + "=" * 80)
    print("URL Configuration Test")
    print("=" * 80)

    # 先测试错误的 URL
    wrong_result = test_with_wrong_url()

    # 再测试正确的 URL
    correct_result = test_with_correct_url()

    print("\n" + "=" * 80)
    print("Test Summary")
    print("=" * 80)
    print(f"Wrong URL (with /v1/v1): {'PASS' if wrong_result else 'FAIL (expected)'}")
    print(f"Correct URL (with /v1): {'PASS' if correct_result else 'FAIL'}")
    print("=" * 80)

    if correct_result:
        print("\n[SOLUTION] Update your base_url in database to:")
        print("  https://api.vectorengine.ai")
        print("  (remove the /v1 suffix)")
