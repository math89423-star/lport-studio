"""投流素材 API（文件直读，不查库）。

- 素材浏览/改名/删除/上传：/assets*（services/media/library_assets.py）
- 方案包收件：packages/（Anime PKG 人工搬运）
- 收包执行：POST /run-traffic（按包 variants 配库内同钩子素材拼装）
"""
import io
import json
import os
import re
import sys
import threading
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

from flask import Blueprint, request, send_file, send_from_directory

from src.api.api_response import ok, fail, bad_request
from src.services.media import library_assets as la

touliu_bp = Blueprint('touliu', __name__, url_prefix='/api/touliu')

# 布局无关：宿主 app/backend/src/api/core/… 与容器 /app/src/api/core/… 兼容
SRC_DIR = Path(__file__).resolve().parents[2]  # .../src
BACKEND_DIR = SRC_DIR.parent  # 宿主: app/backend；容器: /app
LIB = la.LIB
for _cand in (BACKEND_DIR.parent / "app" / "plugins", BACKEND_DIR / "plugins"):
    if _cand.is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))


@touliu_bp.route('/file/<path:filename>', methods=['GET'])
def serve_file(filename):
    safe = Path(filename)
    if '..' in safe.parts or safe.is_absolute():
        return bad_request("非法路径")
    # ads 库 URL 带 ads/ 前缀（见 library_assets.lib_path_url），剥掉后从 ADS 库找；
    # 其余一律从 flow 库找。之前未剥前缀，17 张广告图全 404 黑块。
    if safe.parts and safe.parts[0] == 'ads':
        rest = Path(*safe.parts[1:]).as_posix() if len(safe.parts) > 1 else ''
        if not rest:
            return bad_request("非法路径")
        return send_from_directory(str(la.ADS_LIB), rest)
    return send_from_directory(str(LIB), filename)


@touliu_bp.route('/assets', methods=['GET'])
def list_assets():
    """素材清单（目录直读）：?lib=flow|ads &kind=video|image &q=关键词。"""
    try:
        data = la.list_assets(
            lib=(request.args.get('lib') or '').strip() or None,
            kind=(request.args.get('kind') or '').strip() or None,
            q=(request.args.get('q') or '').strip() or None)
        return ok(data)
    except Exception as e:
        return fail(str(e))


@touliu_bp.route('/assets/upload', methods=['POST'])
def upload_assets():
    """新增素材：multipart（files[] + lib + sub），落进 库/子目录（必须命中扫描计划）。"""
    lib = (request.form.get('lib') or '').strip()
    sub = (request.form.get('sub') or '').strip()
    files = request.files.getlist('files') or request.files.getlist('file')
    if not files:
        return bad_request("没有收到文件")
    saved, failed = [], []
    for f in files:
        try:
            saved.append(la.save_upload(lib, sub, f.filename, f.stream))
        except Exception as e:
            failed.append({"name": getattr(f, 'filename', ''), "msg": str(e)})
    if not saved and failed:
        return fail(f"上传失败: {failed[0]['msg']}")
    return ok({"saved": saved, "failed": failed})


@touliu_bp.route('/assets', methods=['DELETE'])
def delete_assets():
    """删除素材：移入库内回收站 libraries/_trash/<时间戳>/（可恢复，不做不可逆删除）。"""
    body = request.get_json(force=True, silent=True) or {}
    items = body.get('items') or []
    if not isinstance(items, list) or not items:
        return bad_request("缺 items")
    moved, failed = [], []
    for it in items[:200]:
        if not isinstance(it, dict):
            continue
        lib, rel = str(it.get('lib') or ''), str(it.get('rel') or it.get('path') or '')
        try:
            moved.append({"lib": lib, "rel": rel, "trash": la.move_to_trash(lib, rel)})
        except Exception as e:
            failed.append({"lib": lib, "rel": rel, "msg": str(e)})
    if not moved and failed:
        return fail(f"删除失败: {failed[0]['msg']}")
    return ok({"moved": moved, "failed": failed, "count": len(moved)})


@touliu_bp.route('/assets/rename', methods=['POST'])
def rename_asset():
    """素材改名：库内改名（保持扩展名），改名后两侧扫描下一次刷新即见。"""
    body = request.get_json(force=True, silent=True) or {}
    lib = str(body.get('lib') or '').strip()
    rel = str(body.get('rel') or body.get('path') or '').strip()
    new_name = str(body.get('new_name') or body.get('name') or '').strip()
    try:
        return ok({"item": la.rename(lib, rel, new_name)})
    except FileNotFoundError:
        return fail("文件不存在", status=404)
    except Exception as e:
        return bad_request(str(e))


def _list_packages():
    import json as _json
    pkgdir = LIB / "packages"
    if not pkgdir.exists():
        return []
    outs = []
    for f in sorted(pkgdir.glob("*.json")):
        try:
            d = _json.loads(f.read_text(encoding="utf-8"))
            n = len(d.get('variants', [])) if isinstance(d, dict) else (len(d) if isinstance(d, list) else 0)
        except Exception:
            n = 0
        outs.append({"name": f.name, "stem": f.stem, "count": n})
    return outs


@touliu_bp.route('/products', methods=['GET'])
def list_products():
    """产物区（投流成片）：目录直读，不进素材扫描计划。
    ?lib=flow &q=关键词；返回 {items, count, dir}，条目形状同 /assets。"""
    try:
        lib = (request.args.get('lib') or 'flow').strip() or 'flow'
        q = (request.args.get('q') or '').strip() or None
        return ok(la.list_products(lib=lib, q=q))
    except Exception as e:
        return fail(str(e))


# 成片文件名 → 包号/变体（回溯到 Anime 的投流包与复盘口径）
PRODUCT_NAME_RE = re.compile(
    r'^(?P<pkg>PKG-[^_]+)_(?P<variant>T\d+-V\d+)_(?P<hl>H\d+)_(?P<size>\d+x\d+)\.(?P<ext>[A-Za-z0-9]+)$')


def _suli_base():
    """Anime(Suli) 接口基址：容器内走 host.docker.internal，宿主直跑用 127.0.0.1。"""
    return (os.environ.get('SULI_API_BASE') or 'http://host.docker.internal:5001').rstrip('/')


def _suli(method, path, body=None, timeout=20):
    url = _suli_base() + path
    data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def _product_ids(file_name):
    """PKG-TRAFFIC-EP-81695F-1016_T1-V02_H002_720x1280.mp4 → (包号, 变体号)。"""
    m = PRODUCT_NAME_RE.match(Path(file_name or '').name)
    return (m.group('pkg'), m.group('variant')) if m else ('', '')


def _window_of(v, pkg):
    """高光窗口：变体自带 start_s/end_s 优先，其次查 splice_plan 同行；都没有则 0/None。
    """
    def _num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None

    st, en = _num(v.get('start_s')), _num(v.get('end_s'))
    if st is None:
        for sp in (pkg.get('splice_plan') or []):
            if sp.get('variant_id') == v.get('variant_id'):
                st, en = _num(sp.get('start_s')), _num(sp.get('end_s'))
                break
    return (st or 0.0), en


def _product_files(names=None):
    root = la.products_dir('flow')
    if not root.is_dir():
        return root, []
    if names:
        return root, [root / Path(n).name for n in names if (root / Path(n).name).is_file()]
    return root, sorted(p for p in root.rglob('*') if p.is_file())


@touliu_bp.route('/products/zip', methods=['GET'])
def zip_products():
    """批量下载产物：?names=a.mp4,b.mp4（留空=全部）→ ZIP（含同名封面若有）。"""
    raw = request.args.getlist('names') or []
    if len(raw) == 1 and ',' in raw[0]:
        raw = [x for x in raw[0].split(',') if x]
    names = [Path(n).name for n in raw if n]
    root, files = _product_files(names)
    if not files:
        return bad_request('没有可打包的产物')
    stamp = time.strftime('%m%d-%H%M')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(root).as_posix())
            cov = root.parent / 'covers' / (p.stem + '.jpg')     # 封面一起带走，方便建计划
            if cov.is_file():
                zf.write(cov, f'covers/{cov.name}')
    out.seek(0)
    return send_file(out, mimetype='application/zip', as_attachment=True,
                     download_name=f'投流成片_{stamp}_{len(files)}条.zip')


@touliu_bp.route('/products', methods=['DELETE'])
def delete_products():
    """删产物：移入库内回收站（可恢复）。body {items:[{rel|name}]} 或 {names:[…]}。
    只认 products/ 下的文件 —— 产物接口不许误伤素材桶。"""
    body = request.get_json(force=True, silent=True) or {}
    raws = body.get('items') or body.get('names') or []
    if not isinstance(raws, list) or not raws:
        return bad_request('缺 items/names')
    root = la.products_dir('flow')
    moved, failed = [], []
    for it in raws[:200]:
        rel = (it.get('rel') if isinstance(it, dict) else it) or ''
        name = Path(str(rel)).name
        if not name or not (root / name).is_file():
            failed.append({'rel': str(rel), 'msg': '不存在'})
            continue
        try:
            trash = la.move_to_trash('flow', f'{la.PRODUCTS_SUB}/{name}')
            moved.append({'rel': f'{la.PRODUCTS_SUB}/{name}', 'trash': trash})
        except Exception as e:
            failed.append({'rel': str(rel), 'msg': str(e)})
    return ok({'moved': moved, 'failed': failed, 'count': len(moved),
               'trash_dir': str(la.TRASH_DIR)})


@touliu_bp.route('/feedback', methods=['POST'])
def post_feedback():
    """投放回流：{file_name, ctr, keep3s, cvr} → 解析包号/变体 → 写回 Anime 投流复盘。"""
    b = request.get_json(force=True, silent=True) or {}
    pkg, variant = _product_ids(b.get('file_name'))
    if not pkg or not variant:
        return bad_request('文件名不符合 包号_变体_高光_尺寸 规则，无法回流')

    def _num(k):
        try:
            return float(b.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0

    try:
        r = _suli('POST', '/api/v1/traffic/feedback',
                  {'package_id': pkg, 'variant_id': variant,
                   'ctr': _num('ctr'), 'keep3s': _num('keep3s'), 'cvr': _num('cvr')})
    except Exception as e:
        return fail(f'回写 Anime 失败：{e}')
    return ok({'package_id': pkg, 'variant_id': variant, 'suli': (r or {}).get('data', {})})


@touliu_bp.route('/feedback', methods=['GET'])
def get_feedback():
    """读该产物已填的回流：?file_name=… → Anime report 里挑该变体最新一条。"""
    pkg, variant = _product_ids(request.args.get('file_name'))
    if not pkg or not variant:
        return bad_request('文件名无法解析，读不到回流')
    try:
        r = _suli('GET', '/api/v1/traffic/report/%s' % pkg)
    except Exception as e:
        return fail(f'读 Anime 失败：{e}')
    rows = [f for f in ((r or {}).get('data', {}).get('feedbacks') or [])
            if f.get('variant_id') == variant]
    return ok({'package_id': pkg, 'variant_id': variant,
               'latest': rows[-1] if rows else None, 'count': len(rows)})


@touliu_bp.route('/packages', methods=['GET'])
def list_packages():
    try:
        return ok({"packages": _list_packages(), "lib": str(LIB)})
    except Exception as e:
        return fail(str(e))


@touliu_bp.route('/packages/upload', methods=['POST'])
def upload_package():
    """上传草案包：multipart file（.json），落进 packages/ 收件箱。"""
    import json as _json
    f = (request.files.getlist('files') or request.files.getlist('file') or [None])[0]
    if f is None or not getattr(f, 'filename', ''):
        return bad_request("没有收到文件")
    name = Path(f.filename).name
    if not name.lower().endswith('.json'):
        return bad_request("只收 .json 草案包")
    pkgdir = LIB / "packages"
    pkgdir.mkdir(parents=True, exist_ok=True)
    dst = pkgdir / name
    f.save(str(dst))
    try:
        d = _json.loads(dst.read_text(encoding="utf-8"))
        n = len(d.get('variants', [])) if isinstance(d, dict) else (len(d) if isinstance(d, list) else 0)
    except Exception as e:
        dst.unlink(missing_ok=True)
        return bad_request(f"JSON 非法: {e}")
    return ok({"name": name, "count": n})


@touliu_bp.route('/run-traffic', methods=['POST'])
def run_traffic():
    """收包执行（异步）：建 job 即返，前端轮询 GET /run-traffic/<job_id> 看进度。

    body: {package, limit=12}。hook 类型取 hook_text 首段（｜分隔），
    在库内同钩子 mp4 里轮询；输出 products/<variant file_name>。
    """
    import json as _json
    data = request.get_json(force=True, silent=True) or {}
    pkg_name = data.get("package", "")
    try:
        limit = int(data.get("limit", 12) or 12)
    except Exception:
        return bad_request("limit 非法")
    if not pkg_name:
        return bad_request("缺少 package 文件名")
    src = LIB / "packages" / Path(pkg_name).name
    if not src.exists():
        return bad_request(f"方案包不存在: {pkg_name}")
    try:
        d = _json.loads(src.read_text(encoding="utf-8"))
        variants = d.get('variants', []) if isinstance(d, dict) else []
    except Exception as e:
        return bad_request(f"包解析失败: {e}")
    if not variants:
        return bad_request("包内无 variants")
    total = len(variants[:max(limit, 0)])
    job_id = uuid.uuid4().hex[:12]
    _JOB_DIR.mkdir(parents=True, exist_ok=True)
    _prune_jobs()
    _job_write({"id": job_id, "package": Path(pkg_name).name,
                "status": "queued", "total": total, "done": 0,
                "current": "", "outs": [], "skipped": [],
                "error": "", "started": time.time(), "finished": 0})
    # 清掉上一次渲染中断留下的 .tmp.mp4（backend 重启会漏下，产物页不该看到它）
    try:
        _pdir = la.products_dir("flow")
        for _f in _pdir.glob("*.tmp.mp4"):
            if time.time() - _f.stat().st_mtime > 600:
                _f.unlink(missing_ok=True)
    except OSError:
        pass
    th = threading.Thread(target=_run_traffic_job,
                          args=(job_id, Path(pkg_name).name, limit),
                          daemon=True)
    th.start()
    return ok({"job_id": job_id, "total": total})


@touliu_bp.route('/run-traffic/<job_id>', methods=['GET'])
def run_traffic_status(job_id):
    """查执行进度：{status, done, total, current, outs, skipped, error}。"""
    job = _job_read(job_id or '')
    if not job:
        return fail("任务不存在", status=404)
    return ok(job)


@touliu_bp.route('/run-traffic/<job_id>/cancel', methods=['POST'])
def run_traffic_cancel(job_id):
    """停掉执行中的任务：置 cancel 位，后台拼完当前条即收尾（status=cancelled）。"""
    job = _job_read(job_id or '')
    if not job:
        return fail("任务不存在", status=404)
    if job.get("status") in ("done", "error", "cancelled"):
        return ok(job)
    _job_update(job_id, cancel=True)
    return ok(_job_read(job_id))


def _run_traffic_job(job_id, pkg_name, limit):
    """后台拼装：逐条 assemble_one，每条更新进度文件；单条失败记 skipped 不中断整包。"""
    import json as _json
    _job_update(job_id, status="running")
    try:
        from functional.h3_prompt.workflow_assemble_package import assemble_one
    except ImportError as e:
        _job_update(job_id, status="error",
                    error=f"拼装需容器具备 opencv/imageio-ffmpeg: {e}",
                    finished=time.time())
        return
    try:
        src = LIB / "packages" / Path(pkg_name).name
        pkg = _json.loads(src.read_text(encoding="utf-8"))
        variants = pkg.get('variants', []) if isinstance(pkg, dict) else []
        vdir = LIB / "videos"
        odir = la.products_dir("flow")
        odir.mkdir(parents=True, exist_ok=True)
        pool = sorted(vdir.glob("*.mp4"))
        by_hook: dict = {}
        for f in pool:
            by_hook.setdefault(f.name.split('_')[0], []).append(f)
        used: dict = {}
        for v in variants[:max(limit, 0)]:
            if (_job_read(job_id) or {}).get("cancel"):
                _job_update(job_id, status="cancelled", current="", finished=time.time())
                return
            hook_full = str(v.get('hook_text') or '')
            hook_type = hook_full.split('｜')[0].split('|')[0].strip() or 'misc'
            cands = by_hook.get(hook_type) or pool
            if not cands:
                _job_progress(job_id, skipped=v.get('variant_id'))
                continue
            k = used.get(hook_type, 0) % len(cands)
            used[hook_type] = used.get(hook_type, 0) + 1
            src_mp4 = cands[k]
            hook_lines = [s for s in hook_full.replace('|', '｜').split('｜') if s]
            if len(hook_lines) >= 2 and hook_lines[1].startswith(hook_lines[0]):
                tail = hook_lines[1][len(hook_lines[0]):].lstrip(' 　·-|｜')
                hook_lines = [hook_lines[0], tail or hook_lines[1]]
            hook = '｜'.join(hook_lines[:2])
            mount = (v.get('mount') or {})
            cta = str(v.get('cta_text') or '')
            overlay = str(mount.get('overlay_text') or '')
            out_name = str(v.get('file_name') or f"{v.get('variant_id')}.mp4").replace('1080x1920', '720x1280')
            dst = odir / Path(out_name).name
            _job_update(job_id, current=str(v.get('variant_id') or dst.name))
            dur = 15
            try:
                dur = int((v.get('duration_s') or 0))
            except Exception:
                pass
            if not dur:
                for sp in (pkg.get('splice_plan') or []):
                    if sp.get('variant_id') == v.get('variant_id'):
                        try:
                            dur = int(sp.get('duration_s') or 15)
                        except Exception:
                            dur = 15
                        break
                dur = dur or 15
            try:
                st_s, en_s = _window_of(v, pkg)
                assemble_one(src_mp4, hook, cta, dst, float(dur),
                             mount=f"{mount.get('app_name','')} {overlay}".strip(),
                             start_s=st_s, end_s=en_s)
                try:
                    cov = LIB / "covers" / (dst.stem + ".jpg")
                    import imageio_ffmpeg, subprocess
                    FF = imageio_ffmpeg.get_ffmpeg_exe()
                    subprocess.run([FF, "-y", "-ss", "1.5", "-i", str(dst),
                                    "-vframes", "1", "-q:v", "3", str(cov)],
                                   check=True, capture_output=True)
                except Exception:
                    pass
                _job_progress(job_id, out=
                    {"variant": v.get('variant_id'), "src": src_mp4.name,
                     "out": f"{la.PRODUCTS_SUB}/{dst.name}", "hook": hook, "cta": cta,
                     "start_s": st_s, "end_s": en_s,
                     "hypothesis": v.get('hypothesis', '')})
            except Exception:
                _job_progress(job_id, skipped=v.get('variant_id'))
        _job_update(job_id, status="done", finished=time.time())
    except Exception as e:
        import traceback
        traceback.print_exc()
        _job_update(job_id, status="error", error=str(e), finished=time.time())


# —— 进度 store：落盘 JSON（gunicorn 4 worker，内存 dict 会打散，轮询必跨 worker）——
_JOB_DIR = BACKEND_DIR / "data" / "touliu_jobs"


def _job_path(job_id):
    return _JOB_DIR / f"{Path(job_id or '').name}.json"


def _job_read(job_id):
    try:
        import json as _json
        p = _job_path(job_id)
        if p.is_file():
            return _json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return None


def _job_write(job):
    _JOB_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _JOB_DIR / f".{job['id']}.tmp"
    import json as _json
    tmp.write_text(_json.dumps(job, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_JOB_DIR / f"{job['id']}.json")


def _job_update(job_id, **fields):
    job = _job_read(job_id) or {}
    job.update(fields)
    try:
        _job_write(job)
    except Exception:
        pass


def _job_progress(job_id, out=None, skipped=None):
    job = _job_read(job_id) or {"outs": [], "skipped": [], "done": 0}
    if out is not None:
        job.setdefault("outs", []).append(out)
    if skipped is not None:
        job.setdefault("skipped", []).append(skipped)
    job["done"] = int(job.get("done") or 0) + 1
    job["current"] = ""
    try:
        _job_write(job)
    except Exception:
        pass


def _prune_jobs(max_age_s=86400, keep=50):
    """清 24h 前的旧进度文件，顺手封顶 50 个。"""
    try:
        now = time.time()
        files = sorted(_JOB_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for p in files:
            try:
                if now - p.stat().st_mtime > max_age_s:
                    p.unlink(missing_ok=True)
            except OSError:
                pass
        rest = sorted([p for p in _JOB_DIR.glob("*.json") if p.is_file()],
                      key=lambda p: p.stat().st_mtime)
        for p in rest[:max(0, len(rest) - keep)]:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        pass
