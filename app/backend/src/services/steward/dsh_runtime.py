"""Steward 的 DeepSeek Harness（dsh）运行时。

一个 `/agent` 会话对应一个 dsh session：`dsh_session_id` 存在
`copilot_sessions.source_meta`，每轮用短命 `dsh headless --json` 续跑。
DSH 负责文件/命令/检索与工具循环；Steward 的 11 个工具经 stdio MCP 桥
回到 `/api/steward/runtime/tool`，仍只在后端创建审批卡。

安全边界：
- 每会话独立工作区 `data/steward_workspace/<session>`，DSH cwd 指向它；
- DSH 以非 root 用户运行；审批模式使用 `workspace-write`，完全模式使用
  `danger-full-access`，由 Steward 执行权限设置逐轮决定；bwrap/Landlock 仍由 dsh 自带；
- 只注入当前模型 key、MCP 一次性 token、代理变量；不注入 DB/Redis/Docker；
- 运行时 patch 含 token，运行结束立即删除。
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.core.config import Config
from src.core.extensions import db
from src.models.config_model import LLMConfig
from src.services.ai.copilot.session_service import CopilotSessionService
from src.services.ai.streaming_service import StreamCallback
from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.chat_service import StewardChatService
from src.services.steward.permission_service import StewardPermissionService
from src.services.steward.prompt_loader import StewardPromptLoader
from src.services.steward.runtime_auth import issue as issue_runtime_token
from src.services.steward.session_service import StewardSessionService
from src.utils.logger import global_logger


class DshEventAdapter:
    """把 dsh NDJSON 事件翻译成现有 StreamCallback 事件。"""

    def __init__(self, callback: StreamCallback) -> None:
        self.callback = callback
        self.session_id: Optional[str] = None
        self.final_text = ''
        self.text_parts: list[str] = []
        self.usage: dict[str, Any] = {}
        self.tool_calls = 0
        self.approval_tokens: set[str] = set()
        self._call_names: dict[str, str] = {}

    def handle(self, event: dict[str, Any]) -> None:
        event_type = event.get('type')
        if event_type == 'session':
            sid = event.get('sessionId') or event.get('session_id')
            if isinstance(sid, str) and sid:
                self.session_id = sid
            return

        if event_type == 'status':
            phase = event.get('phase')
            if phase == 'turn_start':
                self.callback.on_section('青汐正在核对资源状态')
            elif phase == 'step_start':
                self.callback.on_section('正在推理')
            usage = event.get('usage')
            if isinstance(usage, dict):
                self.usage.update(usage)
            return

        if event_type == 'tool_call':
            call_id = str(event.get('callId') or event.get('call_id') or '')
            name = self._tool_label(event.get('tool') or event.get('name') or 'tool')
            if call_id:
                self._call_names[call_id] = name
            args = event.get('input') if isinstance(event.get('input'), dict) else {}
            self.tool_calls += 1
            self.callback.on_tool_start(name, args)
            return

        if event_type == 'tool_result':
            call_id = str(event.get('callId') or event.get('call_id') or '')
            name = self._call_names.get(call_id) or self._tool_label(event.get('tool') or 'tool')
            status = event.get('status')
            raw = event.get('result')
            inner, runtime_events = self._split_tool_result(raw)
            if status == 'error' or event.get('isError'):
                self.callback.on_tool_error(name, str(inner)[:500])
            else:
                self.callback.on_tool_end(name, str(inner))
            self._emit_runtime_events(runtime_events)
            return

        if event_type == 'text':
            text = event.get('text') or event.get('content') or ''
            if isinstance(text, str) and text:
                self.text_parts.append(text)
                self.callback.on_chunk(text)
            return

        if event_type == 'final':
            text = event.get('text') or event.get('content') or ''
            if isinstance(text, str) and text:
                self.final_text = text
            return

        # thinking / usage / 其他事件不直接进入聊天流；usage 已从 status 收集。

    def _emit_runtime_events(self, events: Any) -> None:
        if not isinstance(events, list):
            return
        for item in events:
            if not isinstance(item, dict):
                continue
            if item.get('type') == 'artifact':
                self.callback.on_artifact(
                    str(item.get('kind') or 'steward'),
                    str(item.get('title') or '资源结果'),
                    str(item.get('summary') or ''),
                    item.get('payload') if isinstance(item.get('payload'), dict) else {},
                )
            elif item.get('type') == 'approval':
                approval = item.get('approval') if isinstance(item.get('approval'), dict) else None
                if approval:
                    token = str(approval.get('token') or '')
                    if token and token in self.approval_tokens:
                        continue
                    if token:
                        self.approval_tokens.add(token)
                    self.callback.on_approval(approval)

    @staticmethod
    def _tool_label(name: Any) -> str:
        text = str(name or 'tool')
        return text.removeprefix('mcp__lport-steward__')

    @staticmethod
    def _split_tool_result(raw: Any) -> tuple[Any, Any]:
        """MCP 结果文本里带 ``runtime_events``，拆出来给 SSE，正文给模型。"""
        if not isinstance(raw, str):
            return raw, []
        stripped = raw.strip()
        if not stripped.startswith('{'):
            return raw, []
        try:
            payload = json.loads(stripped)
        except Exception:
            return raw, []
        if isinstance(payload, dict) and 'runtime_events' in payload:
            return payload.get('result'), payload.get('runtime_events') or []
        return raw, []


@dataclass
class DshRun:
    reply: str
    session_id: str
    usage: dict[str, Any] = field(default_factory=dict)
    tool_calls: int = 0
    stderr_tail: str = ''


class StewardRunCancelled(RuntimeError):
    """客户端断开后，当前轮主动终止。"""


class StewardDshRuntimeService:
    @staticmethod
    def run(
        *,
        session_id: str,
        message: str,
        history: list[Any],
        callback: StreamCallback,
    ) -> None:
        if callback.cancelled:
            raise StewardRunCancelled('客户端已停止当前轮')
        session = CopilotSessionService.get_session(session_id)
        if not session:
            raise ValueError('会话不存在')
        meta = StewardSessionService.runtime_meta(session)
        existing_sid = str(meta.get('dsh_session_id') or '').strip() or None
        workspace = StewardDshRuntimeService._workspace(session_id)
        StewardDshRuntimeService._prepare_workspace(workspace)
        token = issue_runtime_token(session_id, ttl_seconds=max(600, Config.STEWARD_DSH_TIMEOUT_S + 120))
        patch_dir = Path(Config.STEWARD_DSH_HOME).expanduser() / 'run'
        patch_dir.mkdir(parents=True, exist_ok=True)
        StewardDshRuntimeService._chown(patch_dir, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
        patch_path = patch_dir / f'{session_id}-{uuid.uuid4().hex[:8]}.json'
        route = StewardDshRuntimeService._model_route()
        try:
            StewardDshRuntimeService._write_runtime_patch(patch_path, session_id, token, workspace, route)
            callback.on_section('正在启动青汐的 DSH 运行时')
            # DSH 可能运行几分钟，不能把 SQLAlchemy 连接挂在一个长事务上。
            db.session.remove()
            run = StewardDshRuntimeService._execute(
                session_id=session_id,
                message=message,
                history=history,
                workspace=workspace,
                patch_path=patch_path,
                existing_sid=existing_sid,
                route=route,
                callback=callback,
            )
        finally:
            try:
                patch_path.unlink(missing_ok=True)
            except Exception:
                pass
            db.session.remove()

        if not run.session_id:
            raise RuntimeError('DSH 未返回 sessionId')
        session = CopilotSessionService.get_session(session_id)
        if not session:
            raise RuntimeError('DSH 运行结束后会话不存在')
        StewardSessionService.set_runtime_meta(
            session,
            runtime='dsh',
            dsh_session_id=run.session_id,
            dsh_workspace=str(workspace),
        )

        if not run.session_id:
            raise RuntimeError('DSH 未返回 sessionId')
        StewardSessionService.set_runtime_meta(
            session,
            runtime='dsh',
            dsh_session_id=run.session_id,
            dsh_workspace=str(workspace),
        )
        assistant = CopilotSessionService.add_message(session, 'assistant', run.reply)
        session.updated_at = datetime.now(timezone.utc)
        db.session.commit()

        approvals = StewardApprovalService.list(session_id=session.id, status='pending', limit=20)
        adapter = getattr(run, '_adapter', None)
        known_tokens = adapter.approval_tokens if isinstance(adapter, DshEventAdapter) else set()
        for approval in approvals:
            token_value = str(approval.get('token') or '')
            if token_value and token_value in known_tokens:
                continue
            callback.on_approval(approval)

        callback.on_done({
            'reply': run.reply,
            'session_id': session.id,
            'message_id': assistant.id,
            'approvals': approvals,
            'tool_fallback': False,
            'runtime': 'dsh',
            'dsh_session_id': run.session_id,
            'usage': run.usage,
        })
        global_logger.info(
            f'🤖 [Steward:dsh] 对话完成 session={session.id} dsh={run.session_id} '
            f'tools={run.tool_calls}'
        )

    @staticmethod
    def _workspace(session_id: str) -> Path:
        root = Path(Config.STEWARD_WORKSPACE_ROOT).expanduser().resolve()
        workspace = root / session_id
        workspace.mkdir(parents=True, exist_ok=True)
        return workspace

    @staticmethod
    def _prepare_workspace(workspace: Path) -> None:
        agents = workspace / 'AGENTS.md'
        agents.write_text(
            StewardChatService._dsh_agents_prompt(),
            encoding='utf-8',
        )
        StewardDshRuntimeService._chown(workspace, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)
        StewardDshRuntimeService._chown(agents, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)

    @staticmethod
    def _chown(path: Path, uid: int, gid: int) -> None:
        if not hasattr(os, 'chown') or os.geteuid() != 0:
            return
        try:
            os.chown(path, uid, gid)
        except Exception as exc:
            global_logger.warning(f'⚠️ [Steward:dsh] chown 失败 {path}: {exc}')

    @staticmethod
    def _model_route() -> dict[str, Any]:
        cfg = LLMConfig.query.filter_by(is_active=True).first()
        provider = (getattr(cfg, 'provider', '') or '').lower() if cfg else ''
        model = (getattr(cfg, 'model_name', '') or Config.LLM_MODEL_NAME).strip()
        base = (getattr(cfg, 'base_url', '') or Config.LLM_BASE_URL).strip()
        api_key = (getattr(cfg, 'api_key', '') or Config.LLM_API_KEY).strip()
        if not api_key:
            raise RuntimeError('没有可用的 LLM API key，无法启动 DSH')
        if not model:
            raise RuntimeError('没有可用的 LLM 模型名，无法启动 DSH')
        if not base:
            raise RuntimeError('没有可用的 LLM base URL，无法启动 DSH')

        clean_base = base.rstrip('/')
        if clean_base.endswith('/chat/completions'):
            clean_base = clean_base[: -len('/chat/completions')].rstrip('/')
        if clean_base.endswith('/responses'):
            clean_base = clean_base[: -len('/responses')].rstrip('/')
        if not clean_base.startswith(('http://', 'https://')):
            clean_base = 'https://' + clean_base
        if not clean_base.endswith('/v1'):
            clean_base = clean_base.rstrip('/') + '/v1'

        api = 'openai-completions'
        headers: dict[str, str] = {}
        endpoint = '/chat/completions'
        if provider == 'opencode':
            from src.services.ai.llm_provider_catalog import opencode_test_path

            endpoint = opencode_test_path(model)
            if endpoint == '/responses':
                api = 'openai-responses'
            elif endpoint == '/messages':
                api = 'anthropic-messages'
                clean_base = clean_base[:-3] if clean_base.endswith('/v1') else clean_base
            headers = {
                'x-opencode-session': f'lport-dsh-{uuid.uuid4().hex[:12]}',
                'User-Agent': 'lport-steward-dsh/1.0',
            }

        context_window = int(getattr(cfg, 'context_window', 0) or 0) if cfg else 0
        if context_window <= 0:
            context_window = 262144
        max_tokens = min(32768, max(4096, context_window // 4))
        return {
            'provider': provider,
            'model': model,
            'api_key': api_key,
            'base_url': clean_base,
            'api': api,
            'endpoint': endpoint,
            'headers': headers,
            'context_window': context_window,
            'max_tokens': max_tokens,
        }

    @staticmethod
    def _write_runtime_patch(
        path: Path,
        session_id: str,
        token: str,
        workspace: Path,
        route: Optional[dict[str, Any]] = None,
    ) -> None:
        route = route or StewardDshRuntimeService._model_route()
        provider_config: dict[str, Any] = {
            'displayName': 'L-Port',
            'apiKeyEnv': 'LPORT_DSH_API_KEY',
            'api': route['api'],
            'baseURL': route['base_url'],
            'models': [{
                'id': route['model'],
                'name': route['model'],
                'contextWindow': route['context_window'],
                'maxTokens': route['max_tokens'],
                'input': ['text'],
            }],
        }
        if route['headers']:
            provider_config['headers'] = route['headers']

        patch = [
            {
                'id': 'system-prompt',
                'config': {
                    'personaPrefix': StewardChatService._dsh_persona_prefix(),
                    'personaSuffix': StewardPromptLoader.read_raw('dsh_suffix'),
                },
            },
            {
                'id': 'llm-pi-ai',
                'config': {'providers': {'lport': provider_config}},
            },
            {
                'id': 'agent-default-model',
                'config': {'provider': 'lport', 'model': route['model']},
            },
            {
                'insert': [{
                    'id': 'mcp-lport-steward',
                    'name': '@deepseek-ai/dsh-mcp-client',
                    'config': {
                        'serverName': 'lport-steward',
                        'transport': 'stdio',
                        'command': sys.executable,
                        'args': [str(Path(__file__).with_name('mcp_server.py'))],
                        'cwd': str(workspace),
                        'toolCallTimeoutMs': 120000,
                        'failOnStartupError': True,
                        'env': {
                            'LPORT_STEWARD_MCP_URL': Config.STEWARD_RUNTIME_INTERNAL_URL,
                            'LPORT_STEWARD_MCP_TOKEN': token,
                            'LPORT_STEWARD_MCP_SESSION': session_id,
                        },
                    },
                }],
            },
        ]
        path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding='utf-8')
        StewardDshRuntimeService._chown(path, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)

    @staticmethod
    def _build_task(message: str, history: list[Any], seed: bool) -> str:
        if not seed or not history:
            return message
        lines: list[str] = []
        for item in history[-20:]:
            if isinstance(item, dict):
                role = item.get('role', 'user')
                content = str(item.get('content') or '').strip()
            else:
                role = getattr(item, 'role', 'user')
                content = str(getattr(item, 'content', '') or '').strip()
            if content:
                lines.append(f'{role}: {content}')
        if not lines:
            return message
        return (
            '[会话历史（用于延续当前 /agent 会话）]\n'
            + '\n'.join(lines)
            + '\n[/会话历史]\n\n[当前用户消息]\n'
            + message
        )

    @staticmethod
    def _execute(
        *,
        session_id: str,
        message: str,
        history: list[Any],
        workspace: Path,
        patch_path: Path,
        existing_sid: Optional[str],
        route: dict[str, Any],
        callback: StreamCallback,
    ) -> DshRun:
        dsh_bin = Path(Config.STEWARD_DSH_BIN)
        if not dsh_bin.exists():
            raise RuntimeError(f'DSH runtime 不存在: {dsh_bin}')
        dsh_home = Path(Config.STEWARD_DSH_HOME).expanduser()
        dsh_home.mkdir(parents=True, exist_ok=True)
        StewardDshRuntimeService._chown(dsh_home, Config.STEWARD_DSH_UID, Config.STEWARD_DSH_GID)

        env = StewardDshRuntimeService._child_env(route, dsh_home, session_id)
        cmd = [str(dsh_bin), '--profile', Config.STEWARD_DSH_PROFILE, '--patch', str(patch_path), 'headless', '--json']
        if existing_sid:
            cmd.extend(['--session-id', existing_sid])
        task = StewardDshRuntimeService._build_task(message, history, seed=not existing_sid)
        cmd.append(task)

        global_logger.info(
            f'🤖 [Steward:dsh] start session={session_id} dsh={existing_sid or "new"} '
            f'model={route["provider"]}/{route["model"]}'
        )
        proc = subprocess.Popen(
            cmd,
            cwd=str(workspace),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            start_new_session=True,
            **StewardDshRuntimeService._user_kwargs(),
        )
        adapter = DshEventAdapter(callback)
        stderr_lines: list[str] = []
        stderr_lock = threading.Lock()

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            for line in proc.stderr:
                text = line.rstrip('\n')
                if not text:
                    continue
                with stderr_lock:
                    stderr_lines.append(text)
                    if len(stderr_lines) > 80:
                        del stderr_lines[:len(stderr_lines) - 80]

        stderr_thread = threading.Thread(target=_drain_stderr, daemon=True, name='steward-dsh-stderr')
        stderr_thread.start()

        timed_out = False

        def _kill() -> None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            try:
                proc.wait(timeout=8)
            except Exception:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

        def _terminate() -> None:
            nonlocal timed_out
            timed_out = True
            _kill()

        def _watch_cancel() -> None:
            while proc.poll() is None:
                if callback.cancelled:
                    global_logger.info(f'🛑 [Steward:dsh] 客户端断开，终止子进程 session={session_id}')
                    _kill()
                    return
                time.sleep(0.2)

        cancel_thread = threading.Thread(
            target=_watch_cancel,
            daemon=True,
            name='steward-dsh-cancel',
        )
        cancel_thread.start()

        timer = threading.Timer(max(30, Config.STEWARD_DSH_TIMEOUT_S), _terminate)
        timer.daemon = True
        timer.start()
        try:
            if proc.stdout is None:
                raise RuntimeError('DSH stdout 不可读')
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except Exception:
                    # DSH --json 偶尔会有启动横幅；非 JSON 行走日志，不污染 SSE。
                    with stderr_lock:
                        stderr_lines.append(line[:300])
                    continue
                if isinstance(event, dict):
                    try:
                        adapter.handle(event)
                    except Exception as exc:
                        global_logger.warning(f'⚠️ [Steward:dsh] 事件处理失败: {exc}')
        finally:
            timer.cancel()
            try:
                returncode = proc.wait(timeout=12)
            except Exception:
                _terminate()
                returncode = proc.poll()
            cancel_thread.join(timeout=1)
            stderr_thread.join(timeout=3)

        stderr_tail = '\n'.join(stderr_lines[-20:])
        if callback.cancelled:
            raise StewardRunCancelled('客户端已停止当前轮')
        if timed_out:
            raise RuntimeError(f'DSH 运行超时（>{Config.STEWARD_DSH_TIMEOUT_S}s）')
        if returncode != 0:
            raise RuntimeError(f'DSH 运行失败（exit={returncode}）: {stderr_tail[-1200:]}')

        reply = (adapter.final_text or ''.join(adapter.text_parts)).strip()
        if not reply:
            raise RuntimeError(f'DSH 未返回最终回复: {stderr_tail[-800:]}')
        run = DshRun(
            reply=reply,
            session_id=adapter.session_id or existing_sid or '',
            usage=adapter.usage,
            tool_calls=adapter.tool_calls,
            stderr_tail=stderr_tail,
        )
        setattr(run, '_adapter', adapter)
        return run

    @staticmethod
    def _user_kwargs() -> dict[str, Any]:
        if not hasattr(os, 'geteuid') or os.geteuid() != 0:
            return {}
        uid = Config.STEWARD_DSH_UID
        gid = Config.STEWARD_DSH_GID
        if uid <= 0:
            return {}
        try:
            import pwd
            pwd.getpwuid(uid)
        except Exception:
            global_logger.warning(f'⚠️ [Steward:dsh] uid {uid} 不存在，暂以当前用户运行')
            return {}
        return {'user': uid, 'group': gid, 'extra_groups': []}

    @staticmethod
    def _child_env(route: dict[str, Any], dsh_home: Path, session_id: str) -> dict[str, str]:
        home = str(dsh_home.parent)
        env: dict[str, str] = {
            'PATH': '/usr/local/bin:/usr/bin:/bin',
            'HOME': home,
            'USER': 'steward',
            'LOGNAME': 'steward',
            'LANG': 'C.UTF-8',
            'LC_ALL': 'C.UTF-8',
            'TZ': 'Asia/Shanghai',
            'TMPDIR': '/tmp',
            'DSH_HOME': str(dsh_home),
            'DSH_PROFILE': Config.STEWARD_DSH_PROFILE,
            'DSH_PERMISSION_MODE': (
                'danger-full-access' if StewardPermissionService.is_direct() else 'workspace-write'
            ),
            'DSH_TELEMETRY_DISABLED': '1',
            'NODE_OPTIONS': '--use-openssl-ca',
            'LPORT_DSH_API_KEY': route['api_key'],
            'LPORT_STEWARD_MCP_URL': Config.STEWARD_RUNTIME_INTERNAL_URL,
            'LPORT_STEWARD_MCP_TOKEN': '',
            'LPORT_STEWARD_MCP_SESSION': session_id,
        }
        # MCP token 由 patch 的 env 注入；这里留空键避免 DSH 把父进程的 ambient
        # token 带入。其它代理变量按宿主同名透传。
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy'):
            value = os.environ.get(key)
            if value:
                env[key] = value
        env['NO_PROXY'] = env.get('NO_PROXY') or 'localhost,127.0.0.1,::1'
        env['no_proxy'] = env.get('no_proxy') or env['NO_PROXY']
        return env
