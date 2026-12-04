"""Comic Page Diverge — skill 加载（显式 skill_root，不依赖调用栈帧）。"""

from pathlib import Path

try:
    from app.plugins.functional.visual_blueprint_system.common.skill_loader import SkillLoader
except ImportError:  # 插件以 plugins/ 为根导入时
    from functional.visual_blueprint_system.common.skill_loader import SkillLoader

_root = Path(__file__).parent.parent / "skills"
_loader = SkillLoader(_root)


def load_skill(skill_name: str, language: str = "zh", tier: str | None = None) -> str | None:
    return _loader.load_skill(skill_name, language, tier=tier)


def skill_root() -> Path:
    return _root
