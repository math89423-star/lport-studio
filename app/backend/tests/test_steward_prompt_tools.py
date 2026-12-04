"""Steward 提示词、标签与云端 Provider 只读工具契约测试。"""

from __future__ import annotations

import json
import uuid

from src.models.cloud_engine_config_model import CloudEngineConfig
from src.models.workflow_template import WorkflowTemplate
from src.services.steward.tool_registry import (
    cloud_engine_status,
    prompt_craft_lookup,
    steward_tool_catalog,
    tag_lookup,
    workflow_list,
)


def _payload(tool_obj, arguments: dict) -> dict:
    return json.loads(tool_obj.invoke(arguments))


def test_workflow_list_exposes_vram_and_family_fields(app_context):
    template = WorkflowTemplate(
        id=str(uuid.uuid4()),
        name='资源预算测试模板',
        category='test',
        engine_scope='local',
        media_type='image',
        task_type='txt2img',
        api_workflow='{}',
        model_family='sdxl',
        min_vram_mb=8000,
        is_published=True,
        is_draft=False,
    )
    from src.core.extensions import db

    db.session.add(template)
    db.session.commit()
    payload = _payload(workflow_list, {})
    item = next(item for item in payload['items'] if item['id'] == template.id)
    assert item['model_family'] == 'sdxl'
    assert item['min_vram_mb'] == 8000
    assert item['engine_scope'] == 'local'


def test_new_read_tools_are_in_catalog():
    catalog = {item['name']: item for item in steward_tool_catalog()}
    for name in ('prompt_craft_lookup', 'tag_lookup', 'cloud_engine_status'):
        assert name in catalog
        assert catalog[name]['permission'] == 'read'
        assert catalog[name]['description']


def test_prompt_craft_lookup_reads_local_guide(app_context):
    payload = _payload(prompt_craft_lookup, {'query': 'anima 格式'})
    assert payload['ok'] is True
    assert payload['found'] is True
    assert 'Anima' in payload['content']
    assert payload['source'] == 'prompt_craft_guide.md'


def test_tag_lookup_verifies_known_tag(app_context):
    payload = _payload(tag_lookup, {'tags': ['long_hair']})
    assert payload['ok'] is True
    item = payload['tags']['items'][0]
    assert item['tag'] == 'long_hair'
    assert item['exists'] is True
    assert item['category']


def test_cloud_engine_status_masks_keys_and_marks_unimplemented_provider(app_context):
    from src.core.extensions import db

    config = CloudEngineConfig(
        name='test-gemini',
        provider='gemini',
        api_key='sk-test-secret',
        base_url='https://example.invalid',
        model_name='gemini-test',
        is_active=True,
    )
    db.session.add(config)
    db.session.commit()

    payload = _payload(cloud_engine_status, {'include_quota': False})
    assert payload['ok'] is True
    assert 'sk-test-secret' not in json.dumps(payload)
    gemini = next(item for item in payload['items'] if item['provider'] == 'gemini')
    assert gemini['api_key'] == '***'
    assert gemini['executable'] is False
    assert gemini['provider_supported'] is False
    assert '未实现' in gemini['execution_note']
    assert payload['executable_providers'] == ['flux', 'gpt_image', 'novelai']
