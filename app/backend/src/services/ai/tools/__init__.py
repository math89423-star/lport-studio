"""AI Agent 工具集 — 可被 LLM 通过 function calling 调用的能力。

新增工具在此目录下创建模块，在 __init__.py 中注册即可。

统一 adapter 约定 (所有工具遵守):
  输出契约: {"query": ..., "candidates": [{..., "source": <库名>, "confidence"?: <0-1>}], "found": true/false}
  错误处理: found=false + 空 candidates + reason, 禁止抛裸异常炸对话链
  候选 Only: 工具返回候选, LLM 呈现给用户选择, 不替用户决断
"""

from .web_search import web_search
from .web_fetch import fetch_webpage
from .glossary_tools import search_danbooru_tags, verify_tag, lookup_tag_info
from .full_tag_tools import search_all_danbooru_tags
from .artist_tools import search_artists, get_artist_info
from .full_artist_tools import search_all_artists, verify_artist_training
from .character_tools import lookup_character, search_franchise
from .generation_history_tools import query_generation_history
from .asset_tools import list_available_models
from .template_tools import list_available_templates
from .canvas_tools import get_canvas_state
from .param_knowledge_tools import lookup_param_knowledge
from .prompt_craft_tools import lookup_prompt_craft
from .intent_tools import analyze_image, expand_intent, craft_sdxl_prompt, craft_flux_prompt, craft_cloud_prompt, craft_anima_prompt, craft_novelai_prompt, craft_seedream_prompt, craft_mango3_prompt, craft_gpt_image_prompt, craft_cloudmodel_prompt, craft_nanobanana_prompt, craft_tsubaki_prompt

PIPELINE_CHAT_TOOLS = [
    web_search,
    fetch_webpage,
    search_danbooru_tags,
    verify_tag,
    lookup_tag_info,
    search_all_danbooru_tags,
    search_artists,
    get_artist_info,
    search_all_artists,
    verify_artist_training,
    lookup_character,
    search_franchise,
    query_generation_history,
    list_available_models,
    get_canvas_state,
    lookup_param_knowledge,
    lookup_prompt_craft,
    analyze_image,
    expand_intent,
    craft_sdxl_prompt,
    craft_flux_prompt,
    craft_cloud_prompt,
    craft_anima_prompt,
    craft_novelai_prompt,
    craft_seedream_prompt,
    craft_mango3_prompt,
    craft_gpt_image_prompt,
    craft_cloudmodel_prompt,
    craft_nanobanana_prompt,
    craft_tsubaki_prompt,
]

# ── Creative 域工具集 (排除 get_canvas_state: 画布节点状态无意义) ──
CREATIVE_CHAT_TOOLS = [
    web_search,
    fetch_webpage,
    search_danbooru_tags,
    verify_tag,
    lookup_tag_info,
    search_all_danbooru_tags,
    search_artists,
    get_artist_info,
    search_all_artists,
    verify_artist_training,
    lookup_character,
    search_franchise,
    query_generation_history,
    list_available_models,
    list_available_templates,
    lookup_param_knowledge,
    lookup_prompt_craft,
    analyze_image,
    expand_intent,
    craft_sdxl_prompt,
    craft_flux_prompt,
    craft_cloud_prompt,
    craft_anima_prompt,
    craft_novelai_prompt,
    craft_seedream_prompt,
    craft_mango3_prompt,
    craft_gpt_image_prompt,
    craft_cloudmodel_prompt,
    craft_nanobanana_prompt,
    craft_tsubaki_prompt,
]

# ── 查询模式工具子集 (标签/角色/画师查库 + 联网兜底 + 全量标签索引) ──
# 排除: fetch_webpage, query_generation_history,
#        list_available_models, list_available_templates, get_canvas_state
QUERY_CHAT_TOOLS = [
    web_search,                     # L2/L3 auto-retry 联网兜底
    fetch_webpage,                  # 联网搜索后抓取 wiki 页面提取 tag
    search_all_danbooru_tags,       # 全量 1.6M 标签索引
    search_danbooru_tags,
    verify_tag,
    lookup_tag_info,
    search_artists,
    get_artist_info,
    lookup_character,
    search_franchise,
    lookup_param_knowledge,
    lookup_prompt_craft,
]
