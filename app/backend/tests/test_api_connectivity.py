"""
测试 API 连通性和认证
"""
import os
import http.client
import json

import pytest

# 这是对外部第三方 API 的连通性探针（单个用例最长 120s），默认不参与 CI。
pytestmark = pytest.mark.skipif(
    not os.environ.get("LPORT_TEST_API_KEY"),
    reason="需要 LPORT_TEST_API_KEY 与外网，默认跳过（本地可用 LPORT_TEST_API_KEY 显式启用）",
)


def test_api_connectivity():
    """测试基本连通性"""
    print("=" * 80)
    print("API Connectivity Test")
    print("=" * 80)

    HOST = "api.vectorengine.ai"
    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    print(f"\n[TEST 1] Testing HTTPS connection to {HOST}...")
    try:
        conn = http.client.HTTPSConnection(HOST, timeout=10)
        print("[SUCCESS] Connection established")
        conn.close()
    except Exception as e:
        print(f"[FAILED] Connection failed: {e}")
        return False

    print(f"\n[TEST 2] Testing API endpoint with minimal request...")
    print("Using a very simple prompt to minimize processing time")

    conn = http.client.HTTPSConnection(HOST, timeout=120)

    # 最小化请求
    request_body = {
        "model": "gpt-image-2",
        "prompt": "cat",  # 极简 prompt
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
        print(f"Request: {json.dumps(request_body)}")
        print("Sending request...")

        body = json.dumps(request_body).encode('utf-8')
        conn.request("POST", "/v1/images/generations", body, headers)

        print("Waiting for response (timeout: 120s)...")
        import time
        start = time.time()

        res = conn.getresponse()
        elapsed = time.time() - start

        print(f"\n[SUCCESS] Got response in {elapsed:.2f}s")
        print(f"Status: {res.status}")

        data = res.read()

        if res.status == 401:
            print("\n[ERROR] 401 Unauthorized - API Key is invalid or expired")
            print("Response:", data.decode('utf-8', errors='replace'))
            return False
        elif res.status == 429:
            print("\n[ERROR] 429 Too Many Requests - Rate limit exceeded")
            print("Response:", data.decode('utf-8', errors='replace'))
            return False
        elif res.status != 200:
            print(f"\n[ERROR] HTTP {res.status}")
            print("Response:", data.decode('utf-8', errors='replace'))
            return False

        result = json.loads(data.decode('utf-8'))
        print("\n[SUCCESS] API is working!")
        print(f"Response structure: {list(result.keys())}")

        if 'data' in result and result['data']:
            print(f"Number of images: {len(result['data'])}")
            if 'url' in result['data'][0]:
                print(f"Image URL: {result['data'][0]['url'][:80]}...")

        return True

    except TimeoutError as e:
        print(f"\n[TIMEOUT] Request timed out after 120s")
        print("This suggests the API server is not responding")
        return False
    except Exception as e:
        print(f"\n[ERROR] {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()


def test_alternative_endpoint():
    """测试是否有其他可用的端点"""
    print("\n" + "=" * 80)
    print("Testing Alternative Endpoints")
    print("=" * 80)

    endpoints = [
        ("api.vectorengine.ai", "/v1/images/generations"),
        ("api.openai.com", "/v1/images/generations"),
    ]

    for host, path in endpoints:
        print(f"\n[TEST] {host}{path}")
        try:
            conn = http.client.HTTPSConnection(host, timeout=5)
            conn.request("GET", path, headers={'Accept': 'application/json'})
            res = conn.getresponse()
            print(f"  Status: {res.status}")
            conn.close()
        except Exception as e:
            print(f"  Error: {e}")


if __name__ == "__main__":
    success = test_api_connectivity()
    test_alternative_endpoint()

    print("\n" + "=" * 80)
    if success:
        print("RESULT: API is accessible and working")
    else:
        print("RESULT: API test failed - check logs above")
    print("=" * 80)
