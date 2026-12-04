"""L-Port 运行时技能的结构与工具引用校验。

约束运行时 SKILL.md 的基本写法：frontmatter 字段、name 目录一致、
显式 IF→THEN 激活条件、真实存在的 MCP 工具名、体量可控。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from src.services.steward.tool_registry import STEWARD_TOOLS

_ALLOWED_FRONTMATTER = {'name', 'description', 'whenToUse', 'metadata', 'user-invocable', 'disable-model-invocation'}
_NAME_PATTERN = re.compile(r'^[a-z0-9][a-z0-9._-]*$')
_TOOL_PATTERN = re.compile(r'mcp__lport-steward__([a-z0-9_]+)')
_MAX_SKILL_LINES = 260


def _skills_dir() -> Path:
    candidates = [
        Path(os.environ['LPORT_SKILL_SOURCE_DIR']) if os.environ.get('LPORT_SKILL_SOURCE_DIR') else None,
        Path('/opt/lport-dsh-profile/lport/skills'),
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_dir():
            return candidate
    pytest.skip('找不到运行时技能源目录；设置 LPORT_SKILL_SOURCE_DIR 后重跑')


def _read_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith('---\n'):
        raise AssertionError('SKILL.md 必须以 YAML frontmatter 开头')
    end = text.find('\n---\n', 4)
    if end < 0:
        raise AssertionError('SKILL.md frontmatter 未闭合')
    fields: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if ':' not in line:
            raise AssertionError(f'frontmatter 行无法解析: {line}')
        key, value = line.split(':', 1)
        fields[key.strip()] = value.strip()
    return fields


def test_runtime_skills_follow_structure_and_tool_catalog():
    skills_dir = _skills_dir()
    known_tools = {tool_obj.name for tool_obj in STEWARD_TOOLS}
    names: set[str] = set()
    failures: list[str] = []

    for skill_file in sorted(skills_dir.glob('*/SKILL.md')):
        text = skill_file.read_text(encoding='utf-8')
        fields = _read_frontmatter(text)
        name = fields.get('name', '')
        description = fields.get('description', '')
        when_to_use = fields.get('whenToUse', '')

        if name != skill_file.parent.name:
            failures.append(f'{skill_file.parent.name}: name 与目录不一致 ({name})')
        if not name or not _NAME_PATTERN.match(name):
            failures.append(f'{skill_file.parent.name}: name 不是 kebab-case')
        if not description:
            failures.append(f'{skill_file.parent.name}: description 为空')
        if not when_to_use:
            failures.append(f'{skill_file.parent.name}: whenToUse 为空')
        if len(description) > 600:
            failures.append(f'{skill_file.parent.name}: description 超过 600 字符')
        unknown_fields = set(fields) - _ALLOWED_FRONTMATTER
        if unknown_fields:
            failures.append(f'{skill_file.parent.name}: frontmatter 含不允许字段 {sorted(unknown_fields)}')
        if '## 激活条件' not in text or '| IF | THEN |' not in text:
            failures.append(f'{skill_file.parent.name}: 缺少 IF→THEN 激活条件表')
        if len(text.splitlines()) > _MAX_SKILL_LINES:
            failures.append(f'{skill_file.parent.name}: 行数超过 {_MAX_SKILL_LINES}')
        if 'TODO' in text:
            failures.append(f'{skill_file.parent.name}: 仍有 TODO')

        referenced = {match.group(1) for match in _TOOL_PATTERN.finditer(text)}
        missing_tools = sorted(referenced - known_tools)
        if missing_tools:
            failures.append(f'{skill_file.parent.name}: 引用了不存在的工具 {missing_tools}')
        if name in names:
            failures.append(f'{skill_file.parent.name}: 技能名重复')
        names.add(name)

    assert not failures, '\n'.join(failures)
