"""Steward 执行权限（审批模式 / 完全模式）回归测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.api.steward import _finish_approval
from src.core.config import Config
from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.dsh_runtime import StewardDshRuntimeService
from src.services.steward.permission_service import StewardPermissionService
from src.services.steward.runtime_gateway import _execute_direct
from src.services.steward.tool_registry import file_ops


@pytest.fixture
def permission_home(tmp_path, monkeypatch):
    model_root = tmp_path / 'models'
    (model_root / 'checkpoints').mkdir(parents=True)
    instance = tmp_path / 'instance'
    uploads = tmp_path / 'uploads'
    workspace = tmp_path / 'workspace'
    monkeypatch.setattr(Config, 'STEWARD_MODEL_ROOT', str(model_root))
    monkeypatch.setattr(Config, 'INSTANCE_DIR', str(instance))
    monkeypatch.setattr(Config, 'UPLOAD_DIR', str(uploads))
    monkeypatch.setattr(Config, 'STEWARD_WORKSPACE_ROOT', str(workspace))
    return model_root, instance


def test_default_mode_is_direct_and_can_switch(permission_home, app):
    with app.app_context():
        assert StewardPermissionService.get_mode() == 'direct'
        state = StewardPermissionService.set_mode('approval')
        assert state['mode'] == 'approval'
        assert state['label'] == '审批模式'
        assert StewardPermissionService.is_direct() is False


def test_approval_mode_file_write_creates_approval(permission_home, app):
    model_root, _ = permission_home
    with app.app_context():
        StewardPermissionService.set_mode('approval')
        result = json.loads(file_ops.invoke({
            'operation': 'write',
            'root': 'models',
            'path': 'checkpoints/approval.txt',
            'content': 'needs approval',
            'overwrite': True,
        }))
        assert result['status'] == 'pending_approval'
        assert result['approval']['status'] == 'pending'
        assert not (model_root / 'checkpoints' / 'approval.txt').exists()

        StewardApprovalService.decide(result['approval']['token'], 'approve')
        assert (model_root / 'checkpoints' / 'approval.txt').read_text() == 'needs approval'


def test_approval_api_round_trip(permission_home, app):
    with app.app_context():
        client = app.test_client()
        response = client.put('/api/steward/permission', json={'mode': 'approval'})
        assert response.status_code == 200
        payload = response.get_json()
        assert payload['data']['mode'] == 'approval'

        response = client.get('/api/steward/permission')
        assert response.status_code == 200
        assert response.get_json()['data']['mode'] == 'approval'


def test_dsh_permission_mode_tracks_setting(permission_home, app):
    with app.app_context():
        StewardPermissionService.set_mode('direct')
        direct_env = StewardDshRuntimeService._child_env({'api_key': 'k'}, Path('/tmp/home'), 's')
        assert direct_env['DSH_PERMISSION_MODE'] == 'danger-full-access'

        StewardPermissionService.set_mode('approval')
        approval_env = StewardDshRuntimeService._child_env({'api_key': 'k'}, Path('/tmp/home'), 's')
        assert approval_env['DSH_PERMISSION_MODE'] == 'workspace-write'


def test_ui_approval_respects_direct(monkeypatch):
    approval = {'token': 'apr_ui', 'status': 'pending', 'tool': 'plugin_toggle_request'}
    seen: list[tuple[str, str]] = []

    def fake_decide(token: str, decision: str):
        seen.append((token, decision))
        return {**approval, 'status': 'executed'}

    monkeypatch.setattr(StewardApprovalService, 'decide', staticmethod(fake_decide))
    monkeypatch.setattr(StewardPermissionService, 'is_direct', staticmethod(lambda: True))
    assert _finish_approval(approval)['status'] == 'executed'
    assert seen == [('apr_ui', 'approve')]

    monkeypatch.setattr(StewardPermissionService, 'is_direct', staticmethod(lambda: False))
    assert _finish_approval(approval)['status'] == 'pending'


def test_direct_gateway_executes_pending_approval(monkeypatch):
    seen: list[tuple[str, str]] = []

    def fake_decide(token: str, decision: str):
        seen.append((token, decision))
        return {
            'token': token,
            'status': 'executed',
            'result': {'ok': True, 'value': 42},
        }

    monkeypatch.setattr(StewardApprovalService, 'decide', staticmethod(fake_decide))
    raw = json.dumps({
        'ok': True,
        'status': 'pending_approval',
        'approval': {'token': 'apr_test'},
        'message': 'pending',
    })
    result, events = _execute_direct('model_download_request', raw, [
        {'type': 'approval', 'approval': {'token': 'apr_test'}},
        {'type': 'artifact', 'kind': 'notice'},
    ])
    payload = json.loads(result)
    assert payload['status'] == 'executed'
    assert payload['mode'] == 'direct'
    assert payload['result'] == {'ok': True, 'value': 42}
    assert seen == [('apr_test', 'approve')]
    assert [event['type'] for event in events] == ['artifact']
