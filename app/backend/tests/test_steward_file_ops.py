"""Steward 全权文件管理与模型封面绑定的回归测试。"""

from __future__ import annotations

import os

import pytest
from PIL import Image

from src.core.config import Config
from src.services.steward.asset_cover_service import StewardAssetCoverService
from src.services.steward.file_service import StewardFileService
from src.services.steward.tool_registry import steward_tool_catalog


@pytest.fixture
def roots(tmp_path, monkeypatch):
    model_root = tmp_path / 'models'
    (model_root / 'checkpoints').mkdir(parents=True)
    instance = tmp_path / 'instance'
    uploads = tmp_path / 'uploads'
    workspace = tmp_path / 'workspace'
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(model_root))
    monkeypatch.setattr(Config, 'INSTANCE_DIR', str(instance))
    monkeypatch.setattr(Config, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(Config, 'STEWARD_WORKSPACE_ROOT', str(workspace))
    return model_root, instance, uploads, workspace


def test_file_ops_write_list_copy_move_delete(roots):
    model_root, instance, _, _ = roots
    written = StewardFileService.write('models', 'checkpoints/note.txt', 'hello', overwrite=True)
    assert written['path'] == 'checkpoints/note.txt'
    assert (model_root / 'checkpoints' / 'note.txt').read_text() == 'hello'

    listing = StewardFileService.list_dir('models', 'checkpoints')
    assert any(item['path'] == 'checkpoints/note.txt' for item in listing['entries'])

    copied = StewardFileService.copy(
        'models', 'checkpoints/note.txt',
        'instance', 'thumbnails/note.txt',
        overwrite=True,
    )
    assert copied['destination'] == 'thumbnails/note.txt'
    assert (instance / 'thumbnails' / 'note.txt').read_text() == 'hello'

    moved = StewardFileService.move(
        'models', 'checkpoints/note.txt',
        'models', 'checkpoints/renamed.txt',
        overwrite=True,
    )
    assert moved['destination'] == 'checkpoints/renamed.txt'
    assert not (model_root / 'checkpoints' / 'note.txt').exists()

    deleted = StewardFileService.delete('models', 'checkpoints/renamed.txt')
    assert deleted['freed_bytes'] == 5
    assert not (model_root / 'checkpoints' / 'renamed.txt').exists()


def test_file_ops_rejects_escape_and_root_delete(roots):
    with pytest.raises(ValueError, match='路径越界'):
        StewardFileService.stat('models', '../outside.txt')
    with pytest.raises(ValueError, match='根目录'):
        StewardFileService.delete('models', '.')


def test_model_cover_writes_frontend_thumbnail(roots):
    model_root, instance, _, _ = roots
    (model_root / 'checkpoints' / 'demo.safetensors').write_bytes(b'not-a-real-model')
    Image.new('RGB', (64, 64), '#336699').save(model_root / 'checkpoints' / 'demo.png')

    result = StewardAssetCoverService.set_cover('demo.safetensors', 'checkpoints/demo.png')

    target = instance / 'thumbnails' / 'demo.safetensors.png'
    assert target.is_file()
    assert result['thumbnail_url'] == '/api/assets/metadata/thumbnails/demo.safetensors'
    with Image.open(target) as image:
        assert image.size == (64, 64)


def test_catalog_exposes_full_file_and_cover_tools():
    catalog = {item['name']: item for item in steward_tool_catalog()}
    assert catalog['file_ops']['permission'] == 'write'
    assert catalog['model_cover_set']['permission'] == 'write'
