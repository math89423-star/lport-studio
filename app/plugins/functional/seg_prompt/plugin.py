"""Seg Prompt Plugin (v0.1) — 一镜一 seg，把分镜表写成可直接生成的提示词。

定位：只做分镜→提示词的"写稿"段，不做自动化生成执行（人工粘贴投产）。
输入 story_text 的四 outputs（主用 shots_json），输出每 seg 中文导演式
提示词 + 英文关键帧句 + 台词照抄 + 参考待补清单。

v0.1 约定（）：
  1. seg 粒度 = 一镜一 seg（shots_json 无地点/场景字段，无法按地点组切）。
  2. 口径 = 中文导演式中性版，不绑定 H3/PixAI 任一方言，人工粘贴时按目标工具微调。
  3. 台词照抄 sound_cn，不做角色署名结构化（待定事项挂起）。
  4. 参考图一律记"待补"，绝不声称 REF（SHT-23：无真实文件不绑图）。

管线:
  1. 输入 shots_json（+ script_md/beats_json/premise_cn 作上下文，至少其一非空）
  2. 确定性骨架：SEG-01…NN + duration_s 直传 + 台词照抄 + key_text_en 直传
  3. LLM 一次调用：补 director_cn（中文导演描述）+ camera_note（只写有职责的运镜/固定）
  4. 门禁：必备字段/时长正数/总和（SHT-16 算术和口径）→ warnings
"""

import json
import re
from pathlib import Path
from typing import Dict, Any, List

from pydantic import BaseModel, Field

import sys
plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient
except ImportError:
    from functional.common.llm.llm_client import LLMClient

# 单集量程上限（90s 一集约 8-15 镜；超限只告警不截断，截断会静默丢镜）
_MAX_SEGS_SOFT = 16


# ── 中性导演式 system prompt（中文导演描述 + 相机句纪律）──
_SYS_PROMPT = (
    "你是分镜提示词写稿员。把给定分镜逐镜写成中文导演式提示词，"
    "只输出 JSON 数组（```json 包裹），数组每项恰含三个键："
    "seg_id（照抄输入）、director_cn、camera_note。\n"
    "director_cn 规则：短陈述句，一句一事实；写清谁在画面、唯一动作、"
    "景别、声音/台词（台词必须逐字照抄输入的 dialogue_cn，一个字不许改）；"
    "只写本镜会变的东西，不复述静止外观；不编造参考图、文件名、ID、"
    "具体人名外貌（输入没给的不要加）。\n"
    "camera_note 规则：只有运镜/固定机位承担注意力、压力、揭示或节奏职责时才写"
    "（如实写'固定机位：…'或'推镜：…'）；无职责写空串，不要为填空而写。"
)


class SegPromptInput(BaseModel):
    """输入 Schema — seg_prompt v0.1"""
    shots_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="分镜表 [{shot_id, duty_cn, duration_s, crop, sound_cn, key_text_en}]（来自 story_text）",
        json_schema_extra={"portType": "json"},
    )
    script_md: str = Field(
        default="",
        description="剧本正文（上下文，供导演描述对齐，选填）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    beats_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="节拍表 [{beat_id, function, text_cn}]（上下文，选填）",
        json_schema_extra={"portType": "json"},
    )
    premise_cn: str = Field(
        default="",
        description="定稿梗概（上下文，选填）",
        json_schema_extra={"portType": "text", "format": "textarea"},
    )
    llm_config_id: str = Field(
        default="",
        description="LLM 配置（空=默认激活配置）",
        json_schema_extra={"portType": "enum", "options": []},
    )


class SegPromptOutput(BaseModel):
    """输出 Schema — seg_prompt v0.1"""
    seg_prompts_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="每 seg 提示词 [{seg_id, shot_id, duration_s, director_cn, "
                    "key_text_en, dialogue_cn, camera_note, ref_status, ref_missing}]",
        json_schema_extra={"portType": "json"},
    )
    seg_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="过程诊断（segs/total_s/llm_calls/warnings/errors）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


def _extract_json(text: str) -> Any:
    """从 LLM 输出中提取首个 JSON 对象/数组，失败返回 None。"""
    if not text:
        return None
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    cand = m.group(1) if m else text
    for pat in (r"\[.*\]", r"\{.*\}"):
        mm = re.search(pat, cand, re.S)
        if mm:
            try:
                return json.loads(mm.group(0))
            except Exception:
                continue
    return None


def build_skeleton(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """确定性骨架：一镜一 seg，字段直传 + 台词照抄 + 参考记待补（纯函数）。"""
    segs: List[Dict[str, Any]] = []
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            s = {}
        shot_id = s.get("shot_id") or f"shot_{i + 1:02d}"
        seg = {
            "seg_id": f"SEG-{i + 1:02d}",
            "shot_id": shot_id,
            "duration_s": s.get("duration_s"),
            # 台词照抄：不署名结构化、不改写（裁定 #4 挂起前的约定）
            "dialogue_cn": s.get("sound_cn") or "",
            # 英文关键帧句直传上游
            "key_text_en": s.get("key_text_en") or "",
            "duty_en": s.get("duty_en") or "",
            "duty_cn": s.get("duty_cn") or "",
            "crop": s.get("crop") or "",
            "director_cn": "",
            "camera_note": "",
            # 无真实文件，SHT-23：只能记待补
            "ref_status": "待补",
            "ref_missing": ["起始帧画面"],
        }
        segs.append(seg)
    return segs


def lint_segs(segs: List[Dict[str, Any]]) -> List[str]:
    """seg 门禁：必备字段/时长正数（纯函数，可无 LLM 测试）。"""
    warnings: List[str] = []
    if not segs:
        return ["segs 为空"]
    if len(segs) > _MAX_SEGS_SOFT:
        warnings.append(f"seg 数 {len(segs)} 超单集量程 {_MAX_SEGS_SOFT}（只告警不截断）")
    for i, g in enumerate(segs):
        if not g.get("shot_id"):
            warnings.append(f"seg[{i}] 缺 shot_id")
        d = g.get("duration_s")
        if d is None:
            warnings.append(f"seg[{i}] duration_s 未定（显式挂起，非漏记）")
        elif not isinstance(d, (int, float)) or d <= 0:
            warnings.append(f"seg[{i}] duration_s 非正数")
    return warnings


def total_seconds(segs: List[Dict[str, Any]]) -> float:
    """SHT-16 口径：总和 = 数值时长算术和，未定不进总和（纯函数）。"""
    total = 0.0
    for g in segs:
        d = g.get("duration_s")
        if isinstance(d, (int, float)) and d > 0:
            total += d
    return total


def merge_llm(segs: List[Dict[str, Any]], items: Any) -> int:
    """把 LLM 数组按 seg_id 合入骨架（director_cn/camera_note），返回合入数（纯函数）。"""
    if not isinstance(items, list):
        return 0
    by_id = {g["seg_id"]: g for g in segs}
    n = 0
    for it in items:
        if not isinstance(it, dict):
            continue
        g = by_id.get(it.get("seg_id", ""))
        if g is None:
            continue
        if isinstance(it.get("director_cn"), str) and it["director_cn"].strip():
            g["director_cn"] = it["director_cn"].strip()[:1200]
            n += 1
        if isinstance(it.get("camera_note"), str):
            g["camera_note"] = it["camera_note"].strip()[:300]
    return n


class SegPromptPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="seg_prompt",
            display_name="分镜提示词",
            version="0.1.0",
            author="L-Port Team",
            description="一镜一 seg，把分镜表写成可直接生成的中文导演式提示词（含英文关键帧句与参考待补清单）。",
            tags=["分镜", "提示词", "文本", "文本处理", "执行"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = SegPromptInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            try:
                llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
                llm_field.default = self.llm_client.get_default_llm_config_id()
            except Exception:
                pass
        return SegPromptInput

    def get_output_schema(self) -> type[BaseModel]:
        return SegPromptOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "shots_json": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "script_md": PluginParameterConfig(pinnable=True, importance=8, default_pinned=False),
            "beats_json": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "premise_cn": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        shots = inputs.get("shots_json") or []
        script_md = (inputs.get("script_md", "") or "").strip()
        beats = inputs.get("beats_json") or []
        premise_cn = (inputs.get("premise_cn", "") or "").strip()
        llm_config_id = inputs.get("llm_config_id", "") or ""

        report: Dict[str, Any] = {"stage": "init", "llm_calls": 0,
                                  "warnings": [], "errors": []}

        if not shots and not script_md and not beats and not premise_cn:
            report["errors"].append("shots_json、script_md、beats_json、premise_cn 至少需要一个")
            return {"seg_prompts_json": [], "seg_report": report}

        # ── 确定性骨架（无 LLM 也可出）──
        report["stage"] = "skeleton"
        clean = [s for s in shots if isinstance(s, dict)]
        segs = build_skeleton(clean)
        if not segs:
            report["warnings"].append("shots_json 为空：只有上下文文本，无 seg 可写（等 story_text 先拆镜）")
            report["stage"] = "done"
            return {"seg_prompts_json": [], "seg_report": report}

        # ── LLM 一次调用：补 director_cn + camera_note ──
        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            report["errors"].append(f"LLM 配置不可用（只出骨架）: {e}")
            llm_config = {}
        if llm_config:
            report["stage"] = "writing"
            brief = []
            for g in segs:
                brief.append({
                    "seg_id": g["seg_id"],
                    "duty_cn": g.get("duty_cn", ""),
                    "crop": g.get("crop", ""),
                    "duration_s": g.get("duration_s"),
                    "dialogue_cn": g.get("dialogue_cn", ""),
                    "key_text_en": g.get("key_text_en", ""),
                })
            ctx_bits = []
            if premise_cn:
                ctx_bits.append(f"梗概：{premise_cn[:600]}")
            if script_md:
                ctx_bits.append(f"剧本：{script_md[:1500]}")
            ctx = "\n".join(ctx_bits)
            user_p = (f"分镜（JSON）：{json.dumps(brief, ensure_ascii=False)[:4000]}\n"
                      f"{ctx}\n请逐 seg 写 director_cn + camera_note，只输出 JSON 数组。")
            try:
                r = await self.llm_client.chat(_SYS_PROMPT, user_p, llm_config=llm_config)
                report["llm_calls"] += 1
                merged = merge_llm(segs, _extract_json(r.get("content", "")))
                if merged == 0:
                    report["warnings"].append("LLM 输出未解析出可用 seg（骨架照出，导演描述为空）")
            except Exception as e:
                report["errors"].append(f"写稿失败（骨架照出）: {e}")
        # LLM 不可用时骨架 fallback：director_cn 用职责 + 景别拼装（标明非 LLM）
        for g in segs:
            if not g["director_cn"]:
                bits = [g.get("duty_cn", ""), f"景别{g['crop']}" if g.get("crop") else "",
                        f"声音：{g['dialogue_cn']}" if g.get("dialogue_cn") else ""]
                g["director_cn"] = "；".join(b for b in bits if b) or g.get("shot_id", "")

        # ── 门禁（确定性）──
        report["stage"] = "done"
        report["warnings"] += lint_segs(segs)
        report["total_s"] = total_seconds(segs)
        report["segs"] = len(segs)

        _logger.info("[seg_prompt] 完成 segs=%d total_s=%s calls=%d warnings=%d",
                     len(segs), report["total_s"], report["llm_calls"], len(report["warnings"]))
        return {"seg_prompts_json": segs, "seg_report": report}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        import asyncio as _asyncio
        inputs = json.loads(args.json)
        plugin = SegPromptPlugin()
        result = _asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
