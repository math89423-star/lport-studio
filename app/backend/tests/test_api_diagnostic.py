"""
最终诊断脚本 - 测试 API Key 和服务状态
"""
import os
import http.client
import json


def test_api_key_validity():
    """测试 API Key 是否有效"""

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    print("=" * 80)
    print("API Key Validity Test")
    print("=" * 80)
    print(f"API Key: {API_KEY[:30]}...")
    print()

    # 测试 1: 尝试访问 models 端点（如果存在）
    print("[TEST 1] Trying to list models...")
    conn = http.client.HTTPSConnection("api.vectorengine.ai", timeout=10)

    headers = {
        'Authorization': f'Bearer {API_KEY}',
        'Accept': 'application/json'
    }

    try:
        conn.request("GET", "/v1/models", headers=headers)
        res = conn.getresponse()
        data = res.read()

        print(f"Status: {res.status}")
        print(f"Response: {data.decode('utf-8', errors='replace')[:300]}")

        if res.status == 401:
            print("\n[CRITICAL] API Key is INVALID or EXPIRED!")
            print("Please check your API key and update it in the database.")
            return False
        elif res.status == 403:
            print("\n[WARNING] API Key is valid but access is forbidden")

    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

    # 测试 2: 使用错误的 API Key
    print("\n[TEST 2] Testing with invalid API key (should fail quickly)...")
    conn = http.client.HTTPSConnection("api.vectorengine.ai", timeout=10)

    bad_headers = {
        'Authorization': 'Bearer sk-invalid-key-12345',
        'Accept': 'application/json',
        'Content-Type': 'application/json'
    }

    request_body = {
        "model": "gpt-image-2",
        "prompt": "test",
        "n": 1,
        "size": "1024x1024",
        "quality": "low"
    }

    try:
        body = json.dumps(request_body).encode('utf-8')
        conn.request("POST", "/v1/images/generations", body, bad_headers)
        res = conn.getresponse()
        data = res.read()

        print(f"Status with bad key: {res.status}")
        print(f"Response: {data.decode('utf-8', errors='replace')[:200]}")

        if res.status == 401:
            print("[INFO] Bad key correctly rejected with 401")

    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

    # 测试 3: 检查是否是网络问题
    print("\n[TEST 3] Testing basic connectivity...")
    try:
        import socket
        sock = socket.create_connection(("api.vectorengine.ai", 443), timeout=5)
        print("[SUCCESS] Can connect to api.vectorengine.ai:443")
        sock.close()
    except Exception as e:
        print(f"[ERROR] Cannot connect: {e}")
        return False

    return True


def test_minimal_request():
    """最小化请求测试"""

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    print("\n" + "=" * 80)
    print("Minimal Request Test (10s timeout)")
    print("=" * 80)

    conn = http.client.HTTPSConnection("api.vectorengine.ai", timeout=10)

    # 最小化的请求体
    request_body = {
        "model": "gpt-image-2",
        "prompt": "cat"
    }

    headers = {
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

    try:
        print(f"Request: {json.dumps(request_body)}")
        print("Sending...")

        body = json.dumps(request_body).encode('utf-8')
        conn.request("POST", "/v1/images/generations", body, headers)

        print("Waiting for response (10s timeout)...")
        res = conn.getresponse()
        data = res.read()

        print(f"Status: {res.status}")
        print(f"Response: {data.decode('utf-8', errors='replace')[:300]}")

        return res.status == 200

    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        return False
    finally:
        conn.close()


if __name__ == "__main__":
    print("\n" + "=" * 80)
    print("VectorEngine API Diagnostic")
    print("=" * 80)
    print()

    key_valid = test_api_key_validity()
    minimal_works = test_minimal_request()

    print("\n" + "=" * 80)
    print("Diagnostic Summary")
    print("=" * 80)
    print(f"API Key appears valid: {key_valid}")
    print(f"Minimal request works: {minimal_works}")
    print()

    if not key_valid:
        print("[ACTION REQUIRED] Update your API key in the database")
    elif not minimal_works:
        print("[ISSUE] API key seems valid but requests timeout")
        print("Possible causes:")
        print("  1. VectorEngine service is down or overloaded")
        print("  2. Your IP is rate-limited or blocked")
        print("  3. Network/firewall issue")
        print("  4. The API endpoint has changed")
        print()
        print("Recommendations:")
        print("  - Contact VectorEngine support")
        print("  - Try from a different network")
        print("  - Check VectorEngine status page")

    print("=" * 80)
