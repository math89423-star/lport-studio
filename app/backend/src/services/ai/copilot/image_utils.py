"""图片 URL 构建工具: 签名 token + base64 fallback — 从 chat_service.py 提取。

职责:
- HMAC-SHA256 签名 token 生成与验证
- 图片 URL 构建 (HTTP 签名 URL 优先, base64 data URI fallback)
- 超过 10MB 的图片跳过 base64 传输

依赖: src.core.config.Config + src.utils.logger.global_logger (无同包依赖)
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time as _time
from typing import Optional

from src.utils.logger import global_logger

# ── 图片 MIME 类型映射 ──
_IMAGE_MIME_MAP: dict[str, str] = {
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.webp': 'image/webp', '.gif': 'image/gif', '.bmp': 'image/bmp',
}

_MAX_IMAGE_BYTES: int = 10 * 1024 * 1024  # 10MB 上限 (base64 编码后 ~13MB)
_SIGNED_URL_TTL: int = 300  # 签名 URL 有效期 5 分钟

# 首次 base64 fallback 时 warn 一次 (避免每条消息刷屏)
_base64_warned: bool = False

# VLM 图片预处理: 长边最大像素 (保留角色外观细节: 发饰/瞳色/服装纹样)
_VLM_MAX_DIM: int = 1500
_VLM_JPEG_QUALITY: int = 85


def _resize_for_vlm(storage_path: str) -> str:
    """将图片缩放到适合 VLM 识别的尺寸, 返回 (可能已缩放) 的文件路径。

    缩放策略:
    - 长边 > _VLM_MAX_DIM → 等比缩放到 _VLM_MAX_DIM, JPEG 质量 85
    - 已小于阈值 → 返回原路径
    - PIL 不可用 / 非图片 / 缩放失败 → 返回原路径 (不阻断 VLM)

    缩放后的文件保存在原文件旁: {original}_vlm.jpg
    后续请求复用已缩放文件。
    """
    import os as _os

    # 已缩放副本存在 → 直接复用
    resized_path = f"{storage_path}_vlm.jpg"
    if _os.path.exists(resized_path):
        # 检查是否过期 (>1h), 过期则重建 (原图可能已更新)
        age_s = _time.time() - _os.path.getmtime(resized_path)
        if age_s < 3600:
            return resized_path
        # 过期 → 删除旧副本, 重新缩放
        try:
            _os.remove(resized_path)
        except OSError:
            pass

    # 检查原图尺寸, 决定是否需要缩放
    try:
        from PIL import Image
    except ImportError:
        global_logger.warning("PIL 不可用, 跳过 VLM 图片缩放")
        return storage_path

    try:
        with Image.open(storage_path) as img:
            w, h = img.size
            max_dim = max(w, h)
            if max_dim <= _VLM_MAX_DIM:
                return storage_path  # 已足够小

            # 等比缩放
            ratio = _VLM_MAX_DIM / max_dim
            new_w, new_h = int(w * ratio), int(h * ratio)
            # 用 LANCZOS 重采样 (Pillow ≥10: LANCZOS)
            resized = img.resize((new_w, new_h), Image.LANCZOS)
            # 转 RGB (RGBA/P 模式转 JPEG 需要)
            if resized.mode in ('RGBA', 'P', 'LA'):
                resized = resized.convert('RGB')
            resized.save(resized_path, 'JPEG', quality=_VLM_JPEG_QUALITY)

        orig_size = _os.path.getsize(storage_path)
        new_size = _os.path.getsize(resized_path)
        global_logger.info(
            f"📐 [VLM] 图片缩放: {w}x{h} → {new_w}x{new_h} | "
            f"{orig_size/1024:.0f}KB → {new_size/1024:.0f}KB"
        )
        return resized_path
    except Exception as e:
        global_logger.warning(f"VLM 图片缩放失败 ({storage_path}): {e}, 使用原图")
        return storage_path


def cleanup_vlm_resized(storage_path: str) -> None:
    """删除 VLM 缩放缓存文件 (VLM 调用完成后调用, 释放磁盘).

    仅删除 _vlm.jpg 副本, 不影响原文件.
    """
    import os as _os

    resized_path = f"{storage_path}_vlm.jpg"
    if _os.path.exists(resized_path):
        try:
            _os.remove(resized_path)
        except OSError as e:
            global_logger.debug(f"清理 VLM 缓存文件失败: {resized_path}: {e}")


def generate_signed_token(filename: str, expires: int) -> str:
    """生成图片访问签名: HMAC-SHA256(filename:expires, SECRET_KEY)。"""
    from src.core.config import Config
    payload = f"{filename}:{expires}".encode('utf-8')
    key = Config.SECRET_KEY.encode('utf-8')
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def validate_signed_token(filename: str, token: str, expires_str: str) -> bool:
    """验证签名 token: 检查时效 + HMAC 一致性。"""
    try:
        expires = int(expires_str)
    except (ValueError, TypeError):
        return False
    if _time.time() > expires:
        return False
    expected = generate_signed_token(filename, expires)
    return hmac.compare_digest(expected, token)


def build_image_url(storage_path: str, *, force_inline: bool = False) -> Optional[str]:
    """构建供 LLM API 回读的图片 URL。

    优先级:
    1. PUBLIC_BASE_URL 已配置且未强制 inline → 签名+时效 HTTP URL
       e.g. https://my-domain.com/api/generate/image/copilot_uploads/abc.png?token=...&expires=...
       签名防裸公开, 5分钟过期。LLM API HTTP fetch, 零 base64 开销。
    2. 未配置 (dev) 或 force_inline=True → base64 data URI fallback

    force_inline 用于内网/本地部署：PUBLIC_BASE_URL 可能是不可达的占位域名，
    此时 HTTP URL 会让 VLM 上游取图失败，必须直接用 base64 随请求发送。

    超过 10MB 的图片跳过 base64 编码。
    """
    import base64 as _base64
    from src.core.config import Config

    if not os.path.exists(storage_path):
        global_logger.warning(f"图片文件不存在: {storage_path}")
        return None

    # ── VLM 预处理: 缩放长边至 {_VLM_MAX_DIM}px (保留外观细节) ──
    vlm_path = _resize_for_vlm(storage_path)

    # ── 优先: 签名 HTTP URL (生产模式) ──
    public_base = Config.PUBLIC_BASE_URL
    if public_base and not force_inline:
        fname = os.path.basename(vlm_path)
        rel_path = f"copilot_uploads/{fname}"
        expires = int(_time.time()) + _SIGNED_URL_TTL
        token = generate_signed_token(rel_path, expires)
        return f"{public_base}/api/generate/image/{rel_path}?token={token}&expires={expires}"

    # ── Fallback: base64 data URI (dev 模式) ──
    global _base64_warned
    if not _base64_warned:
        global_logger.warning(
            "⚠️ PUBLIC_BASE_URL 未配置 — 图片将以 base64 传给 LLM (dev 模式)。"
            "生产环境请设置 PUBLIC_BASE_URL=https://your-domain.com 启用签名 HTTP URL。"
        )
        _base64_warned = True

    file_size = os.path.getsize(vlm_path)
    if file_size > _MAX_IMAGE_BYTES:
        global_logger.warning(
            f"图片过大 ({file_size / 1024 / 1024:.1f}MB > 10MB), 跳过 base64 传输: {vlm_path}"
        )
        return None

    try:
        with open(vlm_path, 'rb') as f:
            img_bytes = f.read()
        ext = os.path.splitext(vlm_path)[1].lower()
        mime = _IMAGE_MIME_MAP.get(ext, 'image/png')
        b64 = _base64.b64encode(img_bytes).decode('ascii')
        return f"data:{mime};base64,{b64}"
    except Exception as e:
        global_logger.warning(f"加载图片失败: {storage_path}: {e}")
        return None
