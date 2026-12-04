"""Steward 资源管家 API（薄路由）。

端点：
- GET  /api/steward/profile      Agent 人格（姓名、外观、语气、头像）
- GET  /api/steward/tools        工具目录（页面可展示能力边界）
- GET  /api/steward/permission  当前执行权限（审批 / 完全）
- PUT  /api/steward/permission  切换执行权限
- GET  /api/steward/memory      长期记忆列表
- POST /api/steward/memory      新建长期记忆
- PATCH /api/steward/memory/<id> 修改长期记忆
- DELETE /api/steward/memory/<id> 删除长期记忆
- GET  /api/steward/status       左侧实例卡轻量状态
- POST /api/steward/chat/stream  SSE 对话
- POST /api/steward/chat/cancel  取消指定 run，并等待其退出
- GET  /api/steward/approvals    审批列表
- POST /api/steward/approvals/<token> 批准/拒绝
- GET  /api/steward/plugins     技能与插件舱单
- POST /api/steward/plugins/install|toggle|remove 插件审批
- POST /api/steward/skills/toggle 技能启停审批
- POST /api/steward/skills/upload 上传 SKILL.md ZIP 并创建安装审批
- POST /api/steward/skills/remove 技能删除审批
- GET  /api/steward/jobs         下载作业列表
- GET  /api/steward/jobs/<id>    作业详情
- GET  /api/steward/audit        审计记录

会话本身复用 /api/copilot/sessions（source=steward）。
"""

from __future__ import annotations

import threading
import uuid
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, request

from src.api.api_response import bad_request, fail, not_found, ok
from src.services.ai.streaming_service import StreamCallback, format_sse
from src.services.steward.approval_service import StewardApprovalService
from src.services.steward.audit_service import StewardAuditService
from src.services.steward.chat_service import StewardChatService
from src.services.steward.chat_run_registry import StewardChatRunRegistry
from src.services.steward.download_service import StewardDownloadService
from src.services.steward.environment_service import StewardEnvironmentService
from src.services.steward.memory_service import StewardMemoryError, StewardMemoryService
from src.services.steward.persona import StewardPersona
from src.services.steward.permission_service import StewardPermissionService
from src.services.steward.plugin_service import StewardPluginService
from src.services.steward.runtime_auth import verify as verify_runtime_token
from src.services.steward.runtime_gateway import execute_tool
from src.services.steward.skill_package_service import SkillPackageService, SkillPackageError
from src.services.steward.tool_registry import steward_tool_catalog
from src.utils.logger import global_logger


steward_bp = Blueprint('steward', __name__)

_CHAT_LOCKS: dict[str, threading.Lock] = {}
_CHAT_LOCKS_GUARD = threading.Lock()


def _chat_lock(key: str) -> threading.Lock:
    """同一会话串行执行，避免停止后立刻续发造成 DSH 写句柄冲突。"""
    with _CHAT_LOCKS_GUARD:
        return _CHAT_LOCKS.setdefault(key, threading.Lock())


def _valid_run_id(value: str) -> bool:
    return 8 <= len(value) <= 64 and all(
        ch.isalnum() or ch in '-_' for ch in value
    )


@steward_bp.route('/profile', methods=['GET', 'OPTIONS'])
def get_profile():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    return ok(StewardPersona.get_profile())


@steward_bp.route('/tools', methods=['GET', 'OPTIONS'])
def get_tools():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    return ok({'tools': steward_tool_catalog()})


@steward_bp.route('/permission', methods=['GET', 'OPTIONS'])
def get_permission():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    return ok(StewardPermissionService.get_state())


@steward_bp.route('/permission', methods=['PUT', 'OPTIONS'])
def update_permission():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        mode = str(data.get('mode') or '').strip()
        return ok(StewardPermissionService.set_mode(mode, updated_by='agent-ui'))
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 权限设置失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/memory', methods=['GET', 'OPTIONS'])
def list_memory():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        limit = int(request.args.get('limit', '200'))
    except ValueError:
        limit = 200
    try:
        return ok(StewardMemoryService.list(limit))
    except StewardMemoryError as exc:
        return _memory_error(exc)
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 记忆列表读取失败: {exc}', exc_info=True)
        return fail(f'记忆库读取失败: {exc}', 503)


@steward_bp.route('/memory', methods=['POST', 'OPTIONS'])
def create_memory():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        return ok({'record': StewardMemoryService.create(data)})
    except StewardMemoryError as exc:
        return _memory_error(exc)
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 记忆写入失败: {exc}', exc_info=True)
        return fail(f'记忆写入失败: {exc}', 500)


@steward_bp.route('/memory/<int:memory_id>', methods=['PATCH', 'OPTIONS'])
def update_memory(memory_id: int):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        return ok({'record': StewardMemoryService.update(memory_id, data)})
    except StewardMemoryError as exc:
        return _memory_error(exc)
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 记忆修改失败: {exc}', exc_info=True)
        return fail(f'记忆修改失败: {exc}', 500)


@steward_bp.route('/memory/<int:memory_id>', methods=['DELETE', 'OPTIONS'])
def delete_memory(memory_id: int):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        expected = request.args.get('expected_revision')
        if expected is None:
            data: dict[str, Any] = request.get_json(silent=True) or {}
            expected = data.get('expected_revision')
        return ok(StewardMemoryService.delete(memory_id, expected))
    except StewardMemoryError as exc:
        return _memory_error(exc)
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 记忆删除失败: {exc}', exc_info=True)
        return fail(f'记忆删除失败: {exc}', 500)


def _memory_error(exc: StewardMemoryError) -> tuple:
    payload: dict[str, Any] = {
        'message': 'error',
        'error': exc.message,
        'code': exc.code,
    }
    if exc.current_revision is not None:
        payload['current_revision'] = exc.current_revision
    return jsonify(payload), exc.status


@steward_bp.route('/status', methods=['GET', 'OPTIONS'])
def get_status():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        return ok(StewardEnvironmentService.status_snapshot())
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 状态读取失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/chat/stream', methods=['POST', 'OPTIONS'])
def chat_stream():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        message = (data.get('message') or '').strip()
        session_id = data.get('session_id') or None
        attachment_ids = data.get('attachment_ids') or None
        run_id = str(data.get('run_id') or '').strip() or uuid.uuid4().hex
        if not message:
            return bad_request('消息不能为空')
        if len(message) > 12000:
            return bad_request('消息超过 12000 字符上限')
        if not _valid_run_id(run_id):
            return bad_request('run_id 格式无效')
        if attachment_ids is not None:
            if (
                not isinstance(attachment_ids, list)
                or len(attachment_ids) > 4
                or not all(isinstance(item, int) and not isinstance(item, bool) for item in attachment_ids)
            ):
                return bad_request('附件最多 4 个，且 attachment_ids 必须是整数列表')

        callback = StreamCallback()
        if not StewardChatRunRegistry.register(run_id, session_id, callback):
            return fail('该 run_id 已在执行', 409)
        app = current_app._get_current_object()

        def _run_chat():
            with app.app_context():
                try:
                    with _chat_lock(str(session_id or '__new__')):
                        # 还排在会话锁上就被取消：不要写用户消息，也不要启动 DSH。
                        if callback.cancelled:
                            global_logger.info(f'🛑 [Steward] 排队中的任务已取消 run={run_id}')
                            return
                        try:
                            StewardChatService.chat(
                                callback=callback,
                                message=message,
                                session_id=session_id,
                                attachment_ids=attachment_ids,
                            )
                        except ValueError as exc:
                            callback.on_error(str(exc))
                        except Exception as exc:
                            global_logger.error(f'❌ [Steward] SSE 对话失败: {exc}', exc_info=True)
                            callback.on_error(f'内部错误: {exc}')
                finally:
                    # 锁释放后再唤醒取消请求，保证下一轮不会撞上旧会话锁。
                    StewardChatRunRegistry.finish(run_id)

        threading.Thread(target=_run_chat, daemon=True, name='steward-chat').start()

        def _client_disconnected() -> bool:
            try:
                return bool(request.is_disconnected())
            except Exception:
                return False

        def generate():
            try:
                for event in callback.iter_events(
                    idle_timeout=0.5,
                    on_idle=_client_disconnected,
                ):
                    yield format_sse(event)
            finally:
                # 浏览器断开（例如点“停止”）后终止后台 DSH 进程，避免下一轮
                # 因同一会话仍有活跃写句柄而 exit=1。
                callback.cancel()

        return Response(
            generate(),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'Connection': 'keep-alive',
            },
        )
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 对话入口失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/chat/cancel', methods=['POST', 'OPTIONS'])
def cancel_chat_stream():
    """取消当前 run，并等待后台线程退出后返回。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        run_id = str(data.get('run_id') or '').strip()
        if not _valid_run_id(run_id):
            return bad_request('run_id 无效')
        session_id = data.get('session_id')
        session_id = str(session_id) if isinstance(session_id, str) and session_id else None
        result = StewardChatRunRegistry.cancel(run_id, session_id=session_id)
        global_logger.info(
            f"🛑 [Steward] 取消请求 run={run_id} "
            f"status={result['status']} finished={result['finished']}"
        )
        return ok(result)
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 取消失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/runtime/catalog', methods=['GET'])
def runtime_catalog():
    """DSH MCP stdio 进程读取工具目录；只接受回环 + 每轮签名 token。"""
    try:
        payload = _runtime_token_payload()
    except ValueError as exc:
        return fail(str(exc), 403)
    return jsonify({'tools': steward_tool_catalog()})


@steward_bp.route('/runtime/tool', methods=['POST'])
def runtime_tool():
    """DSH MCP 桥调用的内部工具执行端点（不对外）。"""
    try:
        payload = _runtime_token_payload()
        data: dict[str, Any] = request.get_json(silent=True) or {}
        name = str(data.get('name') or '').strip()
        arguments = data.get('arguments') or {}
        if not name:
            return fail('缺少工具名', 400)
        result, events = execute_tool(str(payload['sub']), name, arguments)
        return jsonify({'ok': True, 'result': result, 'events': events})
    except ValueError as exc:
        return fail(str(exc), 400)
    except Exception as exc:
        global_logger.error(f'❌ [Steward:runtime] 工具执行失败: {exc}', exc_info=True)
        return jsonify({'ok': False, 'error': str(exc), 'events': []})


def _runtime_token_payload() -> dict[str, Any]:
    remote = (request.remote_addr or '').strip()
    if remote not in ('127.0.0.1', '::1', '::ffff:127.0.0.1'):
        raise ValueError('内部运行时端点只接受回环地址')
    token = request.headers.get('X-LPort-Steward-Runtime') or ''
    payload = verify_runtime_token(token)
    header_session = request.headers.get('X-LPort-Steward-Session') or ''
    if header_session and header_session != payload.get('sub'):
        raise ValueError('内部 token 与会话不匹配')
    return payload


@steward_bp.route('/approvals', methods=['GET', 'OPTIONS'])
def list_approvals():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session_id = request.args.get('session_id') or None
        status = request.args.get('status') or 'pending'
        limit = int(request.args.get('limit', 50))
        return ok({'approvals': StewardApprovalService.list(session_id=session_id, status=status, limit=limit)})
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 审批列表失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/approvals/<token>', methods=['POST', 'OPTIONS'])
def decide_approval(token: str):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data = request.get_json(silent=True) or {}
        decision = (data.get('decision') or '').strip()
        result = StewardApprovalService.decide(token, decision)
        return ok(result)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 审批执行失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/plugins', methods=['GET', 'OPTIONS'])
def plugin_inventory():
    """技能与插件舱单：页面直接读取，不经过模型。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        return ok(StewardPluginService.inventory())
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 插件盘点失败: {exc}', exc_info=True)
        return fail(str(exc))


def _plugin_record(name: str) -> dict[str, Any]:
    inventory = StewardPluginService.inventory()
    record = next((item for item in inventory['plugins'] if item['name'] == name), None)
    if not record:
        raise ValueError(f'{name} 不在当前 DSH profile 中')
    return record


def _finish_approval(approval: dict[str, Any]) -> dict[str, Any]:
    """完全模式下，UI 发起的审批也立即执行；审批模式保持 pending。"""
    if StewardPermissionService.is_direct():
        return StewardApprovalService.decide(approval['token'], 'approve')
    return approval


def _create_plugin_approval(*, tool: str, args: dict[str, Any], summary: str,
                            details: dict[str, Any], session_id: str | None) -> dict[str, Any]:
    approval = StewardApprovalService.create(
        session_id=session_id or None,
        tool_name=tool,
        args=args,
        summary=summary,
        details=details,
    )
    return _finish_approval(approval)


@steward_bp.route('/plugins/install', methods=['POST', 'OPTIONS'])
def plugin_install():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        risk_ack = bool(data.get('risk_ack'))
        checked = StewardPluginService.validate_spec(str(data.get('spec') or ''), risk_ack)
        reason = str(data.get('reason') or '')
        approval = _create_plugin_approval(
            tool='plugin_install_request',
            args={'spec': str(data.get('spec') or ''), 'reason': reason, 'risk_ack': risk_ack},
            summary=f'安装 DSH 插件 {checked["name"]}',
            details={
                'name': checked['name'], 'spec': checked['spec'], 'reason': reason,
                'official': checked['official'],
                'warning': (
                    '官方 DSH bundle，会以 steward 宿主权限在 DSH 进程内加载。'
                    if checked['official'] else
                    '第三方 npm 插件，会以 steward 宿主权限在 DSH 进程内加载；安装阶段已禁用生命周期脚本。'
                ),
            },
            session_id=data.get('session_id'),
        )
        return ok(approval)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 插件安装审批失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/plugins/toggle', methods=['POST', 'OPTIONS'])
def plugin_toggle():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        clean_name = StewardPluginService._validate_name(str(data.get('name') or ''))
        record = _plugin_record(clean_name)
        enabled = bool(data.get('enabled'))
        if record['enabled'] == enabled:
            raise ValueError(f'{clean_name} 当前已经是{"启用" if enabled else "停用"}状态')
        reason = str(data.get('reason') or '')
        approval = _create_plugin_approval(
            tool='plugin_toggle_request',
            args={'name': clean_name, 'enabled': enabled, 'reason': reason},
            summary=f'{"启用" if enabled else "停用"} DSH 插件 {clean_name}',
            details={'name': clean_name, 'enabled': enabled, 'reason': reason,
                     'warning': 'DSH 插件会随 profile 重新加载，影响所有使用该 profile 的会话。'},
            session_id=data.get('session_id'),
        )
        return ok(approval)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 插件启停审批失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/plugins/remove', methods=['POST', 'OPTIONS'])
def plugin_remove():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        clean_name = StewardPluginService._validate_name(str(data.get('name') or ''))
        _plugin_record(clean_name)
        reason = str(data.get('reason') or '')
        approval = _create_plugin_approval(
            tool='plugin_remove_request',
            args={'name': clean_name, 'reason': reason},
            summary=f'移除 DSH 插件 {clean_name}',
            details={'name': clean_name, 'reason': reason,
                     'warning': '移除会同时卸载依赖；失败的移除可能留下部分文件，需人工复核。'},
            session_id=data.get('session_id'),
        )
        return ok(approval)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 插件移除审批失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/skills/toggle', methods=['POST', 'OPTIONS'])
def skill_toggle():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        clean_name = StewardPluginService.validate_skill_name(str(data.get('name') or ''))
        enabled = bool(data.get('enabled'))
        current = next((item for item in StewardPluginService.skills() if item['name'] == clean_name), None)
        if not current:
            raise ValueError(f'{clean_name} 不存在或已被移除')
        if current['enabled'] == enabled:
            raise ValueError(f'{clean_name} 当前已经是{"启用" if enabled else "停用"}状态')
        reason = str(data.get('reason') or '')
        approval = _create_plugin_approval(
            tool='skill_toggle_request',
            args={'name': clean_name, 'enabled': enabled, 'reason': reason},
            summary=f'{"启用" if enabled else "停用"}本地技能 {clean_name}',
            details={'name': clean_name, 'enabled': enabled, 'reason': reason,
                     'warning': '技能只影响青汐的操作规程，不会执行代码；启停后下一轮对话生效。'},
            session_id=data.get('session_id'),
        )
        return ok(approval)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 技能启停审批失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/skills/upload', methods=['POST', 'OPTIONS'])
def skill_upload():
    """上传 SKILL.md ZIP 并创建安装审批；批准后才解包进 profile。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        if (request.content_length or 0) > 21 * 1024 * 1024:
            return bad_request('技能包不能超过 20 MB')
        file = request.files.get('file')
        if not file or not file.filename:
            return bad_request('缺少技能包文件')
        SkillPackageService.purge_stale_uploads()
        package = SkillPackageService.save_upload(file.stream, file.filename)
        approval = StewardApprovalService.create(
            session_id=str(request.form.get('session_id') or '') or None,
            tool_name='skill_install_request',
            args={'upload_id': package['upload_id'], 'name': package['name'],
                  'filename': file.filename},
            summary=f'安装技能 {package["name"]}',
            details={
                'name': package['name'],
                'description': package['description'],
                'filename': file.filename,
                'file_count': package['file_count'],
                'size_bytes': package['size_bytes'],
                'warning': '技能包解压后会成为青汐的指令；批准前请确认来源与 SKILL.md 内容。',
            },
        )
        return ok({'approval': _finish_approval(approval), 'package': package})
    except (SkillPackageError, ValueError) as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 技能包上传失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/skills/remove', methods=['POST', 'OPTIONS'])
def skill_remove():
    """删除技能目录并创建审批；核心技能不可删除。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data: dict[str, Any] = request.get_json(silent=True) or {}
        clean_name = StewardPluginService.validate_skill_name(str(data.get('name') or ''))
        current = next((item for item in StewardPluginService.skills() if item['name'] == clean_name), None)
        if not current:
            raise ValueError(f'{clean_name} 不存在或已被删除')
        reason = str(data.get('reason') or '')
        approval = _create_plugin_approval(
            tool='skill_remove_request',
            args={'name': clean_name, 'reason': reason},
            summary=f'删除技能 {clean_name}',
            details={'name': clean_name, 'reason': reason,
                     'warning': '技能目录会移入 profile 的 skills-trash，不再被 DSH 加载。'},
            session_id=data.get('session_id'),
        )
        return ok(approval)
    except ValueError as exc:
        return bad_request(str(exc))
    except Exception as exc:
        global_logger.error(f'❌ [Steward] 技能删除审批失败: {exc}', exc_info=True)
        return fail(str(exc))


@steward_bp.route('/jobs', methods=['GET', 'OPTIONS'])
def list_jobs():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        limit = int(request.args.get('limit', 20))
        return ok({'jobs': StewardDownloadService.list_jobs(limit)})
    except Exception as exc:
        return fail(str(exc))


@steward_bp.route('/jobs/<job_id>', methods=['GET', 'OPTIONS'])
def get_job(job_id: str):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    job = StewardDownloadService.get_job(job_id)
    if not job:
        return not_found('Steward job')
    return ok(job)


@steward_bp.route('/audit', methods=['GET', 'OPTIONS'])
def list_audit():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session_id = request.args.get('session_id') or None
        limit = int(request.args.get('limit', 50))
        return ok({'records': StewardAuditService.list(session_id, limit)})
    except Exception as exc:
        return fail(str(exc))
