"""Anima 外部词典静态资源 API

提供 Anima-Style-Explorer 第三方数据文件的访问端点。
所有资源均为外部词典，非 L-Port 官方数据。
"""

import os
from flask import Blueprint, send_file, jsonify, current_app

anima_assets_bp = Blueprint('anima_assets', __name__)

# 资源根目录
_ASSETS_DIR = os.path.join(
    os.path.dirname(__file__), '..', '..', '..', '..',
    'plugins', 'functional', 'visual_blueprint_system',
    'anima_family', 'assets'
)


def _resolve(path: str) -> str:
    """解析 assets 目录下的文件路径"""
    return os.path.normpath(os.path.join(_ASSETS_DIR, path))


@anima_assets_bp.route('/anima/artist-index', methods=['GET'])
def serve_artist_index_gzip():
    """提供 Anima 画师索引 gzip 文件（40,600 条）

    前端通过浏览器 DecompressionStream 解压。
    """
    gz_path = _resolve('anima_artist_index.json.gz')
    if not os.path.isfile(gz_path):
        return jsonify({"error": "artist index gzip not found", "path": gz_path}), 404

    return send_file(
        gz_path,
        mimetype='application/gzip',
        as_attachment=False,
        conditional=True,  # 支持 ETag / 304
        max_age=3600,       # 浏览器缓存 1 小时
    )


@anima_assets_bp.route('/anima/artist-manifest', methods=['GET'])
def serve_artist_manifest():
    """提供 Anima 画师索引 manifest"""
    import json
    manifest_path = _resolve('anima_artist_manifest.json')
    if not os.path.isfile(manifest_path):
        return jsonify({"error": "manifest not found"}), 404

    with open(manifest_path, 'r', encoding='utf-8') as f:
        return jsonify(json.load(f))
