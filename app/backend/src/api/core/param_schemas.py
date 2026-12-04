# app/api/core/param_schemas.py
# 参数面单 API

from flask import Blueprint, request, jsonify, send_file
from src.services.param_schema_service import ParamSchemaService
from src.models.param_schema import ParamSchema
from src.utils.logger import global_logger
import json
import io
from datetime import datetime


def _sync_registry(schema: ParamSchema) -> None:
    """把创建/更新后的参数面单同步到 plugin 仓储（静默失败不影响主流程）。"""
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
        global_logger.warning(f"⚠️ 参数面单 registry 同步失败 {schema.id}: {e}")


def _drop_from_registry(schema_id: str) -> None:
    try:
        from src.infrastructure.dynamic_plugin_loader import unregister_param_schema
        unregister_param_schema(schema_id)
    except Exception as e:
        global_logger.warning(f"⚠️ 参数面单 registry 移除失败 {schema_id}: {e}")


param_schemas_bp = Blueprint('param_schemas', __name__, url_prefix='/api/param-schemas')


@param_schemas_bp.route('', methods=['GET'])
def list_schemas():
    """
    列出参数面单

    Query params:
    - engine_type: 引擎类型过滤
    - category: 分类过滤
    - is_builtin: 是否内置
    - is_published: 是否发布
    """
    try:
        engine_type = request.args.get('engine_type')
        category = request.args.get('category')
        is_builtin = request.args.get('is_builtin')
        is_published = request.args.get('is_published')

        # 转换布尔值
        if is_builtin is not None:
            is_builtin = is_builtin.lower() in ('true', '1', 'yes')
        if is_published is not None:
            is_published = is_published.lower() in ('true', '1', 'yes')

        schemas = ParamSchemaService.list_schemas(
            engine_type=engine_type,
            category=category,
            is_builtin=is_builtin,
            is_published=is_published
        )

        return jsonify({
            'message': 'success',
            'data': [s.to_dict() for s in schemas]
        })

    except Exception as e:
        global_logger.error(f"❌ 列出参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/<schema_id>', methods=['GET'])
def get_schema(schema_id):
    """获取单个参数面单"""
    try:
        schema = ParamSchemaService.get_by_id(schema_id)
        if not schema:
            return jsonify({'error': '参数面单不存在'}), 404

        return jsonify({
            'message': 'success',
            'data': schema.to_dict()
        })

    except Exception as e:
        global_logger.error(f"❌ 获取参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/engine/<engine_type>', methods=['GET'])
def get_schema_for_engine(engine_type):
    """
    按引擎类型获取参数面单

    Query params:
    - category: 可选分类
    """
    try:
        category = request.args.get('category')
        schema = ParamSchemaService.get_schema_for_engine(engine_type, category)

        if not schema:
            return jsonify({'error': '未找到匹配的参数面单'}), 404

        return jsonify({
            'message': 'success',
            'data': schema.to_dict()
        })

    except Exception as e:
        global_logger.error(f"❌ 获取引擎参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('', methods=['POST'])
def create_schema():
    """
    创建参数面单

    Body:
    {
        "name": "参数面单名称",
        "engine_type": "comfyui",
        "fields": [...],
        "description": "描述",
        "version": "1.0.0",
        "category": "txt2img",
        "is_published": false
    }
    """
    try:
        data = request.json

        if not data.get('name'):
            return jsonify({'error': '缺少参数: name'}), 400
        if not data.get('fields'):
            return jsonify({'error': '缺少参数: fields'}), 400

        schema = ParamSchemaService.create_schema(
            name=data['name'],
            fields=data['fields'],
            workflow_template_id=data.get('workflow_template_id'),
            is_default=data.get('is_default', False),
            engine_type=data.get('engine_type', 'comfyui'),
            description=data.get('description'),
            version=data.get('version', '1.0.0'),
            category=data.get('category'),
            is_builtin=False,
            is_published=data.get('is_published', False)
        )

        _sync_registry(schema)

        return jsonify({
            'message': 'success',
            'data': schema.to_dict()
        }), 201

    except Exception as e:
        global_logger.error(f"❌ 创建参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/<schema_id>', methods=['PUT'])
def update_schema(schema_id):
    """
    更新参数面单（仅元数据，fields 不可变）

    Body:
    {
        "name": "新名称",
        "description": "新描述",
        "is_published": true
    }
    """
    try:
        data = request.json

        schema = ParamSchemaService.update_schema(
            schema_id=schema_id,
            name=data.get('name'),
            description=data.get('description'),
            is_published=data.get('is_published')
        )

        if not schema:
            return jsonify({'error': '参数面单不存在'}), 404

        _sync_registry(schema)

        return jsonify({
            'message': 'success',
            'data': schema.to_dict()
        })

    except Exception as e:
        global_logger.error(f"❌ 更新参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/<schema_id>', methods=['DELETE'])
def delete_schema(schema_id):
    """删除参数面单"""
    try:
        success = ParamSchemaService.delete_schema(schema_id)

        if not success:
            return jsonify({'error': '参数面单不存在'}), 404

        _drop_from_registry(schema_id)

        return jsonify({'message': 'success'})

    except Exception as e:
        global_logger.error(f"❌ 删除参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/<schema_id>/export', methods=['GET'])
def export_schema(schema_id):
    """导出参数面单为 JSON 文件"""
    try:
        schema = ParamSchemaService.get_by_id(schema_id)
        if not schema:
            return jsonify({'error': '参数面单不存在'}), 404

        export_data = schema.to_export_dict()
        json_str = json.dumps(export_data, ensure_ascii=False, indent=2)

        # 创建文件流
        buffer = io.BytesIO(json_str.encode('utf-8'))
        buffer.seek(0)

        filename = f"{schema.name.replace(' ', '_')}_v{schema.version}.json"

        return send_file(
            buffer,
            mimetype='application/json',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        global_logger.error(f"❌ 导出参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/import', methods=['POST'])
def import_schema():
    """
    从 JSON 文件导入参数面单

    Body:
    {
        "schema_json": {...}  // 导出的 JSON 内容
    }
    """
    try:
        data = request.json
        schema_json = data.get('schema_json')

        if not schema_json:
            return jsonify({'error': '缺少参数: schema_json'}), 400

        # 验证格式
        if schema_json.get('lport_param_schema_version') != '1.0':
            return jsonify({'error': '不支持的参数面单版本'}), 400

        # 创建参数面单：默认导入即发布，使节点面板立刻可见；payload 可覆盖
        is_published_flag = schema_json.get('is_published')
        if is_published_flag is None:
            is_published_flag = data.get('is_published', True)

        schema = ParamSchemaService.create_schema(
            name=schema_json.get('name', '导入的参数面单'),
            fields=schema_json.get('fields', []),
            workflow_template_id=schema_json.get('workflow_template_id'),
            engine_type=schema_json.get('engine_type', 'comfyui'),
            description=schema_json.get('description'),
            version=schema_json.get('version', '1.0.0'),
            category=schema_json.get('category'),
            is_builtin=False,
            is_published=bool(is_published_flag)
        )

        _sync_registry(schema)

        return jsonify({
            'message': 'success',
            'data': schema.to_dict()
        }), 201

    except Exception as e:
        global_logger.error(f"❌ 导入参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500


@param_schemas_bp.route('/<schema_id>/duplicate', methods=['POST'])
def duplicate_schema(schema_id):
    """
    拷贝参数面单

    Body:
    {
        "name": "新参数面单名称"  // 可选，默认为 "原名称 (副本)"
    }
    """
    try:
        schema = ParamSchemaService.get_by_id(schema_id)
        if not schema:
            return jsonify({'error': '参数面单不存在'}), 404

        data = request.json or {}
        new_name = data.get('name', f"{schema.name} (副本)")

        # 创建副本
        new_schema = ParamSchemaService.create_schema(
            name=new_name,
            fields=schema.get_fields_list(),
            workflow_template_id=schema.workflow_template_id,
            engine_type=schema.engine_type,
            description=schema.description,
            version=schema.version,
            category=schema.category,
            is_builtin=False,
            is_published=False
        )

        _sync_registry(new_schema)

        return jsonify({
            'message': 'success',
            'data': new_schema.to_dict()
        }), 201

    except Exception as e:
        global_logger.error(f"❌ 拷贝参数面单失败: {e}")
        return jsonify({'error': str(e)}), 500
