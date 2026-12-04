"""Blueprint to Mango 3 Prompt Plugin - 蓝图转 Mango 3（mage 平台）通用自然语言提示词

Mango 是 mage 平台（api.mage.space）的旗舰图像模型族，当前代 `mango-v3`（另有
`mango-v3s` 到 3K、`mango-v2` 到 4K、`mango` 一代）。它的形态与 Seedream 同为
自然语言，但有两处硬差异，翻译时必须吃住：

1. **@handle 提及**：prompt 里写 `@名字` 挂载账号已保存的角色（Characters）与参考图
   （References），Mango 3 / 3S / 2 支持（共享 10 张额度），Mango 一代不支持；
   凭空造的 handle 会被接口 400 拒绝 → 只保留原文里真实存在的 handle。
2. **无负向栏**：接口没有 negative_prompt 字段，不产出负向段。

平台参数（分辨率 1K/2K、比例 9 档、seed、参考图槽位）由平台侧决定，不进提示词。

task_type=img2img 时输出 Edit 指令形态（keep / change 各一句），垫图由 `image` /
`additional_images` 承载。实现壳：翻译管线见公共基类 FamilyTranslatorBase；
skill 独立见 skills/。
"""
from pydantic import BaseModel, Field
from typing import Dict, Any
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

# 兼容旧引用（测试/外部）：白名单唯一来源见基类
_ALLOWED_TASK_MODES = FamilyTranslatorBase._ALLOWED_TASK_MODES
_ALLOWED_PROMPT_TASK_TYPES = FamilyTranslatorBase._ALLOWED_PROMPT_TASK_TYPES


class BlueprintToMango3Input(BaseModel):
    """输入 Schema - 按 node_io_contract.md §4.2"""
    visual_blueprint: Dict[str, Any] = Field(
        description="SlimBlueprintIR v2.0 (meta + dimension_narratives + key_concepts)",
        json_schema_extra={"portType": "json"},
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
        description="提示词形态：txt2img=生成段落，img2img=Edit 指令（垫图进管线）",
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


class BlueprintToMango3Output(BaseModel):
    """输出 Schema - 按 node_io_contract.md §4.3"""
    prompt: str = Field(
        description="生成的提示词（干净，不含任何安全/审计文本）",
        json_schema_extra={"portType": "text"},
    )
    safety_report: Dict[str, Any] = Field(
        description="post_scan 安全扫描报告",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class BlueprintToMango3Plugin(FamilyTranslatorBase):
    """提示词生成（Mango 3）（实现见公共基类 FamilyTranslatorBase；skill 独立见 skills/）。"""

    PLUGIN_NAME = "blueprint_to_mango3"
    DISPLAY_NAME = "提示词生成（Mango 3）"
    DESCRIPTION = (
        "将视觉蓝图 IR 转写为 Mango 3（mage 平台 mango-v3）可消费的英文自然语言提示词："
        "主体→场景→光→取景，@handle 挂载角色/参考图，无负向栏，平台参数不进提示词。"
    )
    TAGS = ["蓝图", "Translator", "Mango3", "Mage", "AI绘画", "VB", "VB_翻译"]
    SKILL_NAME = "mango3_translator"
    REQUESTED_MAX_TOKENS = 1000
    PROMPT_FAMILY_USES_TAGS = False  # 自然语言家族：水位用描述句写，不给 tag 串
    SUPPORTS_LANGUAGE = True
    SUPPORTS_TASK_TYPE = True
    INPUT_MODEL = BlueprintToMango3Input
    OUTPUT_MODEL = BlueprintToMango3Output

    def __init__(self):
        super().__init__()
        # SkillLoader 靠调用栈帧定位 skills 目录，必须在此处实例化
        self.skill_loader = SkillLoader()

    def _build_user_prompt(
            self, ir: Dict[str, Any], language: str, *,
            effective_task_mode: str | None = None, task_type: str = "txt2img",
    ) -> str:
        """将 SlimBlueprintIR v2.0 序列化为 LLM 可读文本。

        v2.0: panoramic_narrative → director_notes 维度；fact_card → key_concepts。
        末尾附任务形态（txt2img 生成 / img2img 编辑），skill 按此选择输出形态。
        """
        if effective_task_mode is None:
            effective_task_mode = ir.get("meta", {}).get("task_mode", "general")
        parts = []

        dims = ir.get("dimension_narratives", {})

        # 创作概要 — director_notes 替代旧 panoramic_narrative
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

        # 维度叙事 — 16 维
        parts.append("")
        parts.append("## 维度叙事")
        dim_labels = {
            "character": "角色", "body": "身体特征", "clothing": "服装",
            "pose": "姿态", "expression": "表情",
            "composition": "构图", "scene": "场景",
            "lighting": "光影", "object": "物体/道具",
            "style": "风格", "quality": "画质",
            "artist": "画师", "franchise": "IP/系列", "other": "其他",
            "relationship": "关系层（要素之间的关系，不是第二份要素清单）",
        }
        for key, label in dim_labels.items():
            d = dims.get(key, {})
            cn = d.get("cn", "") if d else ""
            en = d.get("en", "") if d else ""
            if cn or en:
                parts.append(f"- {label}: CN={cn} | EN={en}")

        # 关键概念 — 替代旧 fact_card
        kcs = ir.get("key_concepts", [])
        if kcs:
            parts.append("")
            parts.append("## 关键概念 (Key Concepts) — 概念骨架")
            by_dim: dict = {}
            for kc in kcs:
                dim = kc.get("dimension", "other")
                by_dim.setdefault(dim, []).append(kc)
            DIM_LABEL_CN: dict = {
                "character": "角色", "body": "体型", "clothing": "服装",
                "pose": "姿态", "expression": "表情", "composition": "构图",
                "scene": "场景", "lighting": "光影", "object": "道具",
                "style": "风格", "quality": "画质", "artist": "画师",
                "franchise": "IP", "other": "其他", "director_notes": "导演备注",
            }
            for dim, concepts in by_dim.items():
                label = DIM_LABEL_CN.get(dim, dim)
                parts.append(f"  [{label}]")
                for c in concepts:
                    cn = c.get("text_cn", "")
                    en = c.get("text_en", "")
                    importance = c.get("importance", "")
                    source = c.get("source", "")
                    entry = f"    - [{importance}] {cn}"
                    if en:
                        entry += f" (EN: {en})"
                    if source:
                        entry += f" [来源:{source}]"
                    parts.append(entry)
        else:
            parts.append("")
            parts.append("## 关键概念 (Key Concepts) — 本蓝图未单列此项，请直接从上方维度叙事提取要点，勿视为信息缺失")

        meta = ir.get("meta", {})
        parts.append("")
        parts.append(f"## 元信息: source_type={meta.get('source_type')}, task_mode={effective_task_mode}")
        parts.append("")
        if task_type == "img2img":
            parts.append(
                "## 任务形态: img2img（垫图编辑）— 输出 Edit 指令形态"
                "（keep 保留什么 / change 改成什么，各一句），垫图走 image / additional_images 通道。"
            )
        else:
            parts.append(
                "## 任务形态: txt2img（生成）— 输出英文自然语言提示词："
                "主体 → 场景 → 光 → 取景（景别+镜头），逗号串联的连贯短句。"
            )
        parts.append(
            "## @handle 提示: 只保留原文里真实出现过的 @名字（账号已保存的角色/参考图），"
            "没有就给自然语言描述，不要凭空造 handle。"
        )
        parts.append(
            "## 平台参数: 分辨率（1K/2K/3K）、比例、步数、seed 一律不写进提示词。"
        )

        return "\n".join(parts)


if __name__ == "__main__":
    import asyncio
    import json
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        inputs = json.loads(args.json)
        plugin = BlueprintToMango3Plugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
