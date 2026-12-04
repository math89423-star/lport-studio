"""Comic Page Diverge Plugin v1.0 — 一句话 → 一页 N 格的漫划分镜表

定位：漫画链路的**第一截**（发散节点）。它不是 intent_divergence 的替代，
而是把「一页漫画」拆成可执行的格序列：每格一个事件、一个景别、一个档位、
一份连续性状态，并同时给出每格的下游叙事文本（可直接喂 intent_blueprint）。

管线:
  1. 校验输入（premise / reference_images 至少一个）
  2. 参考图? → VLM 逐张分析（角色外观/服装/画风参考）
  3. 组装上下文（前提 + 角色设定 + 页数/格数/档位 + 画风基底）
  4. LLM 发散（JSON 计划）→ 解析 + 归一（格型/档位/衣物 L 档/连续性）
  5. 每格生成下游叙事（panel_narratives），整页生成 narrative_text
  6. 输出 panel_plan + panel_narratives + comic_report

输出 panel_plan 与 core/paginate.py 的模板名对齐（stack_4 / grid_2x2 /
grid_2x3 / strip_4 / single），逐格出图后可直接拼版。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

import sys
from pathlib import Path

plugins_path = Path(__file__).parent.parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient
except ImportError:
    from functional.common.llm.llm_client import LLMClient

from .core.skill_loader import load_skill
from .core.paginate import TEMPLATES as PAGE_TEMPLATES

try:
    from app.plugins.functional.visual_blueprint_system.common.comic_tiers import (
        tier_clause, style_clause,
    )
except ImportError:
    from functional.visual_blueprint_system.common.comic_tiers import (
        tier_clause, style_clause,
    )

_logger = logging.getLogger(__name__)

# ── 公开内容档位与衣物档（SFW）──────────────────────────────────────────
_TIERS = ("safe", "sensitive")
_TIER_CLOTHING = {"safe": "L0", "sensitive": "L1"}
_CLOTHING = ("L0", "L1")
_PANEL_TYPES = (
    "establishing", "medium", "emotional", "action", "closeup", "detail", "reaction",
)
_GRIDS = ("wide", "large", "medium", "strip")

_VLM_PROMPT = (
    "请描述这张参考图的视觉内容，供漫画分镜复用。只写可复现的客观事实：\n"
    "1. 角色：人数、性别、成年与否、发型/发色/瞳色/体型/辨识特征\n"
    "2. 服装：款式、颜色、材质、件数、配饰\n"
    "3. 画风：线条（粗细/压感）、上色（平涂/厚涂/网点）、配色、纸张/颗粒\n"
    "4. 构图与光：景别、视角、光源方向与色温\n"
    "输出一段连贯中文（150-300 字），不要 JSON，不要评价。"
)


# ═══════════════════════════════════════════════════════════════════════
# Input / Output
# ═══════════════════════════════════════════════════════════════════════
class ComicPageDivergeInput(BaseModel):
    premise: str = Field(
        default="",
        description="一句话/一段剧情前提（可极简、可口语）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    characters: str = Field(
        default="",
        description="角色设定（可选）：谁、什么关系、外观锚点。留空则由模型从前提中提取",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    style_hint: str = Field(
        default="",
        description="画风基底（可选）：如「黑白日漫、网点、细线」",
        json_schema_extra={"portType": "text"},
    )
    page_count: int = Field(
        default=1,
        description="页数（1-4）",
        json_schema_extra={"portType": "number"},
    )
    panels_per_page: int = Field(
        default=4,
        description="每页格数（2-9）",
        json_schema_extra={"portType": "number"},
    )
    tier: str = Field(
        default="safe",
        description="内容档位：safe（安全）/ sensitive（氛围，仍保持 SFW）",
        json_schema_extra={
            "portType": "enum",
            "options": [
                {"label": "安全", "value": "safe"},
                {"label": "氛围", "value": "sensitive"},
            ],
        },
    )
    reference_images: Optional[List[str]] = Field(
        default=None,
        description="参考图（可选，最多 6 张）",
        json_schema_extra={"portType": "image"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置（分镜发散）",
        json_schema_extra={"portType": "enum", "options": []},
    )
    vlm_config_id: str = Field(
        default="",
        description="VLM 配置（参考图分析，留空复用 LLM 配置）",
        json_schema_extra={"portType": "enum", "options": []},
    )
    temperature: float = Field(
        default=0.85,
        description="发散温度（默认 0.85）",
        json_schema_extra={"portType": "number", "advanced": True},
    )

    @field_validator("reference_images", mode="before")
    @classmethod
    def _normalize_refs(cls, v: Any) -> Optional[List[str]]:
        if v is None:
            return None
        items = list(v) if isinstance(v, (list, tuple)) else [v]
        out: List[str] = []
        for it in items:
            if isinstance(it, str):
                s = it.strip()
            elif isinstance(it, dict):
                s = str(it.get("path") or it.get("url") or "").strip()
            else:
                s = str(it or "").strip()
            if s:
                out.append(s)
        return out[:6] or None


class ComicPageDivergeOutput(BaseModel):
    panel_plan: Dict[str, Any] = Field(
        default_factory=dict,
        description="分页分镜计划（pages → panels，含格型/景别/档位/连续性）",
        json_schema_extra={"portType": "json"},
    )
    panel_narratives: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="逐格下游叙事（每项 {page, panel, narrative_text}，可直接喂 intent_blueprint）",
        json_schema_extra={"portType": "json"},
    )
    narrative_text: str = Field(
        default="",
        description="整页叙事（连贯文本，供下游结构化）",
        json_schema_extra={"portType": "text"},
    )
    comic_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="发散诊断（解析策略/格数/档位/降级项）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


# ═══════════════════════════════════════════════════════════════════════
# JSON 解析与归一
# ═══════════════════════════════════════════════════════════════════════
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """从模型输出里取出第一个完整 JSON 对象（容忍围栏/前言/尾随文字）。"""
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    m = _FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return None
                return obj if isinstance(obj, dict) else None
    return None


def _s(v: Any, default: str = "") -> str:
    return str(v).strip() if v is not None else default


def _clamp_int(v: Any, lo: int, hi: int, default: int) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def normalize_plan(
    plan: Dict[str, Any], *,
    page_count: int = 1, tier: str = "safe", style_hint: str = "",
) -> Dict[str, Any]:
    """把模型给的计划归一成可执行结构：格型/档位/L 档/连续性/排版模板。"""
    tier = tier if tier in _TIERS else "safe"
    pages_in = plan.get("pages") if isinstance(plan, dict) else None
    if not isinstance(pages_in, list) or not pages_in:
        pages_in = [{"page": 1, "panels": []}]

    pages: List[Dict[str, Any]] = []
    for p_idx, page in enumerate(pages_in[:page_count], start=1):
        if not isinstance(page, dict):
            page = {}
        layout = _s(page.get("layout"))
        if layout not in PAGE_TEMPLATES:
            layout = "stack_4" if len(page.get("panels") or []) == 4 else "grid_2x2"
        panels_in = page.get("panels")
        if not isinstance(panels_in, list):
            panels_in = []
        panels: List[Dict[str, Any]] = []
        prev = None
        for i, p in enumerate(panels_in, start=1):
            if not isinstance(p, dict):
                p = {}
            p_tier = _s(p.get("tier")).lower()
            if p_tier not in _TIERS:
                p_tier = tier
            lvl = _s(p.get("clothing_level")).upper()
            if lvl not in _CLOTHING:
                lvl = _TIER_CLOTHING[p_tier]
            ptype = _s(p.get("panel_type")).lower()
            if ptype not in _PANEL_TYPES:
                ptype = "medium"
            grid = _s(p.get("grid")).lower()
            if grid not in _GRIDS:
                grid = "medium"
            panel = {
                "index": i,
                "panel_type": ptype,
                "grid": grid,
                "shot": _s(p.get("shot")) or "中景",
                "camera": _s(p.get("camera")) or "平视",
                "action": _s(p.get("action")),
                "dialogue": _s(p.get("dialogue")),
                "sfx": _s(p.get("sfx")),
                "tier": p_tier,
                "clothing_level": lvl,
                "props": _s(p.get("props")),
                "continuity": _s(p.get("continuity")),
                "light": _s(p.get("light")),
                "narrative": _s(p.get("narrative")),
            }
            if prev and not panel["continuity"]:
                panel["continuity"] = (
                    f"与第 {prev['index']} 格一致：衣物 {prev['clothing_level']}"
                    + (f"，{prev['props']}" if prev["props"] else "")
                )
            panels.append(panel)
            prev = panel
        pages.append({"page": p_idx, "layout": layout, "panels": panels})

    chars_in = plan.get("characters")
    characters: List[Dict[str, str]] = []
    if isinstance(chars_in, list):
        for c in chars_in:
            if isinstance(c, dict):
                characters.append({
                    "id": _s(c.get("id")) or _s(c.get("name")),
                    "desc": _s(c.get("desc")),
                    "anchor": _s(c.get("anchor")),
                })
            elif isinstance(c, str) and c.strip():
                characters.append({"id": "", "desc": c.strip(), "anchor": ""})

    return {
        "title": _s(plan.get("title")) or "未命名漫画页",
        "style_base": _s(plan.get("style_base")) or style_hint,
        "characters": characters,
        "pages": pages,
    }


def compose_panel_narrative(panel: Dict[str, Any], style_base: str = "") -> str:
    """从结构化格字段拼出下游可消费的叙事文本（无台词，台词不进画面描述）。"""
    bits: List[str] = []
    if panel.get("action"):
        bits.append(panel["action"].rstrip("。"))
    bits.append(f"{panel.get('shot', '中景')}，{panel.get('camera', '平视')}")
    if panel.get("light"):
        bits.append(panel["light"].rstrip("。"))
    if panel.get("props"):
        bits.append(panel["props"].rstrip("。"))
    if panel.get("continuity"):
        bits.append(panel["continuity"].rstrip("。"))
    return "。".join(b for b in bits if b) + "。"


def build_panel_narratives(plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """逐格叙事 = 画面描述 + **强制附带的档位/衣物/画风三句**。

    为什么强制附加（实测教训）：模型自己写的 narrative 只描述"看到什么"，
    不带档位、不带衣物档、不带画风 → 下游 IR 与提示词就丢了这些约束，
    结果是"分镜档位与逐格提示词不一致"。
    所以这三句由代码拼，不指望模型自觉。
    """
    out: List[Dict[str, Any]] = []
    style = plan.get("style_base", "")
    for page in plan.get("pages", []):
        for panel in page.get("panels", []):
            core = (panel.get("narrative") or "").strip() or compose_panel_narrative(panel)
            tail = " ".join(x for x in (
                tier_clause(panel.get("tier", "safe"), panel.get("clothing_level", "")),
                style_clause(style),
            ) if x)
            out.append({
                "page": page["page"],
                "panel": panel["index"],
                "tier": panel["tier"],
                "clothing_level": panel["clothing_level"],
                "narrative_text": f"{core} {tail}".strip(),
            })
    return out


# 逐格建议画幅（横/竖按格型；拼版时按 cover 裁切，所以只给"倾向"）
_GRID_SIZE_HINT = {
    "wide": "1216x832",
    "large": "1216x832",
    "strip": "1216x832",
    "medium": "832x1216",
}


def expand_page_to_panel_tasks(
    plan: Dict[str, Any], page_index: int = 1,
) -> List[Dict[str, Any]]:
    """把一页分镜计划展开成**逐格任务**（编排层用）。

    每项包含下游要用的全部东西：
    * narrative_text —— 逐格叙事，直接喂 intent_blueprint
    * ir_meta —— 写进 IR meta 的约定键（task_mode=comic + 档位 + 画风），
      翻译器据此注入「## 本格内容档位」段（安全 tag / 构图 / 裁切 / 画风）
    * engine_hint —— 建议画幅
    * bubble —— 台词/拟声词的气泡规格（直接喂 core/speech.py 或 paginate --bubbles）
    """
    from .core.speech import SFX_SHAPES  # 形状枚举集中在 speech 层
    narratives = build_panel_narratives(plan)
    style = plan.get("style_base", "")
    tasks: List[Dict[str, Any]] = []
    for page in plan.get("pages", []):
        if int(page.get("page", 0)) != int(page_index):
            continue
        for panel in page.get("panels", []):
            idx = panel["index"]
            narr = next(
                (x["narrative_text"] for x in narratives
                 if x["page"] == page["page"] and x["panel"] == idx),
                "",
            )
            bubble: Dict[str, Any] = {}
            if panel.get("dialogue"):
                bubble = {"panel": idx, "text": panel["dialogue"],
                          "shape": "round", "tail": "none"}
            elif panel.get("sfx"):
                bubble = {"panel": idx, "sfx": panel["sfx"], "position": "bottom-left"}
            tasks.append({
                "page": page["page"],
                "panel": idx,
                "grid": panel["grid"],
                "shot": panel["shot"],
                "camera": panel["camera"],
                "tier": panel["tier"],
                "clothing_level": panel["clothing_level"],
                "continuity": panel.get("continuity", ""),
                "narrative_text": narr,
                "ir_meta": {
                    "task_mode": "comic",
                    "comic_tier": panel["tier"],
                    "comic_clothing_level": panel["clothing_level"],
                    "comic_style_base": style,
                },
                "engine_hint": {
                    "size": _GRID_SIZE_HINT.get(panel["grid"], "832x1216"),
                    "negative_extra": "panel borders, speech bubble, multiple panels",
                },
                "bubble": bubble,
            })
    return tasks


def build_page_narrative(plan: Dict[str, Any], panel_narratives: List[Dict[str, Any]]) -> str:
    """整页叙事：按页拼格叙事，供只吃单条文本的旧链路。"""
    lines: List[str] = []
    title = plan.get("title") or ""
    if title:
        lines.append(f"《{title}》")
    if plan.get("style_base"):
        lines.append(f"画风：{plan['style_base']}")
    for page in plan.get("pages", []):
        lines.append(f"\n【第 {page['page']} 页 · {page['layout']}】")
        for panel in page.get("panels", []):
            n = next(
                (x["narrative_text"] for x in panel_narratives
                 if x["page"] == page["page"] and x["panel"] == panel["index"]),
                "",
            )
            lines.append(f"第 {panel['index']} 格（{panel['shot']}｜{panel['tier']}｜{panel['clothing_level']}）：{n}")
    return "\n".join(lines).strip()


# ═══════════════════════════════════════════════════════════════════════
# Plugin
# ═══════════════════════════════════════════════════════════════════════
class ComicPageDivergePlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        self._image_processor = None

    @property
    def image_processor(self):
        if self._image_processor is None:
            from functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
                ImageProcessor,
            )
            self._image_processor = ImageProcessor()
        return self._image_processor

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="comic_page_diverge",
            display_name="漫画发散",
            version="1.0.0",
            author="L-Port Team",
            description="一句话展开成一页 N 格的漫画分镜表：格型/景别/档位/台词/连续性，并给出逐格下游叙事。",
            tags=["漫画", "分镜", "发散", "VB", "VB_生成"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self):
        llm_field = self.Input.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
        llm_field.default = self.llm_client.get_default_llm_config_id()
        vlm_field = self.Input.model_fields["vlm_config_id"]
        if vlm_field.json_schema_extra:
            vlm_field.json_schema_extra["options"] = self.llm_client.get_vlm_config_options()
        vlm_field.default = self.llm_client.get_default_vlm_config_id()
        return self.Input

    def get_output_schema(self):
        return ComicPageDivergeOutput

    @property
    def Input(self):
        return ComicPageDivergeInput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "premise": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "characters": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "style_hint": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "page_count": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "panels_per_page": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "tier": PluginParameterConfig(pinnable=True, importance=8, default_pinned=True),
            "reference_images": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "vlm_config_id": PluginParameterConfig(pinnable=True, importance=4, default_pinned=False),
            "temperature": PluginParameterConfig(pinnable=True, importance=2, default_pinned=False, advanced=True),
        }

    # ── 参考图分析 ────────────────────────────────────────────────
    async def _analyze_images(
        self, images: List[str], vlm_config: Dict[str, Any],
    ) -> List[str]:
        descs: List[str] = []
        provider = (vlm_config.get("provider") or "").lower()
        dim = vlm_config.get("vlm_resize_max_dim") if provider in ("ollama", "lmstudio", "llama") else 2048
        dim = dim or (1024 if provider in ("ollama", "lmstudio", "llama") else 2048)
        for idx, img in enumerate(images[:6]):
            try:
                b64, mime = self.image_processor.encode_image(
                    img, enable_resize=True, force_resize_max_dim=dim,
                )
                raw, _, _ = await self.llm_client.call_api(
                    llm_config=vlm_config,
                    system_prompt=_VLM_PROMPT,
                    user_prompt="请描述这张图片。",
                    image_base64=b64,
                    image_mime=mime,
                    requested_max_tokens=800,
                    json_mode=False,
                )
                if raw and raw.strip():
                    descs.append(raw.strip())
            except Exception as e:  # 单张失败不阻断
                _logger.warning("[comic_page_diverge] 参考图[%d]分析失败: %s", idx, e)
        return descs

    # ── 主流程 ────────────────────────────────────────────────────
    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        premise = (inputs.get("premise") or "").strip()
        images = inputs.get("reference_images") or []
        characters = (inputs.get("characters") or "").strip()
        style_hint = (inputs.get("style_hint") or "").strip()
        tier = (inputs.get("tier") or "safe").strip().lower()
        if tier not in _TIERS:
            tier = "safe"
        page_count = _clamp_int(inputs.get("page_count"), 1, 4, 1)
        panels_per_page = _clamp_int(inputs.get("panels_per_page"), 2, 9, 4)
        llm_config_id = inputs.get("llm_config_id", "") or ""
        vlm_config_id = inputs.get("vlm_config_id", "") or llm_config_id
        try:
            temperature = max(0.2, min(1.2, float(inputs.get("temperature") or 0.85)))
        except (TypeError, ValueError):
            temperature = 0.85

        report: Dict[str, Any] = {
            "stage": "init",
            "tier": tier,
            "page_count": page_count,
            "panels_per_page": panels_per_page,
            "images_analyzed": 0,
            "parse": None,
            "errors": [],
        }

        if not premise and not images:
            report["errors"].append("premise 和 reference_images 至少需要一个")
            return self._error_output(report, "premise 和 reference_images 至少需要一个")

        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            report["errors"].append(f"LLM 配置获取失败: {e}")
            return self._error_output(report, f"LLM 配置获取失败: {e}")

        image_descs: List[str] = []
        if images:
            report["stage"] = "analyzing_images"
            try:
                vlm_config = self.llm_client.get_llm_config_from_db(vlm_config_id)
                image_descs = await self._analyze_images(list(images), vlm_config)
            except Exception as e:
                report["errors"].append(f"参考图分析失败（继续）: {e}")
            report["images_analyzed"] = len(image_descs)

        report["stage"] = "diverging"
        try:
            skill = load_skill("LPORT_COMIC_PAGE_DIVERGENCE", "zh")
        except Exception as e:
            return self._error_output(report, f"Skill 加载失败: {e}")
        if not skill:
            return self._error_output(report, "Skill 文件未找到: LPORT_COMIC_PAGE_DIVERGENCE")

        ctx_parts: List[str] = []
        if premise:
            ctx_parts.append(f"【剧情前提】\n{premise}")
        if characters:
            ctx_parts.append(f"【角色设定】\n{characters}")
        if style_hint:
            ctx_parts.append(f"【画风基底】\n{style_hint}")
        for i, d in enumerate(image_descs, 1):
            ctx_parts.append(f"【参考图 {i}】\n{d}")
        ctx_parts.append(
            "【本次要求】\n"
            f"- 页数：{page_count}\n"
            f"- 每页格数：{panels_per_page}\n"
            f"- 内容档位：{tier}（不得自行加码）\n"
            "- 只输出 JSON（无围栏、无前言）"
        )
        user_prompt = "\n\n".join(ctx_parts)

        raw = ""
        plan_obj: Optional[Dict[str, Any]] = None
        last_err: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                raw, _, _ = await self.llm_client.call_api(
                    llm_config=llm_config,
                    system_prompt=skill,
                    user_prompt=user_prompt if attempt == 1 else (
                        user_prompt + "\n\n【上次输出不是合法 JSON】只输出一个 JSON 对象，不要围栏与解释。"
                    ),
                    requested_max_tokens=2400,
                    temperature=temperature,
                    json_mode=False,
                )
            except Exception as e:
                last_err = e
                _logger.warning("[comic_page_diverge] 第 %d/3 次调用失败: %s", attempt, e)
                continue
            plan_obj = extract_json_object(raw)
            if plan_obj:
                report["parse"] = f"json(attempt={attempt})"
                break

        if not plan_obj:
            msg = f"未能从模型输出解析出 JSON 分镜计划（{last_err or '输出为空'}）"
            report["errors"].append(msg)
            report["raw_preview"] = (raw or "")[:400]
            return self._error_output(report, msg)

        plan = normalize_plan(
            plan_obj, page_count=page_count, tier=tier, style_hint=style_hint,
        )
        panel_narratives = build_panel_narratives(plan)
        page_narrative = build_page_narrative(plan, panel_narratives)

        report.update({
            "stage": "done",
            "title": plan.get("title"),
            "layouts": [p["layout"] for p in plan["pages"]],
            "panels": sum(len(p["panels"]) for p in plan["pages"]),
            "characters": len(plan.get("characters") or []),
        })
        _logger.warning(
            "[comic_page_diverge] 完成：%d 页 / %d 格 / 档位 %s / 模板 %s",
            len(plan["pages"]), report["panels"], tier, report["layouts"],
        )
        return {
            "panel_plan": plan,
            "panel_narratives": panel_narratives,
            "narrative_text": page_narrative,
            "comic_report": report,
        }

    def _error_output(self, report: Dict[str, Any], msg: str) -> Dict[str, Any]:
        report = dict(report or {})
        report["stage"] = "fail"
        report.setdefault("errors", []).append(msg)
        return {
            "panel_plan": {},
            "panel_narratives": [],
            "narrative_text": "",
            "comic_report": report,
        }


if __name__ == "__main__":
    import argparse
    import asyncio

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()
    if args.json:
        plugin = ComicPageDivergePlugin()
        result = asyncio.run(plugin.execute(json.loads(args.json), {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
