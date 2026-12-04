"""
prompt_vision 专用 LLM 管线

继承共享 LLMClient，添加两阶段管线 + 幻觉自检能力。
这些是 prompt_vision 的业务逻辑，不属于共享基础设施。
"""

import logging
from typing import Any, Dict, Optional

try:
    from app.plugins.functional.common.llm.llm_client import LLMClient
except ImportError:
    from functional.common.llm.llm_client import LLMClient

from .config import (
    normalize_model_type,
    normalize_language,
    normalize_task_type,
    TASK_LABELS_ZH,
)
from .skill_loader import (
    resolve_core_file,
    resolve_prompt_file,
    read_text_cached,
    get_default_core_prompt,
    get_default_task_prompt,
)

logger = logging.getLogger(__name__)


class PromptVisionLLMClient(LLMClient):
    """prompt_vision 专用 LLM 客户端，继承共享客户端并添加管线方法。"""

    @staticmethod
    def max_tokens_for_model_type(model_type: str) -> int:
        model = normalize_model_type(model_type)
        if model == "sdxl":
            return 1200
        if model == "flux":
            return 1600
        return 2200

    async def post_check_hallucination(
        self,
        prompt: str,
        image_base64: str,
        image_mime: str,
        llm_config: Dict[str, Any],
        language: str,
    ) -> str:
        lang = normalize_language(language)

        if lang == "zh":
            check_system = (
                "你是提示词质量审核专家。检查提示词是否存在以下幻觉问题：\n"
                "1. 手指数量错误（如六指、手指融合）\n"
                "2. 服装归属错误（如衣摆误判为袜子）\n"
                "3. 道具误判（如光带误判为武器）\n"
                "4. 背景误判（如抽象几何误判为室内）\n"
                "5. 小物体过度具体化（压缩图中的模糊小物）\n\n"
                "如果发现问题，输出修正后的提示词；如果没有问题，输出 'OK'。"
            )
            check_user = f"请检查以下提示词是否存在幻觉问题：\n\n{prompt}"
        else:
            check_system = (
                "You are a prompt quality auditor. Check for hallucination issues:\n"
                "1. Incorrect finger count (six fingers, fused fingers)\n"
                "2. Clothing attribution errors (dress hem misidentified as stockings)\n"
                "3. Prop misidentification (light ribbons as weapons)\n"
                "4. Background misidentification (abstract geometry as indoor space)\n"
                "5. Over-specification of small objects in compressed images\n\n"
                "If issues found, output the corrected prompt; if no issues, output 'OK'."
            )
            check_user = f"Check this prompt for hallucination issues:\n\n{prompt}"

        try:
            check_result, _, _ = await self.call_api(
                llm_config=llm_config,
                system_prompt=check_system,
                user_prompt=check_user,
                image_base64=image_base64,
                image_mime=image_mime,
            )

            if check_result.strip().upper() == "OK":
                return prompt

            return check_result.strip()

        except Exception as e:
            logger.error("后处理自检失败: %s", e)
            return prompt

    async def execute_two_stage(
        self,
        image_base64: str,
        image_mime: str,
        llm_config: Dict[str, Any],
        prompt_style: str,
        model_type: str,
        language: str,
    ) -> str:
        lang = normalize_language(language)
        task = normalize_task_type(prompt_style)
        model = normalize_model_type(model_type)

        max_tokens = self.max_tokens_for_model_type("cloud")

        # 阶段 1：提取视觉事实卡
        core_file = resolve_core_file(lang)
        core_content = read_text_cached(core_file) if core_file else get_default_core_prompt(lang)

        if lang == "zh":
            stage1_system = (
                "# 视觉事实抽取器\n\n"
                + core_content
                + "\n\n请提取图片中的视觉事实，输出结构化的事实卡片。"
            )
            stage1_user = "请分析这张图片，提取视觉事实卡片。"
        else:
            stage1_system = (
                "# Visual Fact Extractor\n\n"
                + core_content
                + "\n\nExtract visual facts from the image and output a structured fact card."
            )
            stage1_user = "Analyze this image and extract visual fact cards."

        fact_card, _, _ = await self.call_api(
            llm_config=llm_config,
            system_prompt=stage1_system,
            user_prompt=stage1_user,
            image_base64=image_base64,
            image_mime=image_mime,
            requested_max_tokens=max_tokens,
        )

        # 阶段 2：事实卡转提示词
        prompt_file = resolve_prompt_file(task, model, lang)
        prompt_content = read_text_cached(prompt_file) if prompt_file else get_default_task_prompt(task, model, lang)

        if lang == "zh":
            stage2_system = (
                "# 提示词转写器\n\n"
                + prompt_content
                + f"\n\n根据视觉事实卡片，生成面向 {model.upper()} 的{TASK_LABELS_ZH.get(task, '通用')}提示词。"
            )
            stage2_user = f"根据以下视觉事实卡片，生成提示词：\n\n{fact_card}"
        else:
            stage2_system = (
                "# Prompt Rewriter\n\n"
                + prompt_content
                + f"\n\nGenerate a {task} prompt for {model.upper()} based on the visual fact card."
            )
            stage2_user = f"Generate a prompt based on the following visual fact card:\n\n{fact_card}"

        prompt, _, _ = await self.call_api(
            llm_config=llm_config,
            system_prompt=stage2_system,
            user_prompt=stage2_user,
            requested_max_tokens=self.max_tokens_for_model_type(model),
        )

        return prompt
