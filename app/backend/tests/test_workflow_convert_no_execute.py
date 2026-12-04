#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试工作流转换是否会触发执行

验证修复：转换后立即清空队列，防止意外执行
"""

import json
import urllib.request
import time

COMFYUI_URL = "http://127.0.0.1:8188"

# 简单的测试工作流（frontend 格式）
test_workflow = {
    "nodes": [
        {
            "id": 1,
            "type": "KSampler",
            "pos": [100, 100],
            "size": [300, 200],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [],
            "outputs": [],
            "properties": {},
            "widgets_values": [156680208700286, "fixed", 20, 8, "euler", "normal", 1]
        }
    ],
    "links": [],
    "groups": [],
    "config": {},
    "extra": {},
    "version": 0.4
}

def get_history_count():
    """获取执行历史数量"""
    try:
        req = urllib.request.Request(f"{COMFYUI_URL}/history")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return len(data)
    except Exception as e:
        print(f"❌ 获取历史记录失败: {e}")
        return -1

def test_convert_workflow():
    """测试工作流转换"""
    print("=" * 60)
    print("Test: Workflow conversion execution check")
    print("=" * 60)

    # 1. 记录转换前的状态
    print("\nBefore conversion:")
    before_history_count = get_history_count()
    print(f"   History count: {before_history_count}")

    # 2. 调用转换端点
    print("\nCalling /workflow/convert endpoint...")
    try:
        payload = json.dumps(test_workflow).encode('utf-8')
        req = urllib.request.Request(
            f"{COMFYUI_URL}/workflow/convert",
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )

        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
            print(f"   Conversion successful, returned {len(result)} nodes")
    except Exception as e:
        print(f"   Conversion failed: {e}")
        return

    # 3. 等待一小段时间，看是否有执行
    print("\nWaiting 2 seconds to check for execution...")
    time.sleep(2)

    # 4. 检查转换后的状态
    print("\nAfter conversion:")
    after_history_count = get_history_count()
    print(f"   History count: {after_history_count}")

    # 5. 判断结果
    print("\n" + "=" * 60)
    if after_history_count > before_history_count:
        print("FAILED: Workflow was executed!")
        print(f"   Execution count increased by: {after_history_count - before_history_count}")
    else:
        print("PASSED: Workflow was NOT executed")
    print("=" * 60)

if __name__ == "__main__":
    test_convert_workflow()
