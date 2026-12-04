import os
import time

import pytest
from openai import OpenAI

# ================= 配置区 =================
API_KEY = os.environ.get("LPORT_TEST_API_KEY", "")  # 替换为代理商提供给你的 API Key
BASE_URL = "https://api.xxdlzs.top/v1"  # 替换为代理商的接口地址 (通常以 /v1 结尾)
MODEL_NAME = "claude-opus-4-7" # 替换为你想要测试的具体模型名称 (如 claude-3-sonnet-20240229)
# ==========================================

@pytest.mark.skipif(not API_KEY, reason="LPORT_TEST_API_KEY 未设置，跳过真实代理 LLM 连通性测试")
def test_proxy_llm():
    print(f"🔄 正在初始化客户端...")
    print(f"📍 目标地址: {BASE_URL}")
    print(f"🤖 测试模型: {MODEL_NAME}")
    
    # 初始化客户端，替换默认的 base_url
    client = OpenAI(
        api_key=API_KEY,
        base_url=BASE_URL,
        timeout=30.0 # 设置 30 秒超时，防止代理商接口卡死
    )

    try:
        start_time = time.time()
        
        # 发起聊天请求
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "你是一个有用的 AI 助手。"},
                {"role": "user", "content": "你好！这是一条连通性测试。请用一句简短的话证明你收到了这条消息，并告诉我你的模型版本。"}
            ],
            max_tokens=150,
            temperature=0.7
        )
        
        end_time = time.time()
        cost_time = end_time - start_time

        # 打印测试结果
        print("\n✅ 测试成功！代理商接口工作正常。")
        print(f"⏱️ 响应时间: {cost_time:.2f} 秒")
        print("-" * 40)
        print(f"💬 模型回复:\n{response.choices[0].message.content}")
        print("-" * 40)
        print(f"📊 Token 消耗: Prompt {response.usage.prompt_tokens}, Completion {response.usage.completion_tokens}, Total {response.usage.total_tokens}")

    except Exception as e:
        print("\n❌ 测试失败！")
        print(f"错误详情: {str(e)}")
        print("💡 排查建议:")
        print("1. 检查 BASE_URL 是否正确 (有些代理商不需要加 /v1，有些必须加)")
        print("2. 检查 API_KEY 是否有效或欠费")
        print("3. 检查代理商是否支持该 MODEL_NAME")
        print("4. 检查你的网络是否能直连该代理商的域名")

if __name__ == "__main__":
    test_proxy_llm()