# test_t2m_task.py
"""
测试 SDXL T2M 工作流任务提交

用法:
    python test_t2m_task.py
"""
import os
import requests
import json
import time
import sys

# L-Port 后端地址
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:5000")

def test_t2m_workflow():
    print("🧪 测试 SDXL T2M 工作流任务提交...\n")

    # 1. 获取 SDXL T2M 模板
    print("📋 获取工作流模板...")
    response = requests.get(f"{BACKEND_URL}/api/templates")

    if response.status_code != 200:
        print(f"❌ 获取模板失败: {response.status_code}")
        return

    templates = response.json().get("data", [])
    t2m_template = None

    for template in templates:
        if "SDXL 文生图核心流程" in template.get("name", ""):
            t2m_template = template
            break

    if not t2m_template:
        print("❌ 未找到 SDXL 文生图核心流程模板")
        return

    print(f"✅ 找到模板: {t2m_template['name']}")
    print(f"   ID: {t2m_template['id']}")

    # 2. 准备任务参数
    task_params = {
        "template_id": t2m_template["id"],
        "params": {
            "seed_1": 42,
            "steps_1": 20,
            "cfg_1": 7.0,
            "width_23": 512,
            "height_23": 512,
            "prompt_20": "a cute cat, masterpiece, best quality",
            "prompt_22": "lowres, bad quality",
            "checkpoint_9": "novaAnimeXL_ilV160.safetensors"
        }
    }

    print(f"\n📝 任务参数:")
    for key, value in task_params["params"].items():
        print(f"   {key}: {value}")

    # 3. 提交任务
    print(f"\n🚀 提交任务到 L-Port...")
    response = requests.post(
        f"{BACKEND_URL}/api/generate/template",
        json=task_params,
        headers={"Content-Type": "application/json"}
    )

    if response.status_code not in [200, 201]:
        print(f"❌ 任务提交失败: {response.status_code}")
        print(f"   响应: {response.text}")
        return

    result = response.json()
    task_id = result.get("data", {}).get("task_id") or result.get("data", {}).get("id")

    if not task_id:
        print(f"❌ 未获取到 task_id")
        print(f"   响应: {json.dumps(result, indent=2, ensure_ascii=False)}")
        return

    print(f"✅ 任务已提交")
    print(f"   Task ID: {task_id}")

    # 4. 轮询任务状态
    print(f"\n⏳ 等待任务执行...")
    max_wait = 120  # 最多等待 2 分钟
    start_time = time.time()

    while time.time() - start_time < max_wait:
        response = requests.get(f"{BACKEND_URL}/api/generate/task/{task_id}/status")

        if response.status_code != 200:
            print(f"❌ 查询任务状态失败: {response.status_code}")
            break

        task_status = response.json().get("data", {})
        status = task_status.get("status")

        print(f"   状态: {status}")

        if status == "completed":
            print(f"\n✅ 任务执行成功！")
            print(f"   输出图片: {task_status.get('output_images', [])}")
            break
        elif status == "failed":
            print(f"\n❌ 任务执行失败")
            print(f"   错误: {task_status.get('error_message')}")
            break

        time.sleep(3)
    else:
        print(f"\n⏰ 任务超时（{max_wait}秒）")

if __name__ == "__main__":
    test_t2m_workflow()
