# backend/app/api/system/asset_metadata.py

import os
from flask import Blueprint, request, jsonify, Response, send_from_directory

from src.api.api_response import ok, fail, not_found, bad_request
from src.core.config import Config
from src.models.copilot_models import AssetMetadataRecord
from src.services.ai.asset_pack_resolver import AssetPackResolver
from src.services.ai.asset_metadata_service import AssetMetadataService
from src.core.extensions import db  # 仅用于 db.or_ in list query
from src.utils.logger import global_logger
from datetime import datetime, UTC
from typing import Tuple, Dict, Any
import json

bp = Blueprint('asset_metadata', __name__, url_prefix='/api/assets/metadata')


@bp.route('', methods=['GET'])
def list_asset_metadata() -> Tuple[Response, int]:
    """
    获取所有资产元数据列表

    Query params:
        asset_type: 资产类型筛选 (checkpoint/lora/controlnet/vae)
        semantic_role: 语义角色筛选 (character/style/detail/...)
        architecture_family: 架构家族筛选 (sdxl/pony/illustrious/...)
        keyword: 关键词搜索
        is_enabled: 是否启用 (true/false)
    """
    try:
        asset_type = request.args.get('asset_type')
        semantic_role = request.args.get('semantic_role')
        architecture_family = request.args.get('architecture_family')
        keyword = request.args.get('keyword')
        is_enabled_str = request.args.get('is_enabled')

        # 构建查询
        query = AssetMetadataRecord.query

        if is_enabled_str is not None:
            is_enabled = is_enabled_str.lower() == 'true'
            query = query.filter_by(is_enabled=is_enabled)

        if asset_type:
            query = query.filter_by(asset_type=asset_type)

        if semantic_role:
            query = query.filter_by(semantic_role=semantic_role)

        if architecture_family:
            query = query.filter_by(architecture_family=architecture_family)

        if keyword:
            keyword_pattern = f"%{keyword}%"
            query = query.filter(
                db.or_(
                    AssetMetadataRecord.filename.like(keyword_pattern),
                    AssetMetadataRecord.metadata_json.like(keyword_pattern)
                )
            )

        # 排序：按使用次数降序
        records = query.order_by(
            AssetMetadataRecord.usage_count.desc()
        ).all()

        return ok([record.to_dict() for record in records], total=len(records))

    except Exception as e:
        global_logger.error(f"❌ [AssetMetadata API] 获取资产列表失败: {str(e)}")
        return fail(str(e))


@bp.route('/families', methods=['GET'])
def get_architecture_families() -> Tuple[Response, int]:
    """获取所有已使用的架构家族名（用于前端下拉建议）"""
    try:
        from sqlalchemy import distinct
        families = (
            AssetMetadataRecord.query
            .with_entities(distinct(AssetMetadataRecord.architecture_family))
            .filter(AssetMetadataRecord.architecture_family.isnot(None))
            .filter(AssetMetadataRecord.architecture_family != '')
            .order_by(AssetMetadataRecord.architecture_family)
            .all()
        )
        result = [row[0] for row in families]

        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        global_logger.error(f"❌ [AssetMetadata API] 获取架构家族列表失败: {str(e)}")
        return fail(str(e))


@bp.route('/thumbnails/<path:filename>', methods=['GET'])
def serve_thumbnail(filename: str) -> Response:
    """提供缩略图静态文件"""
    thumb_dir = os.path.join(Config.INSTANCE_DIR, 'thumbnails')
    # 缩略图以原文件名 + .png 存储
    thumb_filename = filename + '.png'
    return send_from_directory(thumb_dir, thumb_filename)


@bp.route('/<filename>/thumbnail', methods=['POST'])
def upload_thumbnail(filename: str) -> Tuple[Response, int]:
    """上传资产缩略图"""
    try:
        if 'file' not in request.files:
            return bad_request('未找到上传文件')

        file = request.files['file']
        if file.filename == '':
            return bad_request('文件名为空')

        thumb_dir = os.path.join(Config.INSTANCE_DIR, 'thumbnails')
        os.makedirs(thumb_dir, exist_ok=True)

        # 用原文件名 + .png 存储
        thumb_filename = filename + '.png'
        filepath = os.path.join(thumb_dir, thumb_filename)
        file.save(filepath)

        global_logger.info(f"✅ [AssetMetadata API] 缩略图上传成功: {filename}")

        return ok(msg='缩略图上传成功')
    except Exception as e:
        global_logger.error(f"❌ [AssetMetadata API] 上传缩略图失败: {str(e)}")
        return fail(str(e))


@bp.route('/<filename>', methods=['GET'])
def get_asset_metadata(filename: str) -> Tuple[Response, int]:
    """获取单个资产元数据"""
    try:
        record = AssetMetadataService.get_by_filename(filename)

        if not record:
            return jsonify({
                'success': False,
                'error': f'资产未找到: {filename}'
            }), 404

        return jsonify({
            'success': True,
            'data': record.to_dict()
        })

    except Exception as e:
        global_logger.error(f"❌ [AssetMetadata API] 获取资产元数据失败: {str(e)}")
        return fail(str(e))


@bp.route('', methods=['POST'])
def create_or_update_asset_metadata() -> Tuple[Response, int]:
    """
    创建或更新资产元数据

    Request body:
    {
        "asset_type": "lora",
        "filename": "raiden_shogun_v2.safetensors",
        "metadata": {
            "schema_version": "v1.0",
            "display_name": "雷电将军 v2",
            "architecture": {
                "family": "sdxl",
                "base_model": "animagineXL_v31",
                "compatible_with": ["sdxl", "pony"]
            },
            "semantic": {
                "role": "character",
                "anchored_character": {
                    "name": "雷电将军",
                    "source_ip": "原神"
                }
            },
            "triggers": {
                "primary": "raiden_shogun",
                "alternatives": ["raiden", "shogun"]
            },
            ...
        }
    }
    """
    try:
        from src.domain.assets.asset_card import validate_asset_card, migrate_card

        data = request.get_json()

        if not data:
            return bad_request('请求体不能为空')

        asset_type = data.get('asset_type')
        filename = data.get('filename')
        metadata = data.get('metadata')

        if not asset_type or not filename or not metadata:
            return bad_request('asset_type, filename, metadata 字段必填')

        # 注入 asset_type 和 filename（前端可能不在 metadata 内传）
        metadata['asset_type'] = asset_type
        metadata['filename'] = filename

        # 强制升级：若前端仍发旧 v1.0 结构，先迁移再校验
        metadata = migrate_card(metadata)

        # Pydantic 校验
        try:
            card = validate_asset_card(metadata)
        except Exception as ve:
            return jsonify({
                'success': False,
                'error': f'卡片数据校验失败: {str(ve)}'
            }), 422

        # 查找是否已存在
        record = AssetMetadataService.get_by_filename(filename)

        if record:
            record.asset_type = asset_type
            record.metadata_json = card.model_dump_json()
            record.schema_version = 'v1.1'
            arch_family = card.architecture_family.value if card.architecture_family else None
            record.architecture_family = arch_family
            if hasattr(card, 'semantic_role') and card.semantic_role:
                record.semantic_role = card.semantic_role.value if hasattr(card.semantic_role, 'value') else card.semantic_role
            record.updated_at = datetime.now(UTC)
            global_logger.info(f"✅ [AssetMetadata API] 更新资产元数据: {filename}")
        else:
            record = AssetMetadataRecord.from_metadata(asset_type, filename, card.model_dump())
            AssetMetadataService.create(record)
            global_logger.info(f"✅ [AssetMetadata API] 创建资产元数据: {filename}")

        AssetMetadataService.save()

        return jsonify({
            'success': True,
            'data': record.to_dict()
        })

    except ValueError as ve:
        AssetMetadataService.rollback()
        return jsonify({
            'success': False,
            'error': f'卡片数据校验失败: {str(ve)}'
        }), 422
    except Exception as e:
        AssetMetadataService.rollback()
        global_logger.error(f"❌ [AssetMetadata API] 创建/更新资产元数据失败: {str(e)}")
        return fail(str(e))


@bp.route('/<filename>', methods=['DELETE'])
def delete_asset_metadata(filename: str) -> Tuple[Response, int]:
    """删除资产元数据"""
    try:
        record = AssetMetadataService.get_by_filename(filename)

        if not record:
            return jsonify({
                'success': False,
                'error': f'资产未找到: {filename}'
            }), 404

        AssetMetadataService.delete(record)
        AssetMetadataService.save()

        global_logger.info(f"✅ [AssetMetadata API] 删除资产元数据: {filename}")

        return jsonify({
            'success': True,
            'message': f'资产元数据已删除: {filename}'
        })

    except Exception as e:
        AssetMetadataService.rollback()
        global_logger.error(f"❌ [AssetMetadata API] 删除资产元数据失败: {str(e)}")
        return fail(str(e))


@bp.route('/<filename>/toggle', methods=['POST'])
def toggle_asset_enabled(filename: str) -> Tuple[Response, int]:
    """切换资产启用状态"""
    try:
        record = AssetMetadataService.get_by_filename(filename)

        if not record:
            return jsonify({
                'success': False,
                'error': f'资产未找到: {filename}'
            }), 404

        record.is_enabled = not record.is_enabled
        record.updated_at = datetime.now(UTC)
        AssetMetadataService.save()

        global_logger.info(
            f"✅ [AssetMetadata API] 切换资产启用状态: {filename} -> {record.is_enabled}"
        )

        return jsonify({
            'success': True,
            'data': record.to_dict()
        })

    except Exception as e:
        AssetMetadataService.rollback()
        global_logger.error(f"❌ [AssetMetadata API] 切换资产启用状态失败: {str(e)}")
        return fail(str(e))


@bp.route('/infer', methods=['POST'])
def infer_asset_metadata() -> Tuple[Response, int]:
    """从文件名推断元数据建议 (本地正则, 不调外部 API).

    Request: {"filename": "waiIllustrious_v10.safetensors", "file_size_bytes": 2134567890}
    Response: {"data": {"architecture_family": "illustrious", ...}}
    """
    from src.services.ai.asset_metadata_inferrer import infer_all

    data = request.json or {}
    filename = data.get('filename', '').strip()
    if not filename:
        return bad_request("Missing 'filename' field")

    file_size = data.get('file_size_bytes') or None
    result = infer_all(filename, file_size)

    global_logger.info(
        f"🔍 [AssetMetadata] 推断: {filename} → "
        f"family={result['architecture_family']}, role={result['semantic_role']}, "
        f"type={result['asset_type']}"
    )

    return jsonify({"data": result})


@bp.route('/validate-compatibility', methods=['POST'])
def validate_compatibility() -> Tuple[Response, int]:
    """检查 checkpoint ↔ LoRA 架构兼容性 (硬阻断).

    Request:
        {"checkpoint": "waiIllustrious_v10.safetensors",
         "loras": ["raiden_shogun_v2.safetensors", ...]}

    Response (兼容):
        {"success": true, "data": {"compatible": true}}

    Response (不兼容):
        {"success": false, "error": "⚠️ LoRA '雷电将军 v2' (sdxl) 与当前模型 ..."}
    """
    from src.services.ai.asset_pack_resolver import AssetPackResolver, CompatibilityError

    data = request.json or {}
    checkpoint = (data.get('checkpoint') or '').strip()
    loras: list[str] = data.get('loras') or []

    if not checkpoint:
        return bad_request("Missing 'checkpoint' field")

    # 用 resolve_asset_pack 走完整校验
    try:
        AssetPackResolver.resolve_asset_pack(
            base_model=checkpoint,
            other_loras=loras if loras else None,
        )
    except CompatibilityError as e:
        global_logger.warning(f"🚫 [AssetMetadata] 兼容性校验失败: {e}")
        return jsonify({"success": False, "error": str(e)}), 422
    except Exception as e:
        global_logger.error(f"❌ [AssetMetadata] 兼容性校验异常: {e}")
        return fail(str(e))

    return jsonify({"success": True, "data": {"compatible": True}})


