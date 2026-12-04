# backend/app/services/ai/copilot/skill_router.py
"""
SkillRouter - Skill 路由器

职责:
- 基于 intent 决定加载哪些 Skill 文件
- 最多加载 3 个 Skill（防止 context 爆炸）
"""

from typing import Dict, Any, List, Optional
from src.utils.logger import global_logger


class SkillRouter:
    """Skill 路由器 - 实装版本"""

    @classmethod
    def resolve(
        cls,
        intent: Dict[str, Any],
        stage: str = "expand"
    ) -> List[str]:
        """
        决定要加载的 Skill 文件路径

        Args:
            intent: StructuredIntent
            stage: 当前阶段 ("expand" | "synthesize")

        Returns:
            Skill 文件路径列表（最多 3 个）
        """
        skills = []

        # ========== 阶段 1: Expand / Ideation（纯语义发散） ==========
        if stage == "expand":
            # 只加载 intent_expander_skill（不涉及任何引擎）
            skills.append("intent_expander_skill.md")
            global_logger.info(f"📚 [SkillRouter] Expand 阶段：只加载 intent_expander_skill.md")

            final_skills = skills[:3]
            global_logger.info(
                f"✅ [SkillRouter] 最终选择: {final_skills} (共 {len(final_skills)} 个)"
            )
            return final_skills

        # ========== 阶段 2: Synthesize（引擎翻译） ==========
        elif stage == "synthesize":
            family = cls._normalize_family(intent)
            global_logger.info(f"🎯 [SkillRouter] 归一化模型族: {family}")

            if family in cls.GATED_FAMILIES:
                global_logger.warning(f"⛔ [SkillRouter] 模型族 '{family}' 入口暂未开放，拒绝分发。")
                return []

            # 明确分发：每个家族唯一 skill，无默认回落到 sdxl
            skill = cls._skill_for_family(family)
            if skill is None:
                global_logger.error(
                    f"❌ [SkillRouter] 未知模型族 '{family}'：拒绝默认回落到 sdxl，返回空列表。"
                    "请先补对应 Skill/Translator，或让用户明确选择模型族。"
                )
                return []

            skills.append(skill)
            global_logger.info(f"📚 [SkillRouter] 加载 Skill: {skill} (family={family})")

            final_skills = skills[:3]
            global_logger.info(
                f"✅ [SkillRouter] 最终选择: {final_skills} (共 {len(final_skills)} 个)"
            )
            return final_skills

        else:
            global_logger.error(f"❌ [SkillRouter] 未知阶段: {stage}")
            return []

    # ---- 明确分发映射表（禁止默认回落） ----

    SDXL_GROUP = {"sdxl", "pony", "illustrious", "noobai", "animagine"}

    # 暂未开放入口的家族：文件保留（skill/translator 已就位），分发层拦截。
    # 开放时只需把对应族从本集合移除。
    # 注：tsubaki.3 系变体一并门禁；CloudModel/nano banana 为云 NL 伞，开放。
    GATED_FAMILIES = {"tsubaki", "tsubaki.3", "tsubaki3", "tsubaki_3"}

    FAMILY_TO_SKILL = {
        "sdxl": "sdxl_family_base.md",
        "pony": "sdxl_family_base.md",
        "illustrious": "sdxl_family_base.md",
        "noobai": "sdxl_family_base.md",
        "animagine": "sdxl_family_base.md",
        "flux": "flux_family_base.md",
        "anima": "anima_family_base.md",
        "novelai": "novelai_family_base.md",
        "tsubaki": "tsubaki_family_base.md",
        "tsubaki.3": "tsubaki_family_base.md",
        "tsubaki3": "tsubaki_family_base.md",
        "tsubaki_3": "tsubaki_family_base.md",
        "seedream": "cloud_nl_base.md",
        "gpt_image": "cloud_nl_base.md",
        "cloud": "cloud_nl_base.md",
        "gemini": "cloud_nl_base.md",
        "natural_language": "cloud_nl_base.md",
        # CloudModel 伞：GPT Image / nano banana / seedream 等吃自然语言的都走云 NL
        "cloudmodel": "cloud_nl_base.md",
        "cloud_model": "cloud_nl_base.md",
        "cloude_model": "cloud_nl_base.md",
        "cloudemodel": "cloud_nl_base.md",
        # nano banana（Gemini 系生图）同样走云 NL
        "nano_banana": "cloud_nl_base.md",
        "nanobanana": "cloud_nl_base.md",
        "nano-banana": "cloud_nl_base.md",
        "nano banana": "cloud_nl_base.md",
    }

    # target_engine 别名 → 规范族
    ENGINE_ALIAS = {
        "comfyui_sdxl": "sdxl",
        "comfyui_flux": "flux",
        "comfyui_anima": "anima",
        "comfyui": "sdxl",
        "comfyui_local": "",
        "novelai": "novelai",
        "nai": "novelai",
        "tsubaki": "tsubaki",
        "tsubaki.3": "tsubaki",
        "tsubaki3": "tsubaki",
        "tsubaki_3": "tsubaki",
        "anima": "anima",
        "flux": "flux",
        "sdxl": "sdxl",
        "pony": "pony",
        "illustrious": "illustrious",
        "noobai": "noobai",
        "animagine": "animagine",
        "seedream": "seedream",
        "gpt_image": "gpt_image",
        "gpt-image": "gpt_image",
        "gptimage": "gpt_image",
        "openai": "gpt_image",
        "cloud": "",
        "gemini": "gemini",
        # CloudModel 伞 → 先落到 cloud 再按 provider 细化
        "cloudmodel": "cloud",
        "cloud_model": "cloud",
        "cloude_model": "cloud",
        "cloudemodel": "cloud",
        # nano banana → Gemini 系云 NL
        "nano_banana": "gemini",
        "nanobanana": "gemini",
        "nano-banana": "gemini",
        "nano banana": "gemini",
        "banana": "gemini",
    }

    @classmethod
    def _normalize_family(cls, intent: Dict[str, Any]) -> str:
        """归一化模型族：target_engine > provider > asset_pack > style_hint。

        Returns:
            规范族小写字符串；完全无法判断时返回 ""（调用方按未知处理）。
        """
        # 1) target_engine（可能是族名，也可能是 comfyui_*/cloud 形态）
        raw_target = str(intent.get("target_engine", "") or "").lower().strip()
        if raw_target in cls.ENGINE_ALIAS:
            mapped = cls.ENGINE_ALIAS[raw_target]
            if mapped:
                return mapped
            # comfyui_local / cloud：继续向下推断具体族
        elif raw_target:
            return raw_target

        # 2) provider（云端区分 seedream / gpt_image / gemini / nano banana / cloudmodel 伞）
        provider = str(intent.get("provider", "") or "").lower().strip()
        if provider in ("seedream", "gpt_image", "gpt-image", "gptimage", "gemini",
                        "nano_banana", "nanobanana", "nano-banana", "nano banana", "banana"):
            if provider in ("gpt_image", "gpt-image", "gptimage"):
                return "gpt_image"
            if provider in ("nano_banana", "nanobanana", "nano-banana", "nano banana", "banana"):
                return "gemini"
            return provider
        if provider in ("cloudmodel", "cloud_model", "cloude_model", "cloudemodel", "cloud"):
            # CloudModel 伞：无更细 provider 时先落到 cloud（FAMILY_TO_SKILL 有通用 NL）
            return "cloud"

        # 3) AssetPack
        asset_pack = intent.get("asset_pack", {}) or {}
        checkpoint = asset_pack.get("checkpoint", {}) or {}
        architecture = checkpoint.get("architecture", {}) or {}
        asset_family = str(architecture.get("family", "") or "").lower().strip()
        if asset_family:
            # 兼容 comfyui 形态的 family 写法
            return cls.ENGINE_ALIAS.get(asset_family, asset_family)

        # 4) style hint
        dimensions = intent.get("dimensions", {}) or {}
        style = dimensions.get("style", {}) or {}
        values = style.get("values", {}) or {}
        hint = str(values.get("model_family_hint", "") or "").lower().strip()
        if hint:
            return cls.ENGINE_ALIAS.get(hint, hint)

        # 5) 裸 cloud：云端各族共用 cloud_nl_base，可安全给通用 NL skill；
        #    裸 comfyui_local：本地族歧义（sdxl/flux/anima），必须返回 "" 强制明确选择。
        if raw_target == "cloud":
            return "cloud"
        return ""

    @classmethod
    def _skill_for_family(cls, family: str) -> Optional[str]:
        """家族 → skill 文件名；未知返回 None（禁止默认 sdxl）。

        为保持方法签名对旧调用兼容，未知时返回 None 而非抛异常。
        暂未开放入口的家族（GATED_FAMILIES）同样返回 None，调用方按未知处理。
        """
        key = (family or "").lower().strip()
        if key in cls.GATED_FAMILIES:
            global_logger.warning(f"⛔ [SkillRouter] 模型族 '{key}' 入口暂未开放，拒绝分发。")
            return None
        return cls.FAMILY_TO_SKILL.get(key)
