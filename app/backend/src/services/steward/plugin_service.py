"""L-Port Steward 的 DSH 插件管理服务。

只管理 `$DSH_HOME/profiles/<profile>` 下的插件 bundle：
- 盘点 profile 当前 bundle、已安装插件和本地技能；
- 安装/移除只接受 `@deepseek-ai/dsh-*` 的 npm 包；
- 启停只改 profile 的 bundle 选择，不改任意 patch 行。

真正的写操作由审批执行器调用；模型只能先拿到 pending 审批卡。
插件会在 DSH 进程内以宿主权限执行，因此审批卡必须明确展示这一风险。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

from src.core.config import Config

_NPM_SPEC = re.compile(
    r'^(?P<name>(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*)'
    r'(?:@(?P<version>[0-9][0-9A-Za-z.+-]*))?$'
)
_NPM_NAME = re.compile(r'^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*$')
_PROTECTED = {'@deepseek-ai/dsh-base', '@deepseek-ai/dsh-headless'}
_RUNTIME_VERSION = re.compile(r'/(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)/')
_SKILL_NAME = re.compile(r'^[a-z0-9][a-z0-9._-]*$')
_CORE_SKILLS = {'lport-steward-ops'}
_SKILLS_DISABLED = 'skills-disabled'


class StewardPluginService:
    @staticmethod
    def profile_root() -> Path:
        root = Path(Config.STEWARD_DSH_HOME).expanduser() / 'profiles' / Config.STEWARD_DSH_PROFILE
        if not root.is_dir():
            raise RuntimeError(f'DSH profile 不存在: {root}')
        return root

    @staticmethod
    def _package_path() -> Path:
        return StewardPluginService.profile_root() / 'package.json'

    @staticmethod
    def _read_package() -> dict[str, Any]:
        try:
            data = json.loads(StewardPluginService._package_path().read_text(encoding='utf-8'))
        except Exception as exc:
            raise RuntimeError(f'无法读取 DSH profile package.json: {exc}') from exc
        if not isinstance(data, dict):
            raise RuntimeError('DSH profile package.json 格式错误')
        return data

    @staticmethod
    def _bundles(package: dict[str, Any]) -> list[str]:
        profile = (package.get('dsh') or {}).get('profile') or {}
        bundles = profile.get('bundles') if isinstance(profile, dict) else []
        return [str(item) for item in bundles] if isinstance(bundles, list) else []

    @staticmethod
    def _package_dir(name: str) -> Path:
        return StewardPluginService.profile_root() / 'node_modules' / Path(name)

    @staticmethod
    def _package_meta(name: str) -> dict[str, Any] | None:
        path = StewardPluginService._package_dir(name) / 'package.json'
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _runtime_package_dir(name: str) -> Path:
        runtime_root = Path(Config.STEWARD_DSH_BIN).expanduser().parent.parent
        return runtime_root / 'lib' / 'node_modules' / '@deepseek-ai' / 'dsh' / 'node_modules' / Path(name)

    @staticmethod
    def _runtime_package_meta(name: str) -> dict[str, Any] | None:
        """核心 bundle 由 DSH 运行时自带，profile 下没有 node_modules，盘点时从运行时补版本。"""
        path = StewardPluginService._runtime_package_dir(name) / 'package.json'
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _has_bundle(name: str) -> bool:
        meta = StewardPluginService._package_meta(name)
        if not meta:
            return False
        bundle = (meta.get('dsh') or {}).get('bundle')
        return bool(bundle)

    @staticmethod
    def _write_package(package: dict[str, Any]) -> None:
        path = StewardPluginService._package_path()
        tmp = path.with_name(f'.{path.name}.steward-tmp')
        tmp.write_text(json.dumps(package, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(tmp, path)
        StewardPluginService._chown(path)

    @staticmethod
    def _chown(path: Path) -> None:
        if not hasattr(os, 'chown') or os.geteuid() != 0:
            return
        try:
            os.chown(path, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
        except Exception:
            pass

    @staticmethod
    def _user_kwargs() -> dict[str, Any]:
        if not hasattr(os, 'geteuid') or os.geteuid() != 0:
            return {}
        uid = Config.STEWARD_DSH_UID
        gid = Config.STEWARD_DSH_GID
        if uid <= 0:
            return {}
        try:
            import pwd
            pwd.getpwuid(uid)
        except Exception:
            return {}
        return {'user': uid, 'group': gid, 'extra_groups': []}

    @staticmethod
    def _pnpm_env() -> dict[str, str]:
        home = str(Path(Config.STEWARD_DSH_HOME).expanduser().parent)
        env: dict[str, str] = {
            'PATH': '/usr/local/bin:/usr/bin:/bin',
            'HOME': home,
            'LANG': 'C.UTF-8',
            'LC_ALL': 'C.UTF-8',
            'TZ': 'Asia/Shanghai',
            'TMPDIR': '/tmp',
            'npm_config_registry': 'https://registry.npmmirror.com',
        }
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy'):
            value = os.environ.get(key)
            if value:
                env[key] = value
        env['NO_PROXY'] = env.get('NO_PROXY') or 'localhost,127.0.0.1,::1'
        env['no_proxy'] = env.get('no_proxy') or env['NO_PROXY']
        return env

    @staticmethod
    def _pnpm(args: list[str], timeout: int = 600) -> str:
        pnpm = shutil.which('pnpm')
        if not pnpm:
            raise RuntimeError('pnpm 不在 PATH 中，无法管理插件')
        proc = subprocess.run(
            [pnpm, *args],
            cwd=str(StewardPluginService.profile_root()),
            env=StewardPluginService._pnpm_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=max(30, timeout),
            **StewardPluginService._user_kwargs(),
        )
        output = (proc.stdout or '') + (proc.stderr or '')
        if proc.returncode != 0:
            raise RuntimeError(f'pnpm {" ".join(args[:2])} 失败（exit={proc.returncode}）：{output[-1200:]}')
        return output

    @staticmethod
    def _validate_name(name: str) -> str:
        name = (name or '').strip()
        if name in _PROTECTED:
            raise ValueError(f'{name} 是 DSH 核心 bundle，不能启停或移除')
        if not _NPM_NAME.fullmatch(name):
            raise ValueError('插件名必须是合法的 npm 包名，不接受路径、git 或 tarball')
        return name

    @staticmethod
    def runtime_version() -> str:
        """从 DSH bin 路径解析运行时版本，避免安装到 peer 不兼容的 latest。"""
        bin_path = str(Config.STEWARD_DSH_BIN or '').replace('\\', '/')
        match = _RUNTIME_VERSION.search(f'/{bin_path.strip("/")}/')
        return match.group(1) if match else ''

    @staticmethod
    def validate_spec(spec: str, third_party_ack: bool = False) -> dict[str, Any]:
        spec = (spec or '').strip()
        match = _NPM_SPEC.fullmatch(spec)
        if not match:
            raise ValueError('只接受 npm 包名，可带 @版本号；不接受路径、git、url 或 tarball')
        name = match.group('name')
        if name in _PROTECTED:
            raise ValueError(f'{name} 是 DSH 核心 bundle，不能重复安装')
        official = name.startswith('@deepseek-ai/dsh-')
        requested = match.group('version') or ''
        if official:
            runtime = StewardPluginService.runtime_version()
            if not runtime:
                raise ValueError('无法确认 DSH 运行时版本，暂不允许安装插件')
            if requested and requested != runtime:
                raise ValueError(
                    f'插件版本 {requested} 与 DSH 运行时 {runtime} 不一致；'
                    '官方 bundle 必须与运行时同版本，省略版本号即可自动对齐'
                )
            return {'spec': f'{name}@{runtime}', 'name': name, 'version': runtime, 'official': True}
        if not requested:
            raise ValueError('第三方插件必须指定明确版本号，例如 @scope/plugin@1.2.0')
        if not third_party_ack:
            raise ValueError('安装第三方插件需要显式风险确认：它会以 steward 宿主权限在 DSH 进程内加载')
        return {'spec': f'{name}@{requested}', 'name': name, 'version': requested, 'official': False}

    @staticmethod
    def _skill_dir(enabled: bool) -> Path:
        return StewardPluginService.profile_root() / ('skills' if enabled else _SKILLS_DISABLED)

    @staticmethod
    def _skill_description(skill_dir: Path) -> str:
        path = skill_dir / 'SKILL.md'
        try:
            text = path.read_text(encoding='utf-8')
        except Exception:
            return ''
        if not text.startswith('---'):
            return ''
        parts = text.split('---', 2)
        if len(parts) < 3:
            return ''
        try:
            meta = yaml.safe_load(parts[1]) or {}
            return str(meta.get('description') or '').strip()
        except Exception:
            return ''

    @staticmethod
    def skills() -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for enabled, root in ((True, StewardPluginService._skill_dir(True)),
                              (False, StewardPluginService._skill_dir(False))):
            if not root.is_dir():
                continue
            for item in sorted(root.iterdir()):
                if not item.is_dir() or not (item / 'SKILL.md').is_file():
                    continue
                result.append({
                    'name': item.name,
                    'description': StewardPluginService._skill_description(item),
                    'enabled': enabled,
                    'core': item.name in _CORE_SKILLS,
                })
        return result

    @staticmethod
    def validate_skill_name(name: str) -> str:
        clean = (name or '').strip()
        if not _SKILL_NAME.match(clean):
            raise ValueError('技能名格式不正确')
        if clean in _CORE_SKILLS:
            raise ValueError(f'{clean} 是资源管家核心技能，不能停用')
        return clean

    @staticmethod
    def set_skill_enabled(name: str, enabled: bool) -> dict[str, Any]:
        clean = StewardPluginService.validate_skill_name(name)
        active = StewardPluginService._skill_dir(True) / clean
        disabled = StewardPluginService._skill_dir(False) / clean
        if enabled:
            if active.is_dir():
                raise ValueError(f'{clean} 已经是启用状态')
            if not disabled.is_dir():
                raise ValueError(f'{clean} 不存在或已被移除')
            active.parent.mkdir(parents=True, exist_ok=True)
            os.replace(disabled, active)
        else:
            if disabled.is_dir():
                raise ValueError(f'{clean} 已经是停用状态')
            if not active.is_dir():
                raise ValueError(f'{clean} 不存在或已被移除')
            disabled.parent.mkdir(parents=True, exist_ok=True)
            os.replace(active, disabled)
        StewardPluginService._chown(active.parent)
        StewardPluginService._chown(disabled.parent)
        return {
            'ok': True,
            'action': 'skill_enable' if enabled else 'skill_disable',
            'name': clean,
            'skills': StewardPluginService.skills(),
        }

    @staticmethod
    def inventory() -> dict[str, Any]:
        package = StewardPluginService._read_package()
        bundles = StewardPluginService._bundles(package)
        deps: dict[str, Any] = {}
        for key in ('dependencies', 'devDependencies', 'optionalDependencies'):
            section = package.get(key)
            if isinstance(section, dict):
                deps.update({str(name): str(version) for name, version in section.items()})

        plugins: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name, requested in deps.items():
            if not name.startswith('@deepseek-ai/dsh-'):
                continue
            meta = StewardPluginService._package_meta(name)
            if not meta:
                meta = StewardPluginService._runtime_package_meta(name)
            meta = meta or {}
            bundle = (meta.get('dsh') or {}).get('bundle') if meta else None
            plugins.append({
                'name': name,
                'requested': requested,
                'version': str(meta.get('version') or ''),
                'description': str(meta.get('description') or ''),
                'bundle': bool(bundle),
                'enabled': name in bundles,
                'core': name in _PROTECTED,
            })
            seen.add(name)

        for name in bundles:
            if name in seen:
                continue
            seen.add(name)
            meta = StewardPluginService._package_meta(name)
            if not meta:
                meta = StewardPluginService._runtime_package_meta(name)
            meta = meta or {}
            plugins.append({
                'name': name,
                'requested': '',
                'version': str(meta.get('version') or ''),
                'description': str(meta.get('description') or ''),
                'bundle': True,
                'enabled': True,
                'core': name in _PROTECTED,
            })

        return {
            'profile': str(StewardPluginService.profile_root()),
            'bundles': bundles,
            'plugins': plugins,
            'skills': StewardPluginService.skills(),
            'runtime_version': StewardPluginService.runtime_version(),
            'pnpm': shutil.which('pnpm') or '',
        }

    @staticmethod
    def install(spec: str, third_party_ack: bool = False) -> dict[str, Any]:
        checked = StewardPluginService.validate_spec(spec, third_party_ack)
        name = checked['name']
        package = StewardPluginService._read_package()
        if name in StewardPluginService._bundles(package):
            raise ValueError(f'{name} 已在 profile 的 bundle 列表中')

        package_path = StewardPluginService._package_path()
        lock_path = StewardPluginService.profile_root() / 'pnpm-lock.yaml'
        package_before = package_path.read_bytes()
        lock_before = lock_path.read_bytes() if lock_path.is_file() else None
        try:
            args = ['add', checked['spec']]
            if not checked['official']:
                # 第三方包不在安装阶段执行生命周期脚本，避免审批前发生代码执行。
                args.insert(1, '--ignore-scripts')
            output = StewardPluginService._pnpm(args)
            if not StewardPluginService._has_bundle(name):
                raise ValueError(f'{name} 不是 DSH bundle（package.json 缺少 dsh.bundle），已拒绝启用')
            package = StewardPluginService._read_package()
            bundles = StewardPluginService._bundles(package)
            if name not in bundles:
                bundles.append(name)
                profile = package.setdefault('dsh', {}).setdefault('profile', {})
                profile['bundles'] = bundles
                StewardPluginService._write_package(package)
            return {
                'ok': True,
                'action': 'install',
                'name': name,
                'spec': checked['spec'],
                'official': checked['official'],
                'enabled': True,
                'output': output[-800:],
                'inventory': StewardPluginService.inventory(),
            }
        except Exception:
            package_path.write_bytes(package_before)
            if lock_before is None:
                lock_path.unlink(missing_ok=True)
            else:
                lock_path.write_bytes(lock_before)
            StewardPluginService._chown(package_path)
            raise

    @staticmethod
    def set_enabled(name: str, enabled: bool) -> dict[str, Any]:
        name = StewardPluginService._validate_name(name)
        package = StewardPluginService._read_package()
        bundles = StewardPluginService._bundles(package)
        deps = package.get('dependencies') if isinstance(package.get('dependencies'), dict) else {}
        if enabled and name not in deps and name not in bundles:
            raise ValueError(f'{name} 尚未安装，不能启用')
        if enabled and name not in StewardPluginService._bundles(package):
            bundles.append(name)
        if not enabled and name in bundles:
            bundles = [item for item in bundles if item != name]
        else:
            bundles = bundles
        profile = package.setdefault('dsh', {}).setdefault('profile', {})
        profile['bundles'] = bundles
        StewardPluginService._write_package(package)
        return {'ok': True, 'action': 'enable' if enabled else 'disable', 'name': name,
                'inventory': StewardPluginService.inventory()}

    @staticmethod
    def remove(name: str) -> dict[str, Any]:
        name = StewardPluginService._validate_name(name)
        package = StewardPluginService._read_package()
        bundles = StewardPluginService._bundles(package)
        if name not in bundles and name not in (package.get('dependencies') or {}):
            raise ValueError(f'{name} 不在 profile 中')
        old_bundles = list(bundles)
        package.setdefault('dsh', {}).setdefault('profile', {})['bundles'] = [
            item for item in bundles if item != name
        ]
        StewardPluginService._write_package(package)
        try:
            output = StewardPluginService._pnpm(['remove', name])
        except Exception:
            package = StewardPluginService._read_package()
            package.setdefault('dsh', {}).setdefault('profile', {})['bundles'] = old_bundles
            StewardPluginService._write_package(package)
            raise
        return {'ok': True, 'action': 'remove', 'name': name, 'output': output[-800:],
                'inventory': StewardPluginService.inventory()}
