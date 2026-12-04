#!/usr/bin/env python3
"""L-Port node daemon — 在 Windows 宿主侧启停 ComfyUI 与 llama.cpp。

backend 容器不能直接创建/终止 Windows 进程；这个守护进程只绑定本地控制口，
由 backend 通过 host.docker.internal 调用。所有请求必须携带共享 token。

服务注册表刻意保持很小：ComfyUI 与 llama.cpp 是 L-Port 当前管理的两个本地
推理服务。新增服务应在这里显式注册，不能把任意 shell 暴露给容器。
"""

from __future__ import annotations

import base64
import hmac
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

COMFYUI_ROOT = Path(os.environ.get('LPORT_COMFYUI_ROOT') or r'D:\ComfyUI')
COMFYUI_PYTHON = Path(os.environ.get('LPORT_COMFYUI_PYTHON') or r'D:\envs\ComfyUI\python.exe')
COMFYUI_MAIN = COMFYUI_ROOT / 'main.py'
COMFYUI_LOG = COMFYUI_ROOT / 'logs' / 'lport_comfyui.out.log'
TOKEN_FILE = COMFYUI_ROOT / 'lport_node_token.txt'
DAEMON_LOG = COMFYUI_ROOT / 'logs' / 'lport_node_daemon.log'

LLAMA_ROOT = Path(os.environ.get('LPORT_LLAMA_ROOT') or r'D:\AI\llama')
LLAMA_SERVER = LLAMA_ROOT / 'build' / 'bin' / 'llama-server.exe'
LLAMA_MODEL = LLAMA_ROOT / 'models' / 'Qwen3.5-9B-abliterated-Q8_0.gguf'
LLAMA_TEMPLATE = LLAMA_ROOT / 'build' / 'qwen35-lenient.jinja'
LLAMA_LOG = LLAMA_ROOT / 'logs' / 'lport_llama.out.log'

CONTROL_HOST = '0.0.0.0'
CONTROL_PORT = 5055
COMFYUI_PORT = 8188
LLAMA_PORT = 8081
COMFYUI_START_ARGS = ['main.py', '--listen', '0.0.0.0', '--port', str(COMFYUI_PORT), '--disable-auto-launch']
LLAMA_START_ARGS = [
    '-m', 'models\\Qwen3.5-9B-abliterated-Q8_0.gguf',
    '-ngl', '22',
    '-c', '16384',
    '--cache-type-k', 'q8_0',
    '--cache-type-v', 'q8_0',
    '--host', '0.0.0.0',
    '--port', str(LLAMA_PORT),
    '--jinja',
    '--chat-template-file', 'build\\qwen35-lenient.jinja',
]
COMFYUI_START_TIMEOUT_SECONDS = 90.0
LLAMA_START_TIMEOUT_SECONDS = 180.0
STOP_TIMEOUT_SECONDS = 12.0
PROBE_TIMEOUT_SECONDS = 2.0
POLL_SECONDS = 1.0
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
LOCAL_POWERSHELL = r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
LOG_LOCK = threading.Lock()
CONTROL_LOCK = threading.Lock()
TOKEN = ''

SERVICES = ('comfyui', 'llama')
SERVICE_LABELS = {'comfyui': 'ComfyUI', 'llama': 'llama.cpp·Qwen3.5-9B'}
PROTECTED_PROCESS_NAMES = {
    'system', 'idle', 'registry', 'secure system', 'memory compression', 'vmmemwsl',
    'smss', 'csrss', 'wininit', 'winlogon', 'services', 'lsass', 'svchost',
    'dwm', 'explorer', 'fontdrvhost', 'sihost', 'ctfmon', 'taskhostw',
}


def log(message: str) -> None:
    line = f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {message}'
    with LOG_LOCK:
        DAEMON_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(DAEMON_LOG, 'a', encoding='utf-8') as handle:
            handle.write(line + '\n')


def read_token() -> str:
    token = (os.environ.get('LPORT_NODE_CONTROL_TOKEN') or '').strip()
    if token:
        return token
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text(encoding='utf-8').strip()
    return ''


def normalize_service(service: Any) -> str:
    name = str(service or 'comfyui').strip().lower()
    if name not in SERVICES:
        raise ValueError(f'不支持的服务: {service}')
    return name


def probe_json(port: int, path: str) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(
            f'http://127.0.0.1:{port}{path}',
            timeout=PROBE_TIMEOUT_SECONDS,
        ) as response:
            payload = json.loads(response.read().decode('utf-8', errors='replace'))
            return payload if isinstance(payload, dict) else None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def is_comfy_online() -> bool:
    return probe_json(COMFYUI_PORT, '/system_stats') is not None


def is_llama_online() -> bool:
    health = probe_json(LLAMA_PORT, '/health')
    return bool(health) and str(health.get('status') or '').lower() != 'error'


def comfy_vram_free_gb() -> float | None:
    stats = probe_json(COMFYUI_PORT, '/system_stats')
    if not stats:
        return None
    devices = stats.get('devices') or []
    if not devices:
        return None
    free = int(devices[0].get('vram_free') or 0)
    return round(free / (1024 ** 3), 2)


def run_powershell(script: str, timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    # pythonw 没有控制台，PowerShell 默认可能按 GBK 输出；显式统一成 UTF-8，
    # 否则 Python 的 text reader 会在中文系统名/进程名上抛 UnicodeDecodeError。
    prefix = (
        '[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n'
        '$OutputEncoding = [System.Text.Encoding]::UTF8\n'
    )
    encoded = base64.b64encode((prefix + script).encode('utf-16-le')).decode('ascii')
    return subprocess.run(
        [LOCAL_POWERSHELL, '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )


def find_comfy_pids() -> list[int]:
    script = r"""
$targets = Get-CimInstance Win32_Process | Where-Object {
  $_.Name -eq 'python.exe' -and
  $_.CommandLine -match 'main\.py' -and
  $_.CommandLine -match '--port\s+8188'
}
$targets | ForEach-Object { $_.ProcessId }
"""
    try:
        result = run_powershell(script)
    except subprocess.TimeoutExpired:
        log('查询 ComfyUI 进程超时')
        return []
    if result.returncode != 0:
        log(f'查询 ComfyUI 进程失败: {result.stderr.strip()[:200]}')
        return []
    return [int(line.strip()) for line in result.stdout.splitlines() if line.strip().isdigit()]


def find_llama_pids() -> list[int]:
    script = r"""
$targets = Get-CimInstance Win32_Process | Where-Object {
  $_.Name -eq 'llama-server.exe' -and
  $_.CommandLine -match 'Qwen3\.5-9B-abliterated-Q8_0\.gguf'
}
$targets | ForEach-Object { $_.ProcessId }
"""
    try:
        result = run_powershell(script)
    except subprocess.TimeoutExpired:
        log('查询 llama.cpp 进程超时')
        return []
    if result.returncode != 0:
        log(f'查询 llama.cpp 进程失败: {result.stderr.strip()[:200]}')
        return []
    return [int(line.strip()) for line in result.stdout.splitlines() if line.strip().isdigit()]


def find_pids(service: str) -> list[int]:
    return find_llama_pids() if normalize_service(service) == 'llama' else find_comfy_pids()


def normalize_process_name(name: Any) -> str:
    return str(name or '').strip().lower().removesuffix('.exe')


def process_info(pid: int) -> dict[str, Any] | None:
    script = rf"""
$p = Get-CimInstance Win32_Process -Filter "ProcessId = {int(pid)}"
if ($p) {{
  [pscustomobject]@{{
    pid = $p.ProcessId
    name = $p.Name
    command_line = $p.CommandLine
  }} | ConvertTo-Json -Compress
}}
"""
    try:
        result = run_powershell(script, timeout=8.0)
    except subprocess.TimeoutExpired:
        raise ValueError('查询进程超时') from None
    stdout = (result.stdout or '').strip()
    if result.returncode != 0 or not stdout:
        return None
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def stop_process(pid: int, expected_name: str, reason: str = '') -> dict[str, Any]:
    pid = int(pid)
    if pid <= 4:
        raise ValueError(f'拒绝停止系统 PID {pid}')
    if pid == os.getpid():
        raise ValueError('拒绝停止守护进程自身')
    expected = normalize_process_name(expected_name)
    if not expected:
        raise ValueError('必须提供要停止的进程名，作为 PID 校验')
    info = process_info(pid)
    if not info:
        raise ValueError(f'PID {pid} 不存在或已经退出')
    actual = normalize_process_name(info.get('name'))
    if actual != expected:
        raise ValueError(f'PID {pid} 当前进程是「{info.get("name")}」，与请求的「{expected_name}」不一致')
    if actual in PROTECTED_PROCESS_NAMES:
        raise ValueError(f'进程「{info.get("name")}」属于系统关键进程，拒绝停止')
    log(f'停止进程: pid={pid} name={info.get("name")} reason={reason[:120]}')
    killed = subprocess.run(
        ['taskkill', '/PID', str(pid), '/F'],
        capture_output=True,
        check=False,
        creationflags=CREATE_NO_WINDOW,
    )
    gone = wait_until(lambda: process_info(pid) is None, 6.0)
    if not gone:
        stderr = (killed.stderr or b'').decode('utf-8', errors='replace')[:200]
        raise ValueError(f'进程 {pid} 停止失败: {stderr or "仍存在"}')
    return {
        'ok': True,
        'action': 'process_stop',
        'pid': pid,
        'name': info.get('name'),
        'status': 'stopped',
        'message': f'已停止进程「{info.get("name")}」（PID {pid}）',
    }


def wait_until(predicate: Callable[[], bool], timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(POLL_SECONDS)
    return predicate()


def comfy_status() -> dict[str, Any]:
    pids = find_comfy_pids()
    online = is_comfy_online()
    return {
        'ok': True,
        'action': 'status',
        'service': 'comfyui',
        'label': SERVICE_LABELS['comfyui'],
        'status': 'online' if online else 'offline',
        'online': online,
        'pids': pids,
        'port': COMFYUI_PORT,
        'vram_free_gb': comfy_vram_free_gb() if online else None,
    }


def llama_status() -> dict[str, Any]:
    pids = find_llama_pids()
    online = is_llama_online()
    status = 'online' if online else ('starting' if pids else 'offline')
    return {
        'ok': True,
        'action': 'status',
        'service': 'llama',
        'label': SERVICE_LABELS['llama'],
        'status': status,
        'online': online,
        'pids': pids,
        'port': LLAMA_PORT,
        'model': LLAMA_MODEL.name,
    }


def status(service: str = 'comfyui') -> dict[str, Any]:
    return llama_status() if normalize_service(service) == 'llama' else comfy_status()


def comfy_start() -> dict[str, Any]:
    if is_comfy_online() or find_comfy_pids():
        return {'ok': True, 'action': 'start', 'service': 'comfyui', 'status': 'already_running',
                'message': 'ComfyUI 已在运行'}
    if not COMFYUI_MAIN.exists():
        raise ValueError(f'ComfyUI 主程序不存在: {COMFYUI_MAIN}')
    if not COMFYUI_PYTHON.exists():
        raise ValueError(f'ComfyUI Python 不存在: {COMFYUI_PYTHON}')
    COMFYUI_LOG.parent.mkdir(parents=True, exist_ok=True)
    log('启动 ComfyUI')
    with open(COMFYUI_LOG, 'ab') as handle:
        process = subprocess.Popen(
            [str(COMFYUI_PYTHON), *COMFYUI_START_ARGS],
            cwd=str(COMFYUI_ROOT),
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
    if not wait_until(is_comfy_online, COMFYUI_START_TIMEOUT_SECONDS):
        return {
            'ok': False,
            'action': 'start',
            'service': 'comfyui',
            'status': 'starting',
            'pid': process.pid,
            'message': 'ComfyUI 进程已拉起，但在 90 秒内未完成就绪',
        }
    return {
        'ok': True,
        'action': 'start',
        'service': 'comfyui',
        'status': 'online',
        'pid': process.pid,
        'vram_free_gb': comfy_vram_free_gb(),
        'message': 'ComfyUI 已启动',
    }


def llama_start() -> dict[str, Any]:
    if is_llama_online() or find_llama_pids():
        return {'ok': True, 'action': 'start', 'service': 'llama', 'status': 'already_running',
                'message': 'llama.cpp 已在运行'}
    for path, label in ((LLAMA_SERVER, 'llama-server'), (LLAMA_MODEL, '模型'), (LLAMA_TEMPLATE, '聊天模板')):
        if not path.exists():
            raise ValueError(f'llama.cpp {label}不存在: {path}')
    LLAMA_LOG.parent.mkdir(parents=True, exist_ok=True)
    log('启动 llama.cpp')
    with open(LLAMA_LOG, 'ab') as handle:
        process = subprocess.Popen(
            [str(LLAMA_SERVER), *LLAMA_START_ARGS],
            cwd=str(LLAMA_ROOT),
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )
    if not wait_until(is_llama_online, LLAMA_START_TIMEOUT_SECONDS):
        returncode = process.poll()
        return {
            'ok': False,
            'action': 'start',
            'service': 'llama',
            'status': 'starting' if returncode is None else 'failed',
            'pid': process.pid,
            'returncode': returncode,
            'message': (
                'llama.cpp 进程已拉起，但在 180 秒内未完成就绪'
                if returncode is None else
                f'llama.cpp 进程启动后退出，returncode={returncode}；查看 {LLAMA_LOG}'
            ),
        }
    return {
        'ok': True,
        'action': 'start',
        'service': 'llama',
        'status': 'online',
        'pid': process.pid,
        'port': LLAMA_PORT,
        'model': LLAMA_MODEL.name,
        'message': 'llama.cpp 已启动',
    }


def stop_service(service: str) -> dict[str, Any]:
    service = normalize_service(service)
    pids = find_pids(service)
    online = is_llama_online() if service == 'llama' else is_comfy_online()
    if not pids:
        if online:
            raise ValueError(f'{SERVICE_LABELS[service]} 在线但找不到对应进程，拒绝猜测停止')
        return {'ok': True, 'action': 'stop', 'service': service, 'status': 'already_stopped',
                'message': f'{SERVICE_LABELS[service]} 未运行'}
    log(f'停止 {SERVICE_LABELS[service]}: pids={pids}')
    for pid in pids:
        subprocess.run(
            ['taskkill', '/PID', str(pid), '/T', '/F'],
            capture_output=True,
            check=False,
            creationflags=CREATE_NO_WINDOW,
        )
    stopped = wait_until(
        lambda: not (is_llama_online() if service == 'llama' else is_comfy_online()) and not find_pids(service),
        STOP_TIMEOUT_SECONDS,
    )
    return {
        'ok': stopped,
        'action': 'stop',
        'service': service,
        'status': 'stopped' if stopped else 'stopping',
        'pids': pids,
        'message': f'{SERVICE_LABELS[service]} 已停止' if stopped else f'{SERVICE_LABELS[service]} 停止指令已下发，但服务仍在响应',
    }


def start_service(service: str) -> dict[str, Any]:
    return llama_start() if normalize_service(service) == 'llama' else comfy_start()


def control(service: str, action: str) -> dict[str, Any]:
    service = normalize_service(service)
    if action == 'status':
        return status(service)
    if action == 'start':
        return start_service(service)
    if action == 'stop':
        return stop_service(service)
    if action == 'restart':
        stopped = stop_service(service)
        if not stopped.get('ok'):
            return stopped
        started = start_service(service)
        started['action'] = 'restart'
        return started
    raise ValueError(f'不支持的动作: {action}')


def system_snapshot() -> dict[str, Any]:
    script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average
$memTotal = [int64]$os.TotalVisibleMemorySize * 1024
$memFree = [int64]$os.FreePhysicalMemory * 1024
$nvidiaSmi = (Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue).Source
if (-not $nvidiaSmi) { $nvidiaSmi = 'C:\Windows\System32\nvidia-smi.exe' }
$gpuRaw = @(& $nvidiaSmi --query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu --format=csv,noheader,nounits 2>$null)
$gpus = @()
foreach ($line in $gpuRaw) {
  if ($line -and $line.Trim()) {
    $parts = $line -split ','
    $gpus += [pscustomobject]@{
      name = $parts[0].Trim()
      total_mb = [double]$parts[1]
      used_mb = [double]$parts[2]
      free_mb = [double]$parts[3]
      util_percent = [double]$parts[4]
    }
  }
}
$disks = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object {
  [pscustomobject]@{
    drive = $_.DeviceID
    total_gb = [math]::Round($_.Size / 1GB, 1)
    free_gb = [math]::Round($_.FreeSpace / 1GB, 1)
  }
})
$procs = @(Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 12 | ForEach-Object {
  [pscustomobject]@{
    pid = $_.Id
    name = $_.ProcessName
    working_set_mb = [math]::Round($_.WorkingSet64 / 1MB, 1)
  }
})
$gpuCounters = @()
try {
  $gpuCounters = @((Get-Counter '\GPU Process Memory(*)\Local Usage' -SampleInterval 1 -MaxSamples 1 -ErrorAction Stop).CounterSamples)
} catch {}
$gpuProcesses = @()
foreach ($sample in $gpuCounters) {
  if ($sample.CookedValue -le 0) { continue }
  if ($sample.InstanceName -match 'pid_([0-9]+)_') {
    $processId = [int]$Matches[1]
    $proc = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($proc) {
      $gpuProcesses += [pscustomobject]@{
        pid = $processId
        name = $proc.ProcessName
        local_mb = [math]::Round([double]$sample.CookedValue / 1MB, 1)
      }
    }
  }
}
$gpuProcesses = @($gpuProcesses | Sort-Object local_mb -Descending | Select-Object -First 12)
$cpuLoad = $null
if ($null -ne $cpu.Average) { $cpuLoad = [math]::Round([double]$cpu.Average, 1) }
$memUsedPercent = $null
if ($memTotal -gt 0) { $memUsedPercent = [math]::Round((($memTotal - $memFree) / $memTotal) * 100, 1) }
[pscustomobject]@{
  os = $os.Caption
  os_version = $os.Version
  uptime_hours = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1)
  cpu_load_percent = $cpuLoad
  memory = [pscustomobject]@{
    total_gb = [math]::Round($memTotal / 1GB, 1)
    free_gb = [math]::Round($memFree / 1GB, 1)
    used_percent = $memUsedPercent
  }
  gpus = $gpus
  gpu_processes = $gpuProcesses
  disks = $disks
  top_processes = $procs
} | ConvertTo-Json -Depth 6 -Compress
"""
    try:
        result = run_powershell(script, timeout=25.0)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('系统快照超时') from exc
    if result.returncode != 0:
        stderr = (result.stderr or '').strip()
        stdout = (result.stdout or '').strip()
        raise ValueError(f'系统快照失败: {(stderr or stdout)[:300]}')
    stdout = (result.stdout or '').strip()
    stderr = (result.stderr or '').strip()
    if not stdout:
        raise ValueError(f'系统快照无输出: rc={result.returncode} stderr={stderr[:300]}')
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f'系统快照不是合法 JSON: {stdout[:200]}') from exc
    return {
        'ok': True,
        'action': 'system',
        'services': {
            'comfyui': comfy_status(),
            'llama': llama_status(),
        },
        'system': data,
    }


def query_service(path: str) -> str:
    parsed = urllib.parse.urlparse(path)
    values = urllib.parse.parse_qs(parsed.query)
    return normalize_service((values.get('service') or ['comfyui'])[0])


class ControlHandler(BaseHTTPRequestHandler):
    server_version = 'L-PortNodeDaemon/1.2'

    def log_message(self, fmt: str, *args: Any) -> None:
        log(f'{self.client_address[0]} {fmt % args}')

    def _send(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        return hmac.compare_digest(self.headers.get('X-LPort-Token', ''), TOKEN)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/health':
            self._send(200, {'ok': True, 'service': 'lport-node-daemon', 'version': '1.2'})
            return
        if parsed.path in ('/status', '/system'):
            if not self._authorized():
                self._send(401, {'ok': False, 'error': 'invalid token'})
                return
            try:
                if parsed.path == '/system':
                    self._send(200, system_snapshot())
                else:
                    with CONTROL_LOCK:
                        self._send(200, status(query_service(self.path)))
            except Exception as exc:
                log(f'{parsed.path} 请求失败: {exc}')
                self._send(500, {'ok': False, 'error': str(exc)})
            return
        self._send(404, {'ok': False, 'error': 'not found'})

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path not in ('/control', '/process/stop'):
            self._send(404, {'ok': False, 'error': 'not found'})
            return
        if not self._authorized():
            self._send(401, {'ok': False, 'error': 'invalid token'})
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
            payload = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
            with CONTROL_LOCK:
                if path == '/process/stop':
                    result = stop_process(
                        int(payload.get('pid') or 0),
                        str(payload.get('name') or ''),
                        str(payload.get('reason') or ''),
                    )
                else:
                    service = normalize_service(payload.get('service') or 'comfyui')
                    action = str(payload.get('action') or '').strip()
                    result = control(service, action)
            self._send(200, result)
        except Exception as exc:
            log(f'控制请求失败: {exc}')
            self._send(500, {'ok': False, 'error': str(exc)})


def main() -> None:
    global TOKEN
    TOKEN = read_token()
    if not TOKEN:
        log(f'缺少节点控制 token: {TOKEN_FILE}')
        raise SystemExit(2)
    if not TOKEN_FILE.exists():
        TOKEN_FILE.write_text(TOKEN, encoding='utf-8')
    log(f'L-Port node daemon 启动: {CONTROL_HOST}:{CONTROL_PORT}')
    server = ThreadingHTTPServer((CONTROL_HOST, CONTROL_PORT), ControlHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log('L-Port node daemon 停止')
        server.server_close()


if __name__ == '__main__':
    main()
