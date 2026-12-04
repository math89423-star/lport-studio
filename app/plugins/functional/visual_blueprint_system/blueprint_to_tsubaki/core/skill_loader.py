"""Blueprint to Tsubaki.3 — skill 加载（显式 skill_root）。"""

from pathlib import Path

try:
    from app.plugins.functional.visual_blueprint_system.common.skill_loader import SkillLoader
except ImportError:
    from functional.visual_blueprint_system.common.skill_loader import SkillLoader

_root = Path(__file__).parent.parent / "skills"
_loader = SkillLoader(_root)


def load_skill(skill_name: str, language: str = "zh", tier: str | None = None) -> str | None:
    return _loader.load_skill(skill_name, language, tier=tier)


def skill_root() -> Path:
    return _root
