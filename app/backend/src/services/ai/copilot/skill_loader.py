# backend/app/services/ai/copilot/skill_loader.py
"""
SkillLoader - Skill 文件加载器

职责:
- 从文件系统加载 Skill 文件内容
- 支持完整加载和章节加载
- 缓存机制（避免重复读取）
"""

from typing import List, Optional, Dict
from pathlib import Path
import re
from src.core.config import Config
from src.utils.logger import global_logger


class SkillLoader:
    """Skill 文件加载器"""

    # 内存缓存（进程级别，避免重复读取）
    _cache: Dict[str, str] = {}

    @classmethod
    def load_skills(cls, skill_names: List[str]) -> str:
        """
        加载多个 Skill 文件内容并拼接

        Args:
            skill_names: Skill 文件名列表，如 ["sdxl_family_base.md"]

        Returns:
            拼接后的 Skill 内容
        """
        if not skill_names:
            return ""

        skills_dir = Path(Config.BASE_DIR) / "src" / "skills" / "core"
        loaded_contents = []

        for skill_name in skill_names:
            # 检查缓存
            if skill_name in cls._cache:
                global_logger.info(f"📚 [SkillLoader] 从缓存加载: {skill_name}")
                loaded_contents.append(cls._cache[skill_name])
                continue

            # 从文件系统加载
            skill_path = skills_dir / skill_name
            if not skill_path.exists():
                global_logger.warning(f"⚠️ [SkillLoader] Skill 文件不存在: {skill_path}")
                continue

            try:
                content = skill_path.read_text(encoding='utf-8')
                cls._cache[skill_name] = content  # 缓存
                loaded_contents.append(content)

                # 统计信息
                lines = content.count('\n')
                words = len(content.split())
                global_logger.info(
                    f"📚 [SkillLoader] 加载成功: {skill_name} "
                    f"({lines} 行, ~{words} 词, ~{int(words * 1.3)} tokens)"
                )
            except Exception as e:
                global_logger.error(f"❌ [SkillLoader] 加载失败: {skill_name} | {e}")

        # 用分隔符拼接
        return "\n\n---\n\n".join(loaded_contents)

    @classmethod
    def load_sections(cls, skill_name: str, section_numbers: list[str]) -> str:
        """
        加载 Skill 的多个章节并拼接

        Args:
            skill_name: Skill 文件名
            section_numbers: 章节号列表，如 ["3", "4", "5", "6"]

        Returns:
            拼接后的章节内容
        """
        parts = []
        for sec in section_numbers:
            content = cls.load_section(skill_name, sec)
            if content:
                parts.append(content)
        combined = "\n\n---\n\n".join(parts)
        if parts:
            total_words = len(combined.split())
            global_logger.info(
                f"📚 [SkillLoader] 多章节加载: {skill_name} §{','.join(section_numbers)} "
                f"({len(parts)}/{len(section_numbers)} 命中, ~{total_words} 词)"
            )
        return combined

    @classmethod
    def load_section(cls, skill_name: str, section_number: str) -> str:
        """
        加载 Skill 的特定章节

        Args:
            skill_name: Skill 文件名
            section_number: 章节号，如 "13" 或 "4.5"

        Returns:
            章节内容
        """
        full_content = cls.load_skills([skill_name])
        if not full_content:
            return ""

        # 正则提取 §section_number 到下一个 § 之间的内容
        # 匹配 "## §13" 或 "### 4.5" 等格式
        pattern = rf"##+ §{re.escape(section_number)}[^\n]*\n(.*?)(?=\n##+ §|\Z)"
        match = re.search(pattern, full_content, re.DOTALL)

        if match:
            section_content = match.group(0)
            global_logger.info(
                f"📖 [SkillLoader] 提取章节: {skill_name} §{section_number} "
                f"({len(section_content.split())} 词)"
            )
            return section_content
        else:
            global_logger.warning(
                f"⚠️ [SkillLoader] 章节不存在: {skill_name} §{section_number}"
            )
            return ""

    @classmethod
    def clear_cache(cls):
        """清空缓存（用于测试或热重载）"""
        cls._cache.clear()
        global_logger.info("🗑️ [SkillLoader] 缓存已清空")

    @classmethod
    def get_cache_stats(cls) -> Dict[str, int]:
        """获取缓存统计信息"""
        return {
            "cached_skills": len(cls._cache),
            "total_cached_chars": sum(len(content) for content in cls._cache.values())
        }

    @classmethod
    def load_tags_library(cls) -> str:
        """
        加载项目根目录下的 6 份 Tags 库作为 LLM 直出 prompt 时的 tag 词表。

        路径: {BASE_DIR}/../知识库/
        用于让 LLM 从真实 Danbooru / 专业摄影 tag 词库中挑词，避免编造。

        Returns:
            拼接后的 Tags 库文本（分隔符分块），若任何一份读失败则跳过。
        """
        cache_key = "__tags_library__"
        if cache_key in cls._cache:
            return cls._cache[cache_key]

        # 知识库位于 BASE_DIR (backend/) 的父目录
        kb_dir = Path(Config.BASE_DIR).parent / "知识库"
        if not kb_dir.exists():
            global_logger.warning(f"⚠️ [SkillLoader] 知识库目录不存在: {kb_dir}")
            cls._cache[cache_key] = ""
            return ""

        # 按主题顺序加载，保证 LLM 读到的分类稳定
        tag_files = [
            ("02_光影控制Tags库.md", "光影控制"),
            ("04_摄影构图Tags库.md", "摄影构图"),
            ("06_画风流派与质量控制Tags库.md", "画风流派与质量控制"),
            ("08_背景叙事与情景交融Tags库.md", "背景叙事与情景交融"),
            ("10_服饰配饰与LoRA控制Tags库.md", "服饰配饰与LoRA控制"),
            ("12_人物动作与物理交互Tags库.md", "人物动作与物理交互"),
        ]

        parts = []
        for filename, topic in tag_files:
            path = kb_dir / filename
            if not path.exists():
                global_logger.warning(f"⚠️ [SkillLoader] Tags 库缺失: {path}")
                continue
            try:
                content = path.read_text(encoding='utf-8').strip()
                parts.append(f"### {topic}\n\n{content}")
            except Exception as e:
                global_logger.error(f"❌ [SkillLoader] 读取 Tags 库失败: {filename} | {e}")

        combined = "\n\n---\n\n".join(parts)
        cls._cache[cache_key] = combined

        total_words = len(combined.split())
        global_logger.info(
            f"📚 [SkillLoader] Tags 库已加载: {len(parts)}/6 份, "
            f"~{total_words} 词, ~{int(total_words * 1.3)} tokens"
        )
        return combined
