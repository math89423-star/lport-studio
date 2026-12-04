"""Steward 提示词文件、占位符和注入边界测试。"""

from pathlib import Path

import pytest

from src.core.config import Config
from src.services.steward import persona as persona_module
from src.services.steward.chat_service import StewardChatService
from src.services.steward.persona import StewardPersona
from src.services.steward.prompt_loader import StewardPromptLoader


def test_prompt_registry_files_exist_and_nonempty():
    for name in StewardPromptLoader.registered():
        path = StewardPromptLoader.path(name)
        assert path.is_file(), f'{name} 缺失: {path}'
        assert StewardPromptLoader.read_raw(name), f'{name} 为空'


def test_persona_prompt_renders_without_unresolved_placeholders():
    prompt = StewardPersona.prompt_block()
    assert '青汐（Aoshio）' in prompt
    assert 'STEWARD / 001' in prompt
    assert '不改变工具权限' in prompt
    assert '主人' in prompt
    assert '导演' not in prompt
    assert '{{' not in prompt


def test_persona_prompt_source_is_not_in_python():
    source = Path(persona_module.__file__).read_text(encoding='utf-8')
    assert '【Agent 人格' not in source
    assert '你是青汐（Aoshio）' not in source


def test_chat_service_has_no_inline_prompt_body():
    source_path = Path(__file__).resolve().parents[1] / 'src' / 'services' / 'steward' / 'chat_service.py'
    assert source_path.is_file()
    text = source_path.read_text(encoding='utf-8')
    assert '## 当前执行权限' not in text
    assert '## 运行时约定' not in text
    assert '你运行在 L-Port 专用的 DeepSeek Harness 工作区里' not in text


def test_dsh_agents_prompt_excludes_persona_block():
    prompt = StewardChatService._dsh_agents_prompt()
    assert '【Agent 人格' not in prompt
    assert '青汐（Aoshio）' not in prompt
    assert '## 运行时约定' in prompt
    assert '## 当前执行权限' in prompt
    assert Config.STEWARD_MODEL_ROOT in prompt


def test_dsh_persona_prefix_contains_persona_block():
    prefix = StewardChatService._dsh_persona_prefix()
    assert '【Agent 人格' in prefix
    assert '青汐（Aoshio）' in prefix
    assert '不要编造已写库' in prefix


def test_dsh_suffix_keeps_cwd_placeholder_for_dsh():
    assert StewardPromptLoader.read_raw('dsh_suffix') == 'Your working directory is {{cwd}}.'


def test_prompt_loader_rejects_missing_placeholder_value():
    with pytest.raises(RuntimeError, match='缺少占位符值'):
        StewardPromptLoader.render('persona', name='青汐')
