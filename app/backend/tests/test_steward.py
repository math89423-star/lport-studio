# backend/tests/test_steward.py
# Steward 安全边界与审批边界单元测试

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from src.core.config import Config
from src.core.extensions import db
from src.models.steward import StewardApproval, StewardAudit, StewardJob
from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.chat_service import StewardChatService
from src.services.steward.comfy_control_service import StewardComfyControlService
from src.services.steward.download_service import StewardDownloadService, _host_allowed
from src.services.steward.host_process_service import StewardHostProcessControlService
from src.services.steward.model_delete_service import StewardModelDeletionService
from src.services.steward.llama_control_service import StewardLlamaControlService
from src.services.steward.persona import StewardPersona
from src.services.steward.tool_registry import steward_tool_catalog
from src.services.steward.workflow_service import StewardWorkflowService


class _FakeGPU:
    def __init__(self, assets):
        self._assets = assets

    def get_cached_assets(self):
        return self._assets


def _model_root(tmp_path):
    root = tmp_path / 'models'
    for name in ('loras', 'checkpoints'):
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def test_persona_is_aoshio_and_keeps_permission_boundary():
    profile = StewardPersona.get_profile()
    assert profile['name'] == '青汐'
    assert profile['latin_name'] == 'Aoshio'
    assert profile['avatar_url'] == '/agent-aoshio.png'
    assert profile['address'] == '主人'
    assert '成年' in profile['appearance']
    assert '少女体型' in profile['appearance']
    assert '腹黑' in profile['personality']
    prompt = StewardPersona.prompt_block()
    assert '青汐（Aoshio）' in prompt
    assert 'STEWARD / 001' in prompt
    assert '不改变工具权限' in prompt
    assert '不要编造已写库' in prompt


def test_download_validate_rejects_untrusted_host(monkeypatch, tmp_path):
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(_model_root(tmp_path)))
    with pytest.raises(ValueError, match='不允许的下载域名'):
        StewardDownloadService.validate({
            'url': 'https://example.com/file.safetensors',
            'category': 'loras',
            'filename': 'probe.safetensors',
        })


def test_download_validate_accepts_hf_aws_cdn_redirect(monkeypatch, tmp_path):
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(_model_root(tmp_path)))
    checked = StewardDownloadService.validate({
        'url': 'https://us.aws.cdn.hf.co/org/repo/resolve/main/file.safetensors',
        'category': 'checkpoints',
        'filename': 'probe.safetensors',
    })
    assert checked['url'].startswith('https://us.aws.cdn.hf.co/')


def test_hf_cdn_suffix_does_not_allow_lookalike_domains():
    assert _host_allowed('us.aws.cdn.hf.co')
    assert _host_allowed('eu.aws.cdn.hf.co')
    assert not _host_allowed('us.aws.cdn.hf.co.example.com')
    assert not _host_allowed('example.com')


def test_image_reference_manifest_numbers_only_images():
    attachments = [
        SimpleNamespace(kind='doc', filename='brief.pdf'),
        SimpleNamespace(kind='image', filename='character.png'),
        SimpleNamespace(kind='image', filename='scene.png'),
    ]
    manifest = StewardChatService._image_reference_manifest(attachments)
    assert '@图片1 = character.png' in manifest
    assert '@图片2 = scene.png' in manifest
    assert 'brief.pdf' not in manifest


def test_download_validate_rejects_existing_file(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    (root / 'loras' / 'probe.safetensors').write_bytes(b'x')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    with pytest.raises(ValueError, match='目标文件已存在'):
        StewardDownloadService.validate({
            'url': 'https://huggingface.co/org/repo/resolve/main/file.safetensors',
            'category': 'loras',
            'filename': 'probe.safetensors',
        })


def test_workflow_asset_map_normalizes_path_dicts():
    assets = {
        'checkpoints': [{'path': 'AWPainting XL_1.0.safetensors', 'size': 1}],
        'loras': ['subdir/foo.safetensors'],
        'custom_nodes': ['ComfyUI-GGUF'],
    }
    normalized = StewardWorkflowService._asset_map(_FakeGPU(assets))
    assert normalized['checkpoints'] == ['AWPainting XL_1.0.safetensors']
    assert normalized['loras'] == ['subdir/foo.safetensors']
    assert 'custom_nodes' not in normalized


def test_reject_approval_has_no_side_effect(app_context, monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='model_download_request',
        args={
            'url': 'https://huggingface.co/org/repo/resolve/main/a.safetensors',
            'category': 'loras',
            'filename': 'a.safetensors',
        },
        summary='test reject',
    )
    try:
        rejected = StewardApprovalService.decide(approval['token'], 'reject')
        assert rejected['status'] == 'rejected'
        assert StewardJob.query.filter_by(approval_token=approval['token']).count() == 0
        assert not (root / 'loras' / 'a.safetensors').exists()
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def _fake_comfy_node():
    return SimpleNamespace(id=2, name='本地ComfyUI·4070Ti', url='http://host.docker.internal:8188')


def _comfy_snapshot(*, running=0, pending=0, free=5800000000, total=12884901888):
    return {
        'vram_total': total,
        'vram_free': free,
        'vram_total_gb': round(total / (1024 ** 3), 2),
        'vram_free_gb': round(free / (1024 ** 3), 2),
        'queue_running': running,
        'queue_pending': pending,
    }


def test_host_service_control_catalog_is_write_tool():
    row = next(item for item in steward_tool_catalog() if item['name'] == 'host_service_control_request')
    assert row['permission'] == 'write'
    assert row['args_schema']['properties']['action']['enum'] == ['free_vram', 'restart', 'start', 'stop']
    assert row['args_schema']['properties']['service']['enum'] == ['comfyui', 'llama']


def test_host_system_status_is_read_tool():
    row = next(item for item in steward_tool_catalog() if item['name'] == 'host_system_status')
    assert row['permission'] == 'read'


def test_host_process_stop_is_write_tool():
    row = next(item for item in steward_tool_catalog() if item['name'] == 'host_process_stop_request')
    assert row['permission'] == 'write'
    assert row['args_schema']['properties']['pid']['minimum'] == 5


def test_model_files_is_read_tool():
    row = next(item for item in steward_tool_catalog() if item['name'] == 'model_files')
    assert row['permission'] == 'read'
    assert row['args_schema']['properties']['limit']['maximum'] == 200


def test_model_delete_is_write_tool():
    row = next(item for item in steward_tool_catalog() if item['name'] == 'model_delete_request')
    assert row['permission'] == 'write'
    props = row['args_schema']['properties']
    assert props['paths']['minItems'] == 1
    assert props['paths']['maxItems'] == 20


def test_model_delete_validate_rejects_traversal(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    (tmp_path / 'secret.safetensors').write_bytes(b'secret')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    with pytest.raises(ValueError, match='非法片段'):
        StewardModelDeletionService.validate(['loras/../secret.safetensors'])


def test_model_delete_validate_rejects_non_model_extension(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    (root / 'loras' / 'notes.txt').write_text('not a model')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    with pytest.raises(ValueError, match='模型权重'):
        StewardModelDeletionService.validate(['loras/notes.txt'])


def test_model_delete_validate_rejects_directory(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    (root / 'loras' / 'folder.safetensors').mkdir()
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    with pytest.raises(ValueError, match='目录'):
        StewardModelDeletionService.validate(['loras/folder.safetensors'])


def test_model_delete_validate_rejects_symlink(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    outside = tmp_path / 'outside.safetensors'
    outside.write_bytes(b'outside')
    (root / 'loras' / 'link.safetensors').symlink_to(outside)
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    with pytest.raises(ValueError, match='符号链接'):
        StewardModelDeletionService.validate(['loras/link.safetensors'])


def test_model_delete_execute_moves_then_removes(monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    first = root / 'loras' / 'old.safetensors'
    second = root / 'checkpoints' / 'old.safetensors'
    keep = root / 'loras' / 'keep.safetensors'
    first.write_bytes(b'a' * 10)
    second.write_bytes(b'b' * 20)
    keep.write_bytes(b'keep')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    checked = StewardModelDeletionService.validate([
        'loras/old.safetensors',
        'checkpoints/old.safetensors',
    ])
    result = StewardModelDeletionService.execute(
        {'paths': checked['paths'], 'items': checked['items']},
        'apr_test_delete',
    )
    assert result['deleted_count'] == 2
    assert result['freed_bytes'] == 30
    assert not first.exists()
    assert not second.exists()
    assert keep.exists()
    assert not (root / '.lport-delete-staging').exists()



def test_approval_does_not_expire(app_context, monkeypatch):
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='host_process_stop_request',
        args={'pid': 16796, 'name': 'NVIDIA Overlay', 'reason': 'test no expiry'},
        summary='停止进程',
    )
    record = StewardApprovalService.get(approval['token'])
    assert record is not None
    assert record.expires_at is None

    # 模拟历史 pending 记录仍带旧的过期时间：批准不应再被时间拦截。
    record.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
    db.session.commit()
    monkeypatch.setattr(
        StewardHostProcessControlService,
        'stop',
        staticmethod(lambda pid, name, reason='': {
            'ok': True,
            'action': 'process_stop',
            'pid': pid,
            'name': name,
            'message': 'stopped',
        }),
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['pid'] == 16796
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_approve_process_stop_delegates(app_context, monkeypatch):
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='host_process_stop_request',
        args={'pid': 16796, 'name': 'NVIDIA Overlay', 'reason': 'test'},
        summary='停止进程',
    )
    monkeypatch.setattr(
        StewardHostProcessControlService,
        'stop',
        staticmethod(lambda pid, name, reason='': {
            'ok': True,
            'action': 'process_stop',
            'pid': pid,
            'name': name,
            'message': 'stopped',
        }),
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['pid'] == 16796
        assert executed['result']['action'] == 'process_stop'
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_comfy_control_rejects_busy_queue(monkeypatch):
    monkeypatch.setattr(
        StewardComfyControlService,
        'find_node',
        staticmethod(lambda gpu_id=None: _fake_comfy_node()),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        'snapshot',
        staticmethod(lambda node: _comfy_snapshot(running=1)),
    )
    with pytest.raises(ValueError, match='还有 1 个执行中'):
        StewardComfyControlService.prepare(2, 'free_vram', force=False)


def test_comfy_free_vram_frees_cache(monkeypatch):
    snapshots = [_comfy_snapshot(free=2000000000), _comfy_snapshot(free=11000000000)]
    calls = []

    monkeypatch.setattr(
        StewardComfyControlService,
        'find_node',
        staticmethod(lambda gpu_id=None: _fake_comfy_node()),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        'snapshot',
        staticmethod(lambda node: snapshots.pop(0)),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        '_request_json',
        staticmethod(lambda url, **kwargs: calls.append((url, kwargs)) or {}),
    )
    monkeypatch.setattr('src.services.steward.comfy_control_service.time.sleep', lambda _seconds: None)

    result = StewardComfyControlService.execute(2, 'free_vram', force=False)
    assert result['action'] == 'free_vram'
    assert result['before']['vram_free'] == 2000000000
    assert result['after']['vram_free'] == 11000000000
    assert calls[0][0] == 'http://host.docker.internal:8188/free'
    assert calls[0][1]['payload'] == {'unload_models': True, 'free_memory': True}


def test_comfy_start_uses_host_daemon(monkeypatch):
    actions = []
    snapshots = [{}, _comfy_snapshot()]
    monkeypatch.setattr(
        StewardComfyControlService,
        'find_node',
        staticmethod(lambda gpu_id=None: _fake_comfy_node()),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        '_safe_snapshot',
        staticmethod(lambda node: snapshots.pop(0)),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        '_daemon_request',
        staticmethod(lambda action: actions.append(action) or {'ok': True, 'status': 'online', 'pid': 123}),
    )
    result = StewardComfyControlService.execute(2, 'start')
    assert actions == ['start']
    assert result['action'] == 'start'
    assert result['after']['vram_free'] == 5800000000
    assert result['fallback'] is False


def test_comfy_start_requires_daemon_token(monkeypatch):
    monkeypatch.setattr(
        StewardComfyControlService,
        'find_node',
        staticmethod(lambda gpu_id=None: _fake_comfy_node()),
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        '_safe_snapshot',
        staticmethod(lambda node: {}),
    )
    monkeypatch.setattr(Config, 'STEWARD_NODE_CONTROL_TOKEN', '')
    with pytest.raises(ValueError, match='未配置 LPORT_NODE_CONTROL_TOKEN'):
        StewardComfyControlService.execute(2, 'start')


def test_llama_start_uses_host_daemon(monkeypatch):
    actions = []
    snapshots = [{}, {'online': True, 'status': 'ok', 'model': 'Qwen3.5-9B'}]
    monkeypatch.setattr(
        StewardLlamaControlService,
        '_safe_snapshot',
        staticmethod(lambda: snapshots.pop(0)),
    )
    monkeypatch.setattr(
        StewardLlamaControlService,
        '_daemon_request',
        staticmethod(lambda action: actions.append(action) or {
            'ok': True, 'status': 'online', 'pid': 456, 'port': 8081,
        }),
    )
    result = StewardLlamaControlService.execute('start')
    assert actions == ['start']
    assert result['service'] == 'llama'
    assert result['after']['online'] is True
    assert result['daemon']['pid'] == 456


def test_llama_stop_uses_host_daemon(monkeypatch):
    monkeypatch.setattr(
        StewardLlamaControlService,
        'snapshot',
        staticmethod(lambda: {'online': True, 'status': 'ok'}),
    )
    monkeypatch.setattr(
        StewardLlamaControlService,
        '_daemon_request',
        staticmethod(lambda action: {
            'ok': True, 'action': action, 'status': 'stopped', 'pids': [99],
        }),
    )
    result = StewardLlamaControlService.execute('stop')
    assert result['after']['online'] is False
    assert result['daemon']['status'] == 'stopped'


def test_llama_start_requires_daemon_token(monkeypatch):
    monkeypatch.setattr(
        StewardLlamaControlService,
        '_safe_snapshot',
        staticmethod(lambda: {}),
    )
    monkeypatch.setattr(Config, 'STEWARD_NODE_CONTROL_TOKEN', '')
    with pytest.raises(ValueError, match='未配置 LPORT_NODE_CONTROL_TOKEN'):
        StewardLlamaControlService.execute('start')


def test_approve_host_service_control_delegates(app_context, monkeypatch):
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='host_service_control_request',
        args={'service': 'llama', 'action': 'stop', 'gpu_id': None, 'force': False, 'reason': 'test'},
        summary='关闭 llama',
    )
    monkeypatch.setattr(
        StewardLlamaControlService,
        'execute',
        staticmethod(lambda action: {
            'ok': True,
            'action': action,
            'service': 'llama',
            'message': 'stopped',
        }),
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['action'] == 'stop'
        assert executed['result']['service'] == 'llama'
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_approve_comfy_control_delegates(app_context, monkeypatch):
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='comfy_node_control_request',
        args={'action': 'stop', 'gpu_id': 2, 'force': False, 'reason': 'test'},
        summary='关闭节点',
    )
    monkeypatch.setattr(
        StewardComfyControlService,
        'execute',
        staticmethod(lambda gpu_id, action, force=False: {
            'ok': True,
            'action': action,
            'gpu_id': gpu_id,
            'message': 'stopped',
        }),
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['action'] == 'stop'
        assert executed['result']['gpu_id'] == 2
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_approve_download_delegates_to_job_creator(app_context, monkeypatch):
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='model_download_request',
        args={
            'url': 'https://huggingface.co/org/repo/resolve/main/a.safetensors',
            'category': 'loras',
            'filename': 'a.safetensors',
        },
        summary='test approve',
    )
    monkeypatch.setattr(
        StewardDownloadService,
        'create_job',
        lambda approval_obj, args: {
            'id': 'stewardjob_test',
            'approval_token': approval_obj.token,
            'status': 'queued',
        },
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['id'] == 'stewardjob_test'
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_reject_model_delete_has_no_side_effect(app_context, monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    target = root / 'loras' / 'old.safetensors'
    target.write_bytes(b'old')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    checked = StewardModelDeletionService.validate(['loras/old.safetensors'])
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='model_delete_request',
        args={'paths': checked['paths'], 'items': checked['items'], 'reason': 'test reject'},
        summary='test reject model delete',
    )
    try:
        rejected = StewardApprovalService.decide(approval['token'], 'reject')
        assert rejected['status'] == 'rejected'
        assert target.exists()
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()


def test_approve_model_delete_executes(app_context, monkeypatch, tmp_path):
    root = _model_root(tmp_path)
    target = root / 'checkpoints' / 'old.safetensors'
    target.write_bytes(b'old')
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(root))
    checked = StewardModelDeletionService.validate(['checkpoints/old.safetensors'])
    token = f'test_{uuid.uuid4().hex[:16]}'
    approval = StewardApprovalService.create(
        session_id=token,
        tool_name='model_delete_request',
        args={'paths': checked['paths'], 'items': checked['items'], 'reason': 'test approve'},
        summary='test approve model delete',
    )
    try:
        executed = StewardApprovalService.decide(approval['token'], 'approve')
        assert executed['status'] == 'executed'
        assert executed['result']['deleted_count'] == 1
        assert executed['result']['freed_bytes'] == 3
        assert not target.exists()
    finally:
        StewardApproval.query.filter_by(session_id=token).delete()
        StewardAudit.query.filter_by(session_id=token).delete()
        db.session.commit()
