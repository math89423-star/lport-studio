# backend/app/api/core/copilot.py
# Copilot 会话 API — 薄路由层，CRUD 在 services/ai/copilot/session_service.py
# Pipeline 对话路由 — POST /api/copilot/chat

from flask import Blueprint, request, jsonify, abort, Response, current_app

import os

from src.api.api_response import ok, fail, bad_request, not_found
from src.core.config import Config
from src.utils.logger import global_logger
from src.services.ai.copilot.session_service import CopilotSessionService


def _handle_reedit(session_id: str | None, reedit_message_id: int, message: str):
    """处理 reedit 前置: 验证会话、截断并更新消息。成功返回 None, 失败返回 (error, status)。"""
    if not session_id:
        return bad_request("'session_id' is required for reedit")
    sess = CopilotSessionService.get_session(session_id)
    if not sess:
        return not_found("Session not found")
    try:
        CopilotSessionService.truncate_messages_after(sess, reedit_message_id)
        CopilotSessionService.update_message(sess, reedit_message_id, message)
        CopilotSessionService.save()
    except ValueError as e:
        return bad_request(str(e))
    return None

from src.services.ai.copilot.session_attachment_service import (
    SessionAttachmentService,
    DOC_ALLOWED_EXTS,
    IMAGE_ALLOWED_EXTS,
)
from src.services.ai.copilot.attachment_processing import (
    process_doc_upload,
    process_image_upload,
)
# ── 文件落盘工具 (原 copilot_upload._save_to_disk, 删除意图创作器后移入) ──

import os as _os
import uuid as _uuid

UPLOAD_SUBDIR = 'copilot_uploads'


def _save_to_disk(image_bytes: bytes, ext: str) -> tuple:
    """落盘上传文件到 data/outputs/copilot_uploads/, 返回 (absolute_path, public_url)。"""
    output_dir = _os.path.join(Config.OUTPUT_DIR, UPLOAD_SUBDIR)
    _os.makedirs(output_dir, exist_ok=True)
    filename = f"upload_{_uuid.uuid4().hex[:12]}{ext}"
    filepath = _os.path.join(output_dir, filename)
    with open(filepath, 'wb') as f:
        f.write(image_bytes)
    url = f"/api/generate/image/{UPLOAD_SUBDIR}/{filename}"
    return filepath, url


copilot_bp = Blueprint('copilot', __name__)


@copilot_bp.route('/sessions', methods=['GET', 'OPTIONS'])
def get_sessions():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        page = int(request.args.get('page', 1))
        page_size = int(request.args.get('page_size', 20))
        source = request.args.get('source')  # pipeline | creative, 为空返回全部
        items, total, total_pages = CopilotSessionService.get_sessions_paginated(
            page, page_size, source=source
        )
        return jsonify({"message": "success", "data": {
            "sessions": [s.to_dict() for s in items],
            "total": total, "page": page, "page_size": page_size, "total_pages": total_pages,
        }}), 200
    except Exception as e:
        global_logger.error(f"❌ 获取会话列表失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@copilot_bp.route('/sessions', methods=['DELETE', 'OPTIONS'])
def delete_all_sessions():
    """批量删除全部会话。可选 ?source=pipeline|creative 过滤。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        source = request.args.get('source')
        count = CopilotSessionService.delete_all_sessions(source=source)
        return ok({"deleted": count})
    except Exception as e:
        return fail(str(e))


@copilot_bp.route('/sessions/export', methods=['GET', 'OPTIONS'])
def export_sessions():
    """导出全部会话 (含消息) 为 JSON。可选 ?source=pipeline|creative 过滤。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        source = request.args.get('source')
        data = CopilotSessionService.export_all_sessions(source=source)
        return ok(data)
    except Exception as e:
        return fail(str(e))


@copilot_bp.route('/sessions/<session_id>/messages', methods=['GET', 'OPTIONS'])
def get_session_messages(session_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return jsonify({"message": "error", "error": "Session not found"}), 404
        page = int(request.args.get('page', 1))
        page_size = int(request.args.get('page_size', 50))
        items, total, total_pages = CopilotSessionService.get_messages_paginated(session_id, page, page_size)
        return jsonify({"message": "success", "data": {
            "messages": [m.to_dict() for m in items],
            "total": total, "page": page, "page_size": page_size, "total_pages": total_pages,
        }}), 200
    except Exception as e:
        global_logger.error(f"❌ 获取消息历史失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@copilot_bp.route('/sessions/<session_id>', methods=['DELETE', 'OPTIONS'])
def delete_session(session_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return jsonify({"message": "error", "error": "Session not found"}), 404
        CopilotSessionService.delete_session(session)
        CopilotSessionService.save()
        global_logger.info(f"🗑️ 已删除会话: {session_id}")
        return jsonify({"message": "success", "data": "Session deleted successfully"}), 200
    except Exception as e:
        global_logger.error(f"❌ 删除会话失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@copilot_bp.route('/sessions/<session_id>', methods=['PATCH', 'OPTIONS'])
def update_session(session_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data = request.json
        if not data or 'title' not in data:
            return jsonify({"message": "error", "error": "Missing title"}), 400
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return jsonify({"message": "error", "error": "Session not found"}), 404
        CopilotSessionService.update_title(session, data['title'])
        CopilotSessionService.save()
        return jsonify({"message": "success", "data": session.to_dict()}), 200
    except Exception as e:
        global_logger.error(f"❌ 更新会话失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@copilot_bp.route('/sessions', methods=['POST', 'OPTIONS'])
def create_session():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data = request.json or {}
        session_id = data.get('session_id')
        if not session_id:
            return jsonify({"message": "error", "error": "Missing session_id"}), 400
        existing = CopilotSessionService.get_session(session_id)
        if existing:
            return jsonify({"message": "success", "data": existing.to_dict()}), 200
        session = CopilotSessionService.create_session(
            session_id, data.get('title', '新对话'),
            data.get('engine_type'), data.get('workflow_mode'),
            data.get('metadata'),
        )
        CopilotSessionService.save()
        return jsonify({"message": "success", "data": session.to_dict()}), 201
    except Exception as e:
        global_logger.error(f"❌ 创建会话失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


@copilot_bp.route('/sessions/<session_id>/messages', methods=['POST', 'OPTIONS'])
def add_session_message(session_id):
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        data = request.json
        if not data or 'role' not in data or 'content' not in data:
            return jsonify({"message": "error", "error": "Missing role or content"}), 400
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return jsonify({"message": "error", "error": "Session not found"}), 404
        msg = CopilotSessionService.add_message(session, data['role'], data['content'])
        CopilotSessionService.save()
        return jsonify({"message": "success", "data": msg.to_dict()}), 201
    except Exception as e:
        global_logger.error(f"❌ 保存消息失败: {str(e)}", exc_info=True)
        return jsonify({"message": "error", "error": str(e)}), 500


# ── Pipeline 对话 ──

@copilot_bp.route('/chat', methods=['POST', 'OPTIONS'])
def pipeline_chat():
    """管线 AI 对话 — 只读顾问

    Request:  {message, session_id?, context?}
    Response: {message: "success", data: {reply, session_id, message_id}}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    try:
        data = request.json or {}
        message = data.get('message', '').strip()
        reedit_message_id = data.get('reedit_message_id') or None

        is_reedit = reedit_message_id is not None
        if not is_reedit and not message:
            return bad_request("消息不能为空：请填写文本描述后再发送（如仅传图，对话框会自动补一句说明）")

        session_id = data.get('session_id') or None
        context = data.get('context') or {}
        attachment_ids = data.get('attachment_ids') or None
        llm_id = data.get('llm_id') or None
        enable_vlm = data.get('enable_vlm', True)
        if attachment_ids is not None:
            if not isinstance(attachment_ids, list) or not all(isinstance(x, int) for x in attachment_ids):
                return bad_request("'attachment_ids' must be a list of integers")

        if is_reedit:
            result = _handle_reedit(session_id, reedit_message_id, message)
            if result is not None:
                return result

        from src.services.ai.copilot.chat_service import (
            ChatService, ChatServiceError,
        )

        try:
            result = ChatService.chat(
                message=message,
                session_id=session_id,
                context=context,
                attachment_ids=attachment_ids,
                llm_id=llm_id,
                enable_vlm=enable_vlm,
                reedit=is_reedit,
            )
            return ok(result)
        except ChatServiceError as e:
            return fail(e.message, 502)

    except ValueError as e:
        return bad_request(str(e))
    except Exception as e:
        global_logger.error(f"❌ 管线对话失败: {str(e)}", exc_info=True)
        return fail(f"内部错误: {str(e)}", 500)


# ── Pipeline 对话 SSE 流式 ──

@copilot_bp.route('/chat/stream', methods=['POST', 'OPTIONS'])
def pipeline_chat_stream():
    """管线 AI 对话 — SSE 流式 (T2: Agent 工具进度反馈)

    Request:  同 POST /api/copilot/chat
    Response: text/event-stream

    事件类型:
      section    — 阶段切换 (正在读取资料 / 正在思考 / 正在生成回复)
      tool_start — 工具开始执行 {tool, args}
      tool_end   — 工具执行成功 {tool, result_preview}
      tool_error — 工具执行失败 {tool, error}
      done       — 对话完成 {reply, session_id, message_id, token_usage, ...}
      error      — 对话失败 {error}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    import threading
    from src.services.ai.streaming_service import StreamCallback, format_sse

    try:
        data = request.json or {}
        message = data.get('message', '').strip()
        reedit_message_id = data.get('reedit_message_id') or None

        is_reedit = reedit_message_id is not None
        if not is_reedit and not message:
            return bad_request("消息不能为空：请填写文本描述后再发送（如仅传图，对话框会自动补一句说明）")

        session_id = data.get('session_id') or None
        context = data.get('context') or {}
        attachment_ids = data.get('attachment_ids') or None
        llm_id = data.get('llm_id') or None
        enable_vlm = data.get('enable_vlm', True)
        if attachment_ids is not None:
            if not isinstance(attachment_ids, list) or not all(isinstance(x, int) for x in attachment_ids):
                return bad_request("'attachment_ids' must be a list of integers")

        # reedit 前置处理与 /chat 相同 — 使用共享辅助函数
        if is_reedit:
            result = _handle_reedit(session_id, reedit_message_id, message)
            if result is not None:
                return result

        callback = StreamCallback()
        app = current_app._get_current_object()

        def _run_chat():
            """后台线程: 执行 chat, 通过 callback 推送事件到主线程"""
            with app.app_context():
                from src.services.ai.copilot.chat_service import (
                    ChatService, ChatServiceError,
                )
                try:
                    ChatService.chat(
                        message=message,
                        session_id=session_id,
                        context=context,
                        attachment_ids=attachment_ids,
                        llm_id=llm_id,
                        enable_vlm=enable_vlm,
                        reedit=is_reedit,
                        callback=callback,
                    )
                except ChatServiceError as e:
                    callback.on_error(e.message)
                except Exception as e:
                    global_logger.error(
                        f"❌ [SSE] 管线对话失败: {str(e)}", exc_info=True
                    )
                    callback.on_error(f"内部错误: {str(e)}")

        thread = threading.Thread(target=_run_chat, daemon=True)
        thread.start()

        def generate():
            """SSE 事件生成器 — 主线程消费 callback 队列"""
            for event in callback.iter_events():
                yield format_sse(event)

        return Response(
            generate(),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',  # 禁用 Nginx 缓冲
                'Connection': 'keep-alive',
            },
        )

    except ValueError as e:
        return bad_request(str(e))
    except Exception as e:
        global_logger.error(f"❌ SSE 流式对话失败: {str(e)}", exc_info=True)
        return fail(f"内部错误: {str(e)}", 500)


@copilot_bp.route('/sessions/<session_id>/compress', methods=['POST', 'OPTIONS'])
def compress_session(session_id):
    """压缩会话对话历史。

    POST /api/copilot/sessions/<session_id>/compress

    响应: {message: "success", data: {compressed, total_messages, ...}}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    session = CopilotSessionService.get_session(session_id)
    if not session:
        return jsonify({"message": "error", "error": "Session not found"}), 404

    try:
        from src.services.ai.copilot.conversation_summarizer import ConversationSummarizer

        data = request.get_json(silent=True) or {}
        llm_id = data.get('llm_id')
        result = ConversationSummarizer.compress_session(session_id, llm_id)
        return ok(result)
    except Exception as e:
        global_logger.error(f"❌ 压缩会话失败: {session_id}: {e}", exc_info=True)
        return fail(f"压缩失败: {str(e)}", 500)


# ── IR (VisualBlueprintIR) 会话级端点 — v4.0 意图编辑器 ──

@copilot_bp.route('/sessions/<session_id>/ir', methods=['GET', 'OPTIONS'])
def get_session_ir(session_id):
    """获取会话的当前 IR。

    GET /api/copilot/sessions/<session_id>/ir
    响应: {message: "success", data: <VisualBlueprintIR>}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    session = CopilotSessionService.get_session(session_id)
    if not session:
        return not_found("会话不存在")

    source_meta = session.source_meta or {}
    ir_data = source_meta.get("active_ir")
    if not ir_data:
        return not_found("当前会话没有活跃的创作蓝图 (IR)")

    return ok(ir_data)


@copilot_bp.route('/sessions/<session_id>/ir/dimension', methods=['PATCH', 'OPTIONS'])
def patch_ir_dimension(session_id):
    """更新 IR 单个维度叙事。

    PATCH /api/copilot/sessions/<session_id>/ir/dimension
    Body: {key: "character", cn: "新的中文叙事", en?: "新的英文叙事"}

    响应: {message: "success", data: {ir: <updated IR>}}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    session = CopilotSessionService.get_session(session_id)
    if not session:
        return not_found("会话不存在")

    data = request.get_json(silent=True) or {}
    dim_key = data.get("key")
    cn_text = data.get("cn")
    en_text = data.get("en")

    if not dim_key:
        return bad_request("缺少 'key' 字段")
    if not cn_text:
        return bad_request("缺少 'cn' 字段")

    source_meta = dict(session.source_meta or {})
    active_ir = source_meta.get("active_ir")
    if not active_ir:
        return bad_request("当前会话没有活跃的创作蓝图 (IR)")

    # 更新维度叙事
    dims = active_ir.get("dimension_narratives", {})
    if dim_key not in dims:
        dims[dim_key] = {}
    dims[dim_key]["cn"] = cn_text
    if en_text is not None:
        dims[dim_key]["en"] = en_text

    # 将编辑过的维度从 inferred 移到 user_stated
    provenance = active_ir.get("provenance", {})
    if dim_key in provenance.get("inferred_fields", []):
        provenance["inferred_fields"] = [f for f in provenance["inferred_fields"] if f != dim_key]
    user_stated = provenance.get("user_stated_fields", [])
    if dim_key not in user_stated:
        user_stated.append(dim_key)
        provenance["user_stated_fields"] = user_stated

    source_meta["active_ir"] = active_ir
    session.source_meta = source_meta
    CopilotSessionService.save()

    return ok({"ir": active_ir})


@copilot_bp.route('/sessions/<session_id>/ir/dimensions', methods=['PUT', 'OPTIONS'])
def put_ir_dimensions(session_id):
    """批量更新 IR 维度叙事 (flush pending edits)。

    PUT /api/copilot/sessions/<session_id>/ir/dimensions
    Body: {dimensions: {"character": "新叙事", "lighting": "新叙事", ...}}

    响应: {message: "success", data: {ir: <updated IR>}}
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200

    session = CopilotSessionService.get_session(session_id)
    if not session:
        return not_found("会话不存在")

    data = request.get_json(silent=True) or {}
    dimensions = data.get("dimensions")
    if not dimensions or not isinstance(dimensions, dict):
        return bad_request("缺少 'dimensions' 字段或格式不正确")

    source_meta = dict(session.source_meta or {})
    active_ir = source_meta.get("active_ir")
    if not active_ir:
        return bad_request("当前会话没有活跃的创作蓝图 (IR)")

    dims = active_ir.get("dimension_narratives", {})
    provenance = active_ir.get("provenance", {})

    for dim_key, cn_text in dimensions.items():
        if not cn_text or not isinstance(cn_text, str):
            continue
        if dim_key not in dims:
            dims[dim_key] = {}
        dims[dim_key]["cn"] = cn_text

        # provenance 迁移: inferred → user_stated
        if dim_key in provenance.get("inferred_fields", []):
            provenance["inferred_fields"] = [f for f in provenance["inferred_fields"] if f != dim_key]
        user_stated = provenance.get("user_stated_fields", [])
        if dim_key not in user_stated:
            user_stated.append(dim_key)
            provenance["user_stated_fields"] = user_stated

    source_meta["active_ir"] = active_ir
    session.source_meta = source_meta
    CopilotSessionService.save()

    return ok({"ir": active_ir})


# ── 会话资料档案 (Session Attachments) ──


@copilot_bp.route('/sessions/<session_id>/attachments', methods=['GET', 'OPTIONS'])
def list_attachments(session_id):
    """列出会话的全部资料 (不含原始文件内容, 仅元数据 + 处理摘要)。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return not_found('Session')
        attachments = SessionAttachmentService.list_attachments(session_id)
        return ok([a.to_dict() for a in attachments])
    except Exception as e:
        global_logger.error(f"❌ 列出资料失败: {str(e)}", exc_info=True)
        return fail(str(e), 500)


@copilot_bp.route('/sessions/<session_id>/attachments', methods=['POST', 'OPTIONS'])
def upload_attachment(session_id):
    """上传资料文件 (文档或图片) — 落盘 + 处理 + 入库。

    multipart/form-data:
        file: 文件 (必填)
        kind: 'doc' | 'image' (默认 'image')
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        session = CopilotSessionService.get_session(session_id)
        if not session:
            return not_found('Session')

        if 'file' not in request.files:
            return bad_request("Missing 'file' field")

        file = request.files['file']
        if not file or not file.filename:
            return bad_request("Empty file")

        kind = (request.form.get('kind') or 'image').strip()
        if kind not in ('doc', 'image'):
            return bad_request(f"Invalid kind: {kind}, expected 'doc' or 'image'")

        original_filename = file.filename
        _, ext = os.path.splitext(original_filename)
        ext = ext.lower() if ext else ''

        # 扩展名校验
        if kind == 'doc':
            if ext not in DOC_ALLOWED_EXTS:
                return bad_request(f"Unsupported doc extension: {ext}, allowed: {', '.join(sorted(DOC_ALLOWED_EXTS))}")
        else:
            if ext not in IMAGE_ALLOWED_EXTS:
                return bad_request(f"Unsupported image extension: {ext}, allowed: {', '.join(sorted(IMAGE_ALLOWED_EXTS))}")

        # 同名文件检查 (会话内文件名唯一)
        existing = SessionAttachmentService.find_by_filename(session_id, original_filename)
        if existing:
            return bad_request(f"文件 '{original_filename}' 已存在于本会话资料区, 请先删除旧文件或重命名后再上传")

        file_bytes = file.read()
        if not file_bytes:
            return bad_request("Empty file content")

        size_mb = len(file_bytes) / (1024 * 1024)
        if size_mb > 20:
            return bad_request(f"File too large ({size_mb:.1f}MB > 20MB)")

        # 落盘 (复用 copilot_upload 的 _save_to_disk)
        storage_path, public_url = _save_to_disk(file_bytes, ext)

        # 按类型处理
        if kind == 'doc':
            processed = process_doc_upload(file_bytes, original_filename)
        else:
            # 图片 VLM 描述统一在 chat 时触发 ("点发送才读"), 上传只落盘
            processed = {}

        # 入库
        attachment = SessionAttachmentService.create_attachment(
            session_id=session_id,
            filename=original_filename,
            kind=kind,
            storage_path=storage_path,
            processed=processed,
        )

        result = attachment.to_dict()
        result['url'] = public_url

        global_logger.info(
            f"📎 [Attachment] 上传成功 | session={session_id} | "
            f"file={original_filename} | kind={kind} | size={size_mb:.2f}MB"
        )
        return ok(result)
    except Exception as e:
        global_logger.error(f"❌ 上传资料失败: {str(e)}", exc_info=True)
        return fail(str(e), 500)


@copilot_bp.route('/sessions/<session_id>/attachments/<int:attachment_id>', methods=['DELETE', 'OPTIONS'])
def delete_attachment(session_id, attachment_id):
    """删除单条资料 (DB 记录 + 磁盘文件)。"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        attachment = SessionAttachmentService.get_attachment(attachment_id)
        if not attachment:
            return not_found('Attachment')
        if attachment.session_id != session_id:
            return bad_request("Attachment does not belong to this session")

        SessionAttachmentService.delete_attachment(attachment_id)
        return ok("Attachment deleted")
    except Exception as e:
        global_logger.error(f"❌ 删除资料失败: {str(e)}", exc_info=True)
        return fail(str(e), 500)
