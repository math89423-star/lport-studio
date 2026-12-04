"""模型封面写入 L-Port 资产缩略图目录。

前端 ModelCard 通过 ``/api/assets/metadata/thumbnails/<model_filename>`` 读取缩略图，
文件实际存放在 ``Config.INSTANCE_DIR/thumbnails/<model_filename>.png``。本服务
把模型目录里已有的封面图规范化成 PNG 并写入该位置，完成“模型卡片封面”的
真正绑定；不再只把图片复制到模型目录。
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

from PIL import Image

from src.core.config import Config
from src.services.steward.file_service import StewardFileService
from src.utils.logger import global_logger

_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
_MODEL_EXTENSIONS = {'.safetensors', '.ckpt', '.pt', '.pth', '.bin', '.onnx', '.sft', '.gguf'}


class StewardAssetCoverService:
    @staticmethod
    def _find_model(filename: str) -> str:
        name = os.path.basename(str(filename or '').strip().replace('\\', '/'))
        if not name or not name.lower().endswith(tuple(_MODEL_EXTENSIONS)):
            raise ValueError(f'不是模型权重文件名: {filename}')
        root = os.path.realpath(Config.STEWARD_MODEL_ROOT)
        matches: list[str] = []
        for current, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if not d.startswith('.') and not os.path.islink(os.path.join(current, d))]
            if name in files:
                candidate = os.path.join(current, name)
                if os.path.isfile(candidate) and not os.path.islink(candidate):
                    matches.append(candidate)
        if not matches:
            raise ValueError(f'模型文件未找到: {name}')
        if len(matches) > 1:
            raise ValueError(f'模型文件名不唯一，请用更精确的文件名: {name}')
        return matches[0]

    @staticmethod
    def set_cover(model_filename: str, image_path: str) -> dict[str, Any]:
        model_path = StewardAssetCoverService._find_model(model_filename)
        image_name = os.path.basename(str(image_path or '').strip().replace('\\', '/'))
        if not image_name or os.path.splitext(image_name)[1].lower() not in _IMAGE_EXTENSIONS:
            raise ValueError(f'封面必须是图片文件: {image_path}')

        # 封面图通常放在模型目录；也允许从 instance/uploads 读取。
        source = None
        last_error: Exception | None = None
        for root in ('models', 'uploads', 'instance', 'workspace'):
            try:
                _, _, candidate = StewardFileService._resolve(root, image_path)
                if os.path.isfile(candidate):
                    source = candidate
                    break
            except ValueError as exc:
                last_error = exc
        if source is None:
            raise ValueError(f'封面图未找到: {image_path}') from last_error

        thumb_root = os.path.join(Config.INSTANCE_DIR, 'thumbnails')
        os.makedirs(thumb_root, exist_ok=True)
        target = os.path.join(thumb_root, os.path.basename(model_path) + '.png')
        with Image.open(source) as image:
            if image.mode not in ('RGB', 'RGBA'):
                image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
            image.save(target, format='PNG', optimize=True)

        url = f'/api/assets/metadata/thumbnails/{quote(os.path.basename(model_path))}'
        global_logger.info(f'🖼️ [Steward:cover] 已绑定模型封面: {os.path.basename(model_path)}')
        return {
            'model_filename': os.path.basename(model_path),
            'model_path': StewardFileService._relative(os.path.realpath(Config.STEWARD_MODEL_ROOT), model_path),
            'thumbnail_path': target,
            'thumbnail_url': url,
            'size_bytes': os.path.getsize(target),
        }
