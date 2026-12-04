"""ComfyUI / Diffusion 参数知识库检索工具。

数据源: app/backend/src/services/ai/copilot/knowledge/comfyui_diffusion_guide.md
触发: 用户询问采样器/CFG/Steps/分辨率/VAE/CLIP Skip/排错等参数问题。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool
from pydantic import BaseModel


_KNOWLEDGE_PATH = Path(__file__).resolve().parent.parent / "copilot" / "knowledge" / "comfyui_diffusion_guide.md"

# 节标题 → 关键词映射 (用于自动定位)
_SECTION_INDEX: dict[str, str] = {
    "sampler": "§1",
    "model_family": "§2",
    "cfg": "§3",
    "steps": "§4",
    "resolution": "§5",
    "vae": "§6",
    "clip_skip": "§7",
    "hires_fix": "§8",
    "troubleshoot": "§9",
    "preset": "§10",
}


def _load_knowledge() -> str:
    """加载完整知识库 (约 8KB, 缓存友好)。"""
    if not _KNOWLEDGE_PATH.exists():
        return "[错误] 参数知识库文件未找到。"
    return _KNOWLEDGE_PATH.read_text(encoding="utf-8")


def _extract_section(section_id: str) -> str:
    """提取指定节 (例如 '§3') 的完整内容。"""
    text = _load_knowledge()
    pattern = rf"(## {re.escape(section_id)} .*?)(?=\n## §|\Z)"
    m = re.search(pattern, text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return f"[未找到节 {section_id}]"


class LookupParamKnowledgeInput(BaseModel):
    query: str  # 用户问题关键词, 如 "cfg" "采样器" "手部畸形" "anima步骤"


@tool(args_schema=LookupParamKnowledgeInput)
def lookup_param_knowledge(query: str) -> str:
    """查询 ComfyUI / Diffusion 参数知识库。

    覆盖: 采样器对比、各模型族(Anima/Animagine/Pony/Illustrious/NoobAI)推荐参数、
    CFG/Steps/分辨率/VAE/CLIP Skip/Hi-res Fix 详解、常见问题排错清单、快速预设卡。

    适用场景: 用户询问"用什么采样器""CFG多少合适""图片模糊怎么修""Anima推荐参数"等。

    Args:
        query: 用户问题中的关键词。例如 "euler a" → 返回采样器对比;
               "animagine cfg" → 返回 Animagine 参数表 + CFG 详解;
               "手部畸形" → 返回排错清单。
    """
    query_lower = query.lower().strip()

    # ── 关键词 → 节定位 ──
    section_hits: list[str] = []

    # 模型族匹配
    if re.search(r'anima|animagine|pony|illustrious|noobai|v.?pred|epsilon', query_lower):
        section_hits.append("§2")  # 模型族参数表

    # 参数关键词匹配
    if re.search(r'sampler|采样器|euler|dpm|dpm\+\+|unipc|ddim|调度器', query_lower):
        section_hits.append("§1")
    if re.search(r'\bcfg\b|guidance|scale|分类器', query_lower):
        section_hits.append("§3")
    if re.search(r'\bsteps?\b|步数|step', query_lower):
        section_hits.append("§4")
    if re.search(r'分辨率|resolution|宽高|aspect|尺寸|像素|1024|896|1152|832|1216|1344|768|1536', query_lower):
        section_hits.append("§5")
    if re.search(r'\bvae\b|变分|编解码|颜色|色彩|灰暗|过饱和', query_lower):
        section_hits.append("§6")
    if re.search(r'clip.?skip|文本编码', query_lower):
        section_hits.append("§7")
    if re.search(r'hires|high.?res|高清|放大|upscale|降噪', query_lower):
        section_hits.append("§8")
    if re.search(r'排错|修[复正]|崩[了坏]|模糊|畸形|走形|伪影|artifact|色彩.*异常|过饱和|bug|手|手指|face|脸', query_lower):
        section_hits.append("§9")
    if re.search(r'预设|快速|推荐.*配置|默认.*参数|preset', query_lower):
        section_hits.append("§10")

    # 去重并排序
    section_hits = sorted(set(section_hits))

    if not section_hits:
        # 未匹配 → 返回全表 (10 节概览)
        return _extract_section("§10")  # 返回预设卡作为最实用的默认回复

    # 组装结果
    parts: list[str] = []
    for sec in section_hits:
        content = _extract_section(sec)
        parts.append(content)

    return "\n\n---\n\n".join(parts)
