"""参数预设服务层 — WorkflowPreset CRUD + 验证逻辑。

从 api/core/presets.py 提取, 遵循 API→Service 分层契约。
"""

import json
from datetime import datetime, UTC

from src.core.extensions import db
from src.models.workflow_preset import WorkflowPreset
from src.models.workflow_template import WorkflowTemplate
from src.models.param_schema import ParamSchema


class PresetService:
    """WorkflowPreset 业务逻辑。所有方法为 @staticmethod, 保持与 TemplateCRUDService 一致。"""

    # ── 查询 ──

    @staticmethod
    def list_presets(
        param_schema_id: str | None = None,
        template_id: str | None = None,
    ) -> list[dict]:
        """列出预设（支持按 param_schema_id 或 template_id 过滤）。"""
        if not param_schema_id and not template_id:
            raise ValueError("需要 param_schema_id 或 template_id")
        query = WorkflowPreset.query
        if param_schema_id:
            query = query.filter_by(param_schema_id=param_schema_id)
        elif template_id:
            query = query.filter_by(template_id=template_id)
        presets = query.order_by(
            WorkflowPreset.is_default.desc(),
            WorkflowPreset.usage_count.desc(),
        ).all()
        return [p.to_dict() for p in presets]

    @staticmethod
    def get_preset(preset_id: str) -> WorkflowPreset:
        """获取单个预设。未找到抛 LookupError。"""
        preset = db.session.get(WorkflowPreset, preset_id)
        if not preset:
            raise LookupError("Not found")
        return preset

    # ── 验证辅助 ──

    @staticmethod
    def _validate_tags(tags: list[str] | None) -> list[str]:
        """标签去重 + 数量上限校验 (≤6)。返回清理后的标签列表。"""
        if not tags:
            return []
        unique = list(dict.fromkeys(tags))
        if len(unique) > 6:
            raise ValueError("标签最多 6 个")
        return unique

    @staticmethod
    def _validate_params_against_schema(schema_id: str, params_data: dict) -> None:
        """校验 params_data 的 key 是否在 ParamSchema fields 范围内。"""
        schema = db.session.get(ParamSchema, schema_id)
        if not schema:
            raise LookupError("参数单不存在")
        schema_keys = {f['key'] for f in schema.get_fields_list()}
        unknown = set(params_data.keys()) - schema_keys
        if unknown:
            raise ValueError(f"未知参数: {', '.join(unknown)}")

    @staticmethod
    def _validate_params_against_template(template_id: str, params_data: dict) -> None:
        """校验 params_data 的 key 是否在 WorkflowTemplate exposed_params 范围内。"""
        template = db.session.get(WorkflowTemplate, template_id)
        if not template:
            raise LookupError("模板不存在")
        exposed_keys = {
            p['key'] for p in json.loads(template.exposed_params or '[]')
            if isinstance(p, dict) and 'key' in p
        }
        unknown = set(params_data.keys()) - exposed_keys
        if unknown:
            raise ValueError(f"未知参数: {', '.join(unknown)}")

    # ── 创建 ──

    @staticmethod
    def create_preset(
        param_schema_id: str | None = None,
        template_id: str | None = None,
        name: str | None = None,
        params_data: dict | None = None,
        tags: list[str] | None = None,
        description: str | None = None,
        thumbnail_url: str | None = None,
        is_default: bool = False,
    ) -> WorkflowPreset:
        """创建预设（支持绑定 param_schema_id 或 template_id）。

        Raises:
            ValueError: 参数校验失败
            LookupError: 关联的 schema/template 不存在
        """
        if not param_schema_id and not template_id:
            raise ValueError("需要 param_schema_id 或 template_id")
        if not name:
            raise ValueError("name is required")

        params_data = params_data or {}
        tags = PresetService._validate_tags(tags)

        # 校验参数范围
        if param_schema_id:
            PresetService._validate_params_against_schema(param_schema_id, params_data)
        if template_id:
            PresetService._validate_params_against_template(template_id, params_data)

        preset = WorkflowPreset(
            param_schema_id=param_schema_id,
            template_id=template_id,
            name=name,
            description=description,
            params_data=json.dumps(params_data, ensure_ascii=False),
            thumbnail_url=thumbnail_url,
            is_default=is_default,
        )
        if tags:
            preset.set_tags(tags)

        # 若设为默认, 取消同组其他默认
        if preset.is_default:
            PresetService._clear_defaults(param_schema_id, template_id)

        db.session.add(preset)
        db.session.commit()
        return preset

    # ── 更新 ──

    @staticmethod
    def update_preset(preset_id: str, data: dict) -> WorkflowPreset:
        """更新预设字段（含 params_data 校验和默认冲突处理）。

        Raises:
            LookupError: preset 不存在
            ValueError: 参数校验失败
        """
        preset = PresetService.get_preset(preset_id)

        if 'name' in data:
            preset.name = data['name']
        if 'description' in data:
            preset.description = data['description']
        if 'thumbnail_url' in data:
            preset.thumbnail_url = data['thumbnail_url']

        if 'tags' in data:
            tags = PresetService._validate_tags(data['tags'])
            preset.set_tags(tags)

        if 'params_data' in data:
            if preset.param_schema_id:
                PresetService._validate_params_against_schema(
                    preset.param_schema_id, data['params_data']
                )
            elif preset.template_id:
                PresetService._validate_params_against_template(
                    preset.template_id, data['params_data']
                )
            preset.params_data = json.dumps(data['params_data'], ensure_ascii=False)

        if 'is_default' in data and data['is_default']:
            PresetService._clear_defaults(preset.param_schema_id, preset.template_id)
            preset.is_default = True

        preset.updated_at = datetime.now(UTC)
        db.session.commit()
        return preset

    # ── 删除 ──

    @staticmethod
    def delete_preset(preset_id: str) -> None:
        """删除预设。未找到抛 LookupError。"""
        preset = PresetService.get_preset(preset_id)
        db.session.delete(preset)
        db.session.commit()

    # ── 默认管理 ──

    @staticmethod
    def _clear_defaults(
        param_schema_id: str | None, template_id: str | None
    ) -> None:
        """取消同 schema 或同 template 组内其他默认标记。"""
        if param_schema_id:
            WorkflowPreset.query.filter_by(
                param_schema_id=param_schema_id, is_default=True
            ).update({"is_default": False})
        elif template_id:
            WorkflowPreset.query.filter_by(
                template_id=template_id, is_default=True
            ).update({"is_default": False})

    @staticmethod
    def set_default(preset_id: str) -> WorkflowPreset:
        """将预设设为默认，同时取消同组其他默认。"""
        preset = PresetService.get_preset(preset_id)
        PresetService._clear_defaults(preset.param_schema_id, preset.template_id)
        preset.is_default = True
        db.session.commit()
        return preset

    # ── 导入/导出 ──

    @staticmethod
    def export_preset_json(preset_id: str) -> bytes:
        """导出预设为 JSON 字节。"""
        preset = PresetService.get_preset(preset_id)
        export_data = preset.to_export_dict()
        return json.dumps(export_data, ensure_ascii=False, indent=2).encode('utf-8')

    @staticmethod
    def import_preset(
        param_schema_id: str | None,
        template_id: str | None,
        preset_json: dict,
    ) -> WorkflowPreset:
        """从 JSON dict 导入预设。

        Raises:
            ValueError: 缺少 param_schema_id 或 template_id
            LookupError: 关联的 schema/template 不存在
        """
        if not param_schema_id and not template_id:
            raise ValueError("需要 param_schema_id 或 template_id")

        params_data = preset_json.get('params_data', {})

        if param_schema_id:
            PresetService._validate_params_against_schema(param_schema_id, params_data)
        if template_id:
            PresetService._validate_params_against_template(template_id, params_data)

        preset = WorkflowPreset(
            param_schema_id=param_schema_id,
            template_id=template_id,
            name=preset_json.get('name', '导入的预设'),
            description=preset_json.get('description'),
            params_data=json.dumps(params_data, ensure_ascii=False),
            thumbnail_url=preset_json.get('thumbnail_url'),
        )
        if 'tags' in preset_json and preset_json['tags']:
            preset.set_tags(preset_json['tags'])

        db.session.add(preset)
        db.session.commit()
        return preset
