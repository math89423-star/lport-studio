"""
管线 API (DDD 架构)

提供管线执行和插件列表查询接口
"""

import asyncio
import base64
import os
import re
import threading
import uuid

from flask import Blueprint, current_app, request, jsonify

from src.api.api_response import ok, fail, not_found, bad_request
from src.application.plugin.execute_pipeline_use_case import ExecutePipelineUseCase
from src.application.plugin.list_plugins_use_case import ListPluginsUseCase
from src.core.config import Config
from src.infrastructure.persistence.repositories.plugin_repository_impl import InMemoryPluginRepository
from src.infrastructure.persistence.repositories.execution_repository import ExecutionRepository
from src.infrastructure.plugin_loader import set_plugin_repository, get_plugin_repository  # noqa: F401 — re-export
from src.models.execution_models import WorkflowRunStatus
from src.utils.logger import global_logger

pipeline_bp = Blueprint('pipeline', __name__, url_prefix='/api/pipeline')

# 依赖注入容器（简化版）
_plugin_repository = InMemoryPluginRepository()
set_plugin_repository(_plugin_repository)  # 注册到 infrastructure 层供全局访问
_exec_repo = ExecutionRepository()
_execute_pipeline_use_case = ExecutePipelineUseCase(_plugin_repository, _exec_repo)
_list_plugins_use_case = ListPluginsUseCase(_plugin_repository)

UPLOAD_SUBDIR = 'pipeline_uploads'
ALLOWED_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp'}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB

_MIME_TO_EXT = {
    'image/png': '.png',
    'image/jpeg': '.jpg',
    'image/jpg': '.jpg',
    'image/webp': '.webp',
    'image/gif': '.gif',
    'image/bmp': '.bmp',
}


def get_execute_pipeline_use_case():
    """获取执行管线用例"""
    return _execute_pipeline_use_case


def get_list_plugins_use_case():
    """获取列出插件用例"""
    return _list_plugins_use_case


@pipeline_bp.route('/execute', methods=['POST'])
def execute_pipeline():
    """
    执行管线（提交即返回 run_id，后台执行，前端轮询节点状态）

    Body:
    {
      "nodes": [...], "edges": [...], "context": {"session_id": "..."},
      "validate": false   # 可选：单节点编排时跳过图级校验（默认 true）
    }
    """
    data = request.json or {}

    nodes = data.get('nodes', [])
    edges = data.get('edges', [])
    context = data.get('context', {})
    # 单节点编排（跨仓跑发散/翻译链）没有 output/side_effect 节点，
    # 图级校验会直接拒；此时传 validate=false 跳过校验（单节点编排口径）。
    validate = bool(data.get('validate', True))

    global_logger.info(f"[API] 收到管线执行请求 | nodes={len(nodes)}, edges={len(edges)}")

    try:
        use_case = get_execute_pipeline_use_case()
        prepared = asyncio.run(use_case.prepare(nodes, edges, context, validate=validate))
        run_id = prepared['run_id']

        app = current_app._get_current_object()
        prepared['_flask_app'] = app

        def _run_in_background():
            with app.app_context():
                try:
                    asyncio.run(use_case.execute_nodes(prepared))
                except Exception as exc:
                    global_logger.error(
                        f"❌ [API] 管线后台执行崩溃 run_id={run_id}: {exc}", exc_info=True
                    )
                    try:
                        _exec_repo.transition_run_status(run_id, WorkflowRunStatus.FAILED)
                        _exec_repo.add_event(run_id, None, 'run_error',
                                            {'error': str(exc)})
                    except Exception:
                        global_logger.error(
                            f"❌ [API] 无法标记 run {run_id} 为 failed", exc_info=True
                        )

        threading.Thread(target=_run_in_background, daemon=True, name=f"pipe-{run_id[:8]}").start()

        global_logger.info(f"🚀 [API] 管线已提交后台执行 | run_id={run_id}")
        return ok({'run_id': run_id})

    except ValueError as e:
        global_logger.warning(f"⚠️ [API] 管线执行参数错误: {e}")
        return bad_request(str(e))

    except Exception as e:
        global_logger.error(f"❌ [API] 管线执行失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/plugins', methods=['GET'])
def list_plugins():
    """
    列出所有可用插件

    Query:
    - active_only: 是否只返回激活的插件 (true/false)
    - tags: 标签过滤，逗号分隔 (例如: tags=text,image)
    """
    try:
        active_only = request.args.get('active_only', 'false').lower() == 'true'
        tags_str = request.args.get('tags', '')
        tags = [t.strip() for t in tags_str.split(',') if t.strip()] if tags_str else None

        use_case = get_list_plugins_use_case()
        plugins = use_case.execute(active_only=active_only, tags=tags)

        return ok(plugins)

    except Exception as e:
        global_logger.error(f"❌ [API] 获取插件列表失败: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return fail(str(e))


@pipeline_bp.route('/plugins/<name>', methods=['GET'])
def get_plugin(name: str):
    """
    获取指定插件信息

    Path:
    - name: 插件名称
    """
    try:
        use_case = get_list_plugins_use_case()
        plugin = use_case.get_plugin_by_name(name)

        if not plugin:
            return jsonify({
                'success': False,
                'error': f'插件不存在: {name}'
            }), 404

        return ok(plugin)

    except Exception as e:
        global_logger.error(f"❌ [API] 获取插件失败: {e}", exc_info=True)
        return fail(str(e))


def _save_upload(image_bytes: bytes, ext: str) -> tuple[str, str]:
    """把 bytes 落盘到 pipeline 上传目录，返回 (绝对路径, public URL)"""
    output_dir = os.path.join(Config.OUTPUT_DIR, UPLOAD_SUBDIR)
    os.makedirs(output_dir, exist_ok=True)
    filename = f"pipe_{uuid.uuid4().hex[:12]}{ext}"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, 'wb') as f:
        f.write(image_bytes)
    url = f"/api/generate/image/{UPLOAD_SUBDIR}/{filename}"
    return filepath, url


def _parse_data_url(data_url: str) -> tuple[bytes, str]:
    """解析 data:<mime>;base64,<payload>，返回 (bytes, ext)"""
    if not data_url.startswith('data:'):
        raise ValueError('不是合法的 data URL')
    comma = data_url.find(',')
    if comma == -1:
        raise ValueError('data URL 缺少 payload')
    header = data_url[5:comma]
    payload = data_url[comma + 1:]
    mime = header.split(';', 1)[0].strip().lower()
    ext = _MIME_TO_EXT.get(mime, '.png')
    if ';base64' in header:
        return base64.b64decode(payload), ext
    # 非 base64 的 data URL 用百分号解码
    import urllib.parse
    return urllib.parse.unquote_to_bytes(payload), ext


@pipeline_bp.route('/upload', methods=['POST', 'OPTIONS'])
def upload_image():
    """把前端 dataUrl / multipart 文件落盘，返回本地路径。

    支持两种提交方式：
    - multipart/form-data: 字段 `file` 上传二进制
    - application/json: { "dataUrl": "data:image/png;base64,..." }

    响应：
    { "success": true, "data": { "path": "<本地绝对路径>", "url": "/api/generate/image/..." } }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        image_bytes: bytes | None = None
        ext = '.png'

        # multipart
        if 'file' in request.files:
            f = request.files['file']
            if not f or not f.filename:
                return bad_request('空文件')
            _, ext_candidate = os.path.splitext(f.filename)
            ext_candidate = ext_candidate.lower() or '.png'
            if ext_candidate not in ALLOWED_EXTS:
                return bad_request({'success': False, 'error': f'不支持的扩展名: {ext_candidate}'})
            ext = ext_candidate
            image_bytes = f.read()
        else:
            # JSON / dataUrl
            payload = request.get_json(silent=True) or {}
            data_url = payload.get('dataUrl') or payload.get('data_url')
            if not data_url:
                return bad_request('缺少 file 或 dataUrl')
            image_bytes, ext = _parse_data_url(data_url)
            if ext not in ALLOWED_EXTS:
                # 兜底为 .png，避免因未知扩展名直接 400
                ext = '.png'

        if not image_bytes:
            return bad_request('空内容')
        if len(image_bytes) > MAX_UPLOAD_BYTES:
            mb = len(image_bytes) / (1024 * 1024)
            limit_mb = MAX_UPLOAD_BYTES / (1024 * 1024)
            return bad_request({'success': False, 'error': f'文件过大 ({mb:.1f}MB > {limit_mb:.0f}MB)'})

        filepath, url = _save_upload(image_bytes, ext)
        global_logger.info(
            f"📤 [pipeline/upload] 落盘 | path={filepath} | size={len(image_bytes)}B"
        )
        return jsonify({
            'success': True,
            'data': {
                'path': filepath,
                'url': url,
                'size': len(image_bytes),
                'ext': ext,
            }
        }), 200

    except ValueError as e:
        return bad_request(str(e))
    except Exception as e:
        global_logger.error(f"❌ [pipeline/upload] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/parse-draft-bundle', methods=['POST', 'OPTIONS'])
def parse_draft_bundle():
    """解析 Suli export-bundle 草案包 zip（内存解析，无落盘无入库）。

    multipart/form-data: 字段 `file` 上传 .zip
    响应 data: { premise_text, package_json, summary }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        from src.services.story_bundle import parse_draft_bundle as _parse, BundleError

        if 'file' not in request.files:
            return bad_request('缺少 file（草案包 zip）')
        f = request.files['file']
        if not f or not f.filename:
            return bad_request('空文件')
        if not f.filename.lower().endswith('.zip'):
            return bad_request(f'只收 .zip 草案包: {f.filename}')
        zip_bytes = f.read()
        if not zip_bytes:
            return bad_request('空内容')
        if len(zip_bytes) > MAX_UPLOAD_BYTES:
            return bad_request('文件过大 (>50MB)')
        try:
            result = _parse(zip_bytes)
        except BundleError as e:
            return bad_request(str(e))
        s = result['summary']
        global_logger.info(
            f"📦 [pipeline/parse-draft-bundle] {s.get('package_id')} "
            f"shots={s.get('shots')} beats={s.get('beats')}"
        )
        return ok(result)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/parse-draft-bundle] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/ground-part', methods=['POST', 'OPTIONS'])
def ground_part():
    """VLM 视觉定位：原图 + 部件描述 → 0-1000 相对框（无落盘无入库）。

    JSON body: { image, part_text, vlm_config_id? }
    响应 data: { x, y, w, h, found }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        from src.services.part_grounding import ground_part as _ground, GroundError

        payload = request.get_json(silent=True) or {}
        image = payload.get('image') or payload.get('imageRef') or ''
        part = (payload.get('part_text') or payload.get('part') or '').strip()
        if not image:
            return bad_request('缺少 image（原图路径）')
        if not part:
            return bad_request('缺少 part_text（部件描述）')
        try:
            box = asyncio.run(_ground(image, part, payload.get('vlm_config_id') or ''))
        except GroundError as e:
            return bad_request(str(e))
        global_logger.info(f"🎯 [pipeline/ground-part] {part[:24]} → {box}")
        return ok(box)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/ground-part] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/segment', methods=['POST', 'OPTIONS'])
def segment_image():
    """SoM 切块：原图 → 编号拼图 + mask 列表（无落盘原图，只存拼图）。

    JSON body: { image }
    响应 data: { panel_url, model_w, model_h, masks: [{id,x,y,w,h,area}] }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.services.som_service import segment_image as _seg, SomError
        payload = request.get_json(silent=True) or {}
        image = payload.get('image') or payload.get('imageRef') or ''
        if not image:
            return bad_request('缺少 image（原图路径）')
        try:
            result = _seg(image)
        except SomError as e:
            return bad_request(str(e))
        global_logger.info(
            f"🧩 [pipeline/segment] {len(result['masks'])} 块 | {image[:48]}"
        )
        return ok(result)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/segment] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/ground-all-parts', methods=['POST', 'OPTIONS'])
def ground_all_parts():
    """SoM 批量定位：切块 + VLM 一次指认全部件。

    JSON body: { image, parts: [str...], vlm_config_id? }
    响应 data: { model_w, model_h, panel_url, mapping: {序号: {mask_id,x,y,w,h}} }
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        from src.services.som_service import ground_all_parts as _gall, SomError
        payload = request.get_json(silent=True) or {}
        image = payload.get('image') or payload.get('imageRef') or ''
        parts = payload.get('parts') or []
        if not image:
            return bad_request('缺少 image（原图路径）')
        if not isinstance(parts, list) or not parts:
            return bad_request('缺少 parts（部件列表）')
        try:
            result = asyncio.run(_gall(image, parts, payload.get('vlm_config_id') or ''))
        except SomError as e:
            return bad_request(str(e))
        global_logger.info(f"🎯 [pipeline/ground-all-parts] {len(parts)} 部件已指认")
        return ok(result)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/ground-all-parts] 失败: {e}", exc_info=True)
        return fail(str(e))


def _suli_base():
    """Anime(Suli) 接口基址：容器内走 host.docker.internal，宿主直跑用 127.0.0.1。"""
    import os as _os
    return (_os.environ.get('SULI_API_BASE') or 'http://host.docker.internal:5001').rstrip('/')


@pipeline_bp.route('/push-shots-to-suli', methods=['POST', 'OPTIONS'])
def push_shots_to_suli():
    """故事板回执代理：把 story_text 的 shots 推给 Anime scriptboard。

    JSON body: { episode_id, shots[], package_id?, mode=merge|replace }
    shots 兼容 L-Port 6 字段，代理层转成 anime 原生字段后 POST
    /api/v1/scriptboard/shots/import。前端跑完分镜后调一次即可。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import urllib.request as _urlreq
        payload = request.get_json(silent=True) or {}
        eid = str(payload.get('episode_id') or '').strip()
        shots = payload.get('shots')
        if not eid:
            return bad_request('缺少 episode_id')
        if not isinstance(shots, list) or not shots:
            return bad_request('shots 为空数组')
        if len(shots) > 64:
            return bad_request('单次最多 64 镜')
        mode = str(payload.get('mode') or 'merge').strip().lower()
        if mode not in ('merge', 'replace'):
            mode = 'merge'
        native = []
        for s in shots[:64]:
            if not isinstance(s, dict):
                continue
            cam = s.get('camera') if isinstance(s.get('camera'), dict) else {}
            framing = s.get('framing') if isinstance(s.get('framing'), dict) else {}
            native.append({
                'id': s.get('id') or s.get('shot_id') or '',
                'duty': s.get('duty') or s.get('purpose') or s.get('duty_cn') or '',
                'duty_en': s.get('duty_en') or '',
                'duration_s': s.get('duration_s', s.get('duration_seconds', 5)),
                'camera': {'crop': cam.get('crop') or s.get('crop') or framing.get('size') or 'medium'},
                'sound': s.get('sound', s.get('sound_cn', '')),
                'key_text_en': s.get('key_text_en') or '',
                'tier': s.get('tier') or '',
            })
        body = _json.dumps({'episode_id': eid, 'shots': native, 'mode': mode,
                            'source': 'lport:' + str(payload.get('package_id') or '')[:40]},
                           ensure_ascii=False).encode('utf-8')
        url = _suli_base() + '/api/v1/scriptboard/shots/import'
        req = _urlreq.Request(url, data=body, method='POST',
                              headers={'Content-Type': 'application/json'})
        try:
            with _urlreq.urlopen(req, timeout=30) as r:
                resp = _json.loads(r.read().decode('utf-8'))
        except Exception as e:
            global_logger.error(f"❌ [pipeline/push-shots-to-suli] 回写 Anime 失败: {e}", exc_info=True)
            return fail(f'回写 Anime 失败：{e}')
        data = (resp or {}).get('data', resp)
        global_logger.info(f"📤 [pipeline/push-shots-to-suli] {eid} {mode} → {data}")
        return ok(data)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/push-shots-to-suli] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/push-prompts-to-suli', methods=['POST', 'OPTIONS'])
def push_prompts_to_suli():
    """提示词回执代理：把 seg_prompt 的逐镜详细提示词推给 Anime scriptboard。

    JSON body: { episode_id, prompts[], package_id?, source?, mode=merge }
    prompts 每项 {shot_id, seg_id?, director_cn?, camera_note?, key_text_en?,
    dialogue_cn?, ref_status?, ref_missing?, duration_s?, crop?}；
    代理层轻转后 POST /api/v1/scriptboard/shots/prompts/import
    （只写 Anime 侧已存在的镜，缺镜回报 missing，不造镜）。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import urllib.request as _urlreq
        payload = request.get_json(silent=True) or {}
        eid = str(payload.get('episode_id') or '').strip()
        prompts = payload.get('prompts')
        if not eid:
            return bad_request('缺少 episode_id')
        if not isinstance(prompts, list) or not prompts:
            return bad_request('prompts 为空数组')
        if len(prompts) > 64:
            return bad_request('单次最多 64 镜')
        norm = []
        for p in prompts[:64]:
            if not isinstance(p, dict):
                continue
            sid = str(p.get('shot_id') or p.get('id') or '').strip()[:64]
            if not sid:
                continue
            item = {'shot_id': sid}
            for k in ('seg_id', 'director_cn', 'camera_note', 'key_text_en',
                      'dialogue_cn', 'ref_status', 'crop'):
                v = p.get(k)
                if isinstance(v, str) and v.strip():
                    item[k] = v.strip()
            rm = p.get('ref_missing')
            if isinstance(rm, list):
                rm = [str(x).strip() for x in rm if str(x).strip()][:8]
                if rm:
                    item['ref_missing'] = rm
            d = p.get('duration_s')
            if isinstance(d, (int, float)) and d > 0:
                item['duration_s'] = float(d)
            norm.append(item)
        if not norm:
            return bad_request('prompts 里没有可回传的条目（缺 shot_id）')
        body = _json.dumps({
            'episode_id': eid, 'prompts': norm,
            'source': str(payload.get('source') or 'lport')[:40],
            'package_id': str(payload.get('package_id') or '')[:64],
        }, ensure_ascii=False).encode('utf-8')
        url = _suli_base() + '/api/v1/scriptboard/shots/prompts/import'
        req = _urlreq.Request(url, data=body, method='POST',
                              headers={'Content-Type': 'application/json'})
        try:
            with _urlreq.urlopen(req, timeout=30) as r:
                resp = _json.loads(r.read().decode('utf-8'))
        except Exception as e:
            global_logger.error(f"❌ [pipeline/push-prompts-to-suli] 回传 Anime 失败: {e}", exc_info=True)
            return fail(f'回传 Anime 失败：{e}')
        data = (resp or {}).get('data', resp)
        global_logger.info(
            f"📤 [pipeline/push-prompts-to-suli] {eid} 更新 {len(norm)} 镜 → {data}")
        return ok(data)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/push-prompts-to-suli] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/push-video-prompts-to-suli', methods=['POST', 'OPTIONS'])
def push_video_prompts_to_suli():
    """视频提示词回执代理：把 video_prompt 节点的逐镜定稿推给 Anime scriptboard。

    JSON body: { episode_id, prompts[], package_id?, source?, mode=merge }
    prompts 每项 {shot_id, prompt*, engine?, video_model?, ref_mode?, tier?,
    duration_s?, refs?, ref_note?, applied?}；代理层轻转后 POST
    /api/v1/scriptboard/shots/video-prompts/import（只写已存在的镜，不造镜）。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import urllib.request as _urlreq
        payload = request.get_json(silent=True) or {}
        eid = str(payload.get('episode_id') or '').strip()
        prompts = payload.get('prompts')
        if not eid:
            return bad_request('缺少 episode_id')
        if not isinstance(prompts, list) or not prompts:
            return bad_request('prompts 为空数组')
        if len(prompts) > 64:
            return bad_request('单次最多 64 镜')
        norm = []
        for p in prompts[:64]:
            if not isinstance(p, dict):
                continue
            sid = str(p.get('shot_id') or p.get('id') or '').strip()[:64]
            prompt = p.get('prompt')
            if not sid or not isinstance(prompt, str) or not prompt.strip():
                continue
            item = {'shot_id': sid, 'prompt': prompt.strip()[:8000]}
            for k, cap in (('engine', 20), ('video_model', 40), ('ref_mode', 20),
                           ('tier', 20), ('gen_mode', 20), ('gen_mode_eff', 20),
                           ('ref_note', 500)):
                v = p.get(k)
                if isinstance(v, str) and v.strip():
                    item[k] = v.strip()[:cap]
            refs = []
            for r in (p.get('refs') or [])[:8]:
                if isinstance(r, dict):
                    refs.append({'tag': str(r.get('tag') or '')[:20],
                                 'name': str(r.get('name') or '')[:120],
                                 'role': str(r.get('role') or '')[:40]})
            if refs:
                item['refs'] = refs
            applied = [str(x)[:160] for x in (p.get('applied') or []) if str(x).strip()][:8]
            if applied:
                item['applied'] = applied
            d = p.get('duration_s')
            if isinstance(d, (int, float)) and d > 0:
                item['duration_s'] = float(d)
            norm.append(item)
        if not norm:
            return bad_request('prompts 里没有可回传的条目（缺 shot_id 或 prompt）')
        body = _json.dumps({
            'episode_id': eid, 'prompts': norm,
            'source': str(payload.get('source') or 'lport')[:40],
            'package_id': str(payload.get('package_id') or '')[:64],
        }, ensure_ascii=False).encode('utf-8')
        url = _suli_base() + '/api/v1/scriptboard/shots/video-prompts/import'
        req = _urlreq.Request(url, data=body, method='POST',
                              headers={'Content-Type': 'application/json'})
        try:
            with _urlreq.urlopen(req, timeout=30) as r:
                resp = _json.loads(r.read().decode('utf-8'))
        except Exception as e:
            global_logger.error(f"❌ [pipeline/push-video-prompts-to-suli] 回传 Anime 失败: {e}", exc_info=True)
            return fail(f'回传 Anime 失败：{e}')
        data = (resp or {}).get('data', resp)
        global_logger.info(
            f"📤 [pipeline/push-video-prompts-to-suli] {eid} 更新 {len(norm)} 镜 → {data}")
        return ok(data)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/push-video-prompts-to-suli] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/push-art-prompts-to-suli', methods=['POST', 'OPTIONS'])
def push_art_prompts_to_suli():
    """单图提示词回执代理：把各引擎（anima/novelai/seedream/gpt_image/…）的发散翻译精修结果
    推给 Anime 单图创作页（art plan）。

    JSON body: { plan_id?, package_id?, slot?, engines: {<engine>: {positive*, negative?, params?, note?}},
                 blueprint?, source? }
    代理层轻转后 POST /api/v1/art/prompts/import（按 plan_id/package_id 归位，不新建方案；
    空正文条目在两层都被丢弃，防假回执）。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import urllib.request as _urlreq
        payload = request.get_json(silent=True) or {}
        plan_id = str(payload.get('plan_id') or '').strip()[:64]
        pkg = str(payload.get('package_id') or '').strip()[:64]
        if not (plan_id or pkg):
            return bad_request('缺少 plan_id / package_id')
        raw = payload.get('engines')
        if not isinstance(raw, dict) or not raw:
            return bad_request('engines 为空对象')
        if len(raw) > 16:
            return bad_request('单次最多 16 个引擎')
        norm = {}
        for eng, val in raw.items():
            key = str(eng or '').strip().lower()[:32]
            if not key or not isinstance(val, dict):
                continue
            pos = str(val.get('positive') or val.get('prompt') or '').strip()
            neg = str(val.get('negative') or '').strip()
            if not (pos or neg):
                continue
            item = {'positive': pos[:20000]}
            if neg:
                item['negative'] = neg[:20000]
            if isinstance(val.get('params'), dict):
                item['params'] = val.get('params')
            if str(val.get('note') or '').strip():
                item['note'] = str(val['note'])[:2000]
            norm[key] = item
        if not norm:
            return bad_request('engines 里没有可回传的条目（正文全空）')
        out = {
            'engines': norm,
            'source': str(payload.get('source') or 'lport:art')[:60],
            'slot': str(payload.get('slot') or '').strip().lower()[:16],
        }
        if plan_id:
            out['plan_id'] = plan_id
        if pkg:
            out['package_id'] = pkg
        if isinstance(payload.get('blueprint'), dict):
            out['blueprint'] = payload.get('blueprint')
        body = _json.dumps(out, ensure_ascii=False).encode('utf-8')
        url = _suli_base() + '/api/v1/art/prompts/import'
        req = _urlreq.Request(url, data=body, method='POST',
                              headers={'Content-Type': 'application/json'})
        try:
            with _urlreq.urlopen(req, timeout=30) as r:
                resp = _json.loads(r.read().decode('utf-8'))
        except Exception as e:
            global_logger.error(f"❌ [pipeline/push-art-prompts-to-suli] 回传 Anime 失败: {e}", exc_info=True)
            return fail(f'回传 Anime 失败：{e}')
        data = (resp or {}).get('data', resp)
        global_logger.info(
            f"📤 [pipeline/push-art-prompts-to-suli] plan={plan_id or pkg} 引擎 {sorted(norm)} → {data}")
        return ok(data)
    except Exception as e:
        global_logger.error(f"❌ [pipeline/push-art-prompts-to-suli] 失败: {e}", exc_info=True)
        return fail(str(e))


def _suli_inbox_dir():
    """Suli 收件箱（Suli 容器写 /lport-lib = 本机 data/libraries/投流素材库/suli_packages）。"""
    import os as _os
    explicit = _os.environ.get('SULI_INBOX_DIR')
    if explicit:
        return explicit
    data_root = _os.path.dirname(Config.OUTPUT_DIR.rstrip('/'))
    return _os.path.join(data_root, 'libraries', '投流素材库', 'suli_packages')


_STORY_PKG_RE = re.compile(r'^PKG-EP-[A-Za-z0-9._-]+$')
_STORY_REF_SUBDIRS = ('ref_image/', 'slot_images/', 'episode_refs/', 'images/', 'outline_image/')


def _read_json_file(path):
    """读 JSON 文件；缺失/坏文件返回 {}（不抛错）。"""
    import json as _json
    try:
        with open(path, encoding='utf-8') as fh:
            data = _json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _read_json_any(path):
    """读 JSON 文件（对象或数组都保留）；缺失/坏文件返回 None。"""
    import json as _json
    try:
        with open(path, encoding='utf-8') as fh:
            return _json.load(fh)
    except Exception:
        return None


def _story_pkg_dir(package_id: str):
    """按 package_id 定位导演包目录（禁路径穿越）。不存在返回 None。"""
    import os as _os
    pid = (package_id or '').strip()
    if not pid or not _STORY_PKG_RE.match(pid):
        return None
    root = _os.path.realpath(_suli_inbox_dir())
    pdir = _os.path.join(root, pid)
    if _os.path.dirname(_os.path.realpath(pdir)) != root or not _os.path.isdir(pdir):
        return None
    return pdir


def _story_pkg_summary(pdir: str, name: str) -> dict:
    """收件箱一行：以 package.json 为主、manifest.json 补齐。"""
    import os as _os
    pkg = _read_json_file(_os.path.join(pdir, 'package.json'))
    man = _read_json_file(_os.path.join(pdir, 'manifest.json'))
    shots = pkg.get('shots') if isinstance(pkg.get('shots'), list) else []
    return {
        'package_id': name,
        'episode_id': pkg.get('episode_id') or man.get('episode_id') or '',
        'project_id': pkg.get('project_id') or man.get('project_id') or '',
        'project_name': pkg.get('project_name') or man.get('project_name') or '',
        'engine': pkg.get('engine') or man.get('engine') or '',
        'video_model': pkg.get('video_model') or man.get('video_model') or '',
        'ref_mode_default': pkg.get('ref_mode_default') or man.get('ref_mode_default') or '',
        'tier': pkg.get('tier') or man.get('tier') or '',
        'verdict': pkg.get('verdict') or man.get('verdict') or '',
        'shot_count': len(shots),
        'created_at': man.get('created_at') or '',
        'zip': f'{name}.zip' if _os.path.isfile(_os.path.join(pdir, f'{name}.zip')) else '',
    }


@pipeline_bp.route('/suli-packages', methods=['GET', 'OPTIONS'])
def list_suli_story_packages():
    """导演包收件箱：列出 Suli 直投的 PKG-EP-*（读 package.json / manifest.json 摘要）。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import os as _os
        root = _suli_inbox_dir()
        rows = []
        if _os.path.isdir(root):
            for name in sorted(_os.listdir(root), reverse=True):
                if not _STORY_PKG_RE.match(name):
                    continue
                pdir = _os.path.join(root, name)
                if not _os.path.isfile(_os.path.join(pdir, 'package.json')):
                    continue
                rows.append(_story_pkg_summary(pdir, name))
        return ok({'dir': root, 'packages': rows})
    except Exception as e:
        global_logger.error(f"❌ [pipeline/suli-packages] 失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/suli-packages/<package_id>', methods=['GET', 'OPTIONS'])
def load_suli_story_package(package_id: str = ''):
    """载入导演包：返回 package_json/manifest，并把包内配图解到本地。

    解包目录：outputs/suli_story_refs/<package_id>/（保留包内相对路径），
    返回每张图的 {file, name, path, url, role, desc, kind, slot}，前端可直接预览/当参考图。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import os as _os
        import zipfile as _zipfile
        from urllib.parse import quote

        pdir = _story_pkg_dir(package_id)
        if not pdir:
            return not_found('导演包不存在')
        pkg = _read_json_file(_os.path.join(pdir, 'package.json'))
        man = _read_json_file(_os.path.join(pdir, 'manifest.json'))
        if not pkg:
            return bad_request('包内缺 package.json')

        ref_root = _os.path.join(Config.OUTPUT_DIR, 'suli_story_refs', package_id)
        zpath = _os.path.join(pdir, f'{package_id}.zip')
        script_md = ''
        outline_md = ''
        shots_raw = None
        if _os.path.isfile(zpath):
            with _zipfile.ZipFile(zpath) as z:
                for zi in z.namelist():
                    if zi in ('screenplay_draft.md', 'outline.md'):
                        try:
                            txt = z.read(zi).decode('utf-8')
                        except Exception:
                            txt = ''
                        if zi == 'screenplay_draft.md':
                            script_md = txt
                        else:
                            outline_md = txt
                    if zi == 'shots.json':
                        try:
                            shots_raw = _json.loads(z.read(zi).decode('utf-8'))
                        except Exception:
                            shots_raw = None
                    if zi.endswith('/') or not zi.startswith(_STORY_REF_SUBDIRS):
                        continue
                    tgt = _os.path.join(ref_root, zi)
                    _os.makedirs(_os.path.dirname(tgt), exist_ok=True)
                    with z.open(zi) as src, open(tgt, 'wb') as dst:
                        dst.write(src.read())

        def ref_row(rel: str, extra: dict | None = None) -> dict:
            rel = rel.replace('\\', '/')
            fname = _os.path.basename(rel)
            url = '/api/generate/image/suli_story_refs/%s/%s' % (
                quote(package_id), '/'.join(quote(p) for p in rel.split('/')))
            row = {'file': rel, 'name': fname,
                   'path': _os.path.join(ref_root, rel), 'url': url}
            row.update(extra or {})
            return row

        def load_idx(fname: str) -> list:
            data = _read_json_any(_os.path.join(ref_root, fname))
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and isinstance(data.get('items'), list):
                return data['items']
            return []

        ep_map = {r.get('file', ''): r for r in load_idx('episode_refs.json') if isinstance(r, dict)}
        slot_map = {r.get('file', ''): r for r in load_idx('slot_images.json') if isinstance(r, dict)}
        # 包内 shots 的参考图元信息（kind/role/desc）按文件名索引
        img_meta = {}
        for s in (pkg.get('shots') or []):
            for im in (s.get('images') or []):
                if isinstance(im, dict) and im.get('name'):
                    img_meta.setdefault(im['name'], im)
        char_meta = {}
        char_json = _read_json_file(_os.path.join(pdir, 'character.json'))
        if not char_json and _os.path.isfile(zpath):
            # 散包缺 character.json 时回 zip 里拿：缺这一份 = 人物锚全空，视频提示词只剩 "the character"
            try:
                with _zipfile.ZipFile(zpath) as _z:
                    char_json = _json.loads(_z.read('character.json').decode('utf-8'))
            except Exception:
                char_json = {}
        if char_json.get('avatar'):
            char_meta[_os.path.basename(str(char_json['avatar']))] = {'role': 'character',
                                                                     'desc': 'character identity reference'}
        dims = char_json.get('dims') if isinstance(char_json.get('dims'), dict) else {}
        character = {'name': char_json.get('name', ''),
                     'identity': dims.get('identity', ''),
                     'hairstyle': dims.get('hairstyle', ''),
                     'face': dims.get('face', ''),
                     'physique': dims.get('physique', ''),
                     'anchor_en': dims.get('anchor_en', ''),
                     'outfits_text': char_json.get('outfits_text', '')}

        refs = {'character': [], 'slots': [], 'episode': [], 'shots': [], 'outline': []}
        for base, key in (('ref_image/', 'character'), ('slot_images/', 'slots'),
                          ('episode_refs/', 'episode'), ('images/', 'shots'),
                          ('outline_image/', 'outline')):
            d = _os.path.join(ref_root, base.rstrip('/'))
            if not _os.path.isdir(d):
                continue
            for fname in sorted(_os.listdir(d)):
                rel = base + fname
                if key == 'slots':
                    meta = slot_map.get(rel) or slot_map.get(fname) or {}
                    refs[key].append(ref_row(rel, {'kind': meta.get('kind', ''),
                                                   'slot': meta.get('slot', ''),
                                                   'note': meta.get('note', '')}))
                elif key == 'episode':
                    meta = ep_map.get(rel) or ep_map.get(fname) or {}
                    refs[key].append(ref_row(rel, {'role': meta.get('role', ''),
                                                   'desc': meta.get('desc', ''),
                                                   'label': meta.get('label', '')}))
                elif key == 'character':
                    refs[key].append(ref_row(rel, char_meta.get(fname) or {'role': 'character'}))
                elif key == 'shots':
                    meta = img_meta.get(fname) or {}
                    refs[key].append(ref_row(rel, {'kind': meta.get('kind', 'ref'),
                                                   'role': meta.get('role', ''),
                                                   'desc': meta.get('desc', '')}))
                else:
                    refs[key].append(ref_row(rel))

        # 给每镜补一份可用参考（仅镜内无图时）：角色立绘 → 本集参考图
        fallback = ([r['url'] for r in refs['character']] +
                    [r['url'] for r in refs['episode']])[:6]
        shots_by_id = {s.get('id'): s for s in (shots_raw or []) if isinstance(s, dict)}
        for s in (pkg.get('shots') or []):
            if not isinstance(s, dict):
                continue
            extra = shots_by_id.get(s.get('id')) or {}
            for k, v in extra.items():
                if k == 'images' and s.get('images'):
                    continue
                if k not in s or s.get(k) in (None, '', []):
                    s[k] = v
            if not (s.get('images') or s.get('first_image')):
                s['fallback_refs'] = fallback

        return ok({'package_id': package_id, 'package_json': pkg, 'manifest': man,
                   'summary': _story_pkg_summary(pdir, package_id), 'refs': refs,
                   'character': character, 'screenplay_md': script_md,
                   'outline_md': outline_md, 'ref_dir': ref_root})
    except Exception as e:
        global_logger.error(f"❌ [pipeline/suli-packages/load] 失败: {e}", exc_info=True)
        return fail(str(e))



@pipeline_bp.route('/art-plans', methods=['GET', 'OPTIONS'])
def list_art_plans():
    """列出 Suli 直投的单图创作方案（收件箱 suli_packages/*/art_plan.json），
    并把包里的参考图解到本地（前端/插件要本地路径）。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import os as _os
        import zipfile as _zipfile
        root = _suli_inbox_dir()
        plans = []
        if _os.path.isdir(root):
            for name in sorted(_os.listdir(root)):
                if not name.startswith('PKG-ART-'):
                    continue
                pdir = _os.path.join(root, name)
                f = _os.path.join(pdir, 'art_plan.json')
                if not _os.path.isfile(f):
                    continue
                try:
                    with open(f, encoding='utf-8') as fh:
                        plan = _json.load(fh)
                except Exception:
                    continue
                refs = []
                zpath = _os.path.join(pdir, name + '.zip')
                if _os.path.isfile(zpath):
                    ref_dir = _os.path.join(Config.OUTPUT_DIR, 'suli_art_refs',
                                            str(plan.get('plan_id') or name))
                    try:
                        with _zipfile.ZipFile(zpath) as z:
                            for zi in z.namelist():
                                if zi.startswith('ref_images/') and not zi.endswith('/'):
                                    _os.makedirs(ref_dir, exist_ok=True)
                                    tgt = _os.path.join(ref_dir, _os.path.basename(zi))
                                    with z.open(zi) as src, open(tgt, 'wb') as dst:
                                        dst.write(src.read())
                                    refs.append(tgt)
                    except Exception as e:
                        global_logger.warning(f"⚠️ [pipeline/art-plans] 解参考图失败 {name}: {e}")
                plans.append({
                    'package_id': name,
                    'plan_id': plan.get('plan_id') or '',
                    'title': plan.get('title') or '',
                    'intent_text': plan.get('intent_text') or '',
                    'engines': plan.get('engines') or [],
                    'user_image_instruction': plan.get('user_image_instruction') or '',
                    'reference_images': plan.get('reference_images') or [],
                    'ref_paths': refs,
                    'pushed_at': plan.get('created_at') or '',
                })
        plans.sort(key=lambda x: x.get('pushed_at') or '', reverse=True)
        return ok({'dir': root, 'plans': plans})
    except Exception as e:
        global_logger.error(f"❌ [pipeline/art-plans] 失败: {e}", exc_info=True)
        return fail(str(e))


_ART_PLAN_PKG_RE = re.compile(r'^PKG-ART-[A-Za-z0-9._-]+$')
_ART_PLAN_WRITABLE = ('title', 'intent_text', 'user_image_instruction')
_ART_PLAN_LIMITS = {'title': 120, 'intent_text': 50000, 'user_image_instruction': 50000}


def _art_plan_dir(package_id: str):
    """按 package_id 定位收件箱里的方案目录（禁路径穿越）。不存在返回 None。"""
    import os as _os
    pid = (package_id or '').strip()
    if not pid or not _ART_PLAN_PKG_RE.match(pid):
        return None
    root = _os.path.realpath(_suli_inbox_dir())
    pdir = _os.path.join(root, pid)
    # 二次校验：解析后的真实路径必须仍是收件箱的直系子目录
    if _os.path.dirname(_os.path.realpath(pdir)) != root:
        return None
    return pdir if _os.path.isdir(pdir) else None


@pipeline_bp.route('/art-plans/<package_id>', methods=['PUT', 'OPTIONS'])
def update_art_plan(package_id: str = ''):
    """写回手改字段：title（改名）/ intent_text / user_image_instruction → 落回包内 art_plan.json。

    Body: { "title": "...", "intent_text": "...", "user_image_instruction": "..." }（至少一个字段）
    写入用临时文件 + 原子替换，避免读到半截 JSON。
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import json as _json
        import os as _os
        pdir = _art_plan_dir(package_id)
        if not pdir:
            return not_found('方案不存在')
        body = request.get_json(silent=True) or {}
        fields = {}
        for k in _ART_PLAN_WRITABLE:
            if k in body:
                v = body[k]
                if not isinstance(v, str):
                    return bad_request(f'{k} 必须是字符串')
                v = v.strip() if k == 'title' else v
                if k == 'title' and not v:
                    return bad_request('方案名不能为空')
                if len(v) > _ART_PLAN_LIMITS[k]:
                    return bad_request(f'{k} 超长（上限 {_ART_PLAN_LIMITS[k]} 字）')
                fields[k] = v
        if not fields:
            return bad_request('没有要写回的字段')
        fpath = _os.path.join(pdir, 'art_plan.json')
        if not _os.path.isfile(fpath):
            return not_found('方案不存在')
        with open(fpath, encoding='utf-8') as fh:
            plan = _json.load(fh)
        if not isinstance(plan, dict):
            return bad_request('art_plan.json 格式不对')
        plan.update(fields)
        tmp = fpath + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            _json.dump(plan, fh, ensure_ascii=False, indent=2)
        _os.replace(tmp, fpath)
        global_logger.info(f"✏️ [pipeline/art-plans] 写回 {package_id}: {list(fields.keys())}")
        return ok({'package_id': package_id, 'fields': fields})
    except Exception as e:
        global_logger.error(f"❌ [pipeline/art-plans] 写回失败: {e}", exc_info=True)
        return fail(str(e))


@pipeline_bp.route('/art-plans/<package_id>', methods=['DELETE', 'OPTIONS'])
def delete_art_plan(package_id: str = ''):
    """删除方案：整包移入回收站 libraries/_trash/<时间戳>/（可恢复，不做不可逆删除）。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        import os as _os
        from src.services.media import library_assets as la
        pdir = _art_plan_dir(package_id)
        if not pdir:
            return not_found('方案不存在')
        lib_root = la.LIB_ROOTS['flow']
        rel = _os.path.relpath(pdir, lib_root)
        if rel.startswith('..'):
            return bad_request('方案不在收件箱内')
        trash = la.move_dir_to_trash('flow', rel)
        global_logger.info(f"🗑️ [pipeline/art-plans] 删除方案 {package_id} → {trash}")
        return ok({'package_id': package_id, 'trash': trash})
    except Exception as e:
        global_logger.error(f"❌ [pipeline/art-plans] 删除失败: {e}", exc_info=True)
        return fail(str(e))
