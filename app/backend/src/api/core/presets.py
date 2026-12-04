# backend/app/api/core/presets.py
"""参数预设 API — 薄路由层, 业务逻辑在 services/workflow/preset_service.py"""

import json
from io import BytesIO

from flask import Blueprint, request, jsonify, send_file

from src.services.workflow.preset_service import PresetService

presets_bp = Blueprint('presets', __name__)


# ── 错误处理辅助 ──

def _handle_service_errors(fn):
    """装饰器: 将 PresetService 异常映射为 HTTP 响应。"""
    try:
        return fn()
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except LookupError as e:
        return jsonify({"error": str(e)}), 404


# ── CRUD 路由 ──

@presets_bp.route('', methods=['GET'])
def list_presets():
    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.list_presets(
                request.args.get('param_schema_id'),
                request.args.get('template_id'),
            ),
        })
    ))


@presets_bp.route('', methods=['POST'])
def create_preset():
    data = request.json

    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.create_preset(
                param_schema_id=data.get('param_schema_id'),
                template_id=data.get('template_id'),
                name=data.get('name'),
                params_data=data.get('params_data', {}),
                tags=data.get('tags', []),
                description=data.get('description'),
                thumbnail_url=data.get('thumbnail_url'),
                is_default=data.get('is_default', False),
            ).to_dict(),
        }),
        201
    ))


@presets_bp.route('/<preset_id>', methods=['GET'])
def get_preset(preset_id):
    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.get_preset(preset_id).to_dict(),
        })
    ))


@presets_bp.route('/<preset_id>', methods=['PUT'])
def update_preset(preset_id):
    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.update_preset(preset_id, request.json).to_dict(),
        })
    ))


@presets_bp.route('/<preset_id>', methods=['DELETE'])
def delete_preset(preset_id):
    return _handle_service_errors(lambda _: (
        PresetService.delete_preset(preset_id) or jsonify({"message": "success"})
    ))


@presets_bp.route('/<preset_id>/set-default', methods=['POST'])
def set_default(preset_id):
    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.set_default(preset_id).to_dict(),
        })
    ))


@presets_bp.route('/<preset_id>/export', methods=['GET'])
def export_preset(preset_id):
    preset = PresetService.get_preset(preset_id)
    json_bytes = PresetService.export_preset_json(preset_id)
    buffer = BytesIO()
    buffer.write(json_bytes)
    buffer.seek(0)
    return send_file(
        buffer,
        mimetype='application/json',
        as_attachment=True,
        download_name=f"{preset.name}.json",
    )


@presets_bp.route('/import', methods=['POST'])
def import_preset():
    data = request.json

    return _handle_service_errors(lambda: (
        jsonify({
            "message": "success",
            "data": PresetService.import_preset(
                param_schema_id=data.get('param_schema_id'),
                template_id=data.get('template_id'),
                preset_json=data.get('preset_json', {}),
            ).to_dict(),
        }),
        201
    ))
