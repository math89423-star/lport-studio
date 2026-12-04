"""资源库更新 API — 前端触发 gchar / Anima-Style-Explorer / 桥接数据更新。

触发 scripts/update_resources.py，同步执行，返回 stdout/stderr 供前端展示。
"""
import json
import os
import subprocess
import sys

from flask import Blueprint, jsonify, Response

from src.utils.logger import global_logger

settings_resources_bp = Blueprint('settings_resources', __name__)

# 项目根目录 (api/settings/ → 向上 4 级到项目根)
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
_UPDATE_SCRIPT = os.path.join(_PROJECT_ROOT, "scripts", "update_resources.py")
_BRIDGE_FILE = os.path.join(
    _PROJECT_ROOT, "third", "sdxl_assets", "glossary", "data", "gchar_zh_en_bridge.json"
)
_ANIMA_DIR = os.path.join(_PROJECT_ROOT, "third", "external_sources", "Anima-Style-Explorer")


def _get_gchar_version() -> str:
    """获取已安装的 gchar 版本。"""
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", "show", "gchar"],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode == 0:
            for line in r.stdout.split("\n"):
                if line.startswith("Version:"):
                    return line.split(":")[1].strip()
    except Exception:
        pass
    return "unknown"


def _get_anima_head() -> str:
    """获取 Anima-Style-Explorer 的 HEAD commit (短哈希)。"""
    if not os.path.isdir(os.path.join(_ANIMA_DIR, ".git")):
        return "not installed"
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=_ANIMA_DIR, capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _get_bridge_count() -> int:
    """获取 gchar 桥接条目数。"""
    if not os.path.exists(_BRIDGE_FILE):
        return 0
    try:
        with open(_BRIDGE_FILE, "r", encoding="utf-8") as f:
            return len(json.load(f))
    except Exception:
        return 0


@settings_resources_bp.route('/', strict_slashes=False, methods=['GET'])
def get_resources_status() -> tuple[Response, int]:
    """返回当前资源版本状态。"""
    return jsonify({
        "data": {
            "gchar_version": _get_gchar_version(),
            "anima_head": _get_anima_head(),
            "bridge_entries": _get_bridge_count(),
        }
    }), 200


@settings_resources_bp.route('/update', strict_slashes=False, methods=['POST'])
def update_resources() -> tuple[Response, int]:
    """执行资源更新脚本，返回执行结果。"""
    if not os.path.exists(_UPDATE_SCRIPT):
        global_logger.error(f"[ResourceUpdate] 更新脚本不存在: {_UPDATE_SCRIPT}")
        return jsonify({"error": "更新脚本不存在", "success": False}), 500

    global_logger.info("[ResourceUpdate] 开始执行资源更新...")
    # 临时允许 HF Hub 联网 — 生产环境默认 HF_HUB_OFFLINE=1,
    # 用户手动触发更新时放开网络以拉取最新数据, 更新完成后恢复。
    prev_offline = os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ["HF_HUB_OFFLINE"] = "0"
    global_logger.info("[ResourceUpdate] HF_HUB_OFFLINE 临时设为 0, 允许联网拉取")
    try:
        r = subprocess.run(
            [sys.executable, _UPDATE_SCRIPT],
            cwd=_PROJECT_ROOT,
            capture_output=True, text=True, timeout=180,  # pip install 可能较慢
        )
        stdout = r.stdout[-4000:] if len(r.stdout) > 4000 else r.stdout  # 截断超长输出
        stderr = r.stderr[-2000:] if len(r.stderr) > 2000 else r.stderr

        if r.returncode == 0:
            global_logger.info("[ResourceUpdate] 更新完成")
        else:
            global_logger.warning(f"[ResourceUpdate] 更新脚本返回非零: {r.returncode}")

        return jsonify({
            "success": r.returncode == 0,
            "stdout": stdout,
            "stderr": stderr,
            "returncode": r.returncode,
            # 返回更新后的状态
            "gchar_version": _get_gchar_version(),
            "anima_head": _get_anima_head(),
            "bridge_entries": _get_bridge_count(),
        }), 200
    except subprocess.TimeoutExpired:
        global_logger.error("[ResourceUpdate] 更新超时")
        return jsonify({"error": "更新超时 (3分钟)", "success": False}), 500
    except Exception as e:
        global_logger.error(f"[ResourceUpdate] 更新异常: {e}")
        return jsonify({"error": str(e), "success": False}), 500
    finally:
        # 恢复离线模式 (无论更新成功/失败/超时)
        if prev_offline is not None:
            os.environ["HF_HUB_OFFLINE"] = prev_offline
        else:
            os.environ.pop("HF_HUB_OFFLINE", None)
        global_logger.info("[ResourceUpdate] HF_HUB_OFFLINE 已恢复")
