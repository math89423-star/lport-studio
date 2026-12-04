"""
NovelAI Provider

对接 NovelAI 图像 API（POST https://image.novelai.net/ai/generate-image）。
- 文生图：action=generate
- 图生图：action=img2img（需 V4 系模型，附 image/strength/noise）

请求体组装参照已验证的官方接口约定：
  POST /ai/generate-image（build_generate_payload / generate_images / generate_img2img）

返回为 zip 包，需解出 png 列表。
"""

import base64
import io
import json
import random
import time
import zipfile
from typing import Any, Dict, List

from src.core.novelai_char_prompts import (
    build_char_caption_blocks,
    build_character_prompts_field,
    strip_solo,
)
from src.infrastructure.adapters.engine.base_provider import BaseCloudProvider
from src.infrastructure.http import CloudEngineError, ErrorCode
from src.infrastructure.http.client import create_sync_client
from src.utils.logger import global_logger

BASE_IMAGE = "https://image.novelai.net"
# 浏览器型 UA：Cloudflare Error 1010 会按 UA 拦非浏览器客户端（403）
_BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) L-Port-Comfy/1.0"

VALID_SIZES = frozenset({
    "832x1216", "1216x832", "1024x1024", "512x768", "768x512",
})

VALID_SAMPLERS = frozenset({
    "k_euler_ancestral", "k_euler", "k_lms", "k_heun",
    "k_dpmpp_2m", "k_dpmpp_2m_sde", "k_dpmpp_2s_ancestral",
    "k_dpmpp_sde", "k_dpm_2", "k_dpm_2_ancestral", "ddim",
})

# 0 Anlas 红线：全模型含 V5，steps 上限 28
MAX_STEPS = 28

DEFAULT_UC = (
    "blurry, lowres, upscaled, artistic error, film grain, scan artifacts, "
    "jpeg artifacts, logo, bad anatomy, worst quality"
)


def _quality_prompt(prompt: str, model: str) -> str:
    m = (model or "").lower()
    if "diffusion-5" in m or "diffusion-4-5" in m or "diffusion-4" in m:
        curated = "curated" in m
        if "diffusion-4-5" in m or "diffusion-5" in m:
            if curated:
                return f"{prompt}, very aesthetic, location, masterpiece, no text, -0.8::feet::, rating:general"
            return f"{prompt}, location, very aesthetic, masterpiece, no text"
        if curated:
            return f"{prompt}, rating:general, best quality, very aesthetic, absurdres"
        return f"{prompt}, no text, best quality, very aesthetic, absurdres"
    if "diffusion-3" in m:
        return f"{prompt}, best quality, amazing quality, very aesthetic, absurdres"
    return f"{prompt}, best quality, very aesthetic, absurdres"


def _is_v4_family(model: str) -> bool:
    m = (model or "").lower()
    return ("diffusion-4" in m) or ("diffusion-5" in m)


def supports_vibes(model: str) -> bool:
    # 参考图仅 V4/V4.5 可用（4.5 归属 V4 家族；V5 实测拒收）
    return "diffusion-4" in str(model or "").lower()


def _parse_size(size: str) -> tuple:
    s = (size or "").strip().lower().replace(" ", "")
    if s not in VALID_SIZES:
        raise CloudEngineError(
            provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
            message=f"size 非法: {size}，可选 {sorted(VALID_SIZES)}",
        )
    w, _, h = s.partition("x")
    return int(w), int(h)


def _unzip_images(raw: bytes) -> List[bytes]:
    if not raw:
        raise CloudEngineError(
            provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
            message="NovelAI 返回空响应",
        )
    # JSON 形态：请求带 Accept: application/json 时，NAI 不回 zip，而是回
    # {"images":[{"image":"<base64 png>"}]}。不解开就会把 JSON 字节当图片落盘（下游全崩）。
    if raw[:1] in (b"{", b"["):
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = None
        if isinstance(data, dict):
            out: List[bytes] = []
            for item in data.get("images") or []:
                b64 = item.get("image") if isinstance(item, dict) else None
                if not b64:
                    continue
                try:
                    out.append(base64.b64decode(b64))
                except Exception:
                    continue
            if out:
                return out
        raise CloudEngineError(
            provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
            message="NovelAI 返回 JSON 但没有可解析的 images 字段",
            raw_detail=raw[:200].decode("utf-8", errors="replace"),
        )
    if len(raw) >= 2 and raw[0] == 0x50 and raw[1] == 0x4B:
        out = []
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for name in zf.namelist():
                if name.lower().endswith((".png", ".webp", ".jpg", ".jpeg")):
                    out.append(zf.read(name))
        if out:
            return out
    if len(raw) >= 8 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        return [raw]
    return [raw]


class NovelAIProvider(BaseCloudProvider):
    """NovelAI 云端 Provider"""

    def ping(self, config: Any) -> Dict[str, Any]:
        return {
            "status": "online",
            "queue_depth": 0,
            "vram_total_mb": 0,
            "vram_free_mb": 0,
            "gpu_name": "NovelAI API",
            "temperature": 0,
        }

    def _encode_vibe(self, api_key: str, base_url: str, image_bytes: bytes,
                       model: str, timeout: int) -> bytes:
        # POST /ai/encode-vibe（V4 家族模型字符串），每张新图扣 2 Anlas
        body = {
            "image": base64.b64encode(image_bytes).decode("ascii"),
            "informationExtracted": 1.0,
            "model": model if supports_vibes(model) else "nai-diffusion-4-5-full",
        }
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            # Cloudflare 按 UA 拦截非浏览器客户端（Error 1010 → 403）；
            # httpx 默认 UA 会被拦。与 opencode 网关同一口径（llm_client 也带浏览器 UA）。
            "User-Agent": _BROWSER_UA,
        }
        with create_sync_client(read_timeout=timeout, write_timeout=60.0) as client:
            try:
                resp = client.post(f"{base_url}/ai/encode-vibe", headers=headers, json=body)
            except Exception as e:
                raise CloudEngineError(
                    provider="NovelAIProvider", code=ErrorCode.NETWORK_ERROR,
                    message=f"Vibe 编码请求失败: {e}", raw_detail=str(e),
                ) from e
        if not 200 <= resp.status_code < 300:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message=f"Vibe 编码失败 HTTP {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )
        if not resp.content:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message="Vibe 编码返回空结果",
            )
        return resp.content

    def execute(self, payload: Dict[str, Any], config: Any,
                timeout: int = 120, get_all: bool = False) -> Any:
        images = payload.pop("_images", None) or []
        payload.pop("_mask", None)

        api_key = getattr(config, "api_key", "")
        base_url = (getattr(config, "base_url", "") or "").rstrip("/")
        if "novelai.net" not in base_url:
            base_url = BASE_IMAGE

        prompt = (payload.get("prompt") or "").strip()
        if not prompt:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message="Missing prompt",
            )
        model = (payload.get("model") or getattr(config, "model_name", "")
                 or "nai-diffusion-4-5-full").strip()
        size = payload.get("size") or "832x1216"
        w, h = _parse_size(size)
        # 0 Anlas 红线：全模型 steps 1-28
        max_steps = MAX_STEPS
        steps = int(payload.get("steps") or 23)
        if not 1 <= steps <= max_steps:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message=f"steps 要求 1-{max_steps}，got {steps}",
            )
        scale = float(payload.get("scale") or 5.0)
        sampler = (payload.get("sampler") or "k_euler_ancestral").strip()
        if sampler not in VALID_SAMPLERS:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message=f"sampler 非法: {sampler}",
            )
        seed = int(payload.get("seed") or 0)
        if seed == 0:
            seed = random.randint(1, 0xFFFFFFFF - 1)
        uc_text = payload.get("negative_prompt")
        if uc_text is None:
            uc_text = payload.get("uc") or DEFAULT_UC
        full_prompt = _quality_prompt(prompt, model)

        # ── 分角色提示词（NovelAI V4+ Multi-Character Prompting）────────────
        # character_prompts + base_prompt **成对**才生效：只有角色块没有 base 时
        # 无法把角色 tag 从主提示词里摘干净，硬拼会造成重复污染 → 退回扁平模式。
        char_prompts = payload.get("character_prompts") or []
        base_prompt = str(payload.get("base_prompt") or "").strip()
        char_blocks: List[Dict[str, Any]] = []
        neg_char_blocks: List[Dict[str, Any]] = []
        use_coords = False
        if char_prompts and base_prompt:
            char_blocks, neg_char_blocks, use_coords, _chars = build_char_caption_blocks(
                char_prompts, model
            )
            if len(char_blocks) > 1:
                base_prompt = strip_solo(base_prompt)
            full_prompt = _quality_prompt(base_prompt, model)
        elif char_prompts:
            global_logger.warning(
                "[NovelAIProvider] 只有 character_prompts 没有 base_prompt，退回扁平模式（避免角色 tag 重复污染）"
            )

        params: Dict[str, Any] = {
            "width": w, "height": h, "steps": steps, "scale": scale,
            "sampler": sampler, "n_samples": 1, "seed": seed,
            "negative_prompt": uc_text, "uc": uc_text,
            "sm": False, "sm_dyn": False, "dynamic_thresholding": False,
            "skip_cfg_above_sigma": None, "qualityToggle": True,
            "ucPreset": 4, "cfg_rescale": 0, "noise_schedule": "karras",
            "params_version": 3, "legacy": False, "legacy_uc": False,
            "normalize_reference_strength_multiple": True,
            "prefer_brownian": True, "add_original_image": True,
            "autoSmea": False, "controlnet_strength": 1,
            "deliberate_euler_ancestral_bug": False,
            "inpaintImg2ImgStrength": 1, "use_coords": False,
        }
        if _is_v4_family(model):
            params["v4_prompt"] = {
                "caption": {"base_caption": full_prompt, "char_captions": char_blocks},
                "use_coords": use_coords, "use_order": True,
            }
            params["v4_negative_prompt"] = {
                "caption": {"base_caption": uc_text, "char_captions": neg_char_blocks},
            }
            params["characterPrompts"] = (
                build_character_prompts_field(char_prompts, model) if char_blocks else []
            )
            if use_coords:
                params["use_coords"] = True

        action = "generate"
        # 垫图 vs 参考图的区分：img2img 模板带 strength 参数；纯文生图模板没有。
        # 前者 images[0]=垫图、images[1:]=Vibe 参考；后者 images 全是 Vibe 参考。
        is_img2img = payload.get("strength") is not None
        if is_img2img:
            if not images:
                raise CloudEngineError(
                    provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                    message="以图生图缺少垫图",
                )
            if not _is_v4_family(model):
                raise CloudEngineError(
                    provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                    message=f"模型 {model} 不支持以图生图，请换 V4/V4.5/V5 模型",
                )
            strength = max(0.05, min(0.95, float(payload.get("strength") or 0.5)))
            params["image"] = base64.b64encode(images[0]).decode("ascii")
            params["strength"] = strength
            params["noise"] = strength
            action = "img2img"
            vibe_raw = images[1:4]
        else:
            vibe_raw = images[:4]

        # Vibe Transfer（4.5 归属 V4 家族，支持；V5 暂不支持）
        # 编码走 /ai/encode-vibe，每张新图扣 2 Anlas（用户主动上传才触发）
        if vibe_raw:
            if not supports_vibes(model):
                raise CloudEngineError(
                    provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                    message=f"模型 {model} 不支持参考图，请换 V4/V4.5 模型或去掉参考图",
                )
            encoded = [self._encode_vibe(api_key, base_url, raw, model, timeout) for raw in vibe_raw]
            params["reference_image_multiple"] = [
                base64.b64encode(v).decode("ascii") for v in encoded
            ]
            n = len(encoded)
            params["reference_strength_multiple"] = [round(1.0 / n, 4)] * n
            params["reference_information_extracted_multiple"] = [1.0] * n

        body = {"input": full_prompt, "model": model, "action": action, "parameters": params}
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            # Cloudflare 按 UA 拦截非浏览器客户端（Error 1010 → 403）；
            # httpx 默认 UA 会被拦。与 opencode 网关同一口径（llm_client 也带浏览器 UA）。
            "User-Agent": _BROWSER_UA,
        }

        _t0 = time.time()
        global_logger.info(
            "[NovelAIProvider] 请求开始 | model=%s size=%sx%s steps=%s action=%s timeout=%ds",
            model, w, h, steps, action, timeout,
        )
        with create_sync_client(read_timeout=timeout, write_timeout=60.0) as client:
            try:
                resp = client.post(f"{base_url}/ai/generate-image", headers=headers, json=body)
            except Exception as e:
                raise CloudEngineError(
                    provider="NovelAIProvider", code=ErrorCode.NETWORK_ERROR,
                    message=f"NovelAI 请求失败: {e}", raw_detail=str(e),
                ) from e
        _elapsed = time.time() - _t0
        global_logger.info("[NovelAIProvider] 请求完成 | elapsed=%.1fs status=%s", _elapsed, resp.status_code)

        if resp.status_code in (401, 403):
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.AUTH_FAILED,
                message=f"NovelAI 鉴权失败 ({resp.status_code})：Token 无效或过期",
                status_code=resp.status_code, raw_detail=resp.text[:300],
            )
        if resp.status_code == 429:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.RATE_LIMITED,
                message="NovelAI 限流 429", status_code=429,
                raw_detail=resp.text[:300],
            )
        if not 200 <= resp.status_code < 300:
            raise CloudEngineError(
                provider="NovelAIProvider", code=ErrorCode.BAD_RESPONSE,
                message=f"NovelAI HTTP {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
            )

        files = _unzip_images(resp.content)
        if get_all:
            return files
        return files[0]
