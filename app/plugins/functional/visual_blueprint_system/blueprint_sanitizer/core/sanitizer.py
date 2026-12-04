"""
blueprint_sanitizer 清洗引擎

对 VisualBlueprintIR JSON 执行规则驱动的幻觉清洗。
每条规则独立、可开关，返回值包含变更报告。
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Dict, List, Tuple

from .blacklist import (
    PHANTOM_PROPS_ZH,
    PHANTOM_PROPS_EN,
    FOOTWEAR_TERMS_ZH,
    FOOTWEAR_TERMS_EN,
    PROSTHETIC_TERMS_ZH,
    PROSTHETIC_TERMS_EN,
    BAREFOOT_INDICATORS_ZH,
    BAREFOOT_INDICATORS_EN,
    ENTITY_COUNT_PATTERNS_ZH,
    ENTITY_COUNT_PATTERNS_EN,
    INDOOR_ARCHITECTURE_ZH,
    INDOOR_ARCHITECTURE_EN,
    OUTDOOR_ABSTRACT_SCENE_ZH,
    OUTDOOR_ABSTRACT_SCENE_EN,
    SDXL_POLLUTION_PATTERNS,
    FACE_POLLUTION_ZH,
)


def _any_match(text: str, terms: List[str]) -> List[str]:
    """返回 text 中命中的所有词条（不区分大小写）。"""
    matches = []
    text_lower = text.lower()
    for term in terms:
        if term.lower() in text_lower:
            matches.append(term)
    return matches


def _remove_terms(text: str, terms: List[str]) -> Tuple[str, List[str]]:
    """从 text 中移除 terms，返回 (cleaned_text, removed_terms)。"""
    removed = []
    result = text
    for term in terms:
        if term.lower() in result.lower():
            # 用正则做整词/短语替换，保留标点空格
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            result, n = pattern.subn("", result)
            if n > 0:
                removed.append(term)
    # 清理多余空格和标点
    result = re.sub(r"\s{2,}", " ", result)
    result = re.sub(r"，\s*，", "，", result)
    result = re.sub(r",\s*,", ",", result)
    result = re.sub(r"\.\s*\.", ".", result)
    result = result.strip(" ,，.")
    return result, removed


def _collect_all_texts(bp: dict) -> Dict[str, str]:
    """遍历 IR 所有文本字段，返回 {路径: 文本} 映射。"""
    texts: Dict[str, str] = {}

    pn = bp.get("panoramic_narrative", {})
    if isinstance(pn, dict):
        for lang in ("cn", "en"):
            if pn.get(lang):
                texts[f"panoramic_narrative.{lang}"] = pn[lang]

    dims = bp.get("dimension_narratives", {})
    if isinstance(dims, dict):
        for dim_name, dim_val in dims.items():
            if isinstance(dim_val, dict):
                for lang in ("cn", "en"):
                    if dim_val.get(lang):
                        texts[f"dimension_narratives.{dim_name}.{lang}"] = dim_val[lang]

    fc = bp.get("fact_card", {})
    if isinstance(fc, dict):
        for section in ("scene", "lighting", "style"):
            sec = fc.get(section, {})
            if isinstance(sec, dict):
                for lang in ("cn", "en"):
                    if sec.get(lang):
                        texts[f"fact_card.{section}.{lang}"] = sec[lang]

        for i, subj in enumerate(fc.get("subjects", []) or []):
            if isinstance(subj, dict):
                for field in ("position", "subject_type"):
                    if subj.get(field):
                        texts[f"fact_card.subjects[{i}].{field}"] = subj[field]
                app = subj.get("appearance", {})
                if isinstance(app, dict):
                    for field in ("hair", "outfit"):
                        if app.get(field):
                            texts[f"fact_card.subjects[{i}].appearance.{field}"] = app[field]

    return texts


def _set_text_by_path(bp: dict, path: str, value: str) -> None:
    """按路径写回文本值。路径格式如 'panoramic_narrative.cn'。"""
    parts = path.replace("[", ".").replace("]", "").split(".")
    current = bp
    for part in parts[:-1]:
        if part.isdigit():
            current = current[int(part)]
        else:
            current = current[part]
    final = parts[-1]
    if final.isdigit():
        current[int(final)] = value
    else:
        current[final] = value


class SanitizerEngine:
    """VisualBlueprintIR 规则清洗引擎。"""

    def sanitize(self, blueprint: dict, config: Dict[str, bool] | None = None) -> Tuple[dict, dict]:
        """执行全部已启用的清洗规则。

        Args:
            blueprint: VisualBlueprintIR 字典
            config: 可选的规则开关，省略则全部启用

        Returns:
            (cleaned_blueprint, report)
        """
        if config is None:
            config = {
                "phantom_props": True,
                "anatomy_forcing": True,
                "entity_count": True,
                "environment_intrusion": True,
                "sdxl_pollution": True,
            }

        bp = deepcopy(blueprint)
        report: Dict[str, Any] = {
            "rules_run": [],
            "total_actions": 0,
            "actions": [],
        }

        if config.get("phantom_props", True):
            bp, actions = self._clean_phantom_props(bp)
            if actions:
                report["rules_run"].append("phantom_props")
                report["actions"].extend(actions)

        if config.get("anatomy_forcing", True):
            bp, actions = self._clean_anatomy_forcing(bp)
            if actions:
                report["rules_run"].append("anatomy_forcing")
                report["actions"].extend(actions)

        if config.get("entity_count", True):
            bp, actions = self._fix_entity_count(bp)
            if actions:
                report["rules_run"].append("entity_count")
                report["actions"].extend(actions)

        if config.get("environment_intrusion", True):
            bp, actions = self._clean_environment_intrusion(bp)
            if actions:
                report["rules_run"].append("environment_intrusion")
                report["actions"].extend(actions)

        if config.get("sdxl_pollution", True):
            bp, actions = self._clean_sdxl_pollution(bp)
            if actions:
                report["rules_run"].append("sdxl_pollution")
                report["actions"].extend(actions)

        report["total_actions"] = len(report["actions"])
        return bp, report

    # ── 幽灵道具 ─────────────────────────────────────────────

    def _clean_phantom_props(self, bp: dict) -> Tuple[dict, list]:
        actions: list = []
        all_terms = PHANTOM_PROPS_ZH + PHANTOM_PROPS_EN

        fc = bp.get("fact_card")
        if not isinstance(fc, dict):
            return bp, actions

        subjects = fc.get("subjects") or []
        for i, subj in enumerate(subjects):
            if not isinstance(subj, dict):
                continue
            app = subj.get("appearance", {})
            if not isinstance(app, dict):
                continue

            # 清洗 accessories 列表
            accessories = app.get("accessories") or []
            if isinstance(accessories, list):
                kept = []
                removed = []
                for item in accessories:
                    if isinstance(item, str) and _any_match(item, all_terms):
                        removed.append(item)
                    else:
                        kept.append(item)
                if removed:
                    app["accessories"] = kept
                    actions.append({
                        "rule": "phantom_props",
                        "target": f"subjects[{i}].appearance.accessories",
                        "removed": removed,
                        "reason": "幽灵道具：模型幻觉物件",
                    })

            # 清洗 outfit 字符串
            outfit = app.get("outfit", "")
            if isinstance(outfit, str) and outfit:
                cleaned, removed = _remove_terms(outfit, all_terms)
                if removed:
                    app["outfit"] = cleaned
                    actions.append({
                        "rule": "phantom_props",
                        "target": f"subjects[{i}].appearance.outfit",
                        "removed": removed,
                        "reason": "幽灵道具：服饰描述含幻觉词",
                    })

        # 清洗叙事文本
        texts = _collect_all_texts(bp)
        for path, text in texts.items():
            cleaned, removed = _remove_terms(text, all_terms)
            if removed:
                _set_text_by_path(bp, path, cleaned)
                actions.append({
                    "rule": "phantom_props",
                    "target": path,
                    "removed": removed,
                    "reason": "幽灵道具：叙事文本含幻觉词",
                })

        return bp, actions

    # ── 穿搭强迫症 ───────────────────────────────────────────

    def _clean_anatomy_forcing(self, bp: dict) -> Tuple[dict, list]:
        actions: list = []

        # 收集所有叙事文本（用于赤足检测）
        all_text = ""
        for text in _collect_all_texts(bp).values():
            all_text += text + " "

        has_barefoot = bool(_any_match(all_text, BAREFOOT_INDICATORS_ZH + BAREFOOT_INDICATORS_EN))

        # 场景文本（仅用于机甲上下文检测，不含 outfit/appearance）
        scene_text = ""
        pn = bp.get("panoramic_narrative", {})
        if isinstance(pn, dict):
            scene_text += pn.get("cn", "") + " " + pn.get("en", "") + " "
        dims = bp.get("dimension_narratives", {})
        if isinstance(dims, dict):
            scene_dim = dims.get("scene", {})
            if isinstance(scene_dim, dict):
                scene_text += scene_dim.get("cn", "") + " " + scene_dim.get("en", "") + " "
            style_dim = dims.get("style", {})
            if isinstance(style_dim, dict):
                scene_text += style_dim.get("cn", "") + " " + style_dim.get("en", "") + " "
        fc = bp.get("fact_card", {})
        if isinstance(fc, dict):
            fc_scene = fc.get("scene", {})
            if isinstance(fc_scene, dict):
                scene_text += fc_scene.get("cn", "") + " " + fc_scene.get("en", "") + " "

        fc = bp.get("fact_card")
        if not isinstance(fc, dict):
            return bp, actions

        subjects = fc.get("subjects") or []
        for i, subj in enumerate(subjects):
            if not isinstance(subj, dict):
                continue
            app = subj.get("appearance", {})
            if not isinstance(app, dict):
                continue

            # 赤足交叉比对：有赤足指示词 → 强制剔除 footwear
            if has_barefoot:
                outfit = app.get("outfit", "")
                if isinstance(outfit, str) and outfit:
                    cleaned, removed = _remove_terms(outfit, FOOTWEAR_TERMS_ZH + FOOTWEAR_TERMS_EN)
                    if removed:
                        app["outfit"] = cleaned
                        actions.append({
                            "rule": "anatomy_forcing",
                            "target": f"subjects[{i}].appearance.outfit",
                            "removed": removed,
                            "reason": "穿搭强迫症：叙事有赤足/光脚指示词，剔除鞋袜",
                        })

                accessories = app.get("accessories") or []
                if isinstance(accessories, list):
                    kept = []
                    removed = []
                    all_footwear = FOOTWEAR_TERMS_ZH + FOOTWEAR_TERMS_EN
                    for item in accessories:
                        if isinstance(item, str) and _any_match(item, all_footwear):
                            removed.append(item)
                        else:
                            kept.append(item)
                    if removed:
                        app["accessories"] = kept
                        actions.append({
                            "rule": "anatomy_forcing",
                            "target": f"subjects[{i}].appearance.accessories",
                            "removed": removed,
                            "reason": "穿搭强迫症：赤足场景剔除鞋袜配件",
                        })

            # 义肢/机械臂检测：非明确机甲/赛博场景 → 标记 warn
            prosthetic_in_outfit = _any_match(app.get("outfit", ""), PROSTHETIC_TERMS_ZH + PROSTHETIC_TERMS_EN)
            prosthetic_in_accessories = []
            for acc in (app.get("accessories") or []):
                if isinstance(acc, str) and _any_match(acc, PROSTHETIC_TERMS_ZH + PROSTHETIC_TERMS_EN):
                    prosthetic_in_accessories.append(acc)

            if prosthetic_in_outfit or prosthetic_in_accessories:
                scene_is_mecha = bool(_any_match(scene_text, ["机甲", "赛博", "cyber", "mecha", "robot", "机械"]))
                if not scene_is_mecha:
                    if prosthetic_in_outfit:
                        cleaned, _ = _remove_terms(app["outfit"], PROSTHETIC_TERMS_ZH + PROSTHETIC_TERMS_EN)
                        app["outfit"] = cleaned
                    if prosthetic_in_accessories:
                        kept = [a for a in (app.get("accessories") or [])
                                if isinstance(a, str) and not _any_match(a, PROSTHETIC_TERMS_ZH + PROSTHETIC_TERMS_EN)]
                        app["accessories"] = kept
                    actions.append({
                        "rule": "anatomy_forcing",
                        "target": f"subjects[{i}].appearance",
                        "removed": prosthetic_in_outfit + prosthetic_in_accessories,
                        "reason": "义肢/机械臂幻觉：非机甲场景强行安装机械部件",
                    })

        return bp, actions

    # ── 多余人称 / 数字幻觉 ──────────────────────────────────

    def _fix_entity_count(self, bp: dict) -> Tuple[dict, list]:
        actions: list = []

        fc = bp.get("fact_card")
        if not isinstance(fc, dict):
            return bp, actions

        subjects = fc.get("subjects") or []
        if not isinstance(subjects, list) or len(subjects) <= 1:
            return bp, actions

        # 从 entity_count 叙事中提取数字
        dims = bp.get("dimension_narratives", {})
        ec = dims.get("entity_count", {}) if isinstance(dims, dict) else {}
        ec_text = (ec.get("cn", "") if isinstance(ec, dict) else "") + " " + \
                  (ec.get("en", "") if isinstance(ec, dict) else "")

        expected_count = None
        for pattern, count in ENTITY_COUNT_PATTERNS_ZH + ENTITY_COUNT_PATTERNS_EN:
            if re.search(pattern, ec_text, re.IGNORECASE):
                expected_count = count
                break

        # 如果 entity_count 叙事明确说只有 1 个，但 subjects 有多个 → 裁剪
        if expected_count is not None and expected_count < len(subjects):
            dropped = subjects[expected_count:]
            fc["subjects"] = subjects[:expected_count]
            actions.append({
                "rule": "entity_count",
                "target": "fact_card.subjects",
                "expected_count": expected_count,
                "actual_count": len(subjects),
                "dropped": [s.get("id", "?") if isinstance(s, dict) else str(s) for s in dropped],
                "reason": f"entity_count 叙事明确为 {expected_count}，但解析出 {len(subjects)} 个 subject，裁剪多余项",
            })

        return bp, actions

    # ── 环境乱入 ─────────────────────────────────────────────

    def _clean_environment_intrusion(self, bp: dict) -> Tuple[dict, list]:
        actions: list = []

        # 判断场景类型
        scene_text = ""
        fc = bp.get("fact_card", {})
        if isinstance(fc, dict):
            scene = fc.get("scene", {})
            if isinstance(scene, dict):
                scene_text = scene.get("cn", "") + " " + scene.get("en", "")
        pn = bp.get("panoramic_narrative", {})
        if isinstance(pn, dict):
            scene_text += " " + pn.get("cn", "") + " " + pn.get("en", "")

        is_outdoor_abstract = bool(_any_match(
            scene_text, OUTDOOR_ABSTRACT_SCENE_ZH + OUTDOOR_ABSTRACT_SCENE_EN
        ))

        if not is_outdoor_abstract:
            return bp, actions

        # 清洗全景叙事
        if isinstance(pn, dict):
            for lang in ("cn", "en"):
                if pn.get(lang):
                    cleaned, removed = _remove_terms(
                        pn[lang], INDOOR_ARCHITECTURE_ZH + INDOOR_ARCHITECTURE_EN
                    )
                    if removed:
                        bp["panoramic_narrative"][lang] = cleaned
                        actions.append({
                            "rule": "environment_intrusion",
                            "target": f"panoramic_narrative.{lang}",
                            "removed": removed,
                            "reason": "室外/抽象场景不应出现室内建筑元素",
                        })

        # 清洗 scene 描述
        if isinstance(fc, dict) and isinstance(fc.get("scene"), dict):
            for lang in ("cn", "en"):
                text = fc["scene"].get(lang, "")
                if text:
                    cleaned, removed = _remove_terms(
                        text, INDOOR_ARCHITECTURE_ZH + INDOOR_ARCHITECTURE_EN
                    )
                    if removed:
                        fc["scene"][lang] = cleaned
                        actions.append({
                            "rule": "environment_intrusion",
                            "target": f"fact_card.scene.{lang}",
                            "removed": removed,
                            "reason": "室外/抽象场景的 scene 描述含室内建筑元素",
                        })

        return bp, actions

    # ── SDXL 污染词清洗 ──────────────────────────────────────

    def _clean_sdxl_pollution(self, bp: dict) -> Tuple[dict, list]:
        actions: list = []
        all_pollution = SDXL_POLLUTION_PATTERNS + FACE_POLLUTION_ZH

        texts = _collect_all_texts(bp)
        for path, text in texts.items():
            # 跳过 safe_face_description 字段（这些是受保护的面部描述，不应被清洗）
            if "safe_face_description" in path:
                continue
            cleaned, removed = _remove_terms(text, all_pollution)
            if removed:
                _set_text_by_path(bp, path, cleaned)
                actions.append({
                    "rule": "sdxl_pollution",
                    "target": path,
                    "removed": removed,
                    "reason": "SDXL 污染词：提示词可能产出低质量结果",
                })

        # 单独处理 safe_face_description — 仅清洗明确的污染词
        fc = bp.get("fact_card")
        if isinstance(fc, dict):
            for i, subj in enumerate(fc.get("subjects", []) or []):
                if not isinstance(subj, dict):
                    continue
                sdxl_tags = subj.get("safe_face_description_sdxl", [])
                if isinstance(sdxl_tags, list):
                    cleaned_tags = []
                    removed_tags = []
                    for tag in sdxl_tags:
                        if isinstance(tag, str) and _any_match(tag, SDXL_POLLUTION_PATTERNS):
                            removed_tags.append(tag)
                        else:
                            cleaned_tags.append(tag)
                    if removed_tags:
                        subj["safe_face_description_sdxl"] = cleaned_tags
                        actions.append({
                            "rule": "sdxl_pollution",
                            "target": f"subjects[{i}].safe_face_description_sdxl",
                            "removed": removed_tags,
                            "reason": "safe_face_description 含 SDXL 污染词，已剔除",
                        })

        return bp, actions
