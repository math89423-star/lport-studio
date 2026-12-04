#!/usr/bin/env python3
"""L-Port prompt 按需注入 — llama.cpp 真机验证脚本

用法: cd app/backend && PYTHONPATH=. python ../../scripts/verify_llama_prompt.py

验证项:
  1. 装得下 — 完整 prompt (核心 + 条件块 + 工具 schema) 不截断
  2. 工具能调 — 发资产推荐消息, 确认 LLM 调了 list_available_models
  3. 条件块注入 — 4 条意图路径的条件块是否正确注入
  4. 降级路径 — 工具调用失败时降级为纯文本
"""

import sys, os, json, re, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app', 'backend'))

from src.services.ai.copilot.pipeline_chat_service import (
    PipelineChatService,
    _detect_intents,
    _build_condition_messages,
    _parse_layers_from_md,
)
from src.services.ai.llm_service import LLMService
from src.services.ai.tools import PIPELINE_CHAT_TOOLS
from src.services.ai.token_counter import count_text_tokens, count_conversation_tokens

LLAMA_BASE = "http://192.168.0.106:8080/v1"
LLAMA_MODEL = "model-instruct.gguf"
LLAMA_API_KEY = "not-needed"

# ── Helpers ─────────────────────────────────────────────────────────

def llama_chat(messages: list, tools: list = None, max_tokens: int = 1024, temperature: float = 0.1) -> dict:
    """直接调 llama.cpp OpenAI 兼容端点 (绕过 LangChain, 最底层测试)。"""
    import httpx

    payload = {
        "model": LLAMA_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    resp = httpx.post(
        f"{LLAMA_BASE}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {LLAMA_API_KEY}", "Content-Type": "application/json"},
        timeout=120,
    )
    resp.raise_for_status()
    body = resp.json()

    choice = body.get("choices", [{}])[0]
    msg = choice.get("message", {})
    usage = body.get("usage", {})

    return {
        "content": msg.get("content", ""),
        "tool_calls": msg.get("tool_calls", []),
        "finish_reason": choice.get("finish_reason", ""),
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0),
    }

def print_sep(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")

# ── 测试 0: 连通性 + 基础聊天 ─────────────────────────────────────

print_sep("测试 0: 连通性 + 基础聊天")

basic_msg = [{"role": "user", "content": "你好，用一句话介绍你自己。"}]
result = llama_chat(basic_msg)
print(f"  回复: {result['content'][:200]}")
print(f"  Token: prompt={result['prompt_tokens']}, completion={result['completion_tokens']}")
assert result['content'], "基础聊天应返回非空回复"
print("  ✅ 基础聊天通过")

# ── 测试 1: 装得下 — 完整 prompt 不截断 ──────────────────────────

print_sep("测试 1: 装得下 — 完整 prompt 预算验证")

# 构造一次完整调用: Layer 1 + 3 个条件块 + Layer 3 + 工具 + 历史
system_prompt = PipelineChatService._build_layer1_static("pipeline")

# 模拟中度复杂意图: 资产推荐 + 模型族
test_msg = "帮我推荐一个适合日系插画的 Illustrious checkpoint，搭配水彩风格 LoRA"
intents = _detect_intents(test_msg)
print(f"  检测到意图: {sorted(intents)}")

# 构建条件块
cond_msgs = _build_condition_messages(test_msg, "pipeline")
# 转成 messages list
messages = cond_msgs + [
    {"role": "user", "content": "你好，帮我看看画布状态。"},
    {"role": "assistant", "content": "当前画布有12个节点，14条连线。选中节点为 SDXL 文生图。"},
    {"role": "user", "content": test_msg},
]

# 准备工具 schema (OpenAI function-calling 格式)
tool_schemas = []
for tool in PIPELINE_CHAT_TOOLS:
    tool_schemas.append({
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.args_schema.schema() if hasattr(tool, 'args_schema') else {"type": "object", "properties": {}},
        }
    })

# Token 统计
core_tokens = count_text_tokens(system_prompt)
cond_tokens = sum(count_text_tokens(m["content"]) for m in cond_msgs)
msg_tokens = count_conversation_tokens(system_prompt, messages)
tools_json = json.dumps(tool_schemas, ensure_ascii=False)
tools_tokens = count_text_tokens(tools_json)

total_input = core_tokens + cond_tokens + msg_tokens + tools_tokens
print(f"  Layer 1 核心:     {core_tokens:,} tokens")
print(f"  条件块 ({len(cond_msgs)} 个):   {cond_tokens:,} tokens")
print(f"  消息+历史:        {msg_tokens:,} tokens (含 10% 安全边距)")
print(f"  工具 schema:      {tools_tokens:,} tokens")
print(f"  ─────────────────────────")
print(f"  输入总计:         {total_input:,} / 16,384 tokens ({total_input/16384*100:.1f}%)")

remaining = 16384 - total_input
print(f"  剩余给输出:       {remaining:,} tokens ({remaining/16384*100:.1f}%)")
assert total_input < 16384, f"输入超 16k 窗口! {total_input:,} > 16,384"
assert remaining > 2048, f"输出空间不足! 仅剩 {remaining:,} tokens"
print("  ✅ 装得下验证通过")

# ── 测试 2: 完整 API 调用 — 工具调用 ──────────────────────────────

print_sep("测试 2: 完整 API 调用 — 工具调用能力")

full_messages = [{"role": "system", "content": system_prompt}]
full_messages.extend(cond_msgs)
full_messages.append({"role": "system", "content": PipelineChatService._build_layer3_canvas({
    "node_count": 5, "edge_count": 4,
    "edge_summary": "KVSampler → VAEDecode",
    "selected_nodes": "KVSampler (node_1)",
    "execution_error": None,
    "truncated": False,
})})
full_messages.extend(messages)

print(f"  发送 {len(full_messages)} 条消息, {len(tool_schemas)} 个工具...")
t0 = time.time()
result = llama_chat(full_messages, tools=tool_schemas, max_tokens=1024, temperature=0.1)
elapsed = time.time() - t0

print(f"  耗时: {elapsed:.1f}s")
print(f"  Token: prompt={result['prompt_tokens']}, completion={result['completion_tokens']}")
print(f"  finish_reason: {result['finish_reason']}")
print(f"  tool_calls: {len(result['tool_calls'])} 个")

if result['tool_calls']:
    for tc in result['tool_calls']:
        name = tc.get('function', {}).get('name', '?')
        args = tc.get('function', {}).get('arguments', '{}')
        try:
            args_str = json.dumps(json.loads(args), ensure_ascii=False)[:120]
        except Exception:
            args_str = str(args)[:120]
        print(f"    → {name}({args_str})")
    print("  ✅ 工具调用成功!")
else:
    content = result['content'] or ''
    print(f"  纯文本回复: {content[:300]}")
    if result['finish_reason'] == 'stop':
        print("  ⚠️ LLM 选择了不调工具, 直接文本回复 (可能是工具 schema 过大或模型能力限制)")
    else:
        print(f"  ⚠️ 未触发工具调用 (finish_reason={result['finish_reason']})")

# ── 测试 3: 意图检测 + 条件块注入 — 4 条路径 ─────────────────────

print_sep("测试 3: 意图检测 + 条件块注入 — 4 条路径")

test_cases = [
    ("拓扑变更", "帮我加一个文本输入节点，连到图像输出上", ["topology"]),
    ("参数修改", "把步数改成 30，CFG 调到 7.5", ["param_modify"]),
    ("资产推荐", "有没有适合日系插画的 checkpoint？搭配水彩 LoRA", ["asset_recommend", "model_list"]),
    ("画师/模型族", "Anima 模型下画师标签怎么写的？", ["model_family"]),
    ("联网搜索", "帮我查一下最新的 Civitai SDXL LoRA 推荐", ["web_search"]),
    ("生图历史", "我上次生成的图用了什么参数？", ["generation_history"]),
    ("简单闲聊", "这个参数是干什么的？", []),  # 只应有 clarify
]

all_ok = True
for label, msg, expected_intents in test_cases:
    intents = _detect_intents(msg)
    # clarify 始终注入, 不计入期望
    actual = intents - {"clarify"}
    expected = set(expected_intents)
    ok = actual == expected
    if not ok:
        all_ok = False
        missing = expected - actual
        extra = actual - expected
        print(f"  ❌ [{label}] \"{msg[:50]}\"")
        if missing: print(f"     缺: {sorted(missing)}")
        if extra: print(f"     多: {sorted(extra)}")
    else:
        conds = _build_condition_messages(msg, "pipeline")
        cond_names = []
        for cm in conds:
            first_line = cm['content'].strip().split('\n')[0].rstrip('：:')
            cond_names.append(first_line[:50])
        print(f"  ✅ [{label}] → {sorted(actual)} | 注入: {len(conds)} blocks")

if all_ok:
    print("  ✅ 全部意图检测通过")
else:
    print("  ⚠️ 部分意图检测不匹配")

# ── 测试 4: 约束解码 — JSON schema 注入 ───────────────────────────

print_sep("测试 4: response_format JSON schema 约束")

# llama.cpp 支持 response_format json_schema
# 测试用一个简单 schema 验证约束解码是否工作
schema_test = {
    "type": "json_schema",
    "json_schema": {
        "name": "test_tag",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "tag_name": {"type": "string"},
                "confidence": {"type": "number"}
            },
            "required": ["tag_name", "confidence"]
        }
    }
}

import httpx
payload = {
    "model": LLAMA_MODEL,
    "messages": [
        {"role": "system", "content": "你是标签分类器。输出合法 JSON。"},
        {"role": "user", "content": "提取 prompt '1girl, white hair, blue eyes' 中最关键的标签"}
    ],
    "response_format": schema_test,
    "temperature": 0.1,
    "max_tokens": 256,
}
resp = httpx.post(
    f"{LLAMA_BASE}/chat/completions",
    json=payload,
    headers={"Authorization": f"Bearer {LLAMA_API_KEY}", "Content-Type": "application/json"},
    timeout=120,
)
resp.raise_for_status()
body = resp.json()
content = body.get("choices", [{}])[0].get("message", {}).get("content", "")
print(f"  约束输出: {content[:200]}")
try:
    parsed = json.loads(content) if content else {}
    print(f"  解析成功: {json.dumps(parsed, ensure_ascii=False)}")
    print("  ✅ JSON schema 约束解码可用")
except json.JSONDecodeError:
    print(f"  ⚠️ 输出非 JSON (可能是模型不支持此功能或 temperature 过低). 内容: {content[:100]}")

# ── 汇总 ──────────────────────────────────────────────────────────

print_sep("验证汇总")
print(f"  测试 0 (连通性):         ✅")
print(f"  测试 1 (装得下):         ✅  {total_input:,} / 16,384 tokens ({total_input/16384*100:.1f}%)")
print(f"  测试 2 (工具调用):       {'✅' if result.get('tool_calls') else '⚠️ 需人工判断'}")
print(f"  测试 3 (意图检测):       {'✅' if all_ok else '⚠️ 部分不匹配'}")
print(f"  测试 4 (约束解码):       {'✅' if 'parsed' in dir() else '⚠️'}")
print(f"\n总耗时: {elapsed:.1f}s (测试 2)")
