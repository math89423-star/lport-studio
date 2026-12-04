# backend/app/services/media/image_service.py
# 功能描述：
# 图片的后期处理、格式转换、保存逻辑

import os
import uuid
from src.core.config import Config

class ImageService:
    @staticmethod
    def save_image_bytes(image_bytes, prefix="gen", subdirectory=None):
        """将二进制图片数据保存到本地，返回相对路径"""
        filename = f"{prefix}_{uuid.uuid4().hex[:8]}.png"
        output_dir = Config.OUTPUT_DIR
        if subdirectory:
            output_dir = os.path.join(output_dir, subdirectory)
        os.makedirs(output_dir, exist_ok=True)
        filepath = os.path.join(output_dir, filename)

        with open(filepath, 'wb') as f:
            f.write(image_bytes)

        if subdirectory:
            return f"/api/generate/image/{subdirectory}/{filename}"
        return f"/api/generate/image/{filename}"