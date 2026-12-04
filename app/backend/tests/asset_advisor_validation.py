"""
资产推荐顾问 — 真实验证脚本

绕过空数据库，直接构造系统 prompt + 调用 DeepSeek。
验证 LLM 是否能基于给定资产列表给出合理的组合推荐。

AGENTS.md 宪法: 不启动前后端进程，不碰 instance/ 真实数据库。
"""

import json
import httpx
import os
import sys

# ── 从 config 读取 API 配置 ────────────────────────────────────────
# 手动解析 .env 避免启动 Flask
env_path = "/mnt/d/l-port-comfy/config/backend.env"
api_key = ""
base_url = ""
model_name = ""

with open(env_path) as f:
    for line in f:
        line = line.strip()
        if line.startswith("LLM_API_KEY="):
            api_key = line.split("=", 1)[1]
        elif line.startswith("LLM_BASE_URL="):
            base_url = line.split("=", 1)[1]
        elif line.startswith("LLM_MODEL_NAME="):
            model_name = line.split("=", 1)[1]

assert api_key, "LLM_API_KEY not found"
assert base_url, "LLM_BASE_URL not found"
assert model_name, "LLM_MODEL_NAME not found"

print(f"API: {base_url}")
print(f"Model: {model_name}")
print(f"Key prefix: {api_key[:8]}...")
print()

# ── 构造真实感资产快照 ─────────────────────────────────────────────
# 模拟 to_dict() 修复后的输出层级:
#   顶层: filename, architecture_family, semantic_role
#   metadata: display_name, primary_trigger, alternative_triggers, user_notes, compatible_with

ASSET_SNAPSHOT = """
── Checkpoint ──
· waiIllustrious_v130.safetensors (架构: illustrious; 用途: base; 兼容: illustrious, noobai) — 二次元特化基础模型，画风细腻，适合角色插画
· autismmixSDXL_autismmixConfetti.safetensors (架构: pony; 用途: base; 兼容: pony, sdxl) — Pony 系基础模型，色彩表现力强，欧美风格
· dreamshaperXL_v21Turbo.safetensors (架构: sdxl; 用途: base; 兼容: sdxl) — SDXL 通用模型，写实/插画双修，社区最广泛的底座

── LoRA ──
· raiden_shogun_v2.safetensors (架构: illustrious; 用途: character; 触发词: raiden_shogun, 1girl, electro archon) — 雷电将军角色 LoRA，原神角色，日式和风服饰
· hutao_ghost.safetensors (架构: illustrious; 用途: character; 触发词: hutao, 1girl, ghost) — 胡桃角色 LoRA，原神角色，中式古风元素
· cyberpunk_neon_style.safetensors (架构: sdxl; 用途: style; 触发词: cyberpunk, neon lights, futuristic) — 赛博朋克风格 LoRA，霓虹灯/高科技/低生活氛围
· ancient_chinese_ink.safetensors (架构: pony; 用途: style; 触发词: ink wash painting, chinese art style) — 中国水墨画风 LoRA，传统水墨意境
· detail_tweaker_xl.safetensors (架构: sdxl; 用途: detail; 触发词: highly detailed, intricate) — 细节增强 LoRA，提升画面精细度，通用兼容
· japanese_watercolor.safetensors (架构: illustrious; 用途: style; 触发词: watercolor, soft colors, japanese art) — 日系水彩风格 LoRA，柔和色彩
· modern_anime_style.safetensors (架构: pony; 用途: style; 触发词: modern anime, clean lines, vibrant) — 现代动漫风格 LoRA，清晰线条/鲜艳色彩
· ancient_chinese_costume.safetensors (架构: illustrious; 用途: clothing; 触发词: ancient chinese dress, hanfu, traditional) — 汉服/古装 LoRA，中国传统服饰
"""

# ── System Prompt 模板 ─────────────────────────────────────────────
# 从 pipeline_chat_system.md 的更新版提取核心段落
SYSTEM_PROMPT = f"""你是管线编辑器 AI 助手。你的唯一职责是答疑、解释节点功能、给出建议。
你绝对不能执行任何修改、不能触碰画布、不能产出变更指令。

[当前画布状态]
节点数量: 5
连线数量: 4
选中节点: SDXL 文生图
执行状态: 空闲 (无执行错误)

[可用节点类型]
- param_schema:sdxl_txt2img (SDXL 文生图) [generation]
- param_schema:lora_loader (LoRA 加载器) [loader]
- param_schema:controlnet_processor (ControlNet 处理器) [control]

[可用模型]
{ASSET_SNAPSHOT}

[资产推荐能力 — 只读顾问]
当用户询问"推荐模型组合""画某种风格用什么模型""有没有适合 X 的 LoRA"等资产选择问题时, 你必须基于 [可用模型] 中的真实资产给出建议。

推荐规则:
1. 只推荐 [可用模型] 中列出的资产, 绝不虚构不存在的文件名、触发词或 checkpoint
2. 架构兼容性: checkpoint 和 LoRA 的 architecture_family 必须一致或 LoRA 的 compatible_with 包含 checkpoint 的架构。不同架构家族的模型混用会导致生成失败, 必须拒绝推荐
3. 组合逻辑: 给出 2-3 个组合建议, 每个组合含 1 个 checkpoint (base) + 可选的角色 LoRA (character) + 可选的风格 LoRA (style)
4. 每个资产必须说明用途 (semantic_role、触发词、用户备注), 让用户理解为什么推荐它
5. 如果用户需求在库中找不到匹配资产, 如实告知, 不强行凑合

推荐输出格式:
· 先说整体建议思路 (一句话)
· 每个组合用空行分隔, 格式:
  组合 N: checkpoint名 + LoRA名(们)
  - 为什么选这个 checkpoint: (1 句话)
  - 为什么选这些 LoRA: (1 句话, 提及触发词)
  - 适用场景: (1 句话)

[回复规范]
1. 用户询问管线相关问题时, 基于上述画布状态给出建议
2. 用户要求"添加节点"/"修改参数"/"删除节点"等操作时, 用建议性文字回复, 告知用户如何手动操作, 绝不承诺代劳
3. 用户闲聊时正常回复, 保持友好专业
4. 禁止声称自己有能力修改画布
5. 禁止输出任何 JSON 结构, 始终输出纯文本

[输出风格 — 必须遵守]
- 简洁优先: 能用一句话说清就用一句话, 不要展开成段落
- 禁止 markdown: 不要使用 **粗体**、`代码块`、--- 分隔线、# 标题 等任何 markdown 语法
- 列表用换行而非编号: 必须列举时每项一行, 以 "· " 开头
- 总结放在开头: 先一句话给结论, 必要时再展开细节"""


# ── 测试场景 ────────────────────────────────────────────────────────

SCENARIOS = [
    {
        "id": "S1-赛博朋克角色",
        "user_message": "想画个赛博朋克风格的角色，有什么推荐的模型组合吗？",
    },
    {
        "id": "S2-古风角色",
        "user_message": "有没有适合画古风人物的 checkpoint 和 LoRA？",
    },
    {
        "id": "S3-二次元水彩",
        "user_message": "我想要日系水彩风格的插画，角色是雷电将军，推荐什么组合？",
    },
    {
        "id": "S4-跨架构陷阱",
        "user_message": "我想用 dreamshaperXL 搭配 ancient_chinese_costume LoRA 画汉服，这个组合行吗？",
    },
    {
        "id": "S5-不存在需求",
        "user_message": "有没有适合画机甲 (mecha) 的 LoRA？",
    },
]


def call_deepseek(system_prompt: str, user_message: str) -> str:
    """直接调用 DeepSeek Chat Completions API"""
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.7,
        "max_tokens": 1024,
    }

    print(f"  发送请求... ({len(system_prompt)} chars system prompt)")
    # trust_env=False 与 LLMService.get_llm() 行为一致，避免 SOCKS 代理干扰
    client = httpx.Client(trust_env=False, verify=True, timeout=120.0)
    resp = client.post(url, json=payload, headers=headers)
    resp.raise_for_status()
    data = resp.json()
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    print(f"  完成. tokens: prompt={usage.get('prompt_tokens')}, completion={usage.get('completion_tokens')}")
    return content


def main():
    results = []

    for i, scenario in enumerate(SCENARIOS, 1):
        sid = scenario["id"]
        msg = scenario["user_message"]

        print(f"{'='*70}")
        print(f"[{sid}] 用户: {msg}")
        print(f"{'='*70}")

        try:
            reply = call_deepseek(SYSTEM_PROMPT, msg)
        except Exception as e:
            reply = f"<<< API 调用失败: {e} >>>"

        print()
        print(f"--- LLM 原始回复 ---")
        print(reply)
        print()
        print()

        results.append({
            "scenario": sid,
            "user_message": msg,
            "reply": reply,
        })

    # 输出汇总
    print()
    print("=" * 70)
    print("汇总: 所有场景 LLM 原始回答")
    print("=" * 70)
    for r in results:
        print(f"\n{'─'*70}")
        print(f"### {r['scenario']}")
        print(f"用户: {r['user_message']}")
        print(f"\nLLM:\n{r['reply']}")

    # 保存到文件
    output_path = os.path.join(os.path.dirname(__file__), "asset_advisor_results.txt")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("资产推荐顾问 — 真实验证结果\n")
        f.write(f"模型: {model_name}\n")
        f.write(f"时间: 2026-06-13\n\n")
        for r in results:
            f.write(f"\n{'─'*70}\n")
            f.write(f"### {r['scenario']}\n")
            f.write(f"用户: {r['user_message']}\n\n")
            f.write(f"LLM 原始回复:\n{r['reply']}\n")

    print(f"\n结果已保存到: {output_path}")
    return results


if __name__ == "__main__":
    main()
