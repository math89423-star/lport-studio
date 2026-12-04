"""Story Text Plugin (v0.2) — 执行侧故事文本：发散 → 成稿 → 拆镜。

定位（A向）：不原创构想，只把输入（Suli 交付包或前提原文）生产为三文本
（梗概/剧本/分镜表）。System prompt 取自 skills/suli/（Suli 原样搬运，
drama-director 含 LICENSE/PROVENANCE），三段 LLM 调用严格串行。

v0.2: 配图输入（垫图 edit_image + 参考图 ref_images）经 VLM 描述为文字后
注入三段 prompts；图片失败只记 errors 并降级纯文本，不中断管线。

管线:
  1. 输入 premise_text 或 package_json 或配图（至少其一）
  2. 配图? → VLM 逐张描述 → 视觉依据文本
  3. diverge: creative-divergence → 3-5 方向 + Top1
  4. draft: short-drama-write → beats + script_md
  5. split: short-drama-storyboard → shots_json
  6. lint: shot 必备字段/对白署名检查 → warnings
"""

import asyncio
import json
import re
from pathlib import Path
from typing import Dict, Any, List

from pydantic import BaseModel

import sys
plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig
from .schemas import StoryTextInput, StoryTextOutput

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient
except ImportError:
    from functional.common.llm.llm_client import LLMClient

_SKILL_ROOT = Path(__file__).parent / "skills" / "suli"


# ── VLM 配图描述 prompt ──
# 垫图（edit）是改画底图，参考图（ref）是只看不改的视觉参照；
# 统一描述为可复现的客观视觉事实，供三段文本 prompts 作视觉依据。
_VLM_DESCRIBE_PROMPT = (
    "请用中文描述这张图片的视觉内容，作为故事文本生产的视觉依据。\n"
    "包括：主体/角色外貌、服装、姿态表情、场景环境、构图景别、"
    "光影色温、色彩倾向、渲染质感。\n"
    "只写可复现的客观视觉事实，不确定的写「无法判断」，不要猜测；"
    "一段连贯自然语言（中文，200-400 字），不要 JSON，不要列表。"
)


def _read_skill(*parts: str) -> str:
    """读 staged skill 文本（缺失返回空串，不抛错）。"""
    try:
        return (_SKILL_ROOT.joinpath(*parts)).read_text(encoding="utf-8")
    except Exception:
        return ""

# ── 工具调用文本泄漏防线（v0.4）─────────────────────────────────────────
# agentic 模型（如 mimo）看到 SKILL.md 会自己想去读文件，而本链没声明工具，
# 于是把 <tool_call><function=shell>cat /app/AGENTS.md ...</tool_call> 当正文吐出来。
# 这不是内容问题，是格式污染：剥掉；剥完为空就带硬约束重试一次；仍为空 → 报错，
# 不许"completed + 空输出"这种假完成。
_TOOL_CALL_RE = re.compile(
    r"<tool_call>[\s\S]*?</tool_call>|</?tool_call>|<function=[\s\S]*?</function>",
    re.IGNORECASE,
)
_NO_TOOL_HINT = (
    "\n\n[格式硬约束] 直接输出正文。不要调用任何工具，不要读取文件，"
    "不要输出 <tool_call> / <function=...> 之类的标记。"
)


def _strip_tool_calls(txt: str) -> str:
    """剥离工具调用文本块，返回剩余正文（可能为空串）。"""
    if not txt:
        return ""
    return _TOOL_CALL_RE.sub("", txt).strip()


# ── 正文清洗 ──────────────────────────────────────────────────────────


def _mark_refusal(report: Dict[str, Any], stage: str, e: Exception) -> bool:
    """云端内容审查拒绝打标（提供商侧政策，代码侧改不了审核本身）。

    命中时 report 记 refusal=content_filter + refused_stage + suggested_action=local_retry，
    前端可据此出一键转本地按钮；未命中返回 False，调用方照常记 errors。
    """
    code = str(getattr(e, "code", "") or "")
    msg = str(e)
    if "CONTENT_MODERATION" in code or "内容审核拒绝" in msg or "content_filter" in msg:
        report["refusal"] = "content_filter"
        report["refused_stage"] = stage
        report["suggested_action"] = "local_retry"
        return True
    return False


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


def lint_shots(shots: List[Dict[str, Any]]) -> List[str]:
    """分镜门禁：shot 必备字段检查（纯函数，可无 LLM 测试）。

    互贴兼容：duration_s/duration_seconds 互为别名，
    crop/framing.size 互为别名，任一存在即算通过。
    """
    warnings: List[str] = []
    if not shots:
        return ["shots 为空"]
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            warnings.append(f"shot[{i}] 非对象")
            continue
        if not s.get("shot_id"):
            warnings.append(f"shot[{i}] 缺字段 shot_id")
        if not s.get("duty_cn") and not s.get("purpose"):
            warnings.append(f"shot[{i}] 缺字段 duty_cn")
        dur = s.get("duration_s", s.get("duration_seconds"))
        if dur is None or (isinstance(dur, str) and not str(dur).strip()):
            warnings.append(f"shot[{i}] 缺字段 duration_s")
        elif not isinstance(dur, (int, float)):
            warnings.append(f"shot[{i}] duration_s 非数字")
        framing = s.get("framing") if isinstance(s.get("framing"), dict) else {}
        if not s.get("crop") and not framing.get("size"):
            warnings.append(f"shot[{i}] 缺字段 crop")
    return warnings


# ── L-Port 6字段 <-> Suli scriptboard 最小互贴子集 ──
# L-Port 保持 6 字段为生产口径（thin-LLM 稳定、token 省）；
# Suli 原生是重型 shot-template（20+字段，见
# skills/suli/short-drama-storyboard/assets/shot-template.jsonl）。
# 互贴只保证最小子集双向可搬运，不把重型全字段搬进 L-Port 输出。
_CROP_TO_SULI_SIZE = {
    "wide": "wide",
    "medium": "medium",
    "close": "close",
    "extreme_wide": "extreme_wide",
    "medium_close": "medium_close",
    "close_up": "close_up",
    "extreme_close_up": "extreme_close_up",
    "detail": "detail",
}

_SULI_SIZE_TO_CROP = {v: k for k, v in _CROP_TO_SULI_SIZE.items()}


def to_suli_shots(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """L-Port shots -> Suli 可粘贴最小 shots（纯函数）。

    映射：shot_id 直通；duty_cn -> purpose；
    duration_s -> duration_seconds（双写保留）；
    crop -> framing.size（双写保留）；
    sound_cn/key_text_en 直通透传。
    Suli 重型必填（source_refs/location_binding/asset_bindings/
    start_boundary/end_boundary）留空由 Suli 侧补，不在本函数编造。
    duty_en/key_text_en 有就透传（video_prompt 只吃英文动作，缺英文占位不明示中文）。
    """
    out: List[Dict[str, Any]] = []
    for s in shots or []:
        if not isinstance(s, dict):
            continue
        framing = s.get("framing") if isinstance(s.get("framing"), dict) else {}
        crop = s.get("crop") or framing.get("size") or "medium"
        dur = s.get("duration_s", s.get("duration_seconds"))
        try:
            dur_num = float(dur) if dur is not None else 5
        except Exception:
            dur_num = 5
        size = _CROP_TO_SULI_SIZE.get(str(crop), str(crop))
        out.append({
            "shot_id": s.get("shot_id", ""),
            "status": "candidate",
            "purpose": s.get("duty_cn") or s.get("purpose") or "",
            "duty_en": s.get("duty_en", ""),
            "duration_seconds": dur_num,
            "duration_s": dur_num,
            "framing": {"size": size},
            "crop": str(crop),
            "sound_cn": s.get("sound_cn", ""),
            "key_text_en": s.get("key_text_en", ""),
        })
    return out


def from_suli_shots(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Suli shots -> L-Port 6字段（纯函数，手工贴入方向）。

    取：shot_id；purpose -> duty_cn；duration_seconds -> duration_s；
    framing.size -> crop；sound_cn/key_text_en/duty_en 直通。
    """
    out: List[Dict[str, Any]] = []
    for s in shots or []:
        if not isinstance(s, dict):
            continue
        framing = s.get("framing") if isinstance(s.get("framing"), dict) else {}
        size = framing.get("size") or s.get("crop") or "medium"
        crop = _SULI_SIZE_TO_CROP.get(str(size), str(size))
        dur = s.get("duration_seconds", s.get("duration_s"))
        try:
            dur_num = float(dur) if dur is not None else 5
        except Exception:
            dur_num = 5
        out.append({
            "shot_id": s.get("shot_id", ""),
            "duty_cn": s.get("duty_cn") or s.get("purpose") or "",
            "duty_en": s.get("duty_en", ""),
            "duration_s": dur_num,
            "crop": crop,
            "sound_cn": s.get("sound_cn", ""),
            "key_text_en": s.get("key_text_en", ""),
        })
    return out


def lint_dialogue(script_md: str) -> List[str]:
    """对白门禁：每行对白须有署名（纯函数）。"""
    warnings: List[str] = []
    if not script_md:
        return ["script 为空"]
    pat = re.compile(r"^\s*([^：:\s\[\]#\-*]{1,12})\s*[:：]\s*.+", re.M)
    if not pat.search(script_md):
        warnings.append("未发现署名对白行（谁：台词）")
    return warnings


class StoryTextPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.llm_client = LLMClient()
        # ImageProcessor 延迟导入，避免 vision_blueprint 未安装时报错
        # （复用 intent_divergence/plugin.py:139-149 同 pattern）。
        self._image_processor = None

    @property
    def image_processor(self):
        if self._image_processor is None:
            try:
                from app.plugins.functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
                    ImageProcessor,
                )
            except ImportError:
                from functional.visual_blueprint_system.vision_blueprint.core.image_processor import (
                    ImageProcessor,
                )
            self._image_processor = ImageProcessor()
        return self._image_processor

    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="story_text",
            display_name="故事文本",
            version="0.2.0",
            author="L-Port Team",
            description="执行侧故事文本生产：发散→成稿→拆镜三段串行，直出梗概/剧本/分镜表。",
            tags=["故事", "剧本", "分镜", "文本", "文本处理", "执行"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        llm_field = StoryTextInput.model_fields["llm_config_id"]
        if llm_field.json_schema_extra:
            try:
                llm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
                llm_field.default = self.llm_client.get_default_llm_config_id()
            except Exception:
                pass
        vlm_field = StoryTextInput.model_fields["vlm_config_id"]
        if vlm_field.json_schema_extra:
            try:
                vlm_field.json_schema_extra["options"] = self.llm_client.get_llm_config_options()
            except Exception:
                pass
        return StoryTextInput

    def get_output_schema(self) -> type[BaseModel]:
        return StoryTextOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "premise_text": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "package_json": PluginParameterConfig(pinnable=True, importance=9, default_pinned=False),
            "edit_image": PluginParameterConfig(pinnable=True, importance=9, default_pinned=True),
            "ref_images": PluginParameterConfig(pinnable=True, importance=8, default_pinned=True),
            "mode": PluginParameterConfig(pinnable=True, importance=8, default_pinned=True),
            "llm_config_id": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
            "vlm_config_id": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        }

    async def _describe_images(
        self,
        jobs: List[Dict[str, str]],
        vlm_config: Dict[str, Any],
        report: Dict[str, Any],
    ) -> str:
        """配图 → VLM 逐张描述 → 视觉依据文本。单张失败记 errors 并跳过，不中断。

        jobs: [{role: 'edit垫图'|'ref参考图N', url}]。返回拼好的视觉依据块（可为空串）。
        """
        import logging as _logging
        _logger = _logging.getLogger(__name__)
        descs: List[str] = []
        for job in jobs:
            role, url = job["role"], job["url"]
            try:
                # 云端 VLM 统一 2048 长边（巨图烧 token 不涨精度，见 vision_blueprint 同策略）
                b64, mime = self.image_processor.encode_image
                text, trunc, _ = await self.llm_client.call_api(
                    llm_config=vlm_config,
                    system_prompt=_VLM_DESCRIBE_PROMPT,
                    user_prompt=f"这张是{role}，请描述。",
                    image_base64=b64,
                    image_mime=mime,
                    requested_max_tokens=1024,
                    json_mode=False,
                )
                if trunc:
                    _logger.warning("[story_text] %s VLM 输出截断: %s", role, trunc.get("hint", ""))
                text = (text or "").strip()
                if text:
                    descs.append(f"【{role}】{text}")
            except Exception as e:
                report["errors"].append(f"{role}分析失败: {e}")
                _logger.error("[story_text] %s 分析失败: %s", role, e)
        report["images_analyzed"] = len(descs)
        report["image_descriptions"] = descs
        if not descs:
            return ""
        return "视觉依据（配图 VLM 描述，创作时保持一致）：\n" + "\n".join(descs)

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        import logging as _logging
        _logger = _logging.getLogger(__name__)

        premise_text = (inputs.get("premise_text", "") or "").strip()
        package_json = inputs.get("package_json") or {}
        mode = (inputs.get("mode", "full") or "full").strip()
        llm_config_id = inputs.get("llm_config_id", "") or ""
        edit_image = inputs.get("edit_image") or ""
        ref_images = inputs.get("ref_images") or []
        if isinstance(ref_images, str):
            ref_images = [ref_images] if ref_images.strip() else []
        vlm_config_id = inputs.get("vlm_config_id", "") or llm_config_id

        report: Dict[str, Any] = {"stage": "init", "mode": mode, "llm_calls": 0, "warnings": [], "errors": [],
                                  "images_analyzed": 0, "image_descriptions": []}

        seed = premise_text
        if package_json:
            eps = package_json.get("episode_id", "")
            shots = package_json.get("shots", [])
            seed_bits = [f"交付包 {package_json.get('package_id', '')}（{eps}）",
                         f"共 {len(shots)} 镜"]
            first = (shots or [{}])[0]
            if isinstance(first, dict) and first.get("assembled_en"):
                seed_bits.append(f"首镜：{first['assembled_en'][:120]}")
            seed = (premise_text + "\n" + "\n".join(seed_bits)).strip() if premise_text else "\n".join(seed_bits)

        # ── 配图：VLM 逐张描述为文字，注入后段 prompts ──
        jobs: List[Dict[str, str]] = []
        if isinstance(edit_image, str) and edit_image.strip():
            jobs.append({"role": "edit垫图", "url": edit_image.strip()})
        for i, u in enumerate(ref_images):
            if isinstance(u, str) and u.strip():
                jobs.append({"role": f"ref参考图{i + 1}", "url": u.strip()})
        visual_basis = ""
        if jobs:
            try:
                vlm_config = self.llm_client.get_llm_config_from_db(vlm_config_id)
            except Exception as e:
                report["errors"].append(f"VLM 配置不可用（跳过配图）: {e}")
                vlm_config = {}
            if vlm_config:
                report["stage"] = "describing_images"
                visual_basis = await self._describe_images(jobs, vlm_config, report)
            if visual_basis:
                seed = (seed + "\n\n" + visual_basis).strip() if seed else visual_basis

        if not seed:
            report["errors"].append("premise_text、package_json、配图至少需要一个")
            return {"premise_cn": "", "beats_json": [], "script_md": "",
                    "shots_json": [], "story_report": report}

        try:
            llm_config = self.llm_client.get_llm_config_from_db(llm_config_id)
        except Exception as e:
            report["errors"].append(f"LLM 配置不可用: {e}")
            return {"premise_cn": "", "beats_json": [], "script_md": "",
                    "shots_json": [], "story_report": report}
        report["llm_provider"] = llm_config.get("provider", "")
        report["llm_model"] = llm_config.get("model", "")

        premise_cn, beats, script_md, shots = "", [], "", []

        async def _ask(sys_p: str, user_p: str) -> str:
            """调 LLM 并剥掉工具调用污染；空了带硬约束重试一次。"""
            r = await self.llm_client.chat(sys_p, user_p, llm_config=llm_config, read_timeout=300)
            report["llm_calls"] += 1
            txt = _strip_tool_calls(r.get("content", "") or "")
            if not txt.strip():
                r2 = await self.llm_client.chat(sys_p, user_p + _NO_TOOL_HINT,
                                                llm_config=llm_config, read_timeout=300)
                report["llm_calls"] += 1
                txt = _strip_tool_calls(r2.get("content", "") or "")
                if txt.strip():
                    report["warnings"].append("首次回复是工具调用文本，已按硬约束重试")
                else:
                    report["errors"].append("模型只输出工具调用文本，重试后仍为空（疑似模型误判为 agent 任务）")
            return txt

        # ── 段1 diverge ──
        if mode in ("diverge", "draft", "full"):
            report["stage"] = "diverging"
            sys_p = _read_skill("creative-divergence", "SKILL.md")
            user_p = (f"前提：{seed}\n\n请发散 3-5 个异质方向并收敛 Top1，"
                      f"最后给出 200-400 字中文梗概（## 梗概起头）。")
            try:
                txt = await _ask(sys_p, user_p)
                # 标题行整行吃掉：模型常写「## 梗概起头」，旧写法会把「起头」带进正文
                m = re.search(r"##\s*梗概[^\n]*\n?([\s\S]*)", txt)
                premise_cn = m.group(1).strip()[:1200] if m else txt.strip()[:1200]
            except Exception as e:
                _mark_refusal(report, "diverge", e)
                report["errors"].append(f"diverge 失败: {e}")

        # ── 段2 draft ──
        if mode in ("draft", "full") and (premise_cn or seed):
            report["stage"] = "drafting"
            sys_p = _read_skill("short-drama-write", "SKILL.md") + "\n\n" + _read_skill(
                "short-drama-write", "references", "screenplay-format.md")
            basis = premise_cn or seed
            user_p = (f"梗概：{basis[:1500]}\n\n请输出两部分："
                      f"1) beats JSON 数组（beat_id/function/text_cn， phen```json 包裹）；"
                      f"2) 剧本 Markdown（场景+动作+署名对白，用 ## 场景起头）。")
            try:
                txt = await _ask(sys_p, user_p)
                j = _extract_json(txt)
                if isinstance(j, list):
                    beats = [b for b in j if isinstance(b, dict)][:24]
                m = re.search(r"##\s*场景([\s\S]*)", txt)
                script_md = ("## 场景" + m.group(0)[6:]).strip()[:6000] if m else txt.strip()[:6000]
            except Exception as e:
                _mark_refusal(report, "draft", e)
                report["errors"].append(f"draft 失败: {e}")

        # ── 段3 split ──
        if mode in ("split", "full"):
            report["stage"] = "splitting"
            sys_p = _read_skill("short-drama-storyboard", "SKILL.md")
            basis = script_md or premise_cn or seed
            user_p = (f"剧本/梗概：{basis[:2000]}\n\n请拆 1-8 镜，只输出 JSON 数组"
                      f"（shot_id/duty_cn/duration_s/crop/sound_cn/key_text_en），```json 包裹。")
            try:
                txt = await _ask(sys_p, user_p)
                j = _extract_json(txt)
                if isinstance(j, list):
                    shots = [s for s in j if isinstance(s, dict)][:16]
            except Exception as e:
                _mark_refusal(report, "split", e)
                report["errors"].append(f"split 失败: {e}")

        # ── 门禁（确定性）──
        report["stage"] = "done"
        report["warnings"] = lint_shots(shots) if shots or mode in ("split", "full") else []
        report["warnings"] += lint_dialogue(script_md) if script_md else []

        _logger.info("[story_text] 完成 mode=%s calls=%d shots=%d warnings=%d images=%d",
                     mode, report["llm_calls"], len(shots), len(report["warnings"]),
                     report.get("images_analyzed", 0))
        return {"premise_cn": premise_cn, "beats_json": beats, "script_md": script_md,
                "shots_json": shots, "story_report": report}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()

    if args.json:
        # CLI 独立运行需要 Flask app context（取 LLM 配置）；后端源码可达时自动建
        try:
            backend_src = Path(__file__).parent.parent.parent.parent / "backend" / "src"
            if str(backend_src) not in sys.path:
                sys.path.insert(0, str(backend_src))
            from src import create_app
            _app = create_app()
            _app.app_context().push()
        except Exception as e:
            print(json.dumps({"cli_warning": f"app context 未建立: {e}"}, ensure_ascii=False))
        inputs = json.loads(args.json)
        plugin = StoryTextPlugin()
        result = asyncio.run(plugin.execute(inputs, {}))
        print(json.dumps(result, ensure_ascii=False, indent=2))
