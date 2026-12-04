"""
使用 requests 库测试 API
"""
import os
import json


def test_with_requests():
    """使用 requests 库测试"""
    try:
        import requests
    except ImportError:
        print("[INFO] requests library not installed, skipping")
        return

    API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")

    print("=" * 80)
    print("Testing with requests library")
    print("=" * 80)

    url = "https://api.vectorengine.ai/v1/images/generations"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }

    data = {
        "model": "gpt-image-2",
        "prompt": "a red apple",
        "n": 1,
        "size": "1024x1024",
        "quality": "low",
        "output_format": "jpeg"
    }

    print(f"URL: {url}")
    print(f"Data: {json.dumps(data, indent=2)}")
    print()

    try:
        print("[INFO] Sending request with 120s timeout...")
        response = requests.post(url, headers=headers, json=data, timeout=120)

        print(f"[SUCCESS] Status code: {response.status_code}")
        print(f"[INFO] Response headers: {dict(response.headers)}")
        print(f"[INFO] Response body:")
        print(response.text[:500])

        if response.status_code == 200:
            result = response.json()
            if 'data' in result and result['data']:
                print(f"\n[SUCCESS] Got {len(result['data'])} image(s)")

                # 下载图片
                if 'url' in result['data'][0]:
                    img_url = result['data'][0]['url']
                    print(f"[INFO] Downloading from: {img_url[:80]}...")

                    img_response = requests.get(img_url, timeout=30)

                    from pathlib import Path
                    from datetime import datetime

                    output_dir = Path(__file__).parent / "outputs"
                    output_dir.mkdir(exist_ok=True)

                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    output_path = output_dir / f"requests_test_{timestamp}.jpeg"

                    with open(output_path, "wb") as f:
                        f.write(img_response.content)

                    print(f"[SUCCESS] Image saved: {output_path}")
                    print(f"[INFO] Size: {len(img_response.content) / 1024:.2f} KB")
                    return True

        return False

    except requests.Timeout:
        print("[ERROR] Request timed out after 120s")
        return False
    except Exception as e:
        print(f"[ERROR] {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    result = test_with_requests()

    print("\n" + "=" * 80)
    if result:
        print("SUCCESS: API is working")
    else:
        print("FAILED: Check logs above")
    print("=" * 80)
