"""Skill 加载器 — 共享基础设施 (common/)

负责 Skill 文件的加载、解析和缓存管理。
各插件通过 skill_root 参数指定各自的 skills/ 目录。

原为 8 份副本（每插件一份），现统一为单一实现。
"""

from pathlib import Path
from typing import Dict, Optional, Tuple


class SkillLoader:
    """Skill 加载器，负责加载和解析 Skill 文件。

    Args:
        skill_root: Skill 文件根目录路径。可选，默认从调用栈推断。
                    推荐显式传入以消除隐式依赖。
    """

    def __init__(self, skill_root: Path | None = None):
        if skill_root is None:
            # Backward compat: infer from the importing module's location
            import inspect
            frame = inspect.currentframe()
            try:
                caller_frame = frame.f_back
                caller_file = caller_frame.f_globals.get("__file__")
                if caller_file:
                    skill_root = Path(caller_file).parent / "skills"
                else:
                    raise ValueError(
                        "SkillLoader requires skill_root. Pass it explicitly or "
                        "ensure the importing module has __file__ set."
                    )
            finally:
                del frame
        if skill_root is None:
            raise ValueError("SkillLoader requires skill_root")
        self._skill_root = skill_root
        self._skill_root = skill_root
        self._skill_text_cache: Dict[str, Tuple[float, str]] = {}

    def skill_root(self) -> Path:
        """Skill 文件根目录。"""
        return self._skill_root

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

    def resolve_skill_file(
        self, skill_name: str, language: str = "zh", tier: Optional[str] = None,
    ) -> Optional[Path]:
        """解析 Skill 文件路径。支持 tier 分层回退。

        Args:
            skill_name: Skill 文件名（不含扩展名），如 "intent_core"
            language: 语言代码，默认 "zh"
            tier: 模型 tier（"strong" | "lite" | None）。None 时跳过 tier 层。

        Returns:
            Skill 文件路径，如果不存在则返回 None

        回退链: {name}.{tier}.{language}.md → {name}.{language}.md → {name}.zh.md → {name}.md
        """
        root = self.skill_root()
        candidates = []
        if tier:
            candidates.append(root / f"{skill_name}.{tier}.{language}.md")
        candidates.extend([
            root / f"{skill_name}.{language}.md",
            root / f"{skill_name}.zh.md",
            root / f"{skill_name}.md",
        ])
        for path in candidates:
            if path.exists() and path.is_file():
                return path
        return None

    def load_skill(
        self, skill_name: str, language: str = "zh", tier: Optional[str] = None,
    ) -> Optional[str]:
        """加载 Skill 文件内容。

        Args:
            skill_name: Skill 文件名（不含扩展名）
            language: 语言代码
            tier: 模型 tier（"strong" | "lite" | None）

        Returns:
            Skill 文件内容，如果不存在则返回 None
        """
        skill_file = self.resolve_skill_file(skill_name, language, tier=tier)
        if skill_file is None:
            return None
        return self.read_text_cached(skill_file)
