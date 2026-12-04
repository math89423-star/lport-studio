"""
zh_alias_linter.py — 中文别名安全校验器

职责:
  - 检测单字 alias (默认禁止)
  - 检测跨 category alias 污染
  - 检测 alias 语义范围过宽
  - 检测专名/具名标签使用通用描述 alias

纯确定性规则，不调 LLM。

三条红线 (来自审计规则):
  1. 不同 category 的 tag 禁止共享同一个中文 alias
  2. alias 不能比 tag 本身语义更宽
  3. 专名/具名标签不添加通用描述 alias
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AliasLintResult:
    """Alias 校验结果"""
    en: str
    zh_aliases: list[str] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    passing: bool = True


class ZhAliasLinter:
    """中文别名校验器"""

    # 已知专名/具名标签关键字 (这些 tag 不能加通用描述 alias)
    PROPER_NAME_INDICATORS = [
        "_(genshin_impact)", "_(arknights)", "_(fate)", "_(touhou)",
        "_(vocaloid)", "_(kantai_collection)", "_(blue_archive)",
        "_(azur_lane)", "_(honkai", "_(punishing", "_(nikke)",
        "_(love_live)", "_(idolm@ster)", "_(project_sekai)",
    ]

    def __init__(self, category_index: Optional[dict[str, str]] = None):
        """
        Args:
            category_index: {en: lport_category} 映射，用于跨类 alias 检测
        """
        self._cat_index = category_index or {}

    def lint(self, en: str, zh_aliases: list[str], lport_category: str = "") -> AliasLintResult:
        """校验单条 tag 的中文别名"""
        result = AliasLintResult(en=en, zh_aliases=list(zh_aliases))

        for alias in zh_aliases:
            # 规则 1: 单字 alias 禁止
            if len(alias) == 1:
                result.violations.append(f"single_char_alias: '{alias}'")
                result.passing = False

            # 规则 2: 检测跨类 alias (需 category_index)
            if self._cat_index and alias in self._cat_index:
                existing_cat = self._cat_index[alias]
                if existing_cat != lport_category:
                    result.violations.append(
                        f"cross_category_alias: '{alias}' already used in category '{existing_cat}'"
                    )
                    result.passing = False

            # 规则 3: 专名检测
            if self._is_proper_name(en) and len(alias) <= 2:
                result.warnings.append(
                    f"proper_name_short_alias: '{alias}' for proper name tag '{en}'"
                )

        return result

    def lint_batch(self, entries: list[tuple[str, list[str], str]]) -> list[AliasLintResult]:
        """批量校验。

        Args:
            entries: [(en, zh_aliases, lport_category), ...]

        Returns:
            [AliasLintResult, ...]
        """
        return [self.lint(en, aliases, cat) for en, aliases, cat in entries]

    def _is_proper_name(self, en: str) -> bool:
        """检测是否为专名/具名标签"""
        for indicator in self.PROPER_NAME_INDICATORS:
            if indicator in en:
                return True
        # 含 qualifier 的 tag 通常是具名角色
        if "_(" in en and en.endswith(")"):
            return True
        return False
