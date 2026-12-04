"""
Mask generation API

POST /api/mask/generate — AI-powered mask generation using VLM bounding box + PIL drawing
"""

import asyncio
import io
import json
import os
import re
import uuid

from flask import Blueprint, request, jsonify
from src.api.api_response import ok, fail, not_found, bad_request
from PIL import Image, ImageDraw, ImageFilter

from src.core.config import Config
from src.utils.logger import global_logger

mask_bp = Blueprint('mask', __name__, url_prefix='/api/mask')

UPLOAD_SUBDIR = 'pipeline_uploads'


def _save_mask(image_bytes: bytes, ext: str = '.png') -> tuple:
    output_dir = os.path.join(Config.OUTPUT_DIR, UPLOAD_SUBDIR)
    os.makedirs(output_dir, exist_ok=True)
    filename = f"mask_{uuid.uuid4().hex[:12]}{ext}"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, 'wb') as f:
        f.write(image_bytes)
    url = f"/api/generate/image/{UPLOAD_SUBDIR}/{filename}"
    return filepath, url


def _resolve_to_local_path(source_image: str) -> str | None:
    """Try to resolve a source_image reference to a local absolute path."""
    if not source_image:
        return None
    if os.path.isfile(source_image):
        return source_image
    if source_image.startswith('/api/generate/image/'):
        relative = source_image[len('/api/generate/image/'):]
        resolved = os.path.join(Config.OUTPUT_DIR, relative)
        if os.path.isfile(resolved):
            return resolved
    return None


def _render_mask(image_w: int, image_h: int, x: int, y: int, w: int, h: int) -> bytes:
    """Draw a soft elliptical mask from bounding box coordinates."""
    mask = Image.new('L', (image_w, image_h), 0)
    draw = ImageDraw.Draw(mask)
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(image_w, int(x + w)), min(image_h, int(y + h))
    draw.ellipse([x0, y0, x1, y1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=5))
    buf = io.BytesIO()
    mask.save(buf, format='PNG')
    return buf.getvalue()


@mask_bp.route('/generate', methods=['POST', 'OPTIONS'])
def generate_mask():
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        body = request.get_json(silent=True) or {}
        source_image = (body.get('source_image') or '').strip()
        prompt = (body.get('prompt') or '').strip()

        if not source_image:
            return bad_request('缺少 source_image')
        if not prompt:
            return bad_request('缺少 prompt 描述')

        # 1. Get source image dimensions
        local_path = _resolve_to_local_path(source_image)
        if not local_path:
            return bad_request(f'无法定位图片: {source_image}')

        try:
            with Image.open(local_path) as src:
                img_w, img_h = src.size
        except Exception as e:
            return bad_request(f'无法读取图片: {str(e)}')

        # 2. Encode image for VLM
        from app.plugins.functional.visual_blueprint_system.vision_blueprint.core.image_processor import ImageProcessor

        try:
            image_b64, image_mime = ImageProcessor().encode_image(source_image)
        except ValueError as e:
            return bad_request(f'图片编码失败: {str(e)}')

        # 3. Get LLM config
        from app.plugins.functional.common.llm.llm_client import LLMClient

        try:
            llm_config = LLMClient().get_llm_config_from_db('')
        except ValueError as e:
            return fail(f'无可用 LLM 配置: {str(e)}', 503)

        # 4. Call VLM
        system_prompt = (
            "You are a precise image segmentation assistant. "
            "Analyze the image and return ONLY a JSON object with bounding box coordinates "
            "for the region matching the user's description. "
            "The image dimensions are {w}x{h}. "
            "Return format: {{\"x\": int, \"y\": int, \"width\": int, \"height\": int}}. "
            "x and y are top-left corner. width and height must be positive. "
            "Output raw JSON only, no markdown, no explanation."
        ).format(w=img_w, h=img_h)

        try:
            text, _ = asyncio.run(LLMClient().call_api(
                llm_config=llm_config,
                system_prompt=system_prompt,
                user_prompt=prompt,
                requested_max_tokens=1024,
                image_base64=image_b64,
                image_mime=image_mime,
                json_mode=True,
            ))
        except Exception as e:
            global_logger.error(f"[mask/generate] VLM call failed: {e}")
            return fail(f'VLM 调用失败: {str(e)}', 502)

        if not text:
            return fail('VLM 返回了空响应', 502)

        # 5. Parse VLM response
        # Strip markdown code fences
        cleaned = re.sub(r'```(?:json)?\s*\n?', '', text)
        cleaned = cleaned.replace('```', '').strip()

        try:
            bbox = json.loads(cleaned)
        except json.JSONDecodeError:
            global_logger.error(f"[mask/generate] VLM returned invalid JSON: {text[:500]}")
            return jsonify({"message": "error", "error": "VLM 返回了非 JSON 格式", "raw_output": text[:1000]}), 502

        x = int(bbox.get('x', -1))
        y_val = int(bbox.get('y', -1))
        width = int(bbox.get('width', -1))
        height = int(bbox.get('height', -1))

        if x < 0 or y_val < 0 or width <= 0 or height <= 0:
            global_logger.error(f"[mask/generate] Invalid bbox: {bbox}")
            return jsonify({"message": "error", "error": "VLM 返回的坐标无效", "raw_output": text[:1000]}), 502

        if (x + width) > img_w or (y_val + height) > img_h:
            global_logger.error(f"[mask/generate] bbox out of bounds: {bbox} vs {img_w}x{img_h}")
            return jsonify({
                'success': False,
                'error': f'VLM 返回的坐标超出图片范围 ({img_w}x{img_h})',
                'raw_output': text[:1000],
            }), 400

        # 6. Render mask
        try:
            mask_bytes = _render_mask(img_w, img_h, x, y_val, width, height)
        except Exception as e:
            global_logger.error(f"[mask/generate] PIL render failed: {e}")
            return fail('遮罩渲染失败')

        # 7. Save
        filepath, url = _save_mask(mask_bytes)
        global_logger.info(
            f"[mask/generate] 生成遮罩 | bbox=({x},{y_val},{width},{height}) "
            f"img={img_w}x{img_h} | path={filepath}"
        )

        return jsonify({
            'success': True,
            'data': {
                'path': filepath,
                'url': url,
                'size': len(mask_bytes),
                'bbox': {'x': x, 'y': y_val, 'width': width, 'height': height},
            }
        }), 200

    except Exception as e:
        global_logger.error(f"[mask/generate] 未知错误: {e}", exc_info=True)
        return fail(str(e))
