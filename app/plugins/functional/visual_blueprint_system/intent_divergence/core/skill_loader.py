"""Intent Divergence Skill 加载 — thin wrapper around common implementation."""
from pathlib import Path
from functional.visual_blueprint_system.common.skill_loader import SkillLoader  # noqa: F401 — re-export

_skill_root = Path(__file__).parent.parent / "skills"
_default_loader = SkillLoader(_skill_root)


def load_skill(skill_name: str, language: str = "zh", tier: str | None = None) -> str | None:
    """加载 Skill 文件内容（模块级便捷函数）。"""
    return _default_loader.load_skill(skill_name, language, tier=tier)
