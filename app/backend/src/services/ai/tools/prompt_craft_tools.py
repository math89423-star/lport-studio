"""AI 绘画提示词工艺知识库检索工具。

数据源: app/backend/src/services/ai/copilot/knowledge/prompt_craft_guide.md
触发: 用户询问提示词写法/格式/换装/换背景/风格/负向词/光影/构图等创作问题。
"""

from __future__ import annotations

import re
from pathlib import Path

from langchain_core.tools import tool
from pydantic import BaseModel


_KNOWLEDGE_PATH = Path(__file__).resolve().parent.parent / "copilot" / "knowledge" / "prompt_craft_guide.md"


def _load_knowledge() -> str:
    if not _KNOWLEDGE_PATH.exists():
        return "[错误] 提示词工艺知识库文件未找到。"
    return _KNOWLEDGE_PATH.read_text(encoding="utf-8")


def _extract_section(section_id: str) -> str:
    text = _load_knowledge()
    pattern = rf"(## {re.escape(section_id)} .*?)(?=\n## §|\Z)"
    m = re.search(pattern, text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return f"[未找到节 {section_id}]"


class LookupPromptCraftInput(BaseModel):
    query: str


@tool(args_schema=LookupPromptCraftInput)
def lookup_prompt_craft(query: str) -> str:
    """查询 AI 绘画提示词工艺知识库。

    覆盖: 提示词分层结构、各模型族(Anima/SDXL/Pony/Illustrious/Animagine/Flux/
    NovelAI/Tsubaki/Tsubaki.3/Seedream/GPT Image/nano banana/CloudModel伞)提示词格式、换装/换背景/换姿态/换画师修改技法、
    高级构图/光影/色彩/风格技法、负向词策略、常见创作场景速查、快速模板、
    云端通用自然语言(Seedream/GPT Image/nano banana/CloudModel)。

    适用场景: 用户询问"怎么写提示词""Anima提示词格式""怎么换衣服""怎么加光影"
    "负向词怎么写""不同模型提示词区别"等。

    Args:
        query: 用户问题中的关键词。例如 "anima格式" → 返回 Anima 提示词格式;
               "换装" → 返回换装技法; "光影" → 返回光影控制表。
               "seedream格式"/"gpt格式"/"cloudmodel格式"/"nanobanana格式" → 返回云端通用自然语言节。
    """
    q = query.lower().strip()

    sections: list[str] = []

    # 分层结构 / 通用格式
    if re.search(r'分层|结构|通用|顺序|排列|解剖', q):
        sections.append("§1")

    # 模型族提示词格式
    if re.search(r'anima|qwen|@', q):
        sections.append("§2")
    if re.search(r'sdxl|sd 1\.0|base|通用.*格式|sdxl.*格式', q):
        sections.append("§2")
    if re.search(r'pony|score_9|score_8|source_anime', q):
        sections.append("§2")
    if re.search(r'illustrious|noobai|noob|epsilon|v.?pred', q):
        sections.append("§2")
    if re.search(r'animagine|cagliostro|4\.0', q):
        sections.append("§2")
    if re.search(r'flux|black.?forest', q):
        sections.append("§2")
    if re.search(r'novelai|nai\b|novel.?ai', q):
        sections.append("§2")
    if re.search(r'tsubaki', q):
        sections.append("§2")
    if re.search(r'seedream|gpt.?image|gpt.?4.?image|openai.*(图|像)|通用.*自然语言|自然语言.*提示词', q):
        sections.append("§9")
    if re.search(r'云端|cloud|cloudmodel|cloud.?model|cloude.?model', q):
        sections.append("§9")
    if re.search(r'nano.?banana|banana|gemini.*(图|像|生图)|香蕉', q):
        sections.append("§9")
    if re.search(r'格式.*对比|模型.*区别|哪个.*模型|不同.*格式|比较|vs', q):
        sections.append("§2")

    # 修改技法
    if re.search(r'换装|换衣服|换背景|换姿态|换表情|换画师|修改.*提示词|替换|服装.*改|改.*衣服|权重|emphasis|weight', q):
        sections.append("§3")

    # 高级技法
    if re.search(r'构图|光影|色彩|风格|高级|技法|镜头|视角|camera|lighting|color|palette|赛璐璐|水彩|厚涂|线稿|视觉小说|动画截图|轻小说|compos', q):
        sections.append("§4")

    # 负向词
    if re.search(r'负向|negative|负面|过饱和|模糊|崩|artifact|deform|blurry', q):
        sections.append("§5")

    # 场景速查
    if re.search(r'场景|模板|template|生成.*新图|快速|例子|example|sample', q):
        sections.append("§6")

    # 插件边界
    if re.search(r'插件|plugin|inpaint|control.?net|换装.*工作流|img2img', q):
        sections.append("§7")

    if not sections:
        # 默认返回核心格式 (各模型族) + 模板
        sections = ["§2", "§8"]

    sections = sorted(set(sections))
    parts = [_extract_section(s) for s in sections]
    return "\n\n---\n\n".join(parts)
