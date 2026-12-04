"""Blueprint to Tsubaki.3 Prompt Plugin — 蓝图转 Tsubaki.3（PixAI）自然语言提示词

Tsubaki.3 是 PixAI 自研的动漫一体模型（插画 / 漫画 / 视频），提示词形态与 tag 系模型相反：
**Describe It, Don't Tag It** —— 它吃 brief，不吃 tag 串。

本插件吃同一份 SlimBlueprintIR v2.0，输出英文自然语言（五槽顺序）：
主体 → 细节（穿什么/做什么/表情）→ 构图机位 → 光 → 风格。

漫画页模式：输入 `comic_page`（comic_page_diverge 的 panel_plan）时，
输出**一整页**的 Tsubaki 提示词（`Panel 1..N` 一段一格、气泡三件、可指定黑白网点）。

平台边界：PixAI 生图 API 在本项目仍是 spec_pending（TsubakiProvider 零网络占位），
本插件只负责**提示词**；出图走平台侧，具体可用能力以平台为准。
"""

from typing import Any, Dict, List

from pydantic import BaseModel, Field

import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

try:
    from visual_blueprint_system.common.family_translator_base import FamilyTranslatorBase
except ImportError:
    _vbs_root = Path(__file__).parent.parent
    if str(_vbs_root) not in sys.path:
        sys.path.insert(0, str(_vbs_root))
    from common.family_translator_base import FamilyTranslatorBase

from .core.skill_loader import SkillLoader


class BlueprintToTsubakiInput(BaseModel):
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR v2.0（meta + dimension_narratives + key_concepts）；漫画模式可在 comic_page 传整页计划",
        json_schema_extra={"portType": "json"},
    )
    comic_page: Dict[str, Any] = Field(
        default_factory=dict,
        description="整页漫画计划（comic_page_diverge 的 panel_plan）；非空则输出 Panel 1..N 整页提示词",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置",
        json_schema_extra={"portType": "enum", "options": []},
    )
    task_mode_override: str = Field(
        default="",
        description="覆盖蓝图 task_mode（空表示继承）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "继承蓝图设置", "value": ""},
                {"label": "通用描述", "value": "general"},
                {"label": "角色设计", "value": "character_design"},
                {"label": "构图与姿态", "value": "composition_pose"},
                {"label": "漫画分格", "value": "comic"},
                {"label": "画风参考", "value": "style_reference"},
                {"label": "场景环境", "value": "scene_environment"},
            ],
        },
    )
    task_type: str = Field(
        default="txt2img",
        description="提示词形态：txt2img=生成；img2img=Edit 指令（keep / change 各一句）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "生成（文生图）", "value": "txt2img"},
                {"label": "编辑（垫图重绘）", "value": "img2img"},
            ],
        },
    )
    language: str = Field(
        default="zh",
        description="输出语言",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "中文", "value": "zh"},
                {"label": "English", "value": "en"},
            ],
        },
    )
    enable_post_check: bool = Field(
        default=True,
        description="启用风险词扫描",
        json_schema_extra={"portType": "boolean"},
    )
    skill_tier: str = Field(
        default="auto",
        description="Skill tier（auto=自动检测, strong=强模型脚手架, lite=弱模型脚手架）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "自动检测", "value": "auto"},
                {"label": "强模型 (strong)", "value": "strong"},
                {"label": "弱模型 (lite)", "value": "lite"},
            ],
        },
    )


class BlueprintToTsubakiOutput(BaseModel):
    prompt: str = Field(
        description="生成的 Tsubaki.3 提示词（自然语言；干净，不含安全/审计文本）",
        json_schema_extra={"portType": "text"},
    )
    safety_report: Dict[str, Any] = Field(
        description="post_scan 安全扫描报告",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


_DIM_LABELS = {
    "character": "角色", "body": "身体特征", "clothing": "服装",
    "pose": "姿态", "expression": "表情",
    "composition": "构图", "scene": "场景",
    "lighting": "光影", "object": "物体/道具",
    "style": "风格", "quality": "画质",
    "artist": "画师", "franchise": "IP/系列", "other": "其他",
    "relationship": "关系层（要素之间的关系，不是第二份要素清单）",
}

_DIM_LABEL_CN = {
    "character": "角色", "body": "体型", "clothing": "服装",
    "pose": "姿态", "expression": "表情", "composition": "构图",
    "scene": "场景", "lighting": "光影", "object": "道具",
    "style": "风格", "quality": "画质", "artist": "画师",
    "franchise": "IP", "other": "其他", "director_notes": "导演备注",
}


class BlueprintToTsubakiPlugin(FamilyTranslatorBase):
    """提示词生成（Tsubaki.3）（实现见公共基类 FamilyTranslatorBase；skill 独立见 skills/）。"""

    PLUGIN_NAME = "blueprint_to_tsubaki"
    DISPLAY_NAME = "提示词生成（Tsubaki.3）"
    DESCRIPTION = (
        "将视觉蓝图 IR 转写为 Tsubaki.3（PixAI）可消费的英文自然语言提示词："
        "五槽顺序（主体→细节→构图机位→光→风格），不吃 tag 堆；"
        "传 comic_page 时输出整页漫画提示词（Panel 1..N + 气泡三件）。"
    )
    TAGS = ["蓝图", "Translator", "Tsubaki", "PixAI", "漫画", "AI绘画", "VB", "VB_翻译"]
    SKILL_NAME = "tsubaki_translator"
    REQUESTED_MAX_TOKENS = 1400
    PROMPT_FAMILY_USES_TAGS = False  # 自然语言家族：水位用描述句写，不给 tag 串
    SUPPORTS_LANGUAGE = True
    SUPPORTS_TASK_TYPE = True
    # 整页漫画是天然长交付（4 格 ≈ 3500 字），基线 2000 字上限会把它判不合格
    # 并走「抢救截断」路径 → 只剩第一格。按格数放宽。
    PROMPT_LENGTH_HINT = "单图 ≤600 词；整页漫画 ≤1500 词"
    INPUT_MODEL = BlueprintToTsubakiInput
    OUTPUT_MODEL = BlueprintToTsubakiOutput

    def __init__(self):
        super().__init__()
        self.skill_loader = SkillLoader(Path(__file__).parent / "skills")

    def _requested_max_tokens(self, ir: Dict[str, Any], task_mode: str) -> int:
        """整页漫画正文更长（4 格 ≈ 900 token）+ 模型 thinking 占预算 → 预算要够。"""
        page = ir.get("comic_page") or {}
        panels = sum(len(pg.get("panels") or []) for pg in page.get("pages") or []) \
            if isinstance(page, dict) else 0
        if panels:
            return min(8000, 1400 + panels * 120)
        return super()._requested_max_tokens(ir, task_mode)

    def _max_prompt_chars(self, ir: Dict[str, Any], task_mode: str) -> int:
        page = ir.get("comic_page") or {}
        panels = sum(len(pg.get("panels") or []) for pg in page.get("pages") or []) \
            if isinstance(page, dict) else 0
        if panels:
            return min(6000, 2000 + panels * 120)
        return super()._max_prompt_chars(ir, task_mode)

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        # comic_page 通过 IR 副本透传（避免实例状态在并发调用间串味）
        page = inputs.get("comic_page") or {}
        if isinstance(page, dict) and page.get("pages"):
            inputs = dict(inputs)
            ir = dict(inputs.get("visual_blueprint") or {})
            ir["comic_page"] = page
            inputs["visual_blueprint"] = ir
        return await super().execute(inputs, context)

    # ── IR 序列化 ─────────────────────────────────────────────────
    def _build_user_prompt(
            self, ir: Dict[str, Any], language: str, *,
            effective_task_mode: str | None = None, task_type: str = "txt2img",
    ) -> str:
        if effective_task_mode is None:
            effective_task_mode = ir.get("meta", {}).get("task_mode", "general")
        parts: List[str] = []

        dims = ir.get("dimension_narratives", {})
        director_notes = dims.get("director_notes", {})
        if director_notes:
            cn = director_notes.get("cn", "")
            en = director_notes.get("en", "")
            if cn or en:
                parts.append("## 创作概要 (Director Notes) [P0 最高优先级]")
                if cn:
                    parts.append(f"CN: {cn}")
                if en:
                    parts.append(f"EN: {en}")

        parts.append("")
        parts.append("## 维度叙事")
        for key, label in _DIM_LABELS.items():
            d = dims.get(key, {})
            cn = d.get("cn", "") if d else ""
            en = d.get("en", "") if d else ""
            if cn or en:
                parts.append(f"- {label}: CN={cn} | EN={en}")

        kcs = ir.get("key_concepts", [])
        if kcs:
            parts.append("")
            parts.append("## 关键概念 (Key Concepts) — 概念骨架")
            by_dim: Dict[str, list] = {}
            for kc in kcs:
                by_dim.setdefault(kc.get("dimension", "other"), []).append(kc)
            for dim, concepts in by_dim.items():
                parts.append(f"  [{_DIM_LABEL_CN.get(dim, dim)}]")
                for c in concepts:
                    entry = f"    - [{c.get('importance', '')}] {c.get('text_cn', '')}"
                    if c.get("text_en"):
                        entry += f" (EN: {c['text_en']})"
                    if c.get("source"):
                        entry += f" [来源:{c['source']}]"
                    parts.append(entry)
        else:
            parts.append("")
            parts.append("## 关键概念 (Key Concepts) — 本蓝图未单列此项，请直接从上方维度叙事提取要点，勿视为信息缺失")

        meta = ir.get("meta", {})
        parts.append("")
        parts.append(f"## 元信息: source_type={meta.get('source_type')}, task_mode={effective_task_mode}")

        # ── 漫画整页模式 ──
        comic_page = ir.get("comic_page") or {}
        if isinstance(comic_page, dict) and comic_page.get("pages"):
            parts.append("")
            parts.append("## 漫画页规格（整页模式 · 最高优先）")
            if comic_page.get("title"):
                parts.append(f"页标题: {comic_page['title']}")
            if comic_page.get("style_base"):
                parts.append(f"项目画风基底: {comic_page['style_base']}")
            for c in comic_page.get("characters") or []:
                parts.append(
                    f"角色 {c.get('id') or ''}: {c.get('desc') or ''}（锚: {c.get('anchor') or '—'}）"
                )
            for page in comic_page.get("pages") or []:
                parts.append(f"第 {page.get('page')} 页 · 排版模板 {page.get('layout')}")
                for p in page.get("panels") or []:
                    line = (
                        f"  第 {p.get('index')} 格｜{p.get('shot')}｜{p.get('camera')}｜"
                        f"水位 {p.get('tier')}｜衣物 {p.get('clothing_level')}｜"
                        f"{p.get('action')}"
                    )
                    if p.get("light"):
                        line += f"｜光: {p['light']}"
                    if p.get("props"):
                        line += f"｜道具: {p['props']}"
                    if p.get("dialogue"):
                        line += f"｜台词: {p['dialogue']}"
                    if p.get("sfx"):
                        line += f"｜拟声: {p['sfx']}"
                    if p.get("continuity"):
                        line += f"｜连续: {p['continuity']}"
                    parts.append(line)
            panel_total = sum(len(pg.get("panels") or []) for pg in comic_page.get("pages") or [])
            parts.append("")
            parts.append(
                "## 输出形态：一整页（Panel 1..N 一格一段、面板号开头；"
                "气泡三件：形状 + 尾巴指向谁 + text \"...\" 精确引号；"
                "黑白漫写 black-and-white manga page + screentone；"
                "版面用关系写，不用坐标）"
            )
            parts.append(
                f"## 硬性条数：**必须输出 {panel_total} 段**，依次是 "
                f"Panel 1 … Panel {panel_total}，每段对应上面规格里的同序号那一格。"
                "**一格一段，不许合并、不许省略、不许只写第一格**。"
                "每段独立写完「谁·在哪·做什么·什么景别机位·什么光」，"
                "跨格状态（衣物/道具）在每段开头复述。"
            )
        elif task_type == "img2img":
            parts.append("")
            parts.append(
                "## 任务形态: img2img（垫图编辑）— 输出 Edit 指令形态"
                "（keep 保留什么 / change 改成什么，各一句），参考图走 reference slot。"
            )
        else:
            parts.append("")
            parts.append(
                "## 任务形态: txt2img（生成）— 输出英文自然语言："
                "主体 → 细节 → 构图机位 → 光 → 风格，五槽成一到两段。"
            )

        parts.append(
            "## 写法约束: 不写 tag 堆、不写风格名（拆成线条/上色/配色/表面）、"
            "光必须写来源、位置用关系或数量写、图上文字写「内容+位置+职责」三件。"
        )
        parts.append("## 平台参数: 分辨率、比例、步数、seed 一律不写进提示词。")

        return "\n".join(parts)


if __name__ == "__main__":
    import argparse
    import asyncio
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()
    if args.json:
        plugin = BlueprintToTsubakiPlugin()
        result = asyncio.run(plugin.execute(json.loads(args.json), {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
