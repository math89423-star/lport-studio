#!/usr/bin/env python3
"""测量三层 prompt + 工具定义的 token 预算分布。

用法: cd app/backend && PYTHONPATH=. python ../../scripts/measure_prompt_tokens.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app', 'backend'))

import tiktoken
import re
import json
from typing import Dict

encoding = tiktoken.encoding_for_model("gpt-4")  # cl100k_base

def tk(text: str) -> int:
    return len(encoding.encode(text))

# ── 1. 读取 .md 模板, 按锚点切分 ──
PROMPT_DIR = os.path.join(
    os.path.dirname(__file__), '..', 'app', 'backend', 'src', 'services', 'ai', 'copilot', 'prompts'
)

def parse_md(filename: str) -> Dict[str, str]:
    with open(os.path.join(PROMPT_DIR, filename), 'r', encoding='utf-8') as f:
        content = f.read()

    anchor_re = re.compile(r'<!-- LAYER:(\d) [^-]+-->')
    matches = list(anchor_re.finditer(content))

    layers = {}
    for i, match in enumerate(matches):
        layer_num = match.group(1)
        start = match.end()
        end = matches[i+1].start() if i+1 < len(matches) else len(content)
        layers[layer_num] = content[start:end].strip()
    return layers

print("=" * 80)
print("Pipeline Chat System Prompt — Token Budget Distribution")
print("=" * 80)

pl_layers = parse_md("pipeline_chat_system.md")

# Layer 1: static spec (no placeholders)
pl_l1_raw = pl_layers["1"]
pl_l1_tokens = tk(pl_l1_raw)
print(f"\n## Layer 1 — Static Specification (pipeline)")
print(f"   Raw template tokens: {pl_l1_tokens:,}")
print(f"   Lines: {len(pl_l1_raw.split(chr(10)))}")
print(f"   Characters: {len(pl_l1_raw):,}")

# Layer 2: semi-stable (model list placeholder)
pl_l2_raw = pl_layers["2"]
pl_l2_template_tokens = tk(pl_l2_raw)
print(f"\n## Layer 2 — Session-level (pipeline)")
print(f"   Template (without models): {pl_l2_template_tokens:,} tokens")
print(f"   Lines: {len(pl_l2_raw.split(chr(10)))}")

# Layer 3: per-turn dynamic
pl_l3_raw = pl_layers["3"]
pl_l3_template_tokens = tk(pl_l3_raw)
print(f"\n## Layer 3 — Per-turn Dynamic (pipeline)")
print(f"   Template (without dynamic values): {pl_l3_template_tokens:,} tokens")
print(f"   Lines: {len(pl_l3_raw.split(chr(10)))}")

# ── 2. Creative Chat System ──
print("\n" + "=" * 80)
print("Creative Chat System Prompt — Token Budget Distribution")
print("=" * 80)

cr_layers = parse_md("creative_chat_system.md")

cr_l1_raw = cr_layers["1"]
cr_l1_tokens = tk(cr_l1_raw)
print(f"\n## Layer 1 — Static Specification (creative)")
print(f"   Raw template tokens: {cr_l1_tokens:,}")
print(f"   Lines: {len(cr_l1_raw.split(chr(10)))}")

cr_l2_raw = cr_layers["2"]
cr_l2_template_tokens = tk(cr_l2_raw)
print(f"\n## Layer 2 — Session-level (creative)")
print(f"   Template (without models+templates): {cr_l2_template_tokens:,} tokens")

cr_l3_raw = cr_layers["3"]
cr_l3_template_tokens = tk(cr_l3_raw)
print(f"\n## Layer 3 — Per-turn Dynamic (creative)")
print(f"   Template (without dynamic values): {cr_l3_template_tokens:,} tokens")

# ── 3. 测量动态内容的最坏情况 ──
print("\n" + "=" * 80)
print("Dynamic Content — Worst-case Estimates")
print("=" * 80)

# Instance status (typical)
typical_instance = """── ComfyUI 实例 ──
· my-comfyui-gpu — 在线 (ComfyUI: running | 队列: 0 | 显存: 3584/8192MB)
── LLM 实例 ──
· local-8B (本地) — 激活中 · 模型: qwen3-vl-8b · http://localhost:8080
· deepseek-cloud (云端) — 激活中 · 模型: deepseek-chat"""
print(f"\n   Instance status (typical 2-instance): ~{tk(typical_instance):,} tokens")

# Model list (worst case: ~20 models with full metadata)
sample_model_list = """── Checkpoint ──
· anima_v3.safetensors (架构: Anima; 用途: base model; 兼容: SDXL) — 主力创作模型 — 📍 实例: my-comfyui-gpu
· sdxl_base.safetensors (架构: SDXL; 用途: base model) — SDXL 基础模型 — 📍 实例: my-comfyui-gpu
· illustrious_v1.safetensors (架构: Illustrious; 用途: base model) — 📍 实例: my-comfyui-gpu
· noobai_v2.safetensors (架构: NoobAI; 用途: base model) — 📍 实例: my-comfyui-gpu
· flux_dev.safetensors (架构: Flux; 用途: base model) — 📍 实例: my-comfyui-gpu

── LoRA ──
· anime_style_v2.safetensors (用途: style; 触发词: anime_style, illustration; 兼容: SDXL, Illustrious) — 日系风格 LoRA — 📍 实例: my-comfyui-gpu
· watercolor_v1.safetensors (用途: style; 触发词: watercolor_painting; 兼容: SDXL, Pony) — 📍 实例: my-comfyui-gpu
· oil_paint_v3.safetensors (用途: style; 触发词: oil_painting, impasto; 兼容: SDXL) — 📍 实例: my-comfyui-gpu
· cyberpunk_v2.safetensors (用途: style; 触发词: cyberpunk, neon; 兼容: SDXL, Illustrious) — 📍 实例: my-comfyui-gpu
· lineart_v1.safetensors (用途: style; 触发词: lineart, monochrome; 兼容: SDXL, Anima) — 📍 实例: my-comfyui-gpu
· portrait_detail_v3.safetensors (用途: style; 触发词: detailed_face, portrait; 兼容: SDXL, Illustrious, NoobAI) — 📍 实例: my-comfyui-gpu
· character_miku_v2.safetensors (用途: character; 触发词: hatsune_miku, miku; 兼容: SDXL, Pony) — 📍 实例: my-comfyui-gpu
· character_rem_v1.safetensors (用途: character; 触发词: rem_re_zero; 兼容: SDXL) — 📍 实例: my-comfyui-gpu
· character_asuka_v1.safetensors (用途: character; 触发词: asuka_langley; 兼容: SDXL) — 📍 实例: my-comfyui-gpu
· bg_cityscape_v1.safetensors (用途: background; 触发词: cityscape, urban; 兼容: SDXL, Illustrious) — 📍 实例: my-comfyui-gpu"""
print(f"   Model list (5 ckpt + 10 LoRA): ~{tk(sample_model_list):,} tokens")

# Node types (typical)
sample_node_types = """- param_schema:abc123 (SDXL 文生图) [generation]
- param_schema:def456 (Flux 文生图) [generation]
- param_schema:ghi789 (图像超分) [postprocess]
- text_input (文本输入) [io]
- image_output (图像输出) [io]
- visual_blueprint_intent (意图理解) [pipeline]
- visual_blueprint_critic (蓝图审查) [pipeline]
- pipeline_reviewer (管线审查) [pipeline]
- param_schema:jkl012 (GPT-Image 生成) [generation]
- param_schema:mno345 (VectorEngine 生成) [generation]
- mask_editor (遮罩编辑) [postprocess]"""
print(f"   Node types (typical 11 nodes): ~{tk(sample_node_types):,} tokens")

# Canvas state (typical medium complexity)
typical_canvas = """[当前画布状态] (以下为前端上报的快照, 仅用于理解上下文)
节点数量: 12
连线数量: 14
连线详情:
  SDXL 文生图 (abc123) → 图像超分 (ghi789)
  文本输入 (text_1) → SDXL 文生图 (abc123)
  ...

选中节点: SDXL 文生图 (abc123)
执行状态: 空闲 (无执行错误)
"""
print(f"   Canvas state (12 nodes): ~{tk(typical_canvas):,} tokens")

# Memory summary (typical)
typical_memory = """[会话记忆摘要]
用户在讨论日系插画风格的参数优化。
已确认选择 Illustrious 架构。
历史话题:
- 用户: "推荐适合日系插画的 checkpoint"
- 助手: "推荐 illustrious_v1.safetensors，架构匹配..."
- 用户: "帮我调整步数和 CFG"
- 助手: "建议 steps=30, cfg=7.5..."
- 用户: "加上一个水彩风格的 LoRA"
- 助手: "推荐 watercolor_v1.safetensors..."
已确认事实:
- 架构: Illustrious
- 风格: 日系插画 (Illustration) + 水彩风格
- 角色: hatsune_miku"""
print(f"   Memory summary (typical): ~{tk(typical_memory):,} tokens")

# ── 4. 工具定义 token 开销 ──
print("\n" + "=" * 80)
print("Tool Definitions — Token Overhead")
print("=" * 80)

# Simulate LangChain bind_tools → OpenAI function format
tool_schemas = []

# web_search
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "联网搜索最新资料、模型信息、社区实践。用于本地工具覆盖不到的查询。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词，用英文"}
            },
            "required": ["query"]
        }
    }
})

# search_danbooru_tags
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "search_danbooru_tags",
        "description": "搜索 Danbooru 标签。输入中文概念，返回匹配的英文标签候选。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "中文概念或关键词"}
            },
            "required": ["query"]
        }
    }
})

# verify_tag
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "verify_tag",
        "description": "确认英文标签是否真实存在于 Danbooru 词库。",
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {"type": "string", "description": "英文标签名"}
            },
            "required": ["tag"]
        }
    }
})

# lookup_tag_info
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "lookup_tag_info",
        "description": "查询已知标签的详细信息（中文释义/分类/使用量）。",
        "parameters": {
            "type": "object",
            "properties": {
                "tag": {"type": "string", "description": "英文标签名"}
            },
            "required": ["tag"]
        }
    }
})

# search_artists
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "search_artists",
        "description": "搜索 Anima 画师库，查找画师候选。输入风格/关键词，返回匹配画师列表。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "风格描述或画师关键词"}
            },
            "required": ["query"]
        }
    }
})

# get_artist_info
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "get_artist_info",
        "description": "查询指定画师的详细信息（token/风格描述/风险/代表作品）。",
        "parameters": {
            "type": "object",
            "properties": {
                "artist_name": {"type": "string", "description": "画师名"}
            },
            "required": ["artist_name"]
        }
    }
})

# lookup_character
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "lookup_character",
        "description": "查询角色信息：罗马音/prompt_token/外观描述/游戏属性/Danbooru标签+热度。多源级联（精选库+gchar 11游戏+Danbooru标签索引 7371角色）。",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "角色名（中文/日文/英文均可）"}
            },
            "required": ["name"]
        }
    }
})

# search_franchise
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "search_franchise",
        "description": "查询 IP 系列/作品信息。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "系列/作品名"}
            },
            "required": ["query"]
        }
    }
})

# query_generation_history
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "query_generation_history",
        "description": "查询用户生图历史记录。默认返回最近10条，可按关键词搜索、仅收藏。每条含 task_id/display_name/prompt/negative_prompt/param_keys/param_snippet/template_name/checkpoint_name/status/engine_type/image_url/is_favorite/execution_time_ms/created_at。",
        "parameters": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "搜索关键词（可选）"},
                "favorite_only": {"type": "boolean", "description": "仅收藏（可选）"},
                "limit": {"type": "integer", "description": "返回条数，默认 10"}
            }
        }
    }
})

# list_available_models
tool_schemas.append({
    "type": "function",
    "function": {
        "name": "list_available_models",
        "description": "获取资产库中当前已录入元数据的 checkpoint 和 LoRA 完整列表。推荐模型前必须调用。",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
})

tools_json = json.dumps(tool_schemas, ensure_ascii=False, indent=2)
tools_tokens = tk(tools_json)
print(f"\n   10 tools as OpenAI function definitions:")
print(f"   JSON schema tokens: {tools_tokens:,}")
print(f"   JSON schema characters: {len(tools_json):,}")

# ── 5. 汇总表 ──
print("\n" + "=" * 80)
print("COMPLETE TOKEN BUDGET — 16k Context Window")
print("=" * 80)

# Pipeline domain totals
pl_l1_total = pl_l1_tokens + tk(sample_node_types)
pl_l2_total = pl_l2_template_tokens + tk(sample_model_list)
# Layer 3 changes every turn
pl_l3_total = pl_l3_template_tokens + tk(typical_instance) + tk(typical_canvas)

# History (10 messages, typical length ~100 tokens each)
typical_msg = "用户: 帮我推荐一个适合日系插画的 checkpoint，我想要水彩风格的角色图。\n助手: 根据你的资产库，推荐 illustrious_v1.safetensors。它在日系插画上表现很好，搭配 watercolor_v1 LoRA 可以实现你想要的水彩风格。你要我帮你调整参数吗？"
msg_tokens = tk(typical_msg)
history_10 = msg_tokens * 5  # 5 user+assistant pairs ≈ 10 messages but pairs make sense

print(f"\n{'Component':<45} {'Tokens':>8} {'% of 16k':>10}")
print("-" * 70)

components = [
    ("Layer 1 — Static spec (template only)", pl_l1_tokens),
    ("  + node types (injected)", tk(sample_node_types)),
    ("Layer 2 — Session (template only)", pl_l2_template_tokens),
    ("  + model list (5ckpt+10LoRA, injected)", tk(sample_model_list)),
    ("Layer 3 — Per-turn (template only)", pl_l3_template_tokens),
    ("  + instance status (injected)", tk(typical_instance)),
    ("  + canvas state (injected)", tk(typical_canvas)),
    ("Tool definitions (10 tools, JSON schema)", tools_tokens),
    ("Memory summary (typical)", tk(typical_memory)),
    ("History (10 messages)", history_10),
]

grand_total = 0
for label, tokens in components:
    pct = tokens / 16384 * 100
    print(f"{label:<45} {tokens:>8,} {pct:>9.1f}%")
    grand_total += tokens

# The grand total here double-counts some things (we listed base + injected separately)
# Let's compute the actual message list total
# In the actual call, we have:
# System message 1: Layer 1 + node types (system_prompt parameter in chat_with_tools)
# System message 2: Layer 2 + model list
# System message 3: memory (if present)
# N history messages
# System message N: Layer 3 + instance + canvas
# Plus tools are attached via bind_tools (not in message content but in API params)

actual_input = (
    pl_l1_total +       # Layer 1 as system_prompt (first system message)
    pl_l2_total +       # Layer 2 as system message
    tk(typical_memory) +  # Memory as system message
    history_10 +        # 10 history messages
    pl_l3_total         # Layer 3 as system message (last)
)
# Plus message overhead (~4 tokens per message for role markers)
msg_count = 1 + 1 + 1 + 10 + 1  # L1, L2, memory, history(10), L3
msg_overhead = msg_count * 4

print("-" * 70)
print(f"{'Messages overhead':<45} {msg_overhead:>8,}")
print(f"{'SUBTOTAL (messages, no tools)':<45} {actual_input + msg_overhead:>8,} {(actual_input + msg_overhead)/16384*100:>9.1f}%")
print(f"{'SUBTOTAL + tools schema':<45} {actual_input + msg_overhead + tools_tokens:>8,} {(actual_input + msg_overhead + tools_tokens)/16384*100:>9.1f}%")
remaining = 16384 - (actual_input + msg_overhead + tools_tokens)
print(f"{'REMAINING for output + thinking':<45} {remaining:>8,} {remaining/16384*100:>9.1f}%")

# ── 6. Creative domain totals ──
print("\n" + "=" * 80)
print("CREATIVE DOMAIN — 16k Context Window")
print("=" * 80)

cr_l1_total = cr_l1_tokens  # pure static, no placeholders
cr_l2_total = cr_l2_template_tokens + tk(sample_model_list) + tk("· 日系插画模板 [Illustrious] — 本地 · txt2img\n· 写实风格模板 [SDXL] — 本地 · txt2img\n· 水彩风格模板 [Anima] — 云端 · img2img")
cr_l3_total = cr_l3_template_tokens + tk(typical_instance) + tk('工作模式: txt2img\n模板名称: 日系插画模板\n参数数量: 15\n参数结构: prompt(str), negative_prompt(str), steps(int:1-50), cfg(float:1-20), width, height, seed(int), sampler(str), scheduler(str), denoise(float:0-1), checkpoint(str), vae(str), clip_skip(int:1-12), batch_size(int:1-8)\n参数当前值: prompt="1girl, hatsune_miku, watercolor", negative_prompt="worst quality", steps=30, cfg=7.5, width=1024, height=1024, seed=-1, sampler="euler_ancestral", scheduler="normal", denoise=0.7, checkpoint="illustrious_v1.safetensors", vae="", clip_skip=2, batch_size=1')

cr_components = [
    ("Layer 1 — Static spec (template only)", cr_l1_tokens),
    ("Layer 2 — Session (template only)", cr_l2_template_tokens),
    ("  + model list (injected)", tk(sample_model_list)),
    ("  + template list (injected, ~3 templates)", tk("· 日系插画模板 [Illustrious] — 本地 · txt2img\n· 写实风格模板 [SDXL] — 本地 · txt2img\n· 水彩风格模板 [Anima] — 云端 · img2img")),
    ("Layer 3 — Per-turn (template + full params)", cr_l3_total),
    ("Tool definitions (10 tools)", tools_tokens),
    ("Memory + History (10 msgs)", tk(typical_memory) + history_10),
]

cr_grand = 0
for label, tokens in cr_components:
    pct = tokens / 16384 * 100
    print(f"{label:<45} {tokens:>8,} {pct:>9.1f}%")
    cr_grand += tokens

cr_grand += msg_overhead
print(f"{'Messages overhead':<45} {msg_overhead:>8,}")
print("-" * 70)
print(f"{'CREATIVE TOTAL (w/ tools)':<45} {cr_grand:>8,} {cr_grand/16384*100:>9.1f}%")
cr_remaining = 16384 - cr_grand
print(f"{'REMAINING for output + thinking':<45} {cr_remaining:>8,} {cr_remaining/16384*100:>9.1f}%")

# ── 7. 8B 模型精简预算估算 ──
print("\n" + "=" * 80)
print("8B MODEL — What Fits? (Target: <8k input, leaving 8k for output+thinking)")
print("=" * 80)

print(f"""
Current pipeline input (w/ tools): ~{actual_input + msg_overhead + tools_tokens:,} tokens
Current creative input (w/ tools):  ~{cr_grand:,} tokens
Target for 8B (8k input):           8,192 tokens

Gap analysis:
  Pipeline: need to cut {(actual_input + msg_overhead + tools_tokens) - 8192:,} tokens ({(actual_input + msg_overhead + tools_tokens)/8192*100 - 100:.0f}% over target)
  Creative: need to cut {cr_grand - 8192:,} tokens ({cr_grand/8192*100 - 100:.0f}% over target)

Key cuts:
  - Layer 1 static spec is the biggest single chunk ({pl_l1_tokens:,} tokens pipeline, {cr_l1_tokens:,} creative)
  - Layer 2 model list is the variable wildcard ({tk(sample_model_list):,} tokens in sample)
  - Tool schemas ({tools_tokens:,} tokens) could be reduced by removing rarely-used tools for 8B
  - History depth: 10 messages = {history_10:,} tokens (could go to 3-5 msgs)
""")
