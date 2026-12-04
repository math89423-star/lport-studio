"""DSH 插件管理与技能包的边界测试：核心受保护、第三方需确认、失败回滚、ZIP 路径安全。"""

import json
import zipfile
from pathlib import Path

import pytest

from src.core.config import Config
from src.services.steward.plugin_service import StewardPluginService
from src.services.steward.skill_package_service import SkillPackageError, SkillPackageService


def _profile(tmp_path: Path, monkeypatch) -> Path:
    root = tmp_path / 'profiles' / 'test-profile'
    (root / 'skills').mkdir(parents=True)
    (root / 'skills' / 'demo-skill').mkdir()
    (root / 'skills' / 'demo-skill' / 'SKILL.md').write_text('# demo\n', encoding='utf-8')
    package = {
        'name': 'test-profile',
        'private': True,
        'dsh': {'profile': {'bundles': ['@deepseek-ai/dsh-base', '@deepseek-ai/dsh-headless']}},
    }
    (root / 'package.json').write_text(json.dumps(package, indent=2) + '\n', encoding='utf-8')
    (root / 'pnpm-lock.yaml').write_text("lockfileVersion: '9.0'\n", encoding='utf-8')
    monkeypatch.setattr(Config, 'STEWARD_DSH_HOME', str(tmp_path))
    monkeypatch.setattr(Config, 'STEWARD_DSH_PROFILE', 'test-profile')
    return root


def _fake_plugin(root: Path, name: str, version: str = '1.0.0', bundle: bool = True) -> Path:
    package_dir = root / 'node_modules' / Path(name)
    package_dir.mkdir(parents=True)
    meta = {'name': name, 'version': version}
    if bundle:
        meta['dsh'] = {'bundle': {'patch': './cordis.patch.yml'}}
    (package_dir / 'package.json').write_text(json.dumps(meta), encoding='utf-8')
    return package_dir


def test_validate_spec_supports_official_and_acknowledged_third_party(monkeypatch):
    monkeypatch.setattr(StewardPluginService, 'runtime_version', staticmethod(lambda: '0.2.0-rc.2'))
    assert StewardPluginService.validate_spec('@deepseek-ai/dsh-experimental-auto-review@0.2.0-rc.2') == {
        'spec': '@deepseek-ai/dsh-experimental-auto-review@0.2.0-rc.2',
        'name': '@deepseek-ai/dsh-experimental-auto-review',
        'version': '0.2.0-rc.2',
        'official': True,
    }
    assert StewardPluginService.validate_spec('@deepseek-ai/dsh-experimental-auto-review') == {
        'spec': '@deepseek-ai/dsh-experimental-auto-review@0.2.0-rc.2',
        'name': '@deepseek-ai/dsh-experimental-auto-review',
        'version': '0.2.0-rc.2',
        'official': True,
    }
    for spec in ('/tmp/plugin', 'git+https://x/y.git', 'https://x/y.tgz', 'file:../x'):
        with pytest.raises(ValueError, match='只接受'):
            StewardPluginService.validate_spec(spec)
    for spec in ('@deepseek-ai/dsh-base', '@deepseek-ai/dsh-headless@0.2.0-rc.2'):
        with pytest.raises(ValueError, match='核心 bundle'):
            StewardPluginService.validate_spec(spec)
    with pytest.raises(ValueError, match='不一致'):
        StewardPluginService.validate_spec('@deepseek-ai/dsh-experimental-auto-review@0.1.6-alpha.1')

    # 第三方包：必须带明确版本，且必须显式确认风险。
    with pytest.raises(ValueError, match='明确版本'):
        StewardPluginService.validate_spec('some-plugin', True)
    with pytest.raises(ValueError, match='风险确认'):
        StewardPluginService.validate_spec('some-plugin@1.2.3')
    assert StewardPluginService.validate_spec('some-plugin@1.2.3', True) == {
        'spec': 'some-plugin@1.2.3',
        'name': 'some-plugin',
        'version': '1.2.3',
        'official': False,
    }
    assert StewardPluginService.validate_spec('@scope/plugin@2.0.0', True)['official'] is False


def test_inventory_reports_bundles_and_local_skills(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    package = json.loads((root / 'package.json').read_text(encoding='utf-8'))
    package['dependencies'] = {'@deepseek-ai/dsh-demo-plugin': '1.0.0'}
    (root / 'package.json').write_text(json.dumps(package), encoding='utf-8')
    _fake_plugin(root, '@deepseek-ai/dsh-demo-plugin')

    inventory = StewardPluginService.inventory()
    assert inventory['bundles'] == ['@deepseek-ai/dsh-base', '@deepseek-ai/dsh-headless']
    assert inventory['skills'] == [{
        'name': 'demo-skill',
        'description': '',
        'enabled': True,
        'core': False,
    }]
    demo = next(item for item in inventory['plugins'] if item['name'] == '@deepseek-ai/dsh-demo-plugin')
    assert demo == {
        'name': '@deepseek-ai/dsh-demo-plugin',
        'requested': '1.0.0',
        'version': '1.0.0',
        'description': '',
        'bundle': True,
        'enabled': False,
        'core': False,
    }


def test_set_enabled_toggles_bundle_and_rejects_core(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    package = json.loads((root / 'package.json').read_text(encoding='utf-8'))
    package['dependencies'] = {'@deepseek-ai/dsh-demo-plugin': '1.0.0'}
    (root / 'package.json').write_text(json.dumps(package), encoding='utf-8')
    _fake_plugin(root, '@deepseek-ai/dsh-demo-plugin')

    StewardPluginService.set_enabled('@deepseek-ai/dsh-demo-plugin', True)
    assert '@deepseek-ai/dsh-demo-plugin' in StewardPluginService.inventory()['bundles']

    StewardPluginService.set_enabled('@deepseek-ai/dsh-demo-plugin', False)
    assert '@deepseek-ai/dsh-demo-plugin' not in StewardPluginService.inventory()['bundles']

    with pytest.raises(ValueError, match='核心 bundle'):
        StewardPluginService.set_enabled('@deepseek-ai/dsh-base', False)
    with pytest.raises(ValueError, match='尚未安装'):
        StewardPluginService.set_enabled('@deepseek-ai/dsh-missing', True)


def test_install_rejects_non_bundle_and_restores_manifest(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    before = (root / 'package.json').read_bytes()
    monkeypatch.setattr(StewardPluginService, 'runtime_version', staticmethod(lambda: '1.0.0'))
    monkeypatch.setattr(StewardPluginService, '_pnpm', staticmethod(lambda args, timeout=600: ''))
    # pnpm 成功但安装包没有 dsh.bundle：必须拒绝并回滚 manifest。
    _fake_plugin(root, '@deepseek-ai/dsh-not-a-bundle', bundle=False)

    with pytest.raises(ValueError, match='不是 DSH bundle'):
        StewardPluginService.install('@deepseek-ai/dsh-not-a-bundle@1.0.0')
    assert (root / 'package.json').read_bytes() == before


def test_install_pnpm_failure_rolls_back_manifest_and_lock(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    before_package = (root / 'package.json').read_bytes()
    before_lock = (root / 'pnpm-lock.yaml').read_bytes()
    monkeypatch.setattr(StewardPluginService, 'runtime_version', staticmethod(lambda: '1.0.0'))

    def _boom(args, timeout=600):
        (root / 'package.json').write_text('{"broken": true}', encoding='utf-8')
        (root / 'pnpm-lock.yaml').write_text('broken: true\n', encoding='utf-8')
        raise RuntimeError('pnpm add failed')

    monkeypatch.setattr(StewardPluginService, '_pnpm', staticmethod(_boom))
    with pytest.raises(RuntimeError, match='pnpm add failed'):
        StewardPluginService.install('@deepseek-ai/dsh-demo-plugin@1.0.0')
    assert (root / 'package.json').read_bytes() == before_package
    assert (root / 'pnpm-lock.yaml').read_bytes() == before_lock


def test_remove_drops_bundle_even_when_package_not_installed(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    package = json.loads((root / 'package.json').read_text(encoding='utf-8'))
    package['dsh']['profile']['bundles'].append('@deepseek-ai/dsh-demo-plugin')
    (root / 'package.json').write_text(json.dumps(package), encoding='utf-8')

    monkeypatch.setattr(StewardPluginService, '_pnpm', staticmethod(lambda args, timeout=600: ''))
    StewardPluginService.remove('@deepseek-ai/dsh-demo-plugin')
    assert '@deepseek-ai/dsh-demo-plugin' not in StewardPluginService.inventory()['bundles']

    with pytest.raises(ValueError, match='不在 profile'):
        StewardPluginService.remove('@deepseek-ai/dsh-absent')


def test_skill_toggle_moves_directory_between_roots(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    StewardPluginService.set_skill_enabled('demo-skill', False)
    assert not (root / 'skills' / 'demo-skill').exists()
    assert (root / 'skills-disabled' / 'demo-skill' / 'SKILL.md').is_file()
    assert StewardPluginService.skills() == [{
        'name': 'demo-skill',
        'description': '',
        'enabled': False,
        'core': False,
    }]

    StewardPluginService.set_skill_enabled('demo-skill', True)
    assert (root / 'skills' / 'demo-skill' / 'SKILL.md').is_file()
    assert not (root / 'skills-disabled' / 'demo-skill').exists()

    with pytest.raises(ValueError, match='已经是启用'):
        StewardPluginService.set_skill_enabled('demo-skill', True)


def test_skill_toggle_protects_core_and_rejects_unknown(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    (root / 'skills' / 'lport-steward-ops').mkdir()
    (root / 'skills' / 'lport-steward-ops' / 'SKILL.md').write_text('# core\n', encoding='utf-8')

    with pytest.raises(ValueError, match='核心技能'):
        StewardPluginService.set_skill_enabled('lport-steward-ops', False)
    with pytest.raises(ValueError, match='不存在'):
        StewardPluginService.set_skill_enabled('demo-missing', False)
    with pytest.raises(ValueError, match='格式不正确'):
        StewardPluginService.set_skill_enabled('../escape', False)


def _skill_zip(path: Path, skill_name: str = 'new-skill', nested: bool = True,
               extra: dict[str, str] | None = None) -> Path:
    prefix = f'{skill_name}/' if nested else ''
    skill_md = (
        '---\n'
        f'name: {skill_name}\n'
        'description: 测试技能\n'
        '---\n\n'
        '# 测试技能\n'
    )
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr(f'{prefix}SKILL.md', skill_md)
        archive.writestr(f'{prefix}notes.md', 'notes\n')
        for member, content in (extra or {}).items():
            archive.writestr(member, content)
    return path


def test_skill_package_upload_install_and_delete(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    uploads = tmp_path / 'uploads'
    monkeypatch.setattr(Config, 'STEWARD_SKILL_UPLOAD_ROOT', str(uploads))
    package = _skill_zip(tmp_path / 'new-skill.zip')

    with open(package, 'rb') as fileobj:
        info = SkillPackageService.save_upload(fileobj, 'new-skill.zip')
    assert info['name'] == 'new-skill'
    assert info['prefix'] == 'new-skill'
    assert info['file_count'] == 2
    assert SkillPackageService.upload_path(info['upload_id']).is_file()

    installed = SkillPackageService.install_upload(info['upload_id'], 'new-skill')
    assert installed['action'] == 'skill_install'
    target = root / 'skills' / 'new-skill'
    assert (target / 'SKILL.md').is_file()
    assert (target / 'notes.md').read_text(encoding='utf-8') == 'notes\n'
    assert not SkillPackageService.upload_path(info['upload_id']).exists()

    removed = SkillPackageService.delete_skill('new-skill')
    assert removed['action'] == 'skill_remove'
    assert not target.exists()
    assert any((root / 'skills-trash').glob('new-skill-*'))


def test_skill_package_supports_root_level_skill_md(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    monkeypatch.setattr(Config, 'STEWARD_SKILL_UPLOAD_ROOT', str(tmp_path / 'uploads'))
    package = _skill_zip(tmp_path / 'root-level.zip', 'root-skill', nested=False)
    with open(package, 'rb') as fileobj:
        info = SkillPackageService.save_upload(fileobj, 'root-level.zip')
    assert info['prefix'] == ''
    SkillPackageService.install_upload(info['upload_id'], 'root-skill')
    assert (root / 'skills' / 'root-skill' / 'SKILL.md').is_file()


def test_skill_package_rejects_traversal_and_duplicates(tmp_path, monkeypatch):
    root = _profile(tmp_path, monkeypatch)
    monkeypatch.setattr(Config, 'STEWARD_SKILL_UPLOAD_ROOT', str(tmp_path / 'uploads'))
    bad = _skill_zip(tmp_path / 'bad.zip', 'traversal-skill', extra={'../evil.txt': 'x'})
    with pytest.raises(SkillPackageError, match='非法路径'):
        SkillPackageService.inspect_zip(bad)

    missing = tmp_path / 'missing.zip'
    with zipfile.ZipFile(missing, 'w') as archive:
        archive.writestr('readme.md', 'no skill here\n')
    with pytest.raises(SkillPackageError, match='缺少 SKILL.md'):
        SkillPackageService.inspect_zip(missing)

    duplicate = _skill_zip(tmp_path / 'duplicate.zip', 'demo-skill')
    with pytest.raises(SkillPackageError, match='已存在'):
        SkillPackageService.inspect_zip(duplicate)

    core = _skill_zip(tmp_path / 'core.zip', 'lport-steward-ops')
    with pytest.raises(SkillPackageError, match='核心技能名'):
        SkillPackageService.inspect_zip(core)


def test_skill_package_rejects_non_zip_and_unknown_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, 'STEWARD_SKILL_UPLOAD_ROOT', str(tmp_path / 'uploads'))
    txt = tmp_path / 'note.txt'
    txt.write_text('not a zip', encoding='utf-8')
    with pytest.raises(SkillPackageError, match='.zip'):
        with open(txt, 'rb') as fileobj:
            SkillPackageService.save_upload(fileobj, 'note.txt')
    with pytest.raises(SkillPackageError, match='不存在'):
        SkillPackageService.install_upload('a' * 32, 'missing-skill')
