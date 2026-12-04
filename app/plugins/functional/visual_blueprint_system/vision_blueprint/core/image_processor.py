"""
Vision Blueprint 插件图片处理模块

负责图片编码、压缩、格式转换。
"""

import base64
from io import BytesIO
from pathlib import Path
from typing import Any, Tuple

import httpx
from PIL import Image


class ImageProcessor:
    """图片处理器，负责图片编码和可选的压缩。"""

    MAX_PAYLOAD_BYTES = 5 * 1024 * 1024  # 5MB（CDN/代理安全上限）
    MAX_DIM = 3200  # 长边最大像素（超过才缩小）
    MIN_DIM = 1600  # 长边最低像素（不再继续缩小）
    MIN_QUALITY = 70  # JPEG 质量下限
    QUALITY_STEP = 5  # 质量递减步长

    @staticmethod
    def _to_rgb(im: Image.Image) -> Image.Image:
        """将图片转为 RGB，透明背景填白。"""
        if im.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            return bg
        if im.mode == "P":
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            return bg
        if im.mode != "RGB":
            return im.convert("RGB")
        return im

    @staticmethod
    def _encode_jpeg(im: Image.Image, quality: int) -> bytes:
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()

    def normalize_image_payload(
        self, raw: bytes, mime: str, enable_resize: bool = False,
        force_resize_max_dim: int | None = None,
    ) -> Tuple[bytes, str]:
        """
        可选的图片压缩处理（按比例，保证不过度压缩）。

        策略：先降 JPEG 质量 → 不够再缩尺寸 → 目标刚好压到 5MB 以下。

        Args:
            raw: 原始图片字节
            mime: MIME 类型
            enable_resize: 是否启用压缩（默认 False，保证输入质量）
            force_resize_max_dim: 强制缩到此长边像素（Ollama 等本地模型用）

        Returns:
            (处理后的字节, MIME 类型)
        """
        # 强制压缩模式（Ollama 等本地 provider）：直接缩到目标尺寸
        if force_resize_max_dim is not None:
            try:
                with Image.open(BytesIO(raw)) as im:
                    im.load()
                    im = self._to_rgb(im)
                    w, h = im.size
                    long_edge = max(w, h)
                    if long_edge > force_resize_max_dim:
                        ratio = force_resize_max_dim / long_edge
                        im = im.resize(
                            (max(1, int(w * ratio)), max(1, int(h * ratio))),
                            Image.LANCZOS,
                        )
                    return self._encode_jpeg(im, 85), "image/jpeg"
            except Exception:
                return raw, mime

        if not enable_resize:
            return raw, mime

        try:
            with Image.open(BytesIO(raw)) as probe:
                w, h = probe.size
        except Exception:
            return raw, mime

        long_edge = max(w, h)

        # 已在安全限制内，不动
        if len(raw) <= self.MAX_PAYLOAD_BYTES and long_edge <= self.MAX_DIM:
            return raw, mime

        with Image.open(BytesIO(raw)) as im:
            im.load()
            im = self._to_rgb(im)

            # 策略：优先保持尺寸，先降质量；质量不够再等比缩尺寸
            # 第一轮：不缩尺寸，纯 JPEG 质量压缩
            quality = 92
            while quality >= self.MIN_QUALITY:
                data = self._encode_jpeg(im, quality)
                if len(data) <= self.MAX_PAYLOAD_BYTES:
                    return data, "image/jpeg"
                quality -= self.QUALITY_STEP

            # 第二轮：质量已触底，逐步等比缩尺寸（每次 -10%）
            while long_edge > self.MIN_DIM:
                long_edge = max(1, int(long_edge * 0.9))
                if long_edge < self.MIN_DIM:
                    long_edge = self.MIN_DIM
                ratio = long_edge / max(im.size)
                im = im.resize(
                    (max(1, int(im.width * ratio)), max(1, int(im.height * ratio))),
                    Image.LANCZOS,
                )

                # 缩小后用中高质量尝试
                for q in (85, self.MIN_QUALITY):
                    data = self._encode_jpeg(im, q)
                    if len(data) <= self.MAX_PAYLOAD_BYTES:
                        return data, "image/jpeg"

            # 兜底：MIN_DIM + MIN_QUALITY
            return self._encode_jpeg(im, self.MIN_QUALITY), "image/jpeg"

    def encode_image(
        self, image_path: Any, enable_resize: bool = False,
        force_resize_max_dim: int | None = None,
    ) -> Tuple[str, str]:
        """
        将图片编码为 base64，返回 (base64, mime_type)。

        支持：
        - dict: {dataUrl, path, url, type, ...}（path 优先于 url，避免 web URL 被当本地路径）
        - data:image/...;base64,<base64>
        - http(s):// 远程地址
        - /api/generate/image/... 同源 URL → 自动解析为本地文件
        - 本地路径

        Args:
            image_path: 图片路径或对象
            enable_resize: 是否启用图片压缩（默认 False）
            force_resize_max_dim: 强制缩到此长边像素（Ollama 等本地模型用）

        Returns:
            (base64编码, MIME类型)
        """
        mime = "image/jpeg"

        if isinstance(image_path, dict):
            dict_type = image_path.get("type")
            if isinstance(dict_type, str) and dict_type.startswith("image/"):
                mime = dict_type
            image_path = (
                image_path.get("dataUrl")
                or image_path.get("path")
                or image_path.get("url")
                or ""
            )

        if not isinstance(image_path, str) or not image_path:
            raise ValueError(f"无效的 image_path 输入：{type(image_path).__name__}")

        if image_path.startswith("data:"):
            comma = image_path.find(",")
            if comma == -1:
                raise ValueError("无效的 data URL 格式")
            header = image_path[5:comma]
            head_parts = header.split(";", 1)
            if head_parts[0].startswith("image/"):
                mime = head_parts[0]
            payload = image_path[comma + 1 :]
            if ";base64" in header:
                raw = base64.b64decode(payload)
            else:
                import urllib.parse

                raw = urllib.parse.unquote_to_bytes(payload)
        elif image_path.startswith(("http://", "https://")):
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                resp = client.get(image_path)
                resp.raise_for_status()
                ct = resp.headers.get("content-type", "").split(";")[0].strip()
                if ct.startswith("image/"):
                    mime = ct
                raw = resp.content
        elif image_path.startswith("/api/generate/image/"):
            relative = image_path[len("/api/generate/image/"):]
            resolved = Path.cwd() / "data" / "outputs" / relative
            ext = resolved.suffix.lower().lstrip(".")
            if ext in ("png", "gif", "webp", "bmp"):
                mime = f"image/{ext}"
            elif ext in ("jpg", "jpeg"):
                mime = "image/jpeg"
            with open(resolved, "rb") as image_file:
                raw = image_file.read()
        else:
            ext = Path(image_path).suffix.lower().lstrip(".")
            if ext in ("png", "gif", "webp", "bmp"):
                mime = f"image/{ext}"
            elif ext in ("jpg", "jpeg"):
                mime = "image/jpeg"
            with open(image_path, "rb") as image_file:
                raw = image_file.read()

        raw, mime = self.normalize_image_payload(raw, mime, enable_resize, force_resize_max_dim)
        return base64.b64encode(raw).decode("utf-8"), mime
