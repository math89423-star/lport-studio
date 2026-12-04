"""Anima Node 1 Skill 加载 — thin wrapper around common SkillLoader."""
from pathlib import Path
from common.skill_loader import SkillLoader  # common/ is at visual_blueprint_system root

_skill_root = Path(__file__).parent.parent / "skills"
_default_loader = SkillLoader(_skill_root)


def load_skill(skill_name: str, language: str = "zh", tier: str | None = None) -> str | None:
    """Load an Anima skill file (module-level convenience)."""
    return _default_loader.load_skill(skill_name, language, tier=tier)
