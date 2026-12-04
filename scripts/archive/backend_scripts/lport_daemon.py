#!/usr/bin/env python3
"""
L-Port Daemon - ComfyUI 进程管理守护进程

职责：
- 独立于 ComfyUI 运行的守护进程
- 负责启动/停止/重启 ComfyUI 进程
- 管理 ComfyUI 启动参数
- 监控 ComfyUI 进程健康状态
- 提供独立的 HTTP API（默认端口 5001）

设计原则：
- 绝对不修改 ComfyUI 源码
- 作为独立进程运行，不依赖 ComfyUI
- 通过 subprocess 管理 ComfyUI 进程
"""

import os
import sys
import json
import time
import signal
import psutil
import subprocess
import threading
import hashlib
import hmac as hmac_mod
import shutil
from pathlib import Path
from typing import Optional, Dict, Any
from flask import Flask, jsonify, request
from flask_cors import CORS

# ============================================================================
# 配置
# ============================================================================

# Daemon 监听端口（独立于 ComfyUI 的 8188）
DAEMON_PORT = 5001

# ComfyUI 根目录
COMFYUI_ROOT = Path(r"D:\ComfyUI")

# ComfyUI conda 环境名称
COMFYUI_CONDA_ENV = "comfyui"

# ComfyUI 主程序入口
COMFYUI_MAIN = COMFYUI_ROOT / "main.py"

# 启动参数配置文件（保存在项目根目录的 config 文件夹）
PROJECT_ROOT = Path(__file__).parent.parent.parent.absolute()
STARTUP_ARGS_FILE = PROJECT_ROOT / "config" / "comfyui_startup_args.json"

# PID 文件（记录 ComfyUI 进程 ID，保存在项目根目录的 data 文件夹）
PID_FILE = PROJECT_ROOT / "data" / ".comfyui.pid"

# 日志文件（保存在项目根目录的 logs 文件夹）
LOG_FILE = PROJECT_ROOT / "logs" / "lport_daemon.log"

# ============================================================================
# 全局状态
# ============================================================================

# ComfyUI 进程对象
comfyui_process: Optional[subprocess.Popen] = None

# 进程锁（防止并发启动/停止）
process_lock = threading.Lock()

# ============================================================================
# 日志工具
# ============================================================================

def log(message: str, level: str = "INFO"):
    """写入日志"""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{timestamp}] [{level}] {message}\n"

    # 打印到控制台
    print(log_line.strip())

    # 写入日志文件
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_line)
    except Exception as e:
        print(f"写入日志失败: {e}")

# ============================================================================
# 启动参数管理
# ============================================================================

def load_startup_args() -> list:
    """加载启动参数"""
    if not STARTUP_ARGS_FILE.exists():
        log("启动参数文件不存在，使用默认参数")
        return []

    try:
        with open(STARTUP_ARGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            args = data.get("args", [])
            log(f"加载启动参数: {args}")
            return args
    except Exception as e:
        log(f"加载启动参数失败: {e}", "ERROR")
        return []

def save_startup_args(args: list):
    """保存启动参数"""
    try:
        with open(STARTUP_ARGS_FILE, "w", encoding="utf-8") as f:
            json.dump({"args": args}, f, indent=2, ensure_ascii=False)
        log(f"保存启动参数: {args}")
    except Exception as e:
        log(f"保存启动参数失败: {e}", "ERROR")
        raise

# ============================================================================
# PID 管理
# ============================================================================

def save_pid(pid: int):
    """保存进程 ID"""
    try:
        with open(PID_FILE, "w") as f:
            f.write(str(pid))
        log(f"保存 PID: {pid}")
    except Exception as e:
        log(f"保存 PID 失败: {e}", "ERROR")

def load_pid() -> Optional[int]:
    """加载进程 ID"""
    if not PID_FILE.exists():
        return None

    try:
        with open(PID_FILE, "r") as f:
            pid = int(f.read().strip())
        return pid
    except Exception as e:
        log(f"加载 PID 失败: {e}", "ERROR")
        return None

def clear_pid():
    """清除 PID 文件"""
    try:
        if PID_FILE.exists():
            PID_FILE.unlink()
        log("清除 PID 文件")
    except Exception as e:
        log(f"清除 PID 文件失败: {e}", "ERROR")

# ============================================================================
# 进程管理
# ============================================================================

def is_process_running(pid: int) -> bool:
    """检查进程是否运行"""
    try:
        process = psutil.Process(pid)
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False

def get_comfyui_status() -> Dict[str, Any]:
    """获取 ComfyUI 进程状态"""
    global comfyui_process

    # 检查全局进程对象
    if comfyui_process is not None:
        try:
            # 检查进程是否还在运行
            if comfyui_process.poll() is None:
                return {
                    "status": "running",
                    "pid": comfyui_process.pid,
                    "message": "ComfyUI 正在运行"
                }
            else:
                # 进程已退出
                exit_code = comfyui_process.returncode
                comfyui_process = None
                clear_pid()
                return {
                    "status": "stopped",
                    "pid": None,
                    "message": f"ComfyUI 已停止（退出码: {exit_code}）"
                }
        except Exception as e:
            log(f"检查进程状态失败: {e}", "ERROR")
            comfyui_process = None

    # 检查 PID 文件
    pid = load_pid()
    if pid is not None:
        if is_process_running(pid):
            return {
                "status": "running",
                "pid": pid,
                "message": "ComfyUI 正在运行（从 PID 文件恢复）"
            }
        else:
            # PID 文件存在但进程不在
            clear_pid()

    return {
        "status": "stopped",
        "pid": None,
        "message": "ComfyUI 未运行"
    }

def start_comfyui(args: Optional[list] = None) -> Dict[str, Any]:
    """启动 ComfyUI"""
    global comfyui_process

    with process_lock:
        # 检查是否已经在运行
        status = get_comfyui_status()
        if status["status"] == "running":
            log("ComfyUI 已在运行，无需重复启动", "WARNING")
            return {
                "success": False,
                "message": "ComfyUI 已在运行",
                "pid": status["pid"]
            }

        # 检查 main.py 是否存在
        if not COMFYUI_MAIN.exists():
            log(f"ComfyUI 主程序不存在: {COMFYUI_MAIN}", "ERROR")
            return {
                "success": False,
                "message": f"ComfyUI 主程序不存在: {COMFYUI_MAIN}"
            }

        # 保存启动参数
        if args is not None:
            save_startup_args(args)
        else:
            args = load_startup_args()

        # 构建启动命令（使用 conda 环境）
        conda_exe = shutil.which("conda") or "conda"
        cmd = [conda_exe, "run", "-n", COMFYUI_CONDA_ENV, "python", str(COMFYUI_MAIN)] + args

        log(f"启动 ComfyUI: {' '.join(cmd)}")

        try:
            # 启动进程（不阻塞）
            comfyui_process = subprocess.Popen(
                cmd,
                cwd=str(COMFYUI_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
            )

            # 保存 PID
            save_pid(comfyui_process.pid)

            log(f"ComfyUI 启动成功，PID: {comfyui_process.pid}")

            return {
                "success": True,
                "message": "ComfyUI 启动成功",
                "pid": comfyui_process.pid,
                "args": args
            }

        except Exception as e:
            log(f"启动 ComfyUI 失败: {e}", "ERROR")
            comfyui_process = None
            return {
                "success": False,
                "message": f"启动失败: {str(e)}"
            }

def stop_comfyui(force: bool = False) -> Dict[str, Any]:
    """停止 ComfyUI"""
    global comfyui_process

    with process_lock:
        # 检查是否在运行
        status = get_comfyui_status()
        if status["status"] == "stopped":
            log("ComfyUI 未运行，无需停止", "WARNING")
            return {
                "success": True,
                "message": "ComfyUI 未运行"
            }

        pid = status["pid"]
        log(f"停止 ComfyUI (PID: {pid}, force: {force})")

        try:
            process = psutil.Process(pid)

            if force:
                # 强制终止
                process.kill()
                log(f"强制终止 ComfyUI (PID: {pid})")
            else:
                # 优雅停止
                if sys.platform == "win32":
                    # Windows: 发送 CTRL_BREAK_EVENT
                    process.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    # Unix: 发送 SIGTERM
                    process.terminate()

                log(f"发送停止信号到 ComfyUI (PID: {pid})")

                # 等待进程退出（最多 10 秒）
                try:
                    process.wait(timeout=10)
                    log(f"ComfyUI 已优雅退出 (PID: {pid})")
                except psutil.TimeoutExpired:
                    log(f"等待超时，强制终止 ComfyUI (PID: {pid})", "WARNING")
                    process.kill()

            # 清理状态
            comfyui_process = None
            clear_pid()

            return {
                "success": True,
                "message": "ComfyUI 已停止",
                "pid": pid
            }

        except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
            log(f"停止 ComfyUI 失败: {e}", "ERROR")
            # 清理状态
            comfyui_process = None
            clear_pid()
            return {
                "success": False,
                "message": f"停止失败: {str(e)}"
            }

def restart_comfyui(args: Optional[list] = None) -> Dict[str, Any]:
    """重启 ComfyUI"""
    log("重启 ComfyUI")

    # 先停止
    stop_result = stop_comfyui()
    if not stop_result["success"]:
        return {
            "success": False,
            "message": f"停止失败: {stop_result['message']}"
        }

    # 等待 2 秒确保进程完全退出
    time.sleep(2)

    # 再启动
    start_result = start_comfyui(args)
    return start_result

# ============================================================================
# Flask API
# ============================================================================

app = Flask(__name__)
CORS(app)

HMAC_SECRET = os.environ.get('LPORT_HMAC_SECRET', 'lport-default-hmac-secret')
HMAC_TIMESTAMP_TOLERANCE = 300

@app.before_request
def verify_hmac():
    if request.path == '/lport/api/daemon/health':
        return None
    ts = request.headers.get('X-LPort-Timestamp', '')
    sig = request.headers.get('X-LPort-Signature', '')
    if not ts or not sig:
        return None  # 向后兼容：无签名时放行，待全面部署后改为 403
    try:
        if abs(time.time() - int(ts)) > HMAC_TIMESTAMP_TOLERANCE:
            return jsonify({"error": "timestamp expired"}), 403
    except ValueError:
        return jsonify({"error": "invalid timestamp"}), 403
    body = request.get_data()
    expected = hmac_mod.new(HMAC_SECRET.encode(), ts.encode() + body, hashlib.sha256).hexdigest()
    if not hmac_mod.compare_digest(sig, expected):
        return jsonify({"error": "invalid signature"}), 403

@app.route("/lport/api/comfyui/status", methods=["GET"])
def api_status():
    """获取 ComfyUI 状态"""
    status = get_comfyui_status()
    return jsonify(status)

@app.route("/lport/api/comfyui/start", methods=["POST"])
def api_start():
    """启动 ComfyUI"""
    data = request.get_json() or {}
    args = data.get("args", [])

    result = start_comfyui(args)
    return jsonify(result), 200 if result["success"] else 500

@app.route("/lport/api/comfyui/stop", methods=["POST"])
def api_stop():
    """停止 ComfyUI"""
    data = request.get_json() or {}
    force = data.get("force", False)

    result = stop_comfyui(force)
    return jsonify(result), 200 if result["success"] else 500

@app.route("/lport/api/comfyui/restart", methods=["POST"])
def api_restart():
    """重启 ComfyUI"""
    data = request.get_json() or {}
    args = data.get("args")

    result = restart_comfyui(args)
    return jsonify(result), 200 if result["success"] else 500

@app.route("/lport/api/daemon/health", methods=["GET"])
def api_health():
    """Daemon 健康检查"""
    return jsonify({
        "status": "healthy",
        "message": "L-Port Daemon 运行正常",
        "version": "1.0.0"
    })

# ============================================================================
# 主程序
# ============================================================================

def cleanup_on_exit():
    """退出时清理"""
    global comfyui_process

    log("Daemon 正在退出，清理资源...")

    if comfyui_process is not None:
        try:
            log(f"停止 ComfyUI 进程 (PID: {comfyui_process.pid})")
            comfyui_process.terminate()
            comfyui_process.wait(timeout=5)
        except Exception as e:
            log(f"清理进程失败: {e}", "ERROR")

def signal_handler(signum, frame):
    """信号处理"""
    log(f"收到信号 {signum}，准备退出")
    cleanup_on_exit()
    sys.exit(0)

def main():
    """主函数"""
    log("=" * 60)
    log("L-Port Daemon 启动")
    log(f"ComfyUI 根目录: {COMFYUI_ROOT}")
    log(f"ComfyUI Conda 环境: {COMFYUI_CONDA_ENV}")
    log(f"监听端口: {DAEMON_PORT}")
    log("=" * 60)

    # 注册信号处理
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 检查是否有遗留的 ComfyUI 进程
    status = get_comfyui_status()
    if status["status"] == "running":
        log(f"检测到 ComfyUI 正在运行 (PID: {status['pid']})")

    # 启动 Flask 服务器
    try:
        log(f"启动 HTTP 服务器，监听端口 {DAEMON_PORT}")
        app.run(
            host="0.0.0.0",
            port=DAEMON_PORT,
            debug=False,
            use_reloader=False
        )
    except Exception as e:
        log(f"启动服务器失败: {e}", "ERROR")
        cleanup_on_exit()
        sys.exit(1)

if __name__ == "__main__":
    main()
