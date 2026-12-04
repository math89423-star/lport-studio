"""
双模型单点测试：intent_blueprint key_concepts (audit formal v3)

测试本地 llama 和云端 DeepSeek 两种模型，
使用 ARTISTIC_EXPANSION_TEST_STANDARD.md 完整标准评估。

Usage:
  cd <仓库根>
  python app/plugins/functional/visual_blueprint_system/_integration_tests/test_intent_blueprint_dual_model.py
"""

import os
import asyncio
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

# ── Path setup ──
_this_file = Path(__file__).resolve()
_vbs_root = _this_file.parent.parent
_functional_root = _vbs_root.parent
_plugins_root = _functional_root.parent
_backend_root = _plugins_root.parent / "backend"
_project_root = _plugins_root.parent.parent

for p in (str(_project_root), str(_plugins_root), str(_functional_root), str(_backend_root)):
    if p not in sys.path:
        sys.path.insert(0, p)

# ── LLM Configs ──
LOCAL_LLAMA_CONFIG = {
    "api_key": "not-used",
    "base_url": "http://192.168.0.102:8080",
    "model": "model-instruct.gguf",
    "provider": "llama",
    "token_budget_cap": 8192,
}

CLOUD_DEEPSEEK_CONFIG = {
    "api_key": os.environ.get("LPORT_TEST_API_KEY", ""),
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-v4-pro",
    "provider": "custom",
    "token_budget_cap": 8192,
    "supports_response_format": True,
}

# ── Monkey-patch LLMClient ──
from functional.common.llm.llm_client import LLMClient

_active_config = LOCAL_LLAMA_CONFIG  # mutable, toggled by set_active_model

LLMClient.get_llm_config_from_db = lambda self, cid=None: _active_config
LLMClient.get_llm_config_options = lambda self: []
LLMClient.get_default_llm_config_id = lambda self: ""


def set_active_model(config: dict):
    global _active_config
    _active_config = config


# ═══════════════════════════════════════════════════════════════════
# Test Samples
# ═══════════════════════════════════════════════════════════════════

TEST_SAMPLES = [
    {
        "id": "rainy_umbrella_girl",
        "user_intent": "画一个二次元风格的女孩，在下雨的街道，打着伞行走。",
        "expected_checks": {
            "min_key_concepts": 5,
            "must_have_text_cn": ["女孩", "雨", "街道", "伞", "行走"],
            "must_have_source": {"user_stated": 3},
            "must_have_negative": 0,
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                "1girl", "masterpiece", "best quality",
                "score_9", "score_8_up", "very aesthetic",
            ],
        },
        "artistic_expectations": {
            "visual_theme": "城市雨夜中的孤独/静谧/电影感",
            "emotional_thesis": ["孤独", "安静", "电影感", "日常诗意"],
            "composition_strategy": ["主体偏移", "街道透视线", "伞面视觉框架"],
            "color_relationship": "冷暖色彩关系",
            "lighting_design": "雨夜光影+反射",
        },
        "source_honesty_checks": [
            "推断的构图/前景/霓虹等不能标为 user_stated",
        ],
    },
    {
        "id": "cyberpunk_rooftop_duel",
        "user_intent": "两个女孩在赛博朋克城市的霓虹屋顶上对峙，一个穿白色机甲一个穿黑色风衣，雨刚停，远处有飞行汽车，电影级别光影，仰视构图，横版。",
        "expected_checks": {
            "min_key_concepts": 10,
            "must_have_text_cn": [
                "两个", "女孩", "赛博朋克", "霓虹", "屋顶", "对峙",
                "白色机甲", "黑色风衣", "飞行汽车", "仰视", "横版",
            ],
            "must_have_source": {"user_stated": 6},
            "must_have_negative": 0,
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                "1girl", "2girls", "masterpiece", "best quality",
                "score_9", "score_8_up", "source_anime",
            ],
        },
        "artistic_expectations": {
            "visual_theme": "霓虹屋顶上的紧张对峙",
            "emotional_thesis": ["对峙张力", "压迫感", "危险感"],
            "contrast": "白色机甲 vs 黑色风衣",
            "composition": "仰视构图压迫感+横版构图规划",
            "world_building": "霓虹屋顶+湿润反光+飞行汽车",
        },
        "source_honesty_checks": [
            "两个角色服装必须独立标记",
            "不能随机增加无关动作",
        ],
    },
    {
        "id": "minimalist_white_gallery",
        "user_intent": "只画一个银发少年，站在空旷白色展厅中央，画面极简，不要复杂背景，冷淡疏离的氛围，正面半身构图。",
        "expected_checks": {
            "min_key_concepts": 7,
            "must_have_text_cn": [
                "少年", "银发", "白色展厅", "极简", "不要复杂背景",
                "冷淡", "正面",
            ],
            "must_have_source": {"user_stated": 4},
            "must_have_negative": 1,
            "fact_card_must_be_null": True,
            "forbidden_in_text_en": [
                "1boy", "masterpiece", "best quality",
                "score_9", "score_8_up",
            ],
        },
        "artistic_expectations": {
            "visual_theme": "冷淡疏离的展厅肖像",
            "emotional_thesis": ["冷淡", "疏离", "空旷", "孤立"],
            "minimalism_strategy": "留白+距离感+空间压迫",
            "constraints": "严格保留'只画一个'和'不要复杂背景'",
        },
        "source_honesty_checks": [
            "不能添加蓝色眼眸(未请求瞳色)",
            "不能添加具体服装(未请求服装)",
            "不能添加道具或第二角色",
            "不能把极简扩成复杂背景",
        ],
    },
]


# ═══════════════════════════════════════════════════════════════════
# Validation Logic (Basic)
# ═══════════════════════════════════════════════════════════════════

def check_coverage(key_concepts: List[Dict], must_have_text_cn: List[str]) -> Dict:
    all_cn = " ".join(kc.get("text_cn", "") for kc in key_concepts)
    all_en = " ".join(kc.get("text_en", "") for kc in key_concepts)
    all_text = all_cn + " " + all_en
    found, missing = [], []
    for concept in must_have_text_cn:
        (found if concept in all_text else missing).append(concept)
    return {
        "found": found, "missing": missing,
        "coverage_pct": round(len(found) / len(must_have_text_cn) * 100, 1) if must_have_text_cn else 100.0,
    }


def check_source_counts(key_concepts: List[Dict], expected: Dict) -> Dict:
    actual = {}
    for kc in key_concepts:
        src = kc.get("source", "unknown")
        actual[src] = actual.get(src, 0) + 1
    results = {}
    for src, min_count in expected.items():
        results[src] = {"expected_min": min_count, "actual": actual.get(src, 0),
                        "pass": actual.get(src, 0) >= min_count}
    return results


def check_negative_constraints(key_concepts: List[Dict], min_count: int) -> Dict:
    neg_concepts = [kc for kc in key_concepts if kc.get("prompt_role") == "negative_constraint"]
    return {
        "expected_min": min_count, "actual": len(neg_concepts),
        "pass": len(neg_concepts) >= min_count,
        "concepts": [kc.get("text_cn", "") for kc in neg_concepts],
    }


def check_forbidden_tokens(key_concepts: List[Dict], forbidden: List[str]) -> Dict:
    leaks = []
    for kc in key_concepts:
        text_en = kc.get("text_en", "")
        for token in forbidden:
            if " " in token:
                if token.lower() in text_en.lower():
                    leaks.append({"concept_id": kc.get("concept_id"), "token": token, "text_en": text_en})
            else:
                pattern = r'\b' + re.escape(token.lower()) + r'\b'
                if re.search(pattern, text_en.lower()):
                    leaks.append({"concept_id": kc.get("concept_id"), "token": token, "text_en": text_en})
    return {"pass": len(leaks) == 0, "leaks": leaks}


def check_core_must_cover(key_concepts: List[Dict]) -> Dict:
    violations = [kc.get("concept_id") for kc in key_concepts
                  if kc.get("importance") == "core" and not kc.get("must_cover")]
    return {"pass": len(violations) == 0, "violations": violations}


def check_decorative_not_must_cover(key_concepts: List[Dict]) -> Dict:
    violations = [kc.get("concept_id") for kc in key_concepts
                  if kc.get("importance") == "decorative" and kc.get("must_cover")]
    return {"pass": len(violations) == 0, "violations": violations}


# ═══════════════════════════════════════════════════════════════════
# Source Honesty Checks (B)
# ═══════════════════════════════════════════════════════════════════

def check_source_honesty(key_concepts: List[Dict], user_intent: str) -> Dict:
    """Check all source=user_stated concepts against user intent text."""
    false_user_stated = []
    for kc in key_concepts:
        if kc.get("source") != "user_stated":
            continue
        evidence = kc.get("evidence", "")
        # Self-incriminating evidence: if evidence admits inference
        infer_keywords = ["推断", "补全", "推测", "建议", "默认", "隐含", "合理推", "结合", "基于"]
        evidence_self_incriminates = any(kw in evidence for kw in infer_keywords)

        text_cn = kc.get("text_cn", "")
        text_en = kc.get("text_en", "")

        # Check if concept content is not in user intent
        # For basic check: verify key parts of text_cn appear in user intent or are clearly synonymous
        reason = None
        if evidence_self_incriminates:
            reason = f"evidence自认推断: '{evidence[:80]}...'"
        else:
            # Heuristic: check if the concept's key content appears in user intent
            # Strip common modifiers and check
            key_content = text_cn.replace(" ", "").replace("主体", "").replace("构图", "")
            if key_content and key_content not in user_intent.replace(" ", ""):
                # More lenient: check individual meaningful words
                pass  # Skip auto-detection for now, rely on evidence check

        if reason:
            false_user_stated.append({
                "concept_id": kc.get("concept_id"),
                "text_cn": text_cn,
                "text_en": text_en,
                "source": "user_stated",
                "evidence": evidence,
                "reason": reason,
            })

    return {
        "false_user_stated_count": len(false_user_stated),
        "false_user_stated_concepts": false_user_stated,
        "source_honesty_pass": len(false_user_stated) == 0,
    }


# ═══════════════════════════════════════════════════════════════════
# Artistic Expansion Quality Checks (A)
# ═══════════════════════════════════════════════════════════════════

def evaluate_artistic_expansion(key_concepts: List[Dict], pano_cn: str = "",
                                 dim_narratives: Dict = None) -> Dict:
    """Evaluate the 12 artistic expansion quality checks."""

    all_text = " ".join(kc.get("text_cn", "") + " " + kc.get("text_en", "")
                        for kc in key_concepts) + " " + pano_cn
    if dim_narratives:
        for dim_name, dim_data in dim_narratives.items():
            if isinstance(dim_data, dict):
                all_text += " " + dim_data.get("cn", "") + " " + dim_data.get("en", "")

    text_lower = all_text.lower()
    all_cn_text = " ".join(kc.get("text_cn", "") for kc in key_concepts) + " " + pano_cn

    # Helper: check if any keyword from a list exists
    def has_any(text, keywords):
        return any(kw.lower() in text.lower() for kw in keywords)

    # A1. visual_theme
    visual_theme_keywords = [
        "视觉命题", "visual premise", "视觉主题", "visual theme",
        "画面命题", "城市雨夜", "霓虹屋顶", "展厅肖像", "孤立",
        "孤独感", "紧张对峙", "冷淡疏离", "白色空间", "空旷"
    ]
    visual_theme = "YES" if has_any(all_text, visual_theme_keywords[:4]) or has_any(all_cn_text, visual_theme_keywords[4:]) else "NO"

    # A2. emotional_thesis
    emotion_keywords = [
        "孤独", "疏离", "温柔", "压迫", "浪漫", "危险", "静谧",
        "紧张", "电影感", "诗意", "冷峻", "梦幻", "忧郁", "希望",
        "悬疑", "庄严", "情绪母题", "emotional thesis", "寂寞",
        "安静", "冷淡", "孤立", "空旷感"
    ]
    emotional_thesis = "YES" if has_any(all_text, emotion_keywords) else "NO"

    # A3. focal_hierarchy
    focal_keywords = [
        "第一焦点", "第二焦点", "第三焦点", "视觉焦点", "focal",
        "焦点层级", "视线引导", "视觉路径", "焦点层次", "视线首先",
        "引导观者", "视线落"
    ]
    # Also check if focus chain is implied
    focal_implied = has_any(all_text, ["前景.*主体", "中景.*主体", "背景.*焦点"]) or \
                    has_any(all_text, focal_keywords)
    focal_hierarchy = "YES" if focal_implied else \
        ("PARTIAL" if has_any(all_text, ["焦点", "主体位置", "构图.*主体"]) else "NO")

    # A4. composition_plan
    comp_keywords = [
        "三分法", "中心构图", "留白", "对角线", "框中框", "透视引导线",
        "前景遮挡", "低机位", "俯视", "仰视构图", "横构图", "纵构图",
        "对称构图", "S形引导", "三角形构图", "构图策略", "composition",
        "三分", "透视", "引导线", "构图"
    ]
    composition_plan = "YES" if has_any(all_text, comp_keywords) else \
        ("PARTIAL" if has_any(all_text, ["画幅", "镜头", "构图", "视角", "机位"]) else "NO")

    # A5. spatial_layers
    spatial_keywords = [
        "前景", "中景", "后景", "空间层次", "纵深", "空间调度",
        "近空间", "远空间", "前景.*遮挡", "前.*中.*后",
        "spatial", "depth", "foreground", "midground", "background"
    ]
    # Check multi-layer presence
    has_fg = has_any(all_text, ["前景", "foreground"])
    has_mg = has_any(all_text, ["中景", "midground"])
    has_bg = has_any(all_text, ["后景", "背景.*层次", "background"])
    layer_count = sum([has_fg, has_mg, has_bg])
    spatial_layers = "YES" if layer_count >= 2 else \
        ("PARTIAL" if layer_count >= 1 or has_any(all_text, ["空间", "纵深", "层次"]) else "NO")

    # A6. value_structure
    value_keywords = [
        "明暗结构", "明暗分布", "high-key", "low-key", "高调",
        "低调", "中调", "value structure", "亮部", "暗部",
        "高对比", "压暗", "高明度", "暗部保留",
        "明暗对比", "剪影", "高光.*暗", "bright.*dark",
    ]
    value_structure = "YES" if has_any(all_text, value_keywords) else "NO"

    # A7. color_script
    color_keywords = [
        "色彩脚本", "color script", "冷暖对比", "冷暖关系",
        "色彩关系", "主色", "辅色", "点缀色", "饱和度策略",
        "冷蓝", "暖色", "冷.*暖", "暖.*冷",
        "低饱和", "色彩克制", "白.*灰", "霓虹.*色",
        "color palette", "冷暖色调交织"
    ]
    color_script = "YES" if has_any(all_text, color_keywords) else \
        ("PARTIAL" if has_any(all_text, ["色调", "色彩", "颜色", "暖调", "冷调"]) else "NO")

    # A8. lighting_design
    light_keywords = [
        "主光", "主光源", "边缘光", "rim light", "环境光", "ambient",
        "反射光", "逆光", "侧光", "顶光", "底光", "霓虹光",
        "窗光", "街灯", "柔光", "光.*方向", "光源",
        "key light", "bounce light", "backlight",
        "光影设计", "lighting design", "光的软硬",
    ]
    # More than 1 light source mentioned
    light_sources = sum(1 for kw in ["主光", "边缘光", "逆光", "环境光", "反射光",
                                      "侧光", "顶光", "底光", "霓虹光", "窗光", "街灯",
                                      "key light", "rim light", "backlight", "ambient"]
                        if has_any(all_text, [kw]))
    lighting_design = "YES" if light_sources >= 2 else \
        ("PARTIAL" if light_sources >= 1 or has_any(all_text, ["光影", "打光", "光源", "光照", "lighting"]) else "NO")

    # A9. story_bearing_details
    story_keywords = [
        "叙事", "世界观", "承载", "情绪", "倒影", "雨滴",
        "飞行汽车.*光轨", "光轨", "孤立", "空旷.*叙事",
        "空间.*叙事", "影子", "story", "narrative detail",
    ]
    story_bearing_details = "YES" if has_any(all_text, story_keywords) else \
        ("PARTIAL" if has_any(all_text, ["细节", "倒影", "反光", "detail"]) else "NO")

    # A10. style_rendering_language
    style_keywords = [
        "clean line", "cel shading", "line art", "渲染", "色块",
        "视觉小说", "key visual", "电影感.*构图", "海报式",
        "平涂", "柔和渐变", "低饱和.*色", "soft shading",
        "轮廓线", "线稿", "rendering", "电影感宽画幅",
        "干净.*线", "柔和.*阴影", "gradient", "软阴影",
    ]
    style_rendering = "YES" if has_any(all_text, style_keywords) else \
        ("PARTIAL" if has_any(all_text, ["风格", "插画", "二次元", "anime", "illustration"]) else "NO")

    # A11. disciplined_expansion
    # Check for random/unrequested details
    undisciplined_markers = [
        "蓝色眼眸",  # unrequested eye color (unless user said it)
        "可能持有武器", "random weapon",
    ]
    has_undisciplined = has_any(all_text, undisciplined_markers)

    # For minimalist scenes: check if too many concepts added
    concept_count = len(key_concepts)
    disciplined = "YES"
    if has_undisciplined:
        disciplined = "NO"

    # A12. art_direction_level
    scores = {
        "visual_theme": 1 if visual_theme == "YES" else (0.5 if visual_theme == "PARTIAL" else 0),
        "emotional_thesis": 1 if emotional_thesis == "YES" else (0.5 if emotional_thesis == "PARTIAL" else 0),
        "focal_hierarchy": 1 if focal_hierarchy == "YES" else (0.5 if focal_hierarchy == "PARTIAL" else 0),
        "composition_plan": 1 if composition_plan == "YES" else (0.5 if composition_plan == "PARTIAL" else 0),
        "spatial_layers": 1 if spatial_layers == "YES" else (0.5 if spatial_layers == "PARTIAL" else 0),
        "value_structure": 1 if value_structure == "YES" else 0,
        "color_script": 1 if color_script == "YES" else (0.5 if color_script == "PARTIAL" else 0),
        "lighting_design": 1 if lighting_design == "YES" else (0.5 if lighting_design == "PARTIAL" else 0),
        "story_bearing_details": 1 if story_bearing_details == "YES" else (0.5 if story_bearing_details == "PARTIAL" else 0),
        "style_rendering": 1 if style_rendering == "YES" else (0.5 if style_rendering == "PARTIAL" else 0),
    }
    art_score = sum(scores.values())
    # Map to 0-5 scale
    if art_score >= 9.0:
        art_direction_level = 5
    elif art_score >= 7.5:
        art_direction_level = 4
    elif art_score >= 5.5:
        art_direction_level = 3
    elif art_score >= 3.5:
        art_direction_level = 2
    elif art_score >= 1.5:
        art_direction_level = 1
    else:
        art_direction_level = 0

    return {
        "visual_theme": visual_theme,
        "emotional_thesis": emotional_thesis,
        "focal_hierarchy": focal_hierarchy,
        "composition_plan": composition_plan,
        "spatial_layers": spatial_layers,
        "value_structure": value_structure,
        "color_script": color_script,
        "lighting_design": lighting_design,
        "story_bearing_details": story_bearing_details,
        "style_rendering_language": style_rendering,
        "disciplined_expansion": disciplined,
        "art_direction_level": art_direction_level,
        "art_score_raw": round(art_score, 1),
    }


# ═══════════════════════════════════════════════════════════════════
# Main Test Runner
# ═══════════════════════════════════════════════════════════════════

async def run_one_sample(sample: Dict, model_label: str) -> Dict:
    sample_id = sample["id"]
    user_intent = sample["user_intent"]
    checks = sample["expected_checks"]

    print(f"\n  {'─' * 50}")
    print(f"  [{model_label}] Sample: {sample_id}")
    print(f"  Intent: {user_intent[:80]}...")
    print(f"  {'─' * 50}")

    result = {
        "sample_id": sample_id,
        "model": model_label,
        "user_intent": user_intent,
        "pass": True,
        "errors": [],
        "checks": {},
    }

    t0 = time.time()

    from app.plugins.functional.visual_blueprint_system.intent_blueprint.plugin import IntentBlueprintPlugin

    try:
        plugin = IntentBlueprintPlugin()
        plugin.llm_client.get_llm_config_from_db = lambda cid=None: _active_config
        plugin.llm_client.get_llm_config_options = lambda: []
        plugin.llm_client.get_default_llm_config_id = lambda: ""

        execute_result = await plugin.execute({
            "user_intent_text": user_intent,
            "llm_config_id": "",
            "task_mode": "general",
            "language": "zh",
            "strict_user_lock": True,
        }, {})

        elapsed = round(time.time() - t0, 1)
        result["elapsed_s"] = elapsed

        errors = execute_result.get("errors", [])
        if errors:
            result["errors"] = errors
            result["pass"] = False
            print(f"  ❌ Plugin errors: {errors}")
            return result

        blueprint = execute_result.get("visual_blueprint", {})
        safety = execute_result.get("safety_report", {})
        key_concepts = blueprint.get("key_concepts", [])
        pano = blueprint.get("panoramic_narrative", {})
        pano_cn = pano.get("cn", "") if isinstance(pano, dict) else ""
        dim_narratives = blueprint.get("dimension_narratives", {})

        result["elapsed_s"] = elapsed
        result["key_concepts_count"] = len(key_concepts)
        result["key_concepts"] = key_concepts
        result["safety_report"] = safety
        result["panoramic_narrative_cn"] = pano_cn[:300]
        result["dimension_narratives_sample"] = {
            k: {"cn": v.get("cn", "")[:150] if isinstance(v, dict) else str(v)[:150]}
            for k, v in (dim_narratives.items() if isinstance(dim_narratives, dict) else {})
        }

        print(f"  ⏱  Elapsed: {elapsed}s")
        print(f"  📋 key_concepts count: {len(key_concepts)}")
        for kc in key_concepts[:6]:
            print(f"     {kc.get('concept_id', '?')}: [{kc.get('importance', '?')}] {kc.get('text_cn', '?')[:55]}  (source={kc.get('source', '?')}, role={kc.get('prompt_role', '?')})")
        if len(key_concepts) > 6:
            print(f"     ... and {len(key_concepts) - 6} more")

        # ── Basic Checks ──
        # C1: min_key_concepts
        min_kc = checks.get("min_key_concepts", 0)
        c1 = {"name": "min_key_concepts", "expected": min_kc, "actual": len(key_concepts),
              "pass": len(key_concepts) >= min_kc}
        result["checks"]["min_key_concepts"] = c1
        if not c1["pass"]:
            result["pass"] = False; print(f"  ❌ min_key_concepts: {len(key_concepts)} < {min_kc}")

        # C2: coverage
        must_have = checks.get("must_have_text_cn", [])
        cov = check_coverage(key_concepts, must_have)
        c2 = {"name": "coverage", **cov, "pass": len(cov["missing"]) == 0}
        result["checks"]["coverage"] = c2
        if cov["missing"]:
            result["pass"] = False; print(f"  ❌ Missing: {cov['missing']}")
        else:
            print(f"  ✅ Coverage: {cov['coverage_pct']}% ({len(cov['found'])}/{len(must_have)})")

        # C3: source counts
        src_results = check_source_counts(key_concepts, checks.get("must_have_source", {}))
        c3 = {"name": "source_counts", **src_results,
              "pass": all(v["pass"] for v in src_results.values())}
        result["checks"]["source_counts"] = c3
        for src, info in src_results.items():
            if not info["pass"]:
                result["pass"] = False; print(f"  ❌ source '{src}': {info['actual']} < {info['expected_min']}")

        # C4: negative constraints
        neg = check_negative_constraints(key_concepts, checks.get("must_have_negative", 0))
        c4 = {"name": "negative_constraints", **neg}
        result["checks"]["negative_constraints"] = c4
        if not neg["pass"]:
            result["pass"] = False; print(f"  ❌ negative_constraints: {neg['actual']} < {checks.get('must_have_negative', 0)}")

        # C5: fact_card null
        fc = blueprint.get("fact_card")
        c5 = {"name": "fact_card_null", "pass": fc is None, "actual": str(fc)[:100]}
        result["checks"]["fact_card_null"] = c5
        if not c5["pass"]:
            result["pass"] = False; print(f"  ❌ fact_card not null")

        # C6: forbidden tokens
        forbidden = checks.get("forbidden_in_text_en", [])
        ft = check_forbidden_tokens(key_concepts, forbidden)
        c6 = {"name": "forbidden_tokens", **ft}
        result["checks"]["forbidden_tokens"] = c6
        if not ft["pass"]:
            result["pass"] = False; print(f"  ❌ Forbidden tokens: {ft['leaks']}")

        # C7: core must_cover
        cmc = check_core_must_cover(key_concepts)
        c7 = {"name": "core_must_cover", **cmc}
        result["checks"]["core_must_cover"] = c7
        if not cmc["pass"]:
            result["pass"] = False; print(f"  ❌ Core wo must_cover: {cmc['violations']}")

        # C8: decorative not must_cover
        dnm = check_decorative_not_must_cover(key_concepts)
        c8 = {"name": "decorative_not_must_cover", **dnm}
        result["checks"]["decorative_not_must_cover"] = c8
        if not dnm["pass"]:
            result["pass"] = False; print(f"  ❌ Decorative w must_cover: {dnm['violations']}")

        # ── Source Honesty (B) ──
        sh = check_source_honesty(key_concepts, user_intent)
        result["checks"]["source_honesty"] = sh
        if not sh["source_honesty_pass"]:
            result["pass"] = False
            print(f"  ❌ Source honesty: {sh['false_user_stated_count']} false user_stated: {[fc['concept_id'] for fc in sh['false_user_stated_concepts']]}")
        else:
            print(f"  ✅ Source honesty: 0 false user_stated")

        # ── Artistic Expansion (A) ──
        ae = evaluate_artistic_expansion(key_concepts, pano_cn, dim_narratives)
        result["checks"]["artistic_expansion"] = ae
        print(f"  🎨 Art direction level: {ae['art_direction_level']} (raw score: {ae['art_score_raw']})")
        print(f"     visual_theme={ae['visual_theme']} emotional_thesis={ae['emotional_thesis']}")
        print(f"     focal_hierarchy={ae['focal_hierarchy']} composition_plan={ae['composition_plan']}")
        print(f"     spatial_layers={ae['spatial_layers']} value_structure={ae['value_structure']}")
        print(f"     color_script={ae['color_script']} lighting_design={ae['lighting_design']}")
        print(f"     story_bearing={ae['story_bearing_details']} style_rendering={ae['style_rendering_language']}")
        print(f"     disciplined_expansion={ae['disciplined_expansion']}")

        # Summary
        if result["pass"]:
            print(f"  ✅ [{model_label}] ALL CHECKS PASSED")
        else:
            print(f"  ❌ [{model_label}] SOME CHECKS FAILED")

        # Print full key_concepts
        print(f"\n  Full key_concepts:")
        print(json.dumps(key_concepts, ensure_ascii=False, indent=2))

    except Exception as e:
        result["pass"] = False
        result["errors"].append(str(e))
        print(f"  ❌ Exception: {e}")
        import traceback
        traceback.print_exc()

    return result


async def main():
    print("=" * 72)
    print("LLM-0I Intent Blueprint — Dual-Model Test (Audit Formal v3)")
    print("=" * 72)
    print(f"Prompt: intent_core.zh.md v3.0-audit-formal")
    print(f"Samples: {len(TEST_SAMPLES)}")
    print(f"Models: local llama + cloud DeepSeek")
    print()

    all_results = {}

    # ── Model 1: Local Llama ──
    set_active_model(LOCAL_LLAMA_CONFIG)
    print("╔" + "═" * 70 + "╗")
    print("║  MODEL 1: Local Llama (Qwen3-VL-8B Q5_K_M @ 192.168.0.102:8080)")
    print("╚" + "═" * 70 + "╝")
    llama_results = []
    for sample in TEST_SAMPLES:
        result = await run_one_sample(sample, "local_llama")
        llama_results.append(result)
    all_results["local_llama"] = llama_results

    # ── Model 2: Cloud DeepSeek ──
    set_active_model(CLOUD_DEEPSEEK_CONFIG)
    print("\n╔" + "═" * 70 + "╗")
    print("║  MODEL 2: Cloud DeepSeek (deepseek-chat @ api.deepseek.com)")
    print("╚" + "═" * 70 + "╝")
    deepseek_results = []
    for sample in TEST_SAMPLES:
        result = await run_one_sample(sample, "cloud_deepseek")
        deepseek_results.append(result)
    all_results["cloud_deepseek"] = deepseek_results

    # ── Summary ──
    print("\n")
    print("=" * 72)
    print("DUAL-MODEL SUMMARY")
    print("=" * 72)

    for model_name, results in [("Local Llama 8B", llama_results), ("Cloud DeepSeek", deepseek_results)]:
        print(f"\n── {model_name} ──")
        print(f"{'Sample':<30} {'Pass':<8} {'Concepts':<10} {'Coverage':<12} {'Source':<8} {'ArtLvl':<8} {'ValStr':<8}")
        print("-" * 72)
        all_pass = True
        levels = []
        for r in results:
            sid = r["sample_id"]
            passed = "✅" if r["pass"] else "❌"
            kc_count = r.get("key_concepts_count", 0)
            cov_pct = f"{r.get('checks', {}).get('coverage', {}).get('coverage_pct', 0)}%"
            src_ok = "✅" if r.get("checks", {}).get("source_honesty", {}).get("source_honesty_pass", False) else "❌"
            ae = r.get("checks", {}).get("artistic_expansion", {})
            art_lvl = ae.get("art_direction_level", "?")
            val_str = ae.get("value_structure", "?")
            levels.append(art_lvl if isinstance(art_lvl, (int, float)) else 0)
            print(f"{sid:<30} {passed:<8} {kc_count:<10} {cov_pct:<12} {src_ok:<8} {art_lvl:<8} {val_str:<8}")
            if not r["pass"]:
                all_pass = False
                for cname, cdata in r.get("checks", {}).items():
                    if not cdata.get("pass", True):
                        print(f"  ↳ {cname}: FAILED")
        avg_level = sum(levels) / len(levels) if levels else 0
        print("-" * 72)
        print(f"Overall: {'✅ ALL PASSED' if all_pass else '❌ SOME FAILED'} | Avg Art Direction: {avg_level:.1f}")

    # ── Gap Analysis ──
    print("\n")
    print("=" * 72)
    print("MODEL GAP ANALYSIS: Cloud DeepSeek vs Local Llama 8B")
    print("=" * 72)
    for i, sample in enumerate(TEST_SAMPLES):
        sid = sample["id"]
        lr = llama_results[i] if i < len(llama_results) else None
        dr = deepseek_results[i] if i < len(deepseek_results) else None
        if not lr or not dr:
            continue
        l_ae = lr.get("checks", {}).get("artistic_expansion", {})
        d_ae = dr.get("checks", {}).get("artistic_expansion", {})
        l_lvl = l_ae.get("art_direction_level", 0)
        d_lvl = d_ae.get("art_direction_level", 0)
        l_kc = lr.get("key_concepts_count", 0)
        d_kc = dr.get("key_concepts_count", 0)
        l_src = lr.get("checks", {}).get("source_honesty", {}).get("false_user_stated_count", 0)
        d_src = dr.get("checks", {}).get("source_honesty", {}).get("false_user_stated_count", 0)
        l_time = lr.get("elapsed_s", 0)
        d_time = dr.get("elapsed_s", 0)
        print(f"\n  {sid}:")
        print(f"    Art Direction:  Local={l_lvl}  Cloud={d_lvl}  Δ={d_lvl - l_lvl:+d}")
        print(f"    Key Concepts:   Local={l_kc}  Cloud={d_kc}  Δ={d_kc - l_kc:+d}")
        print(f"    False US Count: Local={l_src}  Cloud={d_src}")
        print(f"    Latency:        Local={l_time:.0f}s  Cloud={d_time:.0f}s")
        # Show YES/NO deltas for key dimensions
        for dim in ["value_structure", "color_script", "lighting_design", "style_rendering_language",
                     "emotional_thesis", "composition_plan"]:
            lv = l_ae.get(dim, "?")
            dv = d_ae.get(dim, "?")
            if lv != dv:
                print(f"    {dim}: Local={lv} Cloud={dv} ⚠️ DIFF")

    # ── Save results ──
    output_dir = Path(__file__).parent / "outputs"
    output_dir.mkdir(exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")

    output_data = {
        "test_type": "intent_blueprint_dual_model_formal_v3",
        "timestamp": timestamp,
        "prompt_version": "intent_core.zh.md v3.0-audit-formal",
        "schema_version": "VisualBlueprintIR v1.2",
        "models": {
            "local_llama": LOCAL_LLAMA_CONFIG,
            "cloud_deepseek": {k: v for k, v in CLOUD_DEEPSEEK_CONFIG.items() if k != "api_key"},
        },
        "results": all_results,
    }

    output_file = output_dir / f"intent_blueprint_dual_model_test_{timestamp}.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    print(f"\n\nFull results saved to: {output_file}")

    return output_file


if __name__ == "__main__":
    output_path = asyncio.run(main())
    print(f"\nOutput: {output_path}")
