"""Suli 导演包收件箱自动回执（视频快通道，零 LLM 成本）。

背景：Suli `POST /push-lport` 只把交付包写进共享挂载 `suli_packages/<pkg>/`
（落盘即结束）；L-Port 侧原本全靠人工在 TextWorkspace 里三步手点
（载包 → 跑 story/seg → 出视频提示词并回传），没人值守时 Suli 侧就
`0/5 · 333s` 干等。同时 Suli 的等待计数器看的是 receipts 表，而 L-Port
的回执只写 scriptboard（`lport_video_prompts`），receipts 从未有人写过
（Suli receipts 模块 docstring 明写"l-port 按此交回执"，属已设计未实现）。

本模块把"投递 → 执行"接上，只做零成本段：
- 新 `PKG-EP-*` 包 → 读包内 `package.json`/`character.json`
  → 直调 `video_prompt` 插件纯函数（毫秒级，无 LLM 调用，不烧钱）
  → `POST /api/v1/scriptboard/shots/video-prompts/import`（非 force，
  Suli 侧人工改过的镜不会被冲掉）
  → 逐镜 `POST /api/v1/receipts`（`task_id` 按包+镜确定性生成，
  重试前先 GET 已有回执去重，不会把计数器刷爆）。
- `story_text` / `seg_prompt`（LLM 烧钱链）保持手动，不在自动机里跑。
- 只读收件箱、不删不改包内文件；进度记在 L-Port 自家 `OUTPUT_DIR` 下的
  state 文件里，不写共享挂载。

环境变量：
- `SULI_AUTOWATCH`：`1` 开启（默认开），`0` 关闭。
- `SULI_AUTOWATCH_INTERVAL`：扫描间隔秒（默认 30）。
"""

import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

STORY_PKG_RE = re.compile(r"^PKG-EP-[A-Za-z0-9._-]+$")
STATE_FILENAME = "suli_autowatch_state.json"
DEFAULT_INTERVAL = 30
# 跨 worker 认领超时：processing 认领超过此时长视为 stale，可被接管。
CLAIM_TIMEOUT = 600
# 失败退避：fails→秒数，封顶 30min。
_BACKOFF = [60, 300, 900, 1800]

SOURCE = "lport:autowatch-video"

_stop_event = threading.Event()
_thread: Optional[threading.Thread] = None


def _log():
    try:
        from src.utils.logger import global_logger
        return global_logger
    except Exception:  # 单元测试无 backend 上下文时退成标准日志
        import logging
        return logging.getLogger("suli_autowatch")


def _backoff_seconds(fails: int) -> int:
    return _BACKOFF[min(max(fails - 1, 0), len(_BACKOFF) - 1)]


def is_story_package(name: str) -> bool:
    return bool(STORY_PKG_RE.match((name or "").strip()))


def inbox_package_dirs(inbox_root: str) -> List[Path]:
    """收件箱里的故事包目录（只认 `PKG-EP-*` 且有 `package.json` 的）。"""
    root = Path(inbox_root)
    if not root.is_dir():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if not d.is_dir() or not is_story_package(d.name):
            continue
        if (d / "package.json").is_file():
            out.append(d)
    return out


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def load_character(pkgdir: Path) -> Dict[str, Any]:
    """读包内 `character.json`，与 `pipeline_routes.load_suli_story_package`
    的 character 口径对齐（`dims` + `outfits_text`）。"""
    doc = _read_json(pkgdir / "character.json") or {}
    dims = doc.get("dims") if isinstance(doc.get("dims"), dict) else {}
    return {
        "name": doc.get("name", ""),
        "identity": dims.get("identity", ""),
        "hairstyle": dims.get("hairstyle", ""),
        "face": dims.get("face", ""),
        "physique": dims.get("physique", ""),
        "anchor_en": dims.get("anchor_en", ""),
        "outfits_text": doc.get("outfits_text", ""),
    }


def build_video_inputs(pkg: Dict[str, Any], character: Dict[str, Any]) -> Dict[str, Any]:
    """组 `video_prompt` 插件输入。shots 是 Suli 已归一的形态，
    `_norm_shot` 直接兼容；`tier` 传空表示随镜。

    缺失就是缺失：镜上没有 `images`/`first_image` 就不塞立绘兜底
    （`fallback_refs`），无首帧按纯文本出（`_norm_shot` + `build_pixai`
    的 `t2v` 结算），绝不拿角色立绘冒充首帧/参考图回传。"""
    shots = [dict(s) for s in (pkg.get("shots") or []) if isinstance(s, dict)]
    for s in shots:
        s.pop("fallback_refs", None)  # 包里万一自带兜底也去掉：缺失就是缺失
    return {
        "shots_json": shots,
        "character": character,
        "engine": (pkg.get("engine") or "pixai").strip() or "pixai",
        "video_model": (pkg.get("video_model") or "tsubaki-video").strip() or "tsubaki-video",
        "ref_mode": (pkg.get("ref_mode_default") or "startframe").strip() or "startframe",
        "tier": "",
        "style_bible": "",
    }


def default_run_video(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """默认执行器：直调插件仓储里的 `video_prompt`（与管线同一实例来源）。"""
    import asyncio
    from src.api.core.pipeline_routes import get_plugin_repository
    ent = get_plugin_repository().find_by_name("video_prompt")
    if ent is None:
        raise RuntimeError("video_prompt 插件未加载，自动回执跳过")
    inst = ent.plugin_class()
    return asyncio.run(inst.execute(inputs, {"session_id": "suli-autowatch"}))


def build_push_body(items: List[Dict[str, Any]], episode_id: str,
                    package_id: str) -> Dict[str, Any]:
    """回传体。与 `push_video_prompts_to_suli` 同一归一口径
    （caps 对齐 Suli `scriptboard._LP_VIDEO_CAP`，只写已存在镜由 Suli 侧保证）。"""
    norm = []
    for p in items:
        if not isinstance(p, dict):
            continue
        sid = str(p.get("shot_id") or "").strip()[:64]
        prompt = p.get("prompt")
        if not sid or not isinstance(prompt, str) or not prompt.strip():
            continue
        item: Dict[str, Any] = {"shot_id": sid, "prompt": prompt.strip()[:8000]}
        for k, cap in (("engine", 20), ("video_model", 40), ("ref_mode", 20),
                       ("tier", 20), ("gen_mode", 20), ("gen_mode_eff", 20),
                       ("ref_note", 500)):
            v = p.get(k)
            if isinstance(v, str) and v.strip():
                item[k] = v.strip()[:cap]
        refs = []
        for r in (p.get("refs") or [])[:8]:
            if isinstance(r, dict):
                refs.append({"tag": str(r.get("tag") or "")[:20],
                             "name": str(r.get("name") or "")[:120],
                             "role": str(r.get("role") or "")[:40]})
        if refs:
            item["refs"] = refs
        applied = [str(x)[:160] for x in (p.get("applied") or []) if str(x).strip()][:8]
        if applied:
            item["applied"] = applied
        d = p.get("duration_s")
        if isinstance(d, (int, float)) and d > 0:
            item["duration_s"] = float(d)
        norm.append(item)
    return {"episode_id": episode_id, "prompts": norm,
            "source": SOURCE, "package_id": package_id}


def receipt_task_id(package_id: str, shot_id: str) -> str:
    """确定性 task_id：重试幂等的依据（Suli 侧按它去重）。"""
    return f"{package_id}/{shot_id}/video"


def build_receipt_rows(items: List[Dict[str, Any]], package_id: str,
                       episode_id: str, project_id: str) -> List[Dict[str, Any]]:
    """逐镜回执行。字段按 Suli `receipts.REQUIRED`：
    `package_id/shot_id/task_id/engine/status` 必备。"""
    rows = []
    for p in items:
        if not isinstance(p, dict):
            continue
        sid = str(p.get("shot_id") or "").strip()
        if not sid:
            continue
        rows.append({
            "package_id": package_id,
            "shot_id": sid,
            "task_id": receipt_task_id(package_id, sid),
            "engine": str(p.get("engine") or "pixai").strip()[:20] or "pixai",
            "status": "done",
            "episode_id": episode_id,
            "project_id": project_id,
            "log_tail": ("autowatch video "
                         f"{p.get('gen_mode_eff', '')} refs={len(p.get('refs') or [])} "
                         f"{(p.get('ref_note') or '')[:200]}".strip())[:500],
        })
    return rows


def post_json(url: str, body: Dict[str, Any], timeout: int = 30) -> Any:
    """POST JSON 并解析 Suli 的 `{code, data}` 包裹（code!=0 抛错）。

    HTTP 层报错时把 Suli 的响应体带进异常信息（4001 缺字段 / 4002 未知集号等），
    调用方据此区分"可重试"与"永久拒绝"。"""
    import urllib.error
    req = urllib.request.Request(
        url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "ignore")[:300]
        except Exception:
            detail = ""
        raise RuntimeError(f"Suli {url} HTTP {e.code}: {detail}") from e
    if isinstance(resp, dict) and "code" in resp and resp.get("code") != 0:
        raise RuntimeError(f"Suli {url} 返回 code={resp.get('code')}: {resp.get('msg')}")
    return (resp or {}).get("data", resp) if isinstance(resp, dict) else resp


def is_durable_rejection(e: Exception) -> bool:
    """永久拒绝（重试也过不去）：Suli 校验类 4xx（未知集号/项目归属冲突等）。
    网络超时/5xx 返回 False（值得退避重试）。"""
    msg = str(e)
    return ("HTTP 400" in msg or "HTTP 409" in msg or "HTTP 422" in msg
            or "code=4001" in msg or "code=4002" in msg)


def get_json(url: str, timeout: int = 30) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def load_state(path: str) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(path: str, state: Dict[str, Any]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def pending_packages(inbox_root: str, state: Dict[str, Any], now: float) -> List[Path]:
    """本轮待处理：未 done、未被认领、退避期已过。stale 认领（超期）可接管。"""
    out = []
    pkgs = state.setdefault("packages", {})
    for d in inbox_package_dirs(inbox_root):
        st = pkgs.get(d.name)
        if isinstance(st, dict):
            if st.get("status") == "done":
                continue
            if st.get("status") == "processing":
                if now - float(st.get("claimed_at", 0) or 0) < CLAIM_TIMEOUT:
                    continue
            if now < float(st.get("next_retry", 0) or 0):
                continue
        out.append(d)
    # state 里残留、但目录已消失（Suli 同集重推会删旧包）：顺手清理。
    for pid in [k for k in pkgs if k not in {d.name for d in inbox_package_dirs(inbox_root)}]:
        pkgs.pop(pid, None)
    return out


def process_package(pkgdir: Path, *, run_video: Callable[[Dict[str, Any]], Dict[str, Any]],
                    poster: Callable[[str, Dict[str, Any]], Any],
                    getter: Callable[[str], Any],
                    suli_base: str) -> Dict[str, Any]:
    """处理单个包（纯编排，网络/插件全部可注入，单元测试不碰真实服务）。

    返回 `{"ok", "shots", "updated", "receipts_posted", "skipped_receipts"}`
    或抛错（调用方记 error + 退避）。
    """
    pkg = _read_json(pkgdir / "package.json")
    if not pkg:
        raise RuntimeError("包内 package.json 缺失或非法")
    episode_id = str(pkg.get("episode_id") or "").strip()
    if not episode_id:
        raise RuntimeError("包内缺 episode_id")
    shots = [s for s in (pkg.get("shots") or []) if isinstance(s, dict)]
    if not shots:
        return {"ok": True, "shots": 0, "updated": [], "receipts_posted": 0,
                "skipped_receipts": 0, "note": "空包，无镜可回"}
    character = load_character(pkgdir)
    out = run_video(build_video_inputs(pkg, character))
    items = out.get("video_prompts_json") or []
    if not items:
        raise RuntimeError("video_prompt 输出为空")
    body = build_push_body(items, episode_id, pkgdir.name)
    if not body["prompts"]:
        raise RuntimeError("可回传条目为空（缺 shot_id/prompt）")
    pushed = poster(f"{suli_base}/api/v1/scriptboard/shots/video-prompts/import", body) or {}
    updated = list((pushed or {}).get("updated") or [p["shot_id"] for p in body["prompts"]])

    # 回执去重：已登记过同 task_id 的镜不再 POST。
    existing: set = set()
    try:
        from urllib.parse import quote
        got = getter(f"{suli_base}/api/v1/receipts?package_id={quote(pkgdir.name)}")
        rows = (got or {}).get("data", got) if isinstance(got, dict) else got
        for r in (rows or []):
            if isinstance(r, dict) and r.get("task_id"):
                existing.add(str(r["task_id"]))
    except Exception:
        existing = set()
    project_id = str(pkg.get("project_id") or "")
    posted, skipped = 0, 0
    receipt_rejected: List[str] = []
    for row in build_receipt_rows(
            [p for p in items if p.get("shot_id") in set(updated)], pkgdir.name,
            episode_id, project_id):
        if row["task_id"] in existing:
            skipped += 1
            continue
        try:
            poster(f"{suli_base}/api/v1/receipts", row)
            posted += 1
        except Exception as e:
            if is_durable_rejection(e):
                # 集号已删/归属冲突：视频正文已落 scriptboard，重试也过不去，
                # 记 note 不重试（否则退避轮空转）。
                receipt_rejected.append(f"{row['shot_id']}:{str(e)[:120]}")
            else:
                raise
    res: Dict[str, Any] = {"ok": True, "shots": len(shots), "updated": updated,
                           "receipts_posted": posted, "skipped_receipts": skipped}
    if receipt_rejected:
        res["receipts_rejected"] = receipt_rejected
    return res


def scan_once(inbox_root: str, state_path: str, *, now: Optional[float] = None,
              run_video: Optional[Callable] = None,
              poster: Optional[Callable] = None,
              getter: Optional[Callable] = None,
              suli_base: str = "") -> Dict[str, Any]:
    """扫一轮收件箱。返回 `{"checked", "done", "errors"}`。"""
    now = time.time() if now is None else now
    run_video = run_video or default_run_video
    poster = poster or post_json
    getter = getter or get_json
    state = load_state(state_path)
    pkgs = state.setdefault("packages", {})
    summary = {"checked": 0, "done": [], "errors": {}}
    for d in pending_packages(inbox_root, state, now):
        summary["checked"] += 1
        st = pkgs.setdefault(d.name, {})
        st["status"] = "processing"
        st["claimed_at"] = now
        save_state(state_path, state)
        try:
            res = process_package(d, run_video=run_video, poster=poster,
                                  getter=getter, suli_base=suli_base)
            st.update({"status": "done", "at": now, "result": res,
                       "fails": 0, "next_retry": 0})
            summary["done"].append(d.name)
            _log().info(f"📥 [suli-autowatch] {d.name} 自动回执完成 "
                        f"shots={res.get('shots')} updated={len(res.get('updated') or [])} "
                        f"receipts={res.get('receipts_posted')}")
        except Exception as e:
            fails = int(st.get("fails", 0) or 0) + 1
            st.update({"status": "error", "error": str(e)[:500],
                       "fails": fails, "next_retry": now + _backoff_seconds(fails)})
            summary["errors"][d.name] = str(e)[:200]
            _log().warning(f"⚠️ [suli-autowatch] {d.name} 自动回执失败（{fails}次，退避"
                           f"{_backoff_seconds(fails)}s）: {e}")
        save_state(state_path, state)
    return summary


class SuliAutowatch:
    """收件箱自动回执守护（随 Flask 进程启停，与 GPUWatchdog 同 pattern）。"""

    @staticmethod
    def enabled() -> bool:
        return (os.environ.get("SULI_AUTOWATCH", "1") or "").strip() not in ("0", "false", "no")

    @staticmethod
    def interval() -> int:
        try:
            return max(10, int(os.environ.get("SULI_AUTOWATCH_INTERVAL", str(DEFAULT_INTERVAL))))
        except (TypeError, ValueError):
            return DEFAULT_INTERVAL

    @staticmethod
    def start(app) -> None:
        global _thread
        if not SuliAutowatch.enabled():
            _log().info("📥 [suli-autowatch] 未开启（SULI_AUTOWATCH=0），跳过")
            return
        if _thread is not None and _thread.is_alive():
            return
        _stop_event.clear()
        _thread = threading.Thread(target=SuliAutowatch._loop, args=(app,), daemon=True,
                                   name="suli-autowatch")
        _thread.start()
        _log().info(f"📥 [suli-autowatch] 自动回执已启动 | interval={SuliAutowatch.interval()}s")

    @staticmethod
    def stop() -> None:
        _stop_event.set()
        if _thread:
            _thread.join(timeout=5)

    @staticmethod
    def _loop(app) -> None:
        from src.api.core.pipeline_routes import _suli_inbox_dir
        try:
            suli_base = os.environ.get("SULI_API_BASE", "http://host.docker.internal:5001").rstrip("/")
            inbox = str(_suli_inbox_dir())
            state_path = str(Path(app.config["OUTPUT_DIR"]) / STATE_FILENAME)
        except Exception as e:
            _log().warning(f"⚠️ [suli-autowatch] 初始化失败，本轮跳过: {e}")
            return
        while not _stop_event.is_set():
            try:
                scan_once(inbox, state_path, suli_base=suli_base)
            except Exception as e:
                _log().warning(f"⚠️ [suli-autowatch] 扫描轮异常: {e}")
            _stop_event.wait(SuliAutowatch.interval())
