from src.services.workflow.template_crud_service import TemplateCRUDService
from src.services.param_schema_service import ParamSchemaService
# backend/app/api/core/templates_params.py
# ParamSchema CRUD + 上传下载 + 迁移回填

import json
import logging
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request

from src.models.param_schema import ParamSchema

from .template_common import sanitize_filename

logger = logging.getLogger(__name__)
params_bp = Blueprint('templates_params', __name__)


def _sync_registry(schema: ParamSchema) -> None:
    """把参数单写回 plugin 仓储，管线页节点库立即可见。"""
    try:
        from src.infrastructure.dynamic_plugin_loader import (
            register_param_schema,
            unregister_param_schema,
        )
        if schema.is_published:
            register_param_schema(schema)
        else:
            unregister_param_schema(schema.id)
    except Exception as e:
        logger.warning(f"参数单 registry 同步失败 {schema.id}: {e}")


def _drop_from_registry(schema_id: str) -> None:
    try:
        from src.infrastructure.dynamic_plugin_loader import unregister_param_schema
        unregister_param_schema(schema_id)
    except Exception as e:
        logger.warning(f"参数单 registry 移除失败 {schema_id}: {e}")


@params_bp.route('/<template_id>/param-schemas', methods=['GET'])
def list_template_schemas(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404
    schemas = TemplateCRUDService.get_schemas_for_template(template_id)
    schemas.sort(key=lambda s: (not s.is_default, s.created_at or ''), reverse=True)
    return jsonify({"message": "success", "data": [s.to_dict() for s in schemas]}), 200


@params_bp.route('/<template_id>/param-schemas/<schema_id>', methods=['GET'])
def get_template_schema(template_id, schema_id):
    schema = ParamSchemaService.get_by_id(schema_id)
    if not schema or schema.workflow_template_id != template_id:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"message": "success", "data": schema.to_dict()}), 200


@params_bp.route('/<template_id>/param-schemas', methods=['POST'])
def create_template_schema(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    data = request.json
    fields = data.get('fields', [])
    name = data.get('name', f"{t.name}_参数面单")

    is_first = len(t.param_schemas) == 0

    schema = ParamSchema(
        name=name,
        description=data.get('description', ''),
        workflow_template_id=template_id,
        is_default=is_first,
        engine_type=t.target_engine,
        fields=json.dumps(fields, ensure_ascii=False),
        category=t.category,
        is_published=True,
    )
    TemplateCRUDService.add_schema(schema)
    TemplateCRUDService.save()
    _sync_registry(schema)
    return jsonify({"message": "success", "data": schema.to_dict()}), 201


@params_bp.route('/<template_id>/param-schemas/<schema_id>', methods=['PUT'])
def update_template_schema(template_id, schema_id):
    schema = ParamSchemaService.get_by_id(schema_id)
    if not schema or schema.workflow_template_id != template_id:
        return jsonify({"error": "Not found"}), 404

    data = request.json
    if 'name' in data:
        schema.name = data['name']
    if 'description' in data:
        schema.description = data['description']
    if 'fields' in data:
        schema.fields = json.dumps(data['fields'], ensure_ascii=False)
    if 'is_published' in data:
        schema.is_published = bool(data['is_published'])

    TemplateCRUDService.save()
    _sync_registry(schema)
    return jsonify({"message": "success", "data": schema.to_dict()}), 200


@params_bp.route('/<template_id>/param-schemas/<schema_id>', methods=['DELETE'])
def delete_template_schema(template_id, schema_id):
    schema = ParamSchemaService.get_by_id(schema_id)
    if not schema or schema.workflow_template_id != template_id:
        return jsonify({"error": "Not found"}), 404

    was_default = schema.is_default
    TemplateCRUDService.delete_schema(schema)
    TemplateCRUDService.flush()

    if was_default:
        remaining = TemplateCRUDService.get_remaining_schema_for_template(template_id)
        if remaining:
            remaining.is_default = True

    TemplateCRUDService.save()
    _drop_from_registry(schema_id)
    return jsonify({"message": "success"}), 200


@params_bp.route('/<template_id>/param-schemas/<schema_id>/set-default', methods=['POST'])
def set_default_schema(template_id, schema_id):
    schema = ParamSchemaService.get_by_id(schema_id)
    if not schema or schema.workflow_template_id != template_id:
        return jsonify({"error": "Not found"}), 404

    TemplateCRUDService.set_default_schema(schema, template_id)
    schema.is_default = True
    TemplateCRUDService.save()
    return jsonify({"message": "success", "data": schema.to_dict()}), 200


@params_bp.route('/<template_id>/param-schemas/<schema_id>/download', methods=['GET'])
def download_schema(template_id, schema_id):
    schema = ParamSchemaService.get_by_id(schema_id)
    if not schema or schema.workflow_template_id != template_id:
        return jsonify({"error": "Not found"}), 404

    export_data = schema.to_export_dict()
    return Response(
        json.dumps(export_data, ensure_ascii=False, indent=2),
        mimetype='application/json',
        headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(sanitize_filename(schema.name) + '.json')}"}
    )


@params_bp.route('/<template_id>/param-schemas/upload', methods=['POST'])
def upload_schema(template_id):
    t = TemplateCRUDService.get_by_id(template_id)
    if not t:
        return jsonify({"error": "Not found"}), 404

    data = request.json
    schema_json = data.get('schema_json') or data
    fields = schema_json.get('fields', [])
    name = schema_json.get('name', f"{t.name}_导入参数面单")

    schema = ParamSchema(
        name=name,
        description=schema_json.get('description', ''),
        workflow_template_id=template_id,
        is_default=False,
        engine_type=schema_json.get('engine_type', t.target_engine),
        fields=json.dumps(fields, ensure_ascii=False),
        category=schema_json.get('category', t.category),
        is_published=True,
    )
    TemplateCRUDService.add_schema(schema)
    TemplateCRUDService.save()
    _sync_registry(schema)
    return jsonify({"message": "success", "data": schema.to_dict()}), 201


# ---- 迁移回填 ----

@params_bp.route('/migrate/backfill-groups', methods=['POST'])
def backfill_param_groups():
    """
    回填已有参数单中缺失的 group / display_order 字段。
    从 api_workflow 的节点 class_type + topological_order 推导，
    并对 CLIPTextEncode* 节点做正/反向极性追踪。
    """
    try:
        templates = TemplateCRUDService.get_all()
        updated_count = 0

        for t in templates:
            api_wf = t._parse_json(t.api_workflow)
            if not api_wf or not isinstance(api_wf, dict):
                continue

            topo_order = t._parse_json(t.topological_order) or []
            topo_map = {str(nid): idx for idx, nid in enumerate(topo_order)}

            polarity_by_node = {}

            def _trace_polarity(entry_id, polarity, seen):
                if entry_id in seen:
                    return
                seen.add(entry_id)
                up = api_wf.get(entry_id)
                if not isinstance(up, dict):
                    return
                if 'CLIPTextEncode' in up.get('class_type', ''):
                    polarity_by_node.setdefault(entry_id, polarity)
                    return
                for inp_name, inp_val in up.get('inputs', {}).items():
                    if not (isinstance(inp_val, list) and len(inp_val) >= 1):
                        continue
                    nl = inp_name.lower()
                    if polarity == 'positive' and any(k in nl for k in ('negative', 'neg_cond', 'base_neg')):
                        continue
                    if polarity == 'negative' and any(k in nl for k in ('positive', 'pos_cond', 'base_pos')):
                        continue
                    _trace_polarity(str(inp_val[0]), polarity, seen)

            for nid, nd in api_wf.items():
                if not isinstance(nd, dict):
                    continue
                for inp_name, inp_val in nd.get('inputs', {}).items():
                    if not (isinstance(inp_val, list) and len(inp_val) >= 1):
                        continue
                    nl = inp_name.lower()
                    if 'negative' in nl:
                        _trace_polarity(str(inp_val[0]), 'negative', set())
                    elif any(k in nl for k in ('positive', 'pos_cond')):
                        _trace_polarity(str(inp_val[0]), 'positive', set())

            node_info = {}
            for nid, node in api_wf.items():
                if not isinstance(node, dict):
                    continue
                ct = node.get('class_type', '')
                title = (node.get('_meta') or {}).get('title', '') or ct
                if 'CLIPTextEncode' in ct:
                    pol = polarity_by_node.get(str(nid))
                    if pol == 'positive' and '正向' not in title:
                        title = f"{title}（正向）"
                    elif pol == 'negative' and '反向' not in title:
                        title = f"{title}（反向）"
                node_info[str(nid)] = {'class_type': ct, 'title': title}

            for schema in t.param_schemas:
                fields = schema.get_fields_list()
                changed = False

                for i, f in enumerate(fields):
                    inj = (f.get('inject') or [{}])[0]
                    nid = str(inj.get('node_id', ''))
                    info = node_info.get(nid, {})
                    ct = info.get('class_type', '')
                    new_title = info.get('title') or ct or nid

                    needs_group = not f.get('group')
                    if 'CLIPTextEncode' in ct and f.get('group') != new_title:
                        needs_group = True

                    if needs_group and info:
                        f['group'] = new_title
                        changed = True

                    if f.get('display_order') is None and nid:
                        topo_idx = topo_map.get(nid, 999)
                        f['display_order'] = topo_idx * 1000 + i
                        changed = True

                if changed:
                    schema.fields = json.dumps(fields, ensure_ascii=False)
                    updated_count += 1

        TemplateCRUDService.save()
        return jsonify({"message": "success", "updated_schemas": updated_count}), 200

    except Exception as e:
        TemplateCRUDService.rollback()
        logger.error(f"回填参数分组失败: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500
