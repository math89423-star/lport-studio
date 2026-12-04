# backend/tests/test_execution_api.py
"""Atelier 执行契约 HTTP 面、幂等、回执与失败留痕。"""
from __future__ import annotations

import json
import uuid

from src.core.extensions import db
from src.models.cloud_engine_config_model import CloudEngineConfig
from src.models.config_model import GPUConfig
from src.models.execution_job import ExecutionJob, ExecutionReceipt
from src.models.task_log import TaskLog
from src.utils.task_state_machine import TaskStateMachine


def _seed_resources() -> tuple[GPUConfig, CloudEngineConfig]:
    gpu = GPUConfig(
        name=f'Test GPU {uuid.uuid4().hex[:6]}',
        url='http://127.0.0.1:8188',
        engine_type='comfyui',
        is_active=True,
    )
    cloud = CloudEngineConfig(
        name=f'Test Cloud {uuid.uuid4().hex[:6]}',
        provider='gpt_image',
        api_key='test-key',
        base_url='http://127.0.0.1:9999',
        model_name='gpt-image-test',
        is_active=True,
    )
    db.session.add_all([gpu, cloud])
    db.session.commit()
    return gpu, cloud


def _local_capability_id(payload: dict) -> str:
    for capability in payload['data']['capabilities']:
        if capability['engine_type'] == 'comfyui' and capability['task_type'] == 'txt2img':
            return capability['capability_id']
    raise AssertionError('local capability not found')


def _job_body(capability_id: str, job_id: str, idempotency_key: str) -> dict:
    return {
        'job_id': job_id,
        'request_id': f'req-{job_id}',
        'plan_id': 'plan-test',
        'capability_id': capability_id,
        'workflow_version': '1',
        'param_schema_version': '1',
        'params': {
            'prompt': 'test prompt',
            'custom_workflow_data': {
                '1': {'class_type': 'KSampler', 'inputs': {'seed': 1}},
            },
        },
        'project_id': 'default',
        'idempotency_key': idempotency_key,
    }


def test_capabilities_include_local_and_cloud(client, app_context):
    _seed_resources()
    response = client.get('/api/execution/capabilities')

    assert response.status_code == 200
    payload = response.get_json()['data']
    assert payload['count'] >= 2
    assert any(item['engine_type'] == 'comfyui' for item in payload['capabilities'])
    assert any(item['engine_type'] == 'cloud' for item in payload['capabilities'])


def test_quote_returns_local_plan(client, app_context):
    _seed_resources()
    capability_id = _local_capability_id(client.get('/api/execution/capabilities').get_json())

    response = client.post(
        '/api/execution/quote',
        json={
            'request_id': 'quote-test',
            'stage': 'draft',
            'policy': 'local_only',
            'task_type': 'txt2img',
            'width': 1024,
            'height': 1024,
        },
    )

    assert response.status_code == 200
    quote = response.get_json()['data']
    assert quote['request_id'] == 'quote-test'
    assert quote['plans']
    assert quote['plans'][0]['capability_id'] == capability_id
    assert quote['plans'][0]['engine_type'] == 'comfyui'


def test_job_create_is_idempotent(client, app_context):
    _seed_resources()
    capability_id = _local_capability_id(client.get('/api/execution/capabilities').get_json())
    job_id = f'job-{uuid.uuid4().hex[:8]}'
    body = _job_body(capability_id, job_id, f'idem-{uuid.uuid4().hex[:8]}')

    first = client.post('/api/execution/jobs', json=body)
    second = client.post('/api/execution/jobs', json=body)

    assert first.status_code == 201
    assert second.status_code == 201
    first_data = first.get_json()['data']
    second_data = second.get_json()['data']
    assert first_data['job']['job_id'] == job_id
    assert second_data['job']['job_id'] == job_id
    assert first_data['job']['task_id'] == second_data['job']['task_id']
    assert ExecutionJob.query.filter_by(job_id=job_id).count() == 1


def test_completed_job_persists_receipt(client, app_context):
    _seed_resources()
    capability_id = _local_capability_id(client.get('/api/execution/capabilities').get_json())
    job_id = f'job-{uuid.uuid4().hex[:8]}'
    body = _job_body(capability_id, job_id, f'idem-{uuid.uuid4().hex[:8]}')
    created = client.post('/api/execution/jobs', json=body).get_json()['data']
    task_id = created['job']['task_id']

    assert TaskStateMachine.transition_to_running(task_id)
    assert TaskStateMachine.transition_to_completed(
        task_id,
        image_url='/api/generate/image/test.png',
        output_data=json.dumps({'images': ['/api/generate/image/test.png']}),
    )

    response = client.get(f'/api/execution/receipts/{job_id}')
    assert response.status_code == 200
    receipt = response.get_json()['data']['receipt']
    assert receipt['job_id'] == job_id
    assert receipt['status'] == 'completed'
    assert receipt['output_refs'] == ['/api/generate/image/test.png']
    assert ExecutionReceipt.query.filter_by(job_id=job_id).count() == 1


def test_failed_job_keeps_task_and_persists_receipt(client, app_context):
    _seed_resources()
    capability_id = _local_capability_id(client.get('/api/execution/capabilities').get_json())
    job_id = f'job-{uuid.uuid4().hex[:8]}'
    body = _job_body(capability_id, job_id, f'idem-{uuid.uuid4().hex[:8]}')
    created = client.post('/api/execution/jobs', json=body).get_json()['data']
    task_id = created['job']['task_id']

    assert TaskStateMachine.transition_to_running(task_id)
    assert TaskStateMachine.transition_to_failed(task_id, 'synthetic failure')

    task = db.session.get(TaskLog, task_id)
    assert task is not None
    assert task.status == 'failed'
    response = client.get(f'/api/execution/receipts/{job_id}')
    assert response.status_code == 200
    receipt = response.get_json()['data']['receipt']
    assert receipt['status'] == 'failed'
    assert receipt['error'] == 'synthetic failure'


def test_execution_api_requires_key_when_configured(client, app_context):
    client.application.config['EXECUTION_API_KEY'] = 'test-secret'
    client.application.config['EXECUTION_PROJECT_ID'] = 'atelier'
    try:
        unauthorized = client.get('/api/execution/capabilities')
        authorized = client.get(
            '/api/execution/capabilities',
            headers={'X-LPort-Execution-Key': 'test-secret'},
        )
        assert unauthorized.status_code == 401
        assert authorized.status_code == 200
    finally:
        client.application.config['EXECUTION_API_KEY'] = ''
        client.application.config['EXECUTION_PROJECT_ID'] = 'default'
