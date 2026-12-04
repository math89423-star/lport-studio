"""
Prompt Vision 插件 Skill 加载模块

负责 Skill 文件的加载、解析和缓存管理。
只支持多 Skill 架构。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from .config import (
    TASK_LABELS_ZH,
    normalize_language,
    normalize_model_type,
    normalize_task_type,
)


class SkillLoader:
    """Skill 加载器，负责加载和解析 Skill 文件。"""

    def __init__(self):
        self._skill_text_cache: Dict[str, Tuple[float, str]] = {}

    def skill_root(self) -> Path:
        """Skill 文件根目录。"""
        return Path(__file__).parent.parent

    def read_text_cached(self, path: Path) -> str:
        """按 mtime 缓存读取文本文件，支持热更新。"""
        resolved = str(path.resolve())
        mtime = path.stat().st_mtime
        cached = self._skill_text_cache.get(resolved)
        if cached and cached[0] == mtime:
            return cached[1]
        content = path.read_text(encoding="utf-8")
        self._skill_text_cache[resolved] = (mtime, content)
        return content

    def first_existing(self, paths: List[Path]) -> Optional[Path]:
        """返回第一个存在的文件路径。"""
        for path in paths:
            if path.exists() and path.is_file():
                return path
        return None

    def resolve_core_file(self, language: str) -> Optional[Path]:
        """解析 Core Skill 文件路径。"""
        root = self.skill_root()
        lang = normalize_language(language)
        candidates = [
            root / "skills" / "core" / f"core_vision.{lang}.md",
            root / "skills" / "core" / "core_vision.zh.md",
            root / "skills" / "core" / "core_vision.md",
            root / "skills" / "core" / f"vision_core.{lang}.md",
            root / "skills" / "core" / "vision_core.zh.md",
            root / "skills" / "core" / "vision_core.md",
        ]
        return self.first_existing(candidates)

    def resolve_prompt_file(
        self, task_type: str, model_type: str, language: str
    ) -> Optional[Path]:
        """解析 Prompt Skill 文件路径。

        标准命名格式：{task_type}_{model_type}.{lang}.md
        例如：composition_pose_cloud.zh.md
        """
        root = self.skill_root()
        task = normalize_task_type(task_type)
        model = normalize_model_type(model_type)
        lang = normalize_language(language)

        candidates = [
            # 标准命名格式（优先）
            root / "skills" / "prompt" / task / f"{task}_{model}.{lang}.md",
            root / "skills" / "prompt" / task / f"{task}_{model}.zh.md",
            root / "skills" / "prompt" / task / f"{task}_{model}.md",
            # 回退到 general 目录（使用标准命名）
            root / "skills" / "prompt" / "general" / f"general_{model}.{lang}.md",
            root / "skills" / "prompt" / "general" / f"general_{model}.zh.md",
            root / "skills" / "prompt" / "general" / f"general_{model}.md",
        ]
        return self.first_existing(candidates)

    def has_multiskill_files(
        self, language: str, task_type: str, model_type: str
    ) -> bool:
        """检查是否存在多 Skill 文件。"""
        return (
            self.resolve_core_file(language) is not None
            or self.resolve_prompt_file(task_type, model_type, language) is not None
        )

    def get_default_core_prompt(self, language: str) -> str:
        """获取默认的 Core Skill 提示词。"""
        if language == "en":
            return (
                "You are an image-to-prompt visual fact extractor. Identify stable visual facts only. "
                "Avoid hallucinating hidden details. Be conservative with hands, clothing ownership, weapons, "
                "abstract backgrounds, small objects, text, and compressed or blurry regions."
            )
        return (
            "你是图像到提示词的视觉事实抽取器。只提取稳定可见的视觉事实，避免臆造不可见细节。"
            "对手部、服装归属、武器、抽象背景、小物体、文字、压缩或模糊区域保持保守判断。"
        )

    def get_default_task_prompt(
        self, task_type: str, model_type: str, language: str
    ) -> str:
        """获取默认的任务提示词。"""
        task = normalize_task_type(task_type)
        model = normalize_model_type(model_type)

        if language == "en":
            if model == "sdxl":
                return (
                    f"Generate a {task} oriented SDXL prompt. Use concise, front-loaded tags, optional light weights, "
                    "and only output the positive prompt."
                )
            if model == "flux":
                return f"Generate a {task} oriented FLUX prompt in natural language. Use one fluent paragraph and only output the positive prompt."
            return f"Generate a {task} oriented director-style cloud image prompt. Use natural language and only output the positive prompt."

        task_desc = TASK_LABELS_ZH.get(task, "通用描述")
        if model == "sdxl":
            return f"请生成面向 SDXL 的{task_desc}提示词，使用重点前置、逗号分隔的标签词，可少量使用权重，只输出正向提示词。"
        if model == "flux":
            return f"请生成面向 FLUX 的{task_desc}自然语言提示词，使用单段中文自然语言，只输出正向提示词。"
        return f"请生成面向云端图像模型的{task_desc}导演式中文长提示词，只输出正向提示词。"

    def get_default_user_prompt(
        self, language: str, task_type: str, model_type: str
    ) -> str:
        """获取默认的用户提示词。"""
        task = normalize_task_type(task_type)
        model = normalize_model_type(model_type)
        if language == "en":
            return (
                f"Analyze the image and generate the final positive prompt. "
                f"task_type={task}, target_model={model}. Do not include explanations, titles, lists, or negative prompts."
            )
        return (
            f"请分析这张图片并生成最终正向提示词。task_type={task}，target_model={model}。"
            "不要输出解释、标题、列表、JSON、分析过程或负向提示词。"
        )

    def load_multiskill_bundle(
        self, language: str, task_type: str, model_type: str
    ) -> Optional[Dict[str, Any]]:
        """加载多 Skill 架构文档。"""
        lang = normalize_language(language)
        task = normalize_task_type(task_type)
        model = normalize_model_type(model_type)

        core_file = self.resolve_core_file(lang)
        prompt_file = self.resolve_prompt_file(task, model, lang)

        if core_file is None and prompt_file is None:
            return None

        core_content = (
            self.read_text_cached(core_file)
            if core_file
            else self.get_default_core_prompt(lang)
        )
        prompt_content = (
            self.read_text_cached(prompt_file)
            if prompt_file
            else self.get_default_task_prompt(task, model, lang)
        )

        system_prompt = "\n\n---\n\n".join(
            [
                "# Prompt Vision 多 Skill 系统\n"
                f"task_type={task}\n"
                f"target_model={model}\n"
                f"language={lang}\n\n"
                "你必须遵守以下 Core Skill 与当前任务 Skill。最终回答只输出正向提示词。",
                "# Core Skill\n" + core_content.strip(),
                "# Task / Model Skill\n" + prompt_content.strip(),
                "# Runtime Output Contract\n"
                + self.get_default_task_prompt(task, model, lang),
            ]
        )

        return {
            "mode": "multi",
            "task_type": task,
            "model_type": model,
            "language": lang,
            "core_file": str(core_file) if core_file else None,
            "prompt_file": str(prompt_file) if prompt_file else None,
            "system_prompt": system_prompt,
            "user_prompt": self.get_default_user_prompt(lang, task, model),
        }

    def get_prompts(
        self, style: str, model_type: str, language: str
    ) -> Tuple[str, str]:
        """
        组装 system_prompt 与 user_prompt。

        只使用多 Skill 架构；未发现多 Skill 文件时返回默认提示词。

        Returns:
            (system_prompt, user_prompt)
        """
        lang = normalize_language(language)
        task = normalize_task_type(style)
        model = normalize_model_type(model_type)

        if self.has_multiskill_files(lang, task, model):
            bundle = self.load_multiskill_bundle(lang, task, model)
            if bundle:
                return bundle["system_prompt"], bundle["user_prompt"]

        return (
            self.get_default_task_prompt(task, model, lang),
            self.get_default_user_prompt(lang, task, model),
        )


# -----------------------------------------------------------------------------
# 模块级便捷函数（单例模式）
# -----------------------------------------------------------------------------

_default_loader = SkillLoader()


def resolve_core_file(language: str) -> Optional[Path]:
    """解析 Core Skill 文件路径。"""
    return _default_loader.resolve_core_file(language)


def resolve_prompt_file(
    task_type: str, model_type: str, language: str
) -> Optional[Path]:
    """解析 Prompt Skill 文件路径。"""
    return _default_loader.resolve_prompt_file(task_type, model_type, language)


def read_text_cached(path: Path) -> str:
    """按 mtime 缓存读取文本文件，支持热更新。"""
    return _default_loader.read_text_cached(path)


def get_default_core_prompt(language: str) -> str:
    """获取默认的 Core Skill 提示词。"""
    return _default_loader.get_default_core_prompt(language)


def get_default_task_prompt(task_type: str, model_type: str, language: str) -> str:
    """获取默认的任务提示词。"""
    return _default_loader.get_default_task_prompt(task_type, model_type, language)


def get_prompts(style: str, model_type: str, language: str) -> Tuple[str, str]:
    """
    组装 system_prompt 与 user_prompt。

    只使用多 Skill 架构；未发现多 Skill 文件时返回默认提示词。

    Returns:
        (system_prompt, user_prompt)
    """
    return _default_loader.get_prompts(style, model_type, language)
