"""
参数单动态节点 - 把每张 ParamSchema 映射成一个管线节点

设计要点（铁律二：动态反射）：
- 按 schema_id 引用数据库，不冻结 fields 快照到节点 data
- get_output_schema() 反射 fields 生成 Pydantic 模型
- execute() 按 engine_type 分派到 cloud / comfyui，直接调 adapter（不走 TaskExecutor，节点执行是无状态一次性调用，不需要 TaskLog）
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, Field, create_model

from src.infrastructure.adapters.engine.payload_utils import decode_base64, decode_base64_list
from src.utils.logger import global_logger


@dataclass
class _ParamConfig:
    pinnable: bool = True
    importance: int = 5
    default_pinned: bool = False


# field.type → (python_type, portType)
# 🔧 改造：引用 DataType 字典而非硬编码
def _get_type_map() -> Dict[str, Tuple[type, str]]:
    """动态生成类型映射表，从 DataType 字典派生"""
    import sys
    from pathlib import Path

    backend_src = Path(__file__).parent.parent.parent
    if str(backend_src) not in sys.path:
        sys.path.insert(0, str(backend_src))

    from domain.plugin.datatypes import get_datatype, resolve_type_alias

    # 基础映射
    type_map: Dict[str, Tuple[type, str]] = {}

    # 从 DataType 字典生成映射
    common_types = [
        'str', 'string', 'text', 'textarea',
        'int', 'integer', 'number', 'float', 'slider',
        'bool', 'boolean', 'select', 'instance',
        'image', 'image_upload', 'image_path', 'image_array',
        'mask',
    ]

    for type_name in common_types:
        resolved = resolve_type_alias(type_name)
        dt = get_datatype(resolved)
        if dt:
            type_map[type_name] = (dt.python_type, dt.name)

    return type_map

_TYPE_MAP: Dict[str, Tuple[type, str]] = _get_type_map()


def _resolve_type(field: Dict[str, Any]) -> Tuple[type, str]:
    raw = (field.get('type') or field.get('value_type') or 'str').lower()
    return _TYPE_MAP.get(raw, (Any, 'any'))


def _first_inject_class_type(field: Dict[str, Any]) -> Optional[str]:
    """取 inject[0].class_type，实测 100% 单元素"""
    inj = field.get('inject')
    if isinstance(inj, list) and len(inj) > 0:
        ct = inj[0].get('class_type', '')
        if ct:
            return ct
    return None


def _build_schema_model(model_name: str, fields: List[Dict[str, Any]]) -> Type[BaseModel]:
    """按 fields 反射生成 Pydantic model，每个 field 作为一个字段。"""
    definitions: Dict[str, Tuple[Any, Any]] = {}
    for f in fields:
        key = f.get('key') or f.get('name')
        if not key:
            continue
        py_type, port_type = _resolve_type(f)
        default = f.get('default', None)
        description = f.get('description') or f.get('label') or key
        extra = {'portType': port_type}
        if f.get('options') is not None:
            extra['enum'] = [
                opt['value'] if isinstance(opt, dict) else opt
                for opt in f['options']
            ]
        if f.get('format'):
            extra['format'] = f['format']
        # 透传分组与排序，供前端按工作流节点分块折叠
        if f.get('group'):
            extra['group'] = f['group']
        if f.get('display_order') is not None:
            extra['displayOrder'] = f['display_order']
        # 透传来源 class_type，供前端同名参数消歧
        ct = _first_inject_class_type(f)
        if ct:
            extra['classType'] = ct
        # 透传来源 node_id（标量），供拓扑图点节点筛参数
        node_id = (f.get('inject') or [{}])[0].get('node_id', '')
        if node_id:
            extra['nodeId'] = node_id
        definitions[key] = (
            Optional[py_type],
            Field(default=default, description=description, json_schema_extra=extra),
        )
    if not definitions:
        definitions['_empty'] = (Optional[str], Field(default=None, description='empty'))
    return create_model(model_name, **definitions)  # type: ignore[arg-type]


def _build_image_output_model(model_name: str) -> Type[BaseModel]:
    """参数单对外只暴露一个输出端口：image_path（函数调用返回最终生成图）。"""
    return create_model(
        model_name,
        image_path=(
            Optional[str],
            Field(
                default=None,
                description='最终生成的图片路径',
                json_schema_extra={'portType': 'image_path'},
            ),
        ),
    )


class ParamSchemaPlugin:
    """一个参数单实例 = 一个 plugin 实例。"""

    def __init__(
        self,
        schema_id: str,
        *,
        name: str,
        description: str,
        version: str,
        fields: List[Dict[str, Any]],
        engine_type: str = 'comfyui',
        provider: Optional[str] = None,
        category: Optional[str] = None,
        workflow_template_id: Optional[str] = None,
        thumbnail_url: Optional[str] = None,
    ):
        self._schema_id = schema_id
        self._name = name
        self._description = description
        self._version = version
        self._fields = fields or []
        self._engine_type = (engine_type or 'comfyui').lower()
        self._provider = provider
        self._category = category
        self._workflow_template_id = workflow_template_id
        self._thumbnail_url = thumbnail_url

        # 🆕 如果是 ComfyUI 引擎，自动注入实例选择字段
        if self._engine_type == 'comfyui':
            instance_field = {
                'key': 'comfyui_instance_id',
                'name': 'comfyui_instance_id',
                'label': 'ComfyUI 实例',
                'type': 'instance',  # 🔧 使用 instance 类型而不是 select
                'description': '选择执行此工作流的 ComfyUI 实例（留空则使用激活实例）',
                'options': [],  # 前端动态填充
                'default': None,
                'group': '运行配置',  # 独立成组，排在所有工作流节点分组之前
                'display_order': -1,  # 负值确保永远排在最前
            }
            # 插入到字段列表开头，确保在 UI 中优先显示
            self._fields = [instance_field] + self._fields

        # 按 display_order 稳定排序：让"抽象成节点"的参数列表保留源工作流的节点分组 + 数据流顺序。
        # 没有 display_order 的字段沉底（保持原相对顺序）。
        self._fields = sorted(
            enumerate(self._fields),
            key=lambda pair: (
                0 if pair[1].get('display_order') is not None else 1,
                pair[1].get('display_order', 0),
                pair[0],
            ),
        )
        self._fields = [f for _, f in self._fields]

        safe_id = schema_id.replace('-', '_')
        self._input_model = _build_schema_model(f'ParamSchemaInput_{safe_id}', self._fields)
        self._output_model = _build_image_output_model(f'ParamSchemaOutput_{safe_id}')
        self._metadata_name = f'param_schema:{schema_id}'

    # --- PluginBase 协议（duck-typed，DDD Plugin 实体只需要 get_*_schema / get_parameter_config / execute） ---
    @property
    def engine_type(self) -> str:
        return self._engine_type

    @property
    def provider(self) -> Optional[str]:
        return self._provider

    @property
    def workflow_template_id(self) -> Optional[str]:
        return self._workflow_template_id

    @property
    def thumbnail_url(self) -> Optional[str]:
        return self._thumbnail_url

    def get_input_schema(self) -> Type[BaseModel]:
        return self._input_model

    def get_output_schema(self) -> Type[BaseModel]:
        return self._output_model

    def get_parameter_config(self) -> Dict[str, _ParamConfig]:
        config: Dict[str, _ParamConfig] = {}
        for f in self._fields:
            key = f.get('key') or f.get('name')
            if not key:
                continue
            # 🆕 ComfyUI 实例选择器：高优先级、默认暴露
            if key == 'comfyui_instance_id':
                config[key] = _ParamConfig(pinnable=True, importance=10, default_pinned=True)
            else:
                config[key] = _ParamConfig(pinnable=True, importance=5, default_pinned=False)
        return config

    def get_manifest(self):
        """
        返回插件 Manifest（新增方法，归一到静态插件同一产出口）

        动态参数单通过此方法翻译为标准 Manifest 结构。
        """
        import sys
        from pathlib import Path

        backend_src = Path(__file__).parent.parent.parent
        if str(backend_src) not in sys.path:
            sys.path.insert(0, str(backend_src))

        from domain.plugin.manifest import PluginManifest, PluginMetadata, PortDefinition

        # 构建元数据
        metadata = PluginMetadata(
            name=self._metadata_name,
            display_name=self._name,
            version=self._version,
            author="User",
            description=self._description,
            category="param_schema",
            thumbnail_url=self._thumbnail_url,
        )

        # 构建输入端口（从 fields 派生）
        inputs: List[PortDefinition] = []
        for f in self._fields:
            key = f.get('key') or f.get('name')
            if not key:
                continue

            py_type, port_type = _resolve_type(f)
            label = f.get('label') or f.get('name') or key
            default = f.get('default', None)
            description = f.get('description') or label

            # 提取枚举和格式
            enum_values = None
            if f.get('options') is not None:
                enum_values = [
                    opt['value'] if isinstance(opt, dict) else opt
                    for opt in f['options']
                ]
            format_str = f.get('format')

            # 参数配置
            param_cfg = self.get_parameter_config().get(key, _ParamConfig())

            inputs.append(PortDefinition(
                key=key,
                label=label,
                data_type=port_type,
                required=False,  # 参数单字段默认非必需
                default=default,
                description=description,
                enum=enum_values,
                format=format_str,
                pinnable=param_cfg.pinnable,
                importance=param_cfg.importance,
                default_pinned=param_cfg.default_pinned,
                group=f.get('group'),
                display_order=f.get('display_order'),
                class_type=_first_inject_class_type(f),
            ))

        # 构建输出端口（固定为 image_path）
        outputs: List[PortDefinition] = [
            PortDefinition(
                key='image_path',
                label='生成图片',
                data_type='image_path',
                description='最终生成的图片路径',
            )
        ]

        return PluginManifest(metadata=metadata, inputs=inputs, outputs=outputs)

    async def execute(self, inputs: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
        """按 engine_type 分派，对外统一返回 {'image_path': <url>}。"""
        from src.utils.logger import global_logger

        values = self._merge_field_values(inputs)
        try:
            if self._engine_type in ('cloud', 'cloud_image', 'gpt_image'):
                image_path = self._execute_cloud(values)
            elif self._engine_type == 'comfyui':
                image_path = self._execute_comfyui(values)
            else:
                raise ValueError(f'不支持的参数单引擎: {self._engine_type}')
            global_logger.info(
                f'✅ [ParamSchemaPlugin:{self._schema_id}] 执行完成 engine={self._engine_type} → {image_path}'
            )
            return {'image_path': image_path}
        except Exception as e:
            global_logger.error(
                f'❌ [ParamSchemaPlugin:{self._schema_id}] 执行失败 engine={self._engine_type}: {e}'
            )
            raise

    def _merge_field_values(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """按 fields 白名单过滤 inputs；缺字段时用 default 兜底。"""
        result: Dict[str, Any] = {}
        for f in self._fields:
            key = f.get('key') or f.get('name')
            if not key:
                continue
            if key in inputs and inputs[key] not in (None, '', []):
                result[key] = inputs[key]
            elif 'default' in f:
                result[key] = f.get('default')
        return result

    def _execute_cloud(self, values: Dict[str, Any]) -> str:
        from src.infrastructure.adapters.engine import AdapterFactory
        from src.models.cloud_engine_config_model import CloudEngineConfig
        from src.services.media.image_service import ImageService

        config = CloudEngineConfig.query.filter_by(is_active=True).first()
        if not config:
            raise Exception("未配置或未激活云端引擎，请先在设置中配置。")

        payload = self._build_cloud_payload(values)
        payload['_provider'] = values.get('provider') or config.provider or 'gpt_image'
        payload['_config'] = config

        adapter = AdapterFactory.get_adapter('cloud')
        client_id = uuid.uuid4().hex
        task_id = adapter.submit_task(payload, url='', client_id=client_id)
        request_timeout = int(values.get('request_timeout', 300) or 300)
        global_logger.info(f"☁️ [CloudAdapter] 开始获取结果 timeout={request_timeout}s")
        try:
            bytes_data = adapter.fetch_result(task_id, url='', timeout=request_timeout, get_all=False)
        except Exception:
            try:
                adapter.interrupt('')
            except Exception:
                pass
            raise
        return ImageService.save_image_bytes(bytes_data, prefix='pipe', subdirectory='pipeline')

    def _execute_comfyui(self, values: Dict[str, Any]) -> str:
        if not self._workflow_template_id:
            raise ValueError(
                f'ComfyUI 参数单 "{self._name}" 未绑定 workflow_template_id，无法执行'
            )
        from src.infrastructure.adapters.engine import AdapterFactory
        from src.models.config_model import GPUConfig
        from src.models.workflow_template import WorkflowTemplate
        from src.services.media.image_service import ImageService
        from src.services.workflow.template_engine import TemplateEngine

        template = WorkflowTemplate.query.get(self._workflow_template_id)
        if template is None:
            raise ValueError(f'workflow_template 不存在: {self._workflow_template_id}')

        # 优先使用用户指定的实例
        instance_id = values.get('comfyui_instance_id')
        if instance_id:
            try:
                instance_id = int(instance_id)
            except (ValueError, TypeError):
                pass

            gpu = GPUConfig.query.get(instance_id)
            if gpu is None:
                raise ValueError(f'指定的 ComfyUI 实例不存在: {instance_id}')
            if gpu.engine_type not in ('comfyui', 'local'):
                raise ValueError(f'实例 {gpu.name} (ID: {instance_id}) 不是 ComfyUI 类型')
        else:
            gpu = GPUConfig.query.filter(
                GPUConfig.is_active == True,
                GPUConfig.engine_type.in_(['comfyui', 'local']),
            ).first()
            if gpu is None:
                raise RuntimeError('未配置激活的 GPU 节点，无法执行 ComfyUI 工作流')

        adapter = AdapterFactory.get_adapter('comfyui')

        # Phase 1b: mask 资产上传 — ComfyUI LoadImageMask 引用服务器文件名，
        # 不接受路径/base64，必须先 upload_asset 再注入文件名
        for f in self._fields:
            key = f.get('key') or f.get('name')
            if not key or key not in values:
                continue
            _, port_type = _resolve_type(f)
            if port_type != 'mask':
                continue
            mask_val = values[key]
            if not isinstance(mask_val, str) or not mask_val.strip():
                continue
            mask_bytes = ParamSchemaPlugin._resolve_mask_bytes(mask_val, values)
            if mask_bytes is None:
                global_logger.warning(
                    '[ParamSchemaPlugin] mask 字段 %s 无法解析，跳过上传: %s', key, mask_val
                )
                continue
            upload_result = adapter.upload_asset(mask_bytes, 'mask.png', gpu.url)
            comfy_name = upload_result.get('name', 'mask.png')
            values[key] = comfy_name
            global_logger.info(
                '[ParamSchemaPlugin] mask 已上传到 ComfyUI: %s → %s', mask_val, comfy_name
            )

        workflow = TemplateEngine.generate_workflow(template, values)
        client_id = uuid.uuid4().hex
        remote_task_id = adapter.submit_task(workflow, gpu.url, client_id)
        try:
            result = adapter.fetch_result(remote_task_id, gpu.url, timeout=600, get_all=False)
        except Exception:
            try:
                adapter.interrupt(gpu.url)
            except Exception:
                pass
            raise

        bytes_data = result[0] if isinstance(result, list) else result
        return ImageService.save_image_bytes(bytes_data, prefix='pipe', subdirectory='pipeline')

    @staticmethod
    def _build_cloud_payload(values: Dict[str, Any]) -> Dict[str, Any]:
        """把参数单字段组装成 CloudAdapter 约定的 payload。

        注意：不做 provider 专属字段过滤，直接原样透传给具体 Provider 处理。
        仅负责：
        - 识别并解码 reference_images 为 bytes，放入 _images
        - 识别 mask（base64 或文件路径），归一化后放入 _mask
        - 剔除引用图/蒙版的原始值，避免重复传输
        """
        payload: Dict[str, Any] = dict(values)

        images_bytes = decode_base64_list(payload.pop('reference_images', None))
        mask_raw = payload.pop('mask_image', None) or payload.pop('mask', None)
        mask_bytes = ParamSchemaPlugin._resolve_mask_bytes(mask_raw, values)

        if images_bytes:
            payload['_images'] = images_bytes

        if mask_bytes:
            payload['_mask'] = mask_bytes

        return payload

    @staticmethod
    def _resolve_mask_bytes(mask_raw: Any, values: Dict[str, Any]) -> Optional[bytes]:
        """将 mask 原始值（data URL / 文件路径 / base64）解析为归一化后的 PNG bytes。

        供 _build_cloud_payload 和 _execute_comfyui 共用。
        """
        if not isinstance(mask_raw, str) or not mask_raw.strip():
            return None

        # 优先级：data URL → URL path → 磁盘文件 → base64 → 兜底路径
        if mask_raw.startswith('data:'):
            return decode_base64(mask_raw)

        # Handle URL paths like /api/generate/image/pipeline_uploads/filename.jpg
        if mask_raw.startswith('/api/generate/image/'):
            import os as _os
            from src.core.config import Config
            rel_path = mask_raw[len('/api/generate/image/'):]
            resolved = _os.path.join(Config.OUTPUT_DIR, rel_path)
            if _os.path.exists(resolved):
                return ParamSchemaPlugin._read_and_normalize_mask(resolved, values)

        if __import__('os').path.exists(mask_raw):
            return ParamSchemaPlugin._read_and_normalize_mask(mask_raw, values)

        # 文件不存在时优先尝试 base64（base64 含 / 等合法路径字符，不能仅凭字符特征判断）
        decoded = decode_base64(mask_raw)
        if decoded is not None:
            return decoded

        return ParamSchemaPlugin._read_and_normalize_mask(mask_raw, values)

    @staticmethod
    def _read_and_normalize_mask(mask_path: str, values: Dict[str, Any]) -> Optional[bytes]:
        """从磁盘读取 mask 并执行归一化（蓝图 §1.1）。

        归一化规则：
        1. 通道归一：RGBA→alpha 通道，RGB→灰度
        2. 二值化：阈值 128，白=inpaint，黑=保留
        3. 尺寸对齐：与 sourceImage 尺寸不一致时 resize（NEAREST 插值）
        4. 格式：PNG 编码
        """
        import io
        import os
        from PIL import Image

        if not os.path.exists(mask_path):
            global_logger.warning('[ParamSchemaPlugin] mask 路径不存在: %s', mask_path)
            return None

        try:
            mask_img = Image.open(mask_path)

            # 1. 通道归一
            if mask_img.mode == 'RGBA':
                mask_img = mask_img.split()[-1]
            elif mask_img.mode != 'L':
                mask_img = mask_img.convert('L')

            # 2. 二值化（阈值 128）
            mask_img = mask_img.point(lambda p: 255 if p >= 128 else 0)

            # 3. 尺寸对齐：匹配 sourceImage
            source_path = values.get('image_path') or values.get('image')
            if source_path and os.path.exists(source_path):
                try:
                    src_img = Image.open(source_path)
                    if mask_img.size != src_img.size:
                        mask_img = mask_img.resize(src_img.size, Image.NEAREST)
                except Exception:
                    pass

            # 4. PNG 编码
            buf = io.BytesIO()
            mask_img.save(buf, format='PNG')
            return buf.getvalue()
        except Exception as e:
            global_logger.warning('[ParamSchemaPlugin] mask 归一化失败: %s', e)
            return None



def build_instance_factory(schema_snapshot: Dict[str, Any]):
    """接收 ParamSchema.to_dict() 的快照，返回 zero-arg callable（给 RegisterPluginUseCase 用）。"""
    schema_id = schema_snapshot['id']
    name = schema_snapshot.get('name') or f'ParamSchema {schema_id[:8]}'
    description = schema_snapshot.get('description') or ''
    version = schema_snapshot.get('version') or '1.0.0'
    fields = schema_snapshot.get('fields') or []
    engine_type = schema_snapshot.get('engine_type') or 'comfyui'
    provider = schema_snapshot.get('provider')
    category = schema_snapshot.get('category')
    workflow_template_id = schema_snapshot.get('workflow_template_id')
    thumbnail_url = schema_snapshot.get('thumbnail_url')

    def factory():
        return ParamSchemaPlugin(
            schema_id=schema_id,
            name=name,
            description=description,
            version=version,
            fields=fields,
            engine_type=engine_type,
            provider=provider,
            category=category,
            workflow_template_id=workflow_template_id,
            thumbnail_url=thumbnail_url,
        )

    return factory
