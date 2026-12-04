"""Video Prompt Plugin (v0.1) — 分镜 → 目标引擎的视频提示词定稿。

定位：执行侧的"最后一遍格式定稿"。上游 story_text/seg_prompt 管文本与分镜；
本节点只把已定稿的分镜按目标视频引擎的方言组装成可直接投产的提示词全文，
不新增镜、不改动作，只输出公开安全内容。

口径同源：`skills/video/pixai-video-prompting/SKILL.md`（PixAI 视频 canonical）与
`skills/video/h3-prompt-writing/SKILL.md`（H3 字段格式）。两套格式互不通用，按 engine 分叉。

管线:
  1. 输入 shots_json（Suli 交付包或 story_text 的 shots），逐镜归一
  2. pixai：@imageN 参考行 + [0-Xs] beat + 相机动词 + Voice/SFX，按型号校准
     （时长上限 / 无音频改口型 / v2.7 运镜不写正文）
  3. h3：用上游 assembled_en/prompt 原样透传；缺则按字段骨架补
  4. 门禁：缺 shot_id / 时长非正 / 缺 prompt → warnings，不静默丢
"""

import re
from typing import Dict, Any, List

from pydantic import BaseModel, Field

import sys
from pathlib import Path
plugins_path = Path(__file__).parent.parent.parent
if str(plugins_path) not in sys.path:
    sys.path.insert(0, str(plugins_path))

from base import PluginBase, PluginMetadata, PluginParameterConfig

# ── 参考图角色短语（@imageN 行用）──
REF_ROLE_PHRASE = {
    "character": "character identity",
    "outfit": "outfit",
    "style": "art style",
    "face": "face",
    "pose": "pose",
    "scene": "scene",
    "prop": "prop",
    "ending": "ending state",
}
MAX_REFS = 6

# ── 相机动词（PixAI 真动词；v2.7 走相机下拉，正文不写）──
PIXAI_CAM = {
    "固定": "fixed shot, the camera holds still",
    "推": "the camera slowly pushes in",
    "拉": "the camera pulls back to reveal the composition",
    "摇": "the camera pans smoothly across the scene",
    "移": "the camera trucks sideways with the subject",
    "跟": "the camera tracks alongside the subject",
    "环绕": "the camera orbits the subject in a slow motion",
    "升降": "the camera cranes up",
    "手持": "handheld camera with a slight shake",
    "航拍": "the camera cranes up to a high wide view",
}

PIXAI_SFX = {
    "sfw": "quiet room tone — a slow breath — soft fabric shift",
}
PIXAI_SFX_DEFAULT = "soft room tone — light fabric movement"

# 型号能力（与 Suli 侧同一张表：时长上限 / 有无音频 / 参考图语义 / 运镜是否进正文）
PIXAI_MODELS = {
    "tsubaki-video": {"label": "Tsubaki Video", "max_s": 15, "audio": True, "ref": "multi", "last": True, "cam_in_prompt": True, "durations": [5, 10, 15]},
    "tsubaki-video-flash": {"label": "Tsubaki Video Flash", "max_s": 15, "audio": True, "ref": "multi", "last": True, "cam_in_prompt": True, "durations": [5, 10, 15]},
    "v4": {"label": "V4.0 Preview / Lite", "max_s": 15, "audio": True, "ref": "multi", "last": True, "cam_in_prompt": True},
    "v3.2": {"label": "V3.2", "max_s": 10, "audio": True, "ref": "startframe", "last": True, "cam_in_prompt": True},
    "v3.0": {"label": "V3.0 Lite", "max_s": 10, "audio": False, "ref": "startframe", "last": True, "cam_in_prompt": True},
    "v2.7": {"label": "V2.7 (High Dynamics)", "max_s": 10, "audio": False, "ref": "startframe", "last": False, "cam_in_prompt": False},
}

# 生成方式（意图由 Suli 定）：纯文本 / 首帧 / 首尾帧 / 多图参考
GEN_MODES = ("t2v", "i2v-first", "i2v-first-last", "multi-ref")

TIERS = {
    "sfw": {
        "anchor": "",
        "clause": ("Keep the content non-explicit and suitable for all audiences: "
                   "clothing remains in place, no sexual content."),
    },
}
LEGACY_TIERS = {}


def normalize_tier(v: str) -> str:
    v = (v or "").strip()
    return v if v in TIERS else ""


CJK_RE = re.compile(r"[\u3400-\u9fff]")


def _clean_anchor(text: str) -> str:
    """英文提示词正文里不塞中文锚：角色库字段是中文（身份/发型/脸）时整句丢掉，
    身份改由 @image1 / 参考图承担。中文锚混进英文正文，模型只会把它当噪声。"""
    t = (text or "").strip()
    return "" if CJK_RE.search(t) else t


def _clean_en(text: str) -> str:
    """英文动作/描述字段清洗：含 CJK 一律丢掉（与 _clean_anchor 同口径）。

    duty/desc/SFX 的中文直拼进英文正文只会当噪声；缺英文时调用方用占位 +
    ref_note/warning 明示，不拿中文硬拼。"""
    t = (text or "").strip()
    return "" if CJK_RE.search(t) else t


DIALOG = re.compile(r'^\s*([^：:\s\[\]]{1,12})\s*[:：]\s*(.+)\s*$')


def normalize_tier(v: str) -> str:
    v = (v or "").strip()
    return v if v in TIERS else LEGACY_TIERS.get(v, "")


def _norm_shot(s: Dict[str, Any], i: int) -> Dict[str, Any]:
    """分镜归一：兼容 Suli 包（id/duty_en/sound/images）与 L-Port shots（shot_id/purpose/sound_cn）。
    sound 优先 sound_en（英文 SFX），再退 sound，最后 sound_cn（中文 SFX 进 build_pixai 会被丢弃+记 ref_note）。"""
    cam = s.get("camera")
    if isinstance(cam, str):
        cam = {"crop": cam, "movement": "固定"}
    if not isinstance(cam, dict):
        cam = {}
    movement = str(cam.get("movement") or s.get("movement") or "固定").strip() or "固定"
    if movement not in PIXAI_CAM:
        movement = "固定"
    try:
        duration = float(s.get("duration_s", s.get("duration_seconds", 5)) or 5)
    except (TypeError, ValueError):
        duration = 5.0
    imgs = []
    for x in (s.get("images") or []):
        if isinstance(x, dict) and x.get("name"):
            imgs.append({"name": x["name"], "kind": x.get("kind", "ref"),
                         "role": x.get("role", ""), "desc": x.get("desc", "")})
    first_name = s.get("first_image") or ""
    if first_name and not any(x["name"] == first_name for x in imgs):
        imgs.insert(0, {"name": first_name, "kind": "first", "role": "", "desc": ""})
    if not imgs:
        for u in (s.get("fallback_refs") or [])[:MAX_REFS]:
            name = str(u or "").split("/")[-1].split("?")[0]
            if name:
                imgs.append({"name": name, "kind": "ref", "role": "character", "desc": ""})
    return {
        "shot_id": str(s.get("shot_id") or s.get("id") or f"shot_{i + 1:02d}"),
        "duty_en": str(s.get("duty_en") or "").strip(),
        "duty": str(s.get("duty") or s.get("duty_cn") or s.get("purpose") or "").strip(),
        "key_text_en": str(s.get("key_text_en") or "").strip(),
        "sound": str(s.get("sound_en") or s.get("sound") or s.get("sound_cn") or "").strip(),
        "duration_s": duration,
        "camera": {"crop": cam.get("crop", ""), "movement": movement},
        "tier": normalize_tier(s.get("tier") or ""),
        "images": imgs,
        "assembled_en": str(s.get("assembled_en") or "").strip(),
        "prompt": str(s.get("prompt") or "").strip(),
        "ref_mode": str(s.get("ref_mode") or "").strip(),
        "gen_mode": str(s.get("gen_mode") or "").strip(),
        # 镜级一张图都没有、靠立绘/本集参考图兜底：按 Multi-Reference 出，不算纯文本
        "fallback_used": (not (s.get("images") or [])) and bool(s.get("fallback_refs")),
    }


def _snap_duration(raw: float, vcfg: Dict[str, Any]):
    """时长归位：有档位的型号贴最近档（并列取小），否则按上限夹。返回 (秒数, 说明或None)。"""
    tiers = sorted(t for t in (vcfg.get("durations") or []) if t > 0)
    if tiers:
        new = min(tiers, key=lambda x: (abs(x - raw), x))
        if abs(new - raw) < 1e-6:
            return float(new), None
        return float(new), "%gs → %gs（%s档位 %s）" % (raw, new, vcfg["label"], "/".join(str(x) for x in tiers))
    new = min(max(raw, 0.5), float(vcfg["max_s"]))
    if abs(new - raw) < 1e-6:
        return new, None
    return new, None


def _ordered_refs(imgs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    first = next((x for x in imgs if x.get("kind") == "first"), None)
    lasts = [x for x in imgs if x.get("kind") == "last" and x is not first]
    others = [x for x in imgs if x is not first and x not in lasts]
    return (([first] if first else []) + lasts + others)[:MAX_REFS]


def _pixai_preformatted(text: str) -> bool:
    t = text or ""
    return ("@image" in t.lower()) or bool(re.search(r"\[\s*(?:Scene\s*\d+:)?\s*\d", t)) or ("SFX:" in t)


def build_pixai(s: Dict[str, Any], character: Dict[str, Any], tier: str, mode: str,
                video_model: str, style_bible: str = "",
                assume_complete: bool = False) -> Dict[str, Any]:
    """PixAI 视频定稿：@imageN 参考行 + [0-Xs] beat + 相机动词 + Voice/SFX（纯函数）。
    assume_complete=True 按意图出（缺图不降级，提示词假设关键图已存在，缺失只记状态）：给回传 Suli 的预览用，默认关闭不影响投产。"""
    anchors = ", ".join([x for x in [
        _clean_anchor((character or {}).get("anchor_en") or ""),
        _clean_anchor((character or {}).get("identity") or (character or {}).get("anchors") or ""),
        _clean_anchor(f"{(character or {}).get('hairstyle', '')} {(character or {}).get('face', '')}".strip()),
        _clean_anchor(((character or {}).get("outfits_text") or "").strip()[:100]),
    ] if x]) or _clean_anchor((character or {}).get("name") or "") or "the character"
    style = (style_bible or "").strip() or "2D anime illustration"
    tier = normalize_tier(tier or s.get("tier"))
    tcfg = TIERS.get(tier)

    # 动作只吃英文：duty_en / key_text_en 含 CJK 一律丢掉，不拿中文 duty 硬拼。
    # 缺英文时用 holds position 占位 + ref_note 明示（执行侧不编造英文动作）。
    duty_en_clean = _clean_en(s.get("duty_en"))
    key_en_clean = _clean_en(s.get("key_text_en"))
    duty_missing_en = not (duty_en_clean or key_en_clean)
    raw_duty = duty_en_clean or key_en_clean or "holds position"
    pre = _pixai_preformatted(raw_duty)
    duty = raw_duty if (pre or raw_duty.endswith((".", "!", "?"))) else raw_duty + "."
    if duty and not pre:
        duty = duty[0].upper() + duty[1:]

    vkey = video_model if video_model in PIXAI_MODELS else "tsubaki-video"
    vcfg = PIXAI_MODELS[vkey]
    raw_duration = float(s.get("duration_s") or 5)
    duration, _snap_note = _snap_duration(raw_duration, vcfg)
    multi_ok = vcfg["ref"] == "multi"
    last_ok = bool(vcfg.get("last", False))
    ordered = _ordered_refs(s.get("images") or [])
    first = next((x for x in ordered if x.get("kind") == "first"), None)
    lasts = [x for x in ordered if x.get("kind") == "last" and x is not first]
    extras = [x for x in ordered if x is not first and x.get("kind") != "last"]
    applied: List[str] = []
    ref_note = ""
    if duty_missing_en:
        ref_note = "动作缺英文（duty_en/key_text_en 为空或含中文），已用 holds position 占位，需上游补英文"
    if len(s.get("images") or []) > MAX_REFS:
        ref_note += ("；" if ref_note else "") + f"参考图超过 {MAX_REFS} 张上限，只取前 {MAX_REFS} 张"
    # 生成方式：镜上写的是 Suli 定的意图，这里只做本机型号能力结算（换型号也不失真）
    want = str(s.get("gen_mode") or "").strip()
    if want not in GEN_MODES:
        want = "multi-ref" if mode == "reference" else ("i2v-first-last" if (first and lasts) else "i2v-first")
    if assume_complete:
        if want not in GEN_MODES:
            want = ("i2v-first-last" if (first and lasts) else
                    "multi-ref" if (first and extras) or (extras and not first) else
                    "i2v-first" if first else
                    "multi-ref" if ordered else "t2v")
        gen_eff = want
        eff_mode = "reference" if gen_eff == "multi-ref" else "startframe"
        assume_missing = []
        if gen_eff in ("i2v-first", "i2v-first-last") and not first:
            ordered.insert(0, {"name": "", "kind": "first", "role": "", "desc": ""})
            first = ordered[0]
            assume_missing.append("first")
        if gen_eff == "i2v-first-last" and not lasts:
            ordered.append({"name": "", "kind": "last", "role": "ending", "desc": ""})
            assume_missing.append("last")
        if gen_eff == "multi-ref" and not ordered:
            assume_missing.append("ref")
        fell_back = False
        if gen_eff == "t2v":
            ordered = []
        elif assume_missing:
            _miss_label = {"first": "首帧待生成", "last": "尾帧待生成"}
            ref_note += ("；" if ref_note else "") + "、".join(
                _miss_label.get(k, "参考图待生成") for k in assume_missing)
    else:
        fell_back = bool(s.get("fallback_used"))
        gen_eff = "i2v-first" if first else "t2v"
        if want == "t2v":
            gen_eff = "t2v"
        elif want == "i2v-first-last":
            if first and lasts and last_ok:
                gen_eff = "i2v-first-last"
            elif first:
                gen_eff = "i2v-first"
                if lasts and not last_ok:
                    ref_note += ("；" if ref_note else "") + f"{vcfg['label']}不支持尾帧，首尾帧退成首帧"
                elif not lasts:
                    ref_note += ("；" if ref_note else "") + "本镜缺尾帧，首尾帧退成首帧"
        elif want == "i2v-first":
            if first:
                gen_eff = "i2v-first"
            elif fell_back and multi_ok:
                gen_eff = "multi-ref"
                ref_note += ("；" if ref_note else "") + "无镜级首帧，按立绘/本集参考图走 Multi-Reference"
            else:
                gen_eff = "t2v"
        elif want == "multi-ref":
            if not multi_ok:
                gen_eff = "i2v-first" if first else "t2v"
                ref_note += ("；" if ref_note else "") + f"{vcfg['label']}不支持多图参考，已按{'首帧' if first else '纯文本'}出"
            elif extras or not first:
                gen_eff = "multi-ref"
            else:
                gen_eff = "i2v-first"
        # 缺失就是缺失：无首帧/无参考图时不硬凑，落纯文本并明示。
        # 立绘兜底（fallback）是调用方显式给的才用，不在此处发明。
        if gen_eff == "multi-ref" and not ordered:
            gen_eff = "t2v"
            ref_note += ("；" if ref_note else "") + "本镜无参考图，按纯文本出"
        if gen_eff == "t2v" and want != "t2v" and not first:
            ref_note += ("；" if ref_note else "") + "本镜无首帧参考图，按纯文本出"
        eff_mode = "reference" if gen_eff == "multi-ref" else "startframe"
    if gen_eff == "i2v-first-last":
        ordered = [x for x in ordered if x.get("kind") in ("first", "last")][:2]
    elif gen_eff != "multi-ref":
        ordered = [x for x in ordered if x.get("kind") != "last"]
    if gen_eff == "t2v":
        ordered = []
    first = next((x for x in ordered if x.get("kind") == "first"), None) or (ordered[0] if ordered else None)

    tagged = [(f"@image{i}", x) for i, x in enumerate(ordered, start=1)]
    ref_entries = [{"tag": tag, "name": x.get("name"), "kind": x.get("kind", "ref"),
                    "role": (x.get("role") or "").strip(), "desc": (x.get("desc") or "").strip()}
                   for tag, x in tagged]

    lines: List[str] = []
    if pre:
        lines.append(duty)
        if first and "@image" not in duty.lower():
            if first.get("kind") == "first":
                lines.insert(0, "@image1 (from the attached first frame) is the identity and composition anchor.")
            else:
                # 参考图不是首帧：按多图参考口径锚身份，不谎称首帧。
                lines.insert(0, "@image1 is the character reference throughout this video, "
                                "keeping the character exactly as in the reference.")
        tail = f"{style}, anime image-to-video"
        if tcfg and "adult" not in duty.lower():
            tail += (f", {tcfg['anchor']}" if tcfg.get("anchor") else "")
        prompt = "\n\n".join(lines + ["", tail + "."])
        applied = ([_snap_note] if _snap_note else []) + applied + _model_deltas(prompt, vcfg, raw_duration)
        prompt = _apply_deltas(prompt, vcfg)
        return {"shot_id": s["shot_id"], "engine": "pixai", "video_model": vkey,
                "ref_mode": ("reference" if gen_eff == "multi-ref" else ("startframe" if first else "t2v")),
                "gen_mode": want, "gen_mode_eff": gen_eff,
                "preformatted": True, "duration_s": duration, "prompt": prompt[:2000].strip(),
                "refs": ref_entries, "ref_note": ref_note, "applied": applied,
                "tier": tier, "missing_image": not bool(first and first.get("name"))}

    if first:
        if eff_mode == "reference":
            lines.append(f"@image1 is the character reference throughout this video, keeping {anchors} "
                         f"exactly as in the reference.")
        else:
            lines.append(f"@image1 is the first frame and the identity anchor — keep {anchors} "
                         f"and the composition of @image1 unchanged at the start.")
    else:
        lines.append(f"{anchors} as the subject of the clip.")
    if gen_eff in ("multi-ref", "i2v-first-last"):
        desc_dropped = 0
        for tag, x in tagged:
            if x is first:
                continue
            role = (x.get("role") or "").strip()
            if not role and x.get("kind") == "last":
                role = "ending"
            raw_desc = (x.get("desc") or "").strip()
            desc = _clean_en(raw_desc)
            if raw_desc and not desc:
                desc_dropped += 1
            phrase = REF_ROLE_PHRASE.get(role, "reference")
            if desc:
                lines.append(f"{tag} — {phrase} reference: {desc}.")
            else:
                lines.append(f"{tag} — {phrase} reference (see attached image).")
        if desc_dropped:
            ref_note += ("；" if ref_note else "") + f"{desc_dropped} 张参考描述含中文已丢弃，只留身份引用，需上游补 desc 英文"

    cam_phrase = PIXAI_CAM.get(s["camera"].get("movement") or "固定", PIXAI_CAM["固定"])
    cam_txt = f" {cam_phrase.capitalize()}" if vcfg["cam_in_prompt"] else ""
    beat = f"[0-{duration:g}s] {duty}{cam_txt}"
    beat += (f". {tcfg['clause']}" if tcfg else ".")
    carry = [f"the {REF_ROLE_PHRASE.get(((x.get('role') or '').strip() or ('ending' if x.get('kind') == 'last' else '')), 'reference')} from {tag}"
             for tag, x in tagged if gen_eff in ("multi-ref", "i2v-first-last") and x is not first]
    if carry:
        beat = beat.rstrip(".") + ". Carry " + " and ".join(carry) + " into this shot."
    if gen_eff == "i2v-first-last":
        end_tag = next((tag for tag, x in tagged if x.get("kind") == "last"), "")
        if end_tag:
            beat = beat.rstrip(".") + f". The clip must end exactly on {end_tag}."
    lines.append("")
    lines.append(beat if beat.endswith(".") else beat + ".")

    sound = (s.get("sound") or "").strip()
    sound_dropped_zh = False
    if sound:
        m = DIALOG.match(sound)
        if m:
            _, line = m.group(1).strip(), m.group(2).strip()
            lines.append("")
            if vcfg["audio"]:
                lines.append(f"Voice — clear, calm: 「{line}」")
            else:
                lines.append(f"Her lips move in a quiet, breathy whisper: 「{line}」")
        elif CJK_RE.search(sound):
            # SFX 中文不进英文正文：丢掉用档位默认英文 SFX + ref_note 明示。
            # 台词（DIALOG 分支）保留原文是 skill 故意为之，不在此列。
            sound_dropped_zh = True
        else:
            lines.append("")
            lines.append(f"SFX: {sound}")
    if sound_dropped_zh:
        ref_note += ("；" if ref_note else "") + "SFX 含中文已丢弃，改用档位默认英文 SFX，需上游补 sound 英文"
    if not (sound and not DIALOG.match(sound) and not sound_dropped_zh):
        lines.append("")
        lines.append(f"SFX: {PIXAI_SFX.get(tier, PIXAI_SFX_DEFAULT)}")
    lines.append("")
    tail = f"{style}, anime image-to-video"
    if tcfg and tcfg.get("anchor"):
        tail += f", {tcfg['anchor']}"
    lines.append(tail + ".")

    prompt = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()[:2000]
    applied = ([_snap_note] if _snap_note else []) + applied + _model_deltas(prompt, vcfg, raw_duration)
    prompt = _apply_deltas(prompt, vcfg)
    # 用实际生效的模式（eff_mode）；按"有图就算 reference"回填会把首帧模式错标成多图参考
    ref_mode = ("reference" if gen_eff == "multi-ref" else ("startframe" if first else "t2v"))
    return {"shot_id": s["shot_id"], "engine": "pixai", "video_model": vkey,
            "ref_mode": ref_mode, "gen_mode": want, "gen_mode_eff": gen_eff,
            "preformatted": False, "duration_s": duration,
            "prompt": prompt, "refs": ref_entries, "ref_note": ref_note,
            "applied": applied, "tier": tier, "missing_image": not bool(first and first.get("name"))}


def _model_deltas(prompt: str, vcfg: Dict[str, Any], duration: float) -> List[str]:
    out = []
    if vcfg["max_s"] < duration:
        out.append(f"时长按 {vcfg['label']} 上限夹到 {vcfg['max_s']}s")
    if not vcfg["audio"] and re.search(r"Voice\s*[—\-][^:：]*[:：]\s*「", prompt):
        out.append(f"{vcfg['label']} 无音频：台词改为口型提示")
    if not vcfg["cam_in_prompt"] and re.search(r"The camera [^.]*\.", prompt):
        out.append(f"{vcfg['label']} 运镜走相机下拉：正文不写运镜")
    return out


def _apply_deltas(prompt: str, vcfg: Dict[str, Any]) -> str:
    out = prompt
    def _snap_tier(cur: float) -> float:
        tiers = sorted(t for t in (vcfg.get("durations") or []) if t > 0)
        if tiers:
            return min(tiers, key=lambda x: (abs(x - cur), x))
        return min(cur, float(vcfg["max_s"]))
    out = re.sub(r"\[0-(\d+(?:\.\d+)?)s\]",
                 lambda m: f"[0-{_snap_tier(float(m.group(1))):g}s]", out)
    if not vcfg["audio"]:
        out = re.sub(r"Voice\s*[—\-][^:：]*[:：]\s*「([^」]*)」",
                     lambda m: f"Her lips move in a quiet, breathy whisper: 「{m.group(1)}」", out)
    if not vcfg["cam_in_prompt"]:
        out = re.sub(r"(?:^|(?<=[.\s]))The camera [^.]*\.\s*", "", out)
    return " ".join(out.split()) if not vcfg["cam_in_prompt"] else out


def build_h3(s: Dict[str, Any], character: Dict[str, Any]) -> Dict[str, Any]:
    """H3：上游 assembled_en/prompt 原样透传；缺则用字段骨架（不编内容）。"""
    prompt = s.get("prompt") or s.get("assembled_en")
    if not prompt:
        anchors = ((character or {}).get("identity") or "the character")
        duty = s.get("duty_en") or s.get("duty") or ""
        prompt = f"{anchors}. {duty}".strip()
    has_first = any(x.get("kind") == "first" for x in s.get("images") or [])
    return {"shot_id": s["shot_id"], "engine": "h3", "video_model": "h3",
            "ref_mode": "startframe" if has_first else "t2v",
            "gen_mode": s.get("gen_mode") or "", "gen_mode_eff": "i2v-first" if has_first else "t2v",
            "duration_s": float(s.get("duration_s") or 5), "prompt": prompt[:2000],
            "refs": [], "ref_note": "H3 走上游成稿透传", "applied": [],
            "tier": normalize_tier(s.get("tier") or ""), "missing_image": not bool(s.get("images"))}


class VideoPromptInput(BaseModel):
    """输入 Schema — video_prompt v0.1"""
    shots_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="分镜表（Suli 包或 story_text 输出；一镜一条）。镜上 gen_mode 是意图，按本机型号能力结算",
        json_schema_extra={"portType": "json"},
    )
    character: Dict[str, Any] = Field(
        default_factory=dict,
        description="角色锚点（identity/hairstyle/face/outfits_text/name）",
        json_schema_extra={"portType": "json"},
    )
    engine: str = Field(
        default="pixai",
        description="目标视频引擎",
        json_schema_extra={"portType": "enum", "options": [
            {"label": "PixAI 视频", "value": "pixai"},
            {"label": "MiniMax H3", "value": "h3"},
        ]},
    )
    video_model: str = Field(
        default="tsubaki-video",
        description="PixAI 型号（按型号校准时长/音频/运镜）",
        json_schema_extra={"portType": "enum", "options": [
            {"label": "Tsubaki Video", "value": "tsubaki-video"},
            {"label": "Tsubaki Video Flash", "value": "tsubaki-video-flash"},
            {"label": "V4.0 Preview / Lite", "value": "v4"},
            {"label": "V3.2", "value": "v3.2"},
            {"label": "V3.0 Lite", "value": "v3.0"},
            {"label": "V2.7 HD", "value": "v2.7"},
        ]},
    )
    ref_mode: str = Field(
        default="startframe",
        description="参考方式默认值：startframe=首帧；reference=多图参考。镜上带 ref_mode 时以镜上为准",
        json_schema_extra={"portType": "enum", "options": [
            {"label": "首帧", "value": "startframe"},
            {"label": "多图参考", "value": "reference"},
        ]},
    )
    tier: str = Field(
        default="",
        description="档位：留空或 sfw（公开安全内容）",
        json_schema_extra={"portType": "enum", "options": [
            {"label": "不分级（随镜）", "value": ""},
            {"label": "普通", "value": "sfw"},
        ]},
    )
    style_bible: str = Field(
        default="",
        description="画风约束（默认 2D anime illustration）",
        json_schema_extra={"portType": "text"},
    )
    assume_complete: bool = Field(
        default=False,
        description="意图口径：缺图不降级，提示词假设关键图已存在（给回传 Suli 预览用）",
        json_schema_extra={"portType": "boolean"},
    )


class VideoPromptOutput(BaseModel):
    """输出 Schema — video_prompt v0.1"""
    video_prompts_json: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="逐镜定稿 [{shot_id, engine, video_model, ref_mode, duration_s, prompt, refs, ref_note, applied}]",
        json_schema_extra={"portType": "json"},
    )
    video_report: Dict[str, Any] = Field(
        default_factory=dict,
        description="过程诊断（shots/total_s/engine/video_model/warnings/errors）",
        json_schema_extra={"portType": "json", "defaultPinned": False},
    )


class VideoPromptPlugin(PluginBase):
    @property
    def metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="video_prompt",
            display_name="视频提示词",
            version="0.1.0",
            author="L-Port Team",
            description="把定稿分镜按目标视频引擎（PixAI/H3）组装成可直接投产的提示词全文，不新增镜、不降档。",
            tags=["视频", "提示词", "PixAI", "执行"],
            category="plugin",
            role="process",
        )

    def get_input_schema(self) -> type[BaseModel]:
        return VideoPromptInput

    def get_output_schema(self) -> type[BaseModel]:
        return VideoPromptOutput

    def get_parameter_config(self) -> Dict[str, PluginParameterConfig]:
        return {
            "shots_json": PluginParameterConfig(pinnable=True, importance=10, default_pinned=True),
            "character": PluginParameterConfig(pinnable=True, importance=8, default_pinned=True),
            "engine": PluginParameterConfig(pinnable=True, importance=8, default_pinned=True),
            "video_model": PluginParameterConfig(pinnable=True, importance=8, default_pinned=False),
            "ref_mode": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "tier": PluginParameterConfig(pinnable=True, importance=7, default_pinned=False),
            "style_bible": PluginParameterConfig(pinnable=True, importance=5, default_pinned=False),
            "assume_complete": PluginParameterConfig(pinnable=True, importance=6, default_pinned=False),
        }

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        shots = [s for s in (inputs.get("shots_json") or []) if isinstance(s, dict)]
        character = inputs.get("character") if isinstance(inputs.get("character"), dict) else {}
        engine = (inputs.get("engine") or "pixai").strip()
        video_model = (inputs.get("video_model") or "tsubaki-video").strip()
        ref_mode = (inputs.get("ref_mode") or "startframe").strip()
        tier = normalize_tier(inputs.get("tier") or "")
        style = inputs.get("style_bible") or ""
        assume_complete = bool(inputs.get("assume_complete") or inputs.get("intent"))

        report: Dict[str, Any] = {"stage": "init", "engine": engine,
                                  "video_model": video_model, "warnings": [], "errors": []}
        if not shots:
            report["errors"].append("shots_json 为空：先让上游拆镜")
            report["stage"] = "done"
            return {"video_prompts_json": [], "video_report": report}

        out = []
        for i, s in enumerate(shots):
            shot = _norm_shot(s, i)
            row_tier = tier or shot["tier"]
            if engine == "h3":
                item = build_h3(shot, character)
            else:
                shot_mode = shot.get("ref_mode") or ref_mode
                item = build_pixai(shot, character, row_tier, shot_mode, video_model, style, assume_complete)
            if not item.get("prompt"):
                report["warnings"].append(f"{shot['shot_id']} 提示词为空")
            if not _clean_en(shot.get("duty_en")) and not _clean_en(shot.get("key_text_en")):
                report["warnings"].append(f"{shot['shot_id']} 缺 duty_en/key_text_en 英文动作（已用 holds position 占位，需上游补英文）")
            if item.get("ref_note"):
                report["warnings"].append(f"{shot['shot_id']} {item['ref_note']}")
            out.append(item)

        total = sum(float(x.get("duration_s") or 0) for x in out)
        report.update({"stage": "done", "shots": len(out), "total_s": round(total, 1)})
        if len(out) > 16:
            report["warnings"].append(f"镜数 {len(out)} 超单集量程 16（只告警不截断）")
        return {"video_prompts_json": out, "video_report": report}


if __name__ == "__main__":
    import argparse
    import asyncio as _asyncio
    import json as _json

    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, help="JSON input")
    args = parser.parse_args()
    if args.json:
        plugin = VideoPromptPlugin()
        print(_json.dumps(_asyncio.run(plugin.execute(_json.loads(args.json), {})), ensure_ascii=False, indent=2))
