"""Steward 提示词文件加载器。

提示词正文只维护在 ``prompts/`` 的 Markdown 文件里；本模块只负责按注册表
读取、替换 ``{{name}}`` 占位符，并在缺文件或缺值时立即失败，避免提示词
在运行期悄悄降级。
"""

from __future__ import annotations

import re
from pathlib import Path


_PROMPT_DIR = Path(__file__).with_name('prompts')
_PROMPT_FILES: dict[str, str] = {
    'persona': 'persona.md',
    'system': 'system.md',
    'runtime': 'runtime.md',
    'permission_direct': 'permissions/direct.md',
    'permission_approval': 'permissions/approval.md',
    'dsh_suffix': 'dsh_suffix.md',
}
_PLACEHOLDER_RE = re.compile(r'\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}')


class StewardPromptLoader:
    @staticmethod
    def path(prompt_name: str) -> Path:
        filename = _PROMPT_FILES.get(prompt_name)
        if not filename:
            raise RuntimeError(f'未注册的提示词: {prompt_name}')
        return _PROMPT_DIR / filename

    @staticmethod
    def read_raw(prompt_name: str) -> str:
        path = StewardPromptLoader.path(prompt_name)
        try:
            text = path.read_text(encoding='utf-8').strip()
        except OSError as exc:
            raise RuntimeError(f'提示词文件读取失败: {path}: {exc}') from exc
        if not text:
            raise RuntimeError(f'提示词文件为空: {path}')
        return text

    @staticmethod
    def render(prompt_name: str, **values: str) -> str:
        template = StewardPromptLoader.read_raw(prompt_name)
        placeholders = set(_PLACEHOLDER_RE.findall(template))
        missing = placeholders - set(values)
        if missing:
            raise RuntimeError(
                f'提示词 {prompt_name} 缺少占位符值: {", ".join(sorted(missing))}'
            )
        for key in placeholders:
            template = template.replace(f'{{{{{key}}}}}', values[key])
        unresolved = _PLACEHOLDER_RE.search(template)
        if unresolved:
            raise RuntimeError(
                f'提示词 {prompt_name} 有未解析占位符: {unresolved.group(1)}'
            )
        return template.strip()

    @staticmethod
    def registered() -> tuple[str, ...]:
        return tuple(_PROMPT_FILES)
