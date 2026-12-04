"""
ParamSchemaPlugin 单元测试

覆盖：
- fields → Pydantic 输入端口反射（含 select 枚举、image_upload portType）
- build_instance_factory 从 snapshot 透传 engine_type / category / workflow_template_id
- execute 按 engine_type 分派：cloud_image / comfyui / 未知引擎
- comfyui 路径缺 workflow_template_id 时抛 ValueError
- 图像落盘使用 ImageService.save_image_bytes
"""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import MagicMock, patch

import pytest


# ---- path bootstrap：backend src 在 sys.path ----------------------------------
from pathlib import Path

_BACKEND_SRC = Path(__file__).resolve().parents[1] / 'src'
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

from infrastructure.dynamic_plugins.param_schema_plugin import (  # noqa: E402
    ParamSchemaPlugin,
    build_instance_factory,
)
from infrastructure.adapters.engine.payload_utils import (  # noqa: E402
    decode_base64,
    decode_base64_list,
)


# ---- 公共构造器 ---------------------------------------------------------------

def _sample_fields() -> List[Dict[str, Any]]:
    return [
        {'key': 'prompt', 'label': '描述', 'type': 'textarea', 'default': ''},
        {'key': 'size', 'label': '尺寸', 'type': 'select', 'default': '1024x1024',
         'options': [{'label': '1024', 'value': '1024x1024'}, {'label': '2048', 'value': '2048x2048'}]},
        {'key': 'n', 'label': '张数', 'type': 'int', 'default': 1},
        {'key': 'mask_image', 'label': '蒙版', 'type': 'image_upload', 'default': ''},
    ]


def _make_plugin(**overrides) -> ParamSchemaPlugin:
    kwargs = dict(
        schema_id='test-abc-123',
        name='测试参数单',
        description='',
        version='1.0.0',
        fields=_sample_fields(),
        engine_type='gpt_image',
        category='txt2img',
        workflow_template_id=None,
    )
    kwargs.update(overrides)
    return ParamSchemaPlugin(**kwargs)


# ---- 反射 / schema ------------------------------------------------------------

class TestReflectSchema:

    def test_input_schema_contains_all_fields(self):
        plugin = _make_plugin()
        schema = plugin.get_input_schema().model_json_schema()
        props = schema['properties']
        for key in ('prompt', 'size', 'n', 'mask_image'):
            assert key in props, f'字段 {key} 未反射进输入 schema'

    def test_select_exposes_enum(self):
        plugin = _make_plugin()
        props = plugin.get_input_schema().model_json_schema()['properties']
        assert props['size'].get('enum') == ['1024x1024', '2048x2048']

    def test_image_upload_port_type(self):
        plugin = _make_plugin()
        props = plugin.get_input_schema().model_json_schema()['properties']
        assert props['mask_image'].get('portType') == 'image'

    def test_output_schema_fixed_image_path(self):
        plugin = _make_plugin()
        out_props = plugin.get_output_schema().model_json_schema()['properties']
        assert 'image_path' in out_props
        assert out_props['image_path']['portType'] == 'image_path'


# ---- factory 透传 -------------------------------------------------------------

class TestInstanceFactory:

    def test_factory_propagates_engine_fields(self):
        snapshot = {
            'id': 'sid-1',
            'name': '云端',
            'version': '1.0.0',
            'description': '',
            'fields': _sample_fields(),
            'engine_type': 'gpt_image',
            'category': 'txt2img',
            'workflow_template_id': 'tpl-9',
        }
        factory = build_instance_factory(snapshot)
        plugin = factory()
        assert isinstance(plugin, ParamSchemaPlugin)
        assert plugin._engine_type == 'gpt_image'  # type: ignore[attr-defined]
        assert plugin._category == 'txt2img'  # type: ignore[attr-defined]
        assert plugin._workflow_template_id == 'tpl-9'  # type: ignore[attr-defined]


# ---- execute 分派 -------------------------------------------------------------

class TestExecuteDispatch:

    @staticmethod
    def _fake_cloud_config():
        return SimpleNamespace(
            api_key='sk-test',
            base_url='https://api.example.com',
            model_name='gpt-image-2',
            provider='gpt_image',
            default_background=None,
            default_moderation=None,
        )

    @classmethod
    def _patch_cloud_config(cls):
        fake_query = MagicMock()
        fake_query.filter_by.return_value.first.return_value = cls._fake_cloud_config()
        fake_mod = SimpleNamespace(CloudEngineConfig=SimpleNamespace(query=fake_query))
        return patch.dict(sys.modules, {'src.models.cloud_engine_config_model': fake_mod})

    def test_cloud_image_dispatches_to_adapter(self):
        plugin = _make_plugin(engine_type='gpt_image', category='txt2img')

        fake_adapter = MagicMock()
        fake_adapter.submit_task.return_value = 'remote-task-1'
        fake_adapter.fetch_result.return_value = b'PNG-BYTES'

        with self._patch_cloud_config(), patch(
            'src.infrastructure.adapters.engine.AdapterFactory.get_adapter',
            return_value=fake_adapter,
        ) as get_adapter_mock, patch(
            'src.services.media.image_service.ImageService.save_image_bytes',
            return_value='/api/generate/image/pipeline/pipe_xxx.png',
        ) as save_mock:
            result = asyncio.run(
                plugin.execute({'prompt': 'a cat', 'size': '1024x1024'}, context={})
            )

        get_adapter_mock.assert_called_once_with('cloud')
        assert fake_adapter.submit_task.called, 'adapter.submit_task 未被调用'
        fake_adapter.fetch_result.assert_called_once()
        save_mock.assert_called_once_with(b'PNG-BYTES', prefix='pipe', subdirectory='pipeline')
        assert result == {'image_path': '/api/generate/image/pipeline/pipe_xxx.png'}

    def test_cloud_image_payload_carries_prompt_and_size(self):
        plugin = _make_plugin(engine_type='gpt_image', category='txt2img')

        fake_adapter = MagicMock()
        fake_adapter.submit_task.return_value = 'tid'
        fake_adapter.fetch_result.return_value = b'OK'

        with self._patch_cloud_config(), patch(
            'src.infrastructure.adapters.engine.AdapterFactory.get_adapter',
            return_value=fake_adapter,
        ), patch(
            'src.services.media.image_service.ImageService.save_image_bytes',
            return_value='/p.png',
        ):
            asyncio.run(plugin.execute({'prompt': 'hi', 'size': '1536x1024', 'n': 2}, context={}))

        args, kwargs = fake_adapter.submit_task.call_args
        payload = args[0]
        assert payload['prompt'] == 'hi'
        assert payload['size'] == '1536x1024'
        assert payload['n'] == 2
        assert '_images' not in payload

    def test_cloud_image_switches_to_edits_when_reference_images_present(self):
        img2img_fields = [
            {'key': 'prompt', 'type': 'textarea', 'default': ''},
            {'key': 'reference_images', 'type': 'image_array', 'default': []},
        ]
        plugin = _make_plugin(
            engine_type='gpt_image',
            category='img2img',
            fields=img2img_fields,
        )

        fake_adapter = MagicMock()
        fake_adapter.submit_task.return_value = 'tid'
        fake_adapter.fetch_result.return_value = b'OK'

        import base64
        b64 = base64.b64encode(b'FAKEIMG').decode()

        with self._patch_cloud_config(), patch(
            'src.infrastructure.adapters.engine.AdapterFactory.get_adapter',
            return_value=fake_adapter,
        ), patch(
            'src.services.media.image_service.ImageService.save_image_bytes',
            return_value='/p.png',
        ):
            asyncio.run(plugin.execute(
                {'prompt': 'edit', 'reference_images': [b64]}, context={}
            ))

        payload = fake_adapter.submit_task.call_args[0][0]
        assert payload['_images'] == [b'FAKEIMG']

    def test_comfyui_requires_workflow_template_id(self):
        plugin = _make_plugin(engine_type='comfyui', workflow_template_id=None)
        with pytest.raises(ValueError, match='workflow_template_id'):
            asyncio.run(plugin.execute({'prompt': 'x'}, context={}))

    def test_comfyui_dispatch_happy_path(self):
        plugin = _make_plugin(engine_type='comfyui', workflow_template_id='tpl-1')

        fake_template = SimpleNamespace(id='tpl-1')
        fake_gpu = SimpleNamespace(url='http://127.0.0.1:8188')
        fake_adapter = MagicMock()
        fake_adapter.submit_task.return_value = 'prompt-123'
        fake_adapter.fetch_result.return_value = b'WF-PNG'

        fake_wf_query = MagicMock()
        fake_wf_query.get.return_value = fake_template
        fake_gpu_query = MagicMock()
        fake_gpu_query.filter_by.return_value.first.return_value = fake_gpu

        fake_workflow_template_mod = SimpleNamespace(WorkflowTemplate=SimpleNamespace(query=fake_wf_query))
        fake_config_mod = SimpleNamespace(GPUConfig=SimpleNamespace(query=fake_gpu_query))

        with patch.dict(
            sys.modules,
            {
                'src.models.workflow_template': fake_workflow_template_mod,
                'src.models.config_model': fake_config_mod,
            },
        ), patch(
            'src.services.workflow.template_engine.TemplateEngine.generate_workflow',
            return_value={'3': {'inputs': {}}},
        ) as gen_mock, patch(
            'src.infrastructure.adapters.engine.AdapterFactory.get_adapter',
            return_value=fake_adapter,
        ) as get_adapter_mock, patch(
            'src.services.media.image_service.ImageService.save_image_bytes',
            return_value='/api/generate/image/pipeline/pipe_yyy.png',
        ) as save_mock:
            result = asyncio.run(plugin.execute({'prompt': 'wf'}, context={}))

        get_adapter_mock.assert_called_once_with('comfyui')
        gen_mock.assert_called_once()
        fake_adapter.submit_task.assert_called_once()
        save_mock.assert_called_once_with(b'WF-PNG', prefix='pipe', subdirectory='pipeline')
        assert result == {'image_path': '/api/generate/image/pipeline/pipe_yyy.png'}

    def test_unknown_engine_raises(self):
        plugin = _make_plugin(engine_type='replicate')
        with pytest.raises(ValueError, match='不支持的参数单引擎'):
            asyncio.run(plugin.execute({'prompt': 'x'}, context={}))


# ---- base64 工具函数 ----------------------------------------------------------

class TestBase64Helpers:

    def test_decode_base64_plain(self):
        import base64
        b = base64.b64encode(b'HELLO').decode()
        assert decode_base64(b) == b'HELLO'

    def test_decode_base64_with_data_url_prefix(self):
        import base64
        b = 'data:image/png;base64,' + base64.b64encode(b'HELLO').decode()
        assert decode_base64(b) == b'HELLO'

    def test_decode_base64_list_filters_invalid(self):
        import base64
        good = base64.b64encode(b'X').decode()
        assert decode_base64_list([good, None, '', 123]) == [b'X']
