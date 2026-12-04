"""会话资料档案服务 — SessionAttachment CRUD + 确定性匹配注入

职责:
- CRUD: 资料入库/列表/删除 (含磁盘文件清理)
- 匹配: 调 attachment_processing 关键词提取 → 与池中资料求交集 → 返回匹配条目
- 注入: 匹配条目格式化为 [本轮参考资料] 块, 供 ChatService 注入 Layer 3

架构约束:
- 检索由确定性代码做, 不由 LLM 做
- 注入的是处理后产物 (processed), 非原始字节
- 会话级生命周期, 会话删 → 级联清理
"""

from __future__ import annotations

import os
from typing import List, Tuple, Optional, Dict, Any

from src.core.extensions import db
from src.models.chat_model import SessionAttachment
from src.utils.logger import global_logger
from src.services.ai.copilot.attachment_processing import (
    extract_keywords,
    extract_keywords_from_processed,
    DOC_ALLOWED_EXTS,
)


IMAGE_ALLOWED_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp'}


class SessionAttachmentService:
    """会话资料档案 CRUD + 匹配注入"""

    # ── CRUD ──

    @staticmethod
    def list_attachments(session_id: str) -> List[SessionAttachment]:
        return SessionAttachment.query.filter_by(session_id=session_id).order_by(
            SessionAttachment.created_at.asc()
        ).all()

    @staticmethod
    def get_attachment(attachment_id: int) -> Optional[SessionAttachment]:
        return db.session.get(SessionAttachment, attachment_id)

    @staticmethod
    def find_by_filename(session_id: str, filename: str) -> Optional[SessionAttachment]:
        """按文件名查找会话内的资料 (同名禁止)。"""
        return SessionAttachment.query.filter_by(
            session_id=session_id,
            filename=filename,
        ).first()

    @staticmethod
    def create_attachment(
        session_id: str,
        filename: str,
        kind: str,
        storage_path: str,
        processed: Optional[dict] = None,
    ) -> SessionAttachment:
        attachment = SessionAttachment(
            session_id=session_id,
            filename=filename,
            kind=kind,
            storage_path=storage_path,
            processed=processed,
        )
        db.session.add(attachment)
        db.session.commit()
        global_logger.info(
            f"📎 [Attachment] 资料入库 | session={session_id} | "
            f"file={filename} | kind={kind} | id={attachment.id}"
        )
        return attachment

    @staticmethod
    def delete_attachment(attachment_id: int) -> bool:
        """删除单条资料记录 + 磁盘文件。"""
        attachment = db.session.get(SessionAttachment, attachment_id)
        if not attachment:
            return False

        if attachment.storage_path and os.path.exists(attachment.storage_path):
            try:
                os.remove(attachment.storage_path)
                global_logger.info(f"🗑️ [Attachment] 磁盘文件已删除 | path={attachment.storage_path}")
            except OSError as e:
                global_logger.warning(f"⚠️ [Attachment] 磁盘文件删除失败: {e}")

        db.session.delete(attachment)
        db.session.commit()
        global_logger.info(f"🗑️ [Attachment] 资料已删除 | id={attachment_id}")
        return True

    @staticmethod
    def delete_session_attachments(session_id: str) -> int:
        """级联删除会话下全部资料 (记录 + 磁盘文件)。"""
        attachments = SessionAttachment.query.filter_by(session_id=session_id).all()
        count = len(attachments)
        for att in attachments:
            if att.storage_path and os.path.exists(att.storage_path):
                try:
                    os.remove(att.storage_path)
                except OSError as e:
                    global_logger.warning(f"⚠️ [Attachment] 级联删除磁盘文件失败: {e}")
            db.session.delete(att)
        if count > 0:
            global_logger.info(
                f"🗑️ [Attachment] 级联删除完成 | session={session_id} | count={count}"
            )
        return count

    # ── 图片附件查询 (供多模态 LLM 消息使用) ──

    @staticmethod
    def get_image_attachments(attachment_ids: List[int]) -> List[SessionAttachment]:
        """获取图片附件中尚无 VLM 描述的 (需调 VLM 生成文字描述)。

        有 VLM 描述的图片走 inject_by_ids 文本注入路径, 不需要重复处理。
        只返回文件确实存在于磁盘的记录。
        """
        image_atts: list = []
        for aid in attachment_ids:
            att = SessionAttachmentService.get_attachment(aid)
            if att and att.kind == 'image' and att.storage_path:
                if not os.path.exists(att.storage_path):
                    global_logger.warning(
                        f"⚠️ [Attachment] 图片文件缺失, 跳过: {att.storage_path}"
                    )
                    continue
                # 已有 VLM 描述 → inject_by_ids 文本注入已覆盖, 不重复直传
                if (att.processed or {}).get('vlm_description'):
                    continue
                image_atts.append(att)
        return image_atts

    # ── 直接注入 (按 ID, 零关键词匹配) ──

    @staticmethod
    def inject_by_ids(attachment_ids: List[int]) -> Tuple[str, List[Dict[str, Any]]]:
        """直接注入指定资料的全部 processed 产物，不做关键词匹配。

        使用场景: 用户刚上传的资料，当前消息中引用 (如 "这张图片...")。
        此时关键词匹配会漏掉，因为 "这张图片" 不匹配描述文本中的任何词。
        此方法直接将指定资料的全部内容注入，确保 LLM 能理解引用。

        Returns:
            (injection_text, injected_summary)
        """
        if not attachment_ids:
            return '', []

        injection_parts: list = []
        injected_summary: list = []

        for aid in attachment_ids:
            att = SessionAttachmentService.get_attachment(aid)
            if not att or not att.processed:
                continue

            if att.kind == 'doc':
                entries = att.processed if isinstance(att.processed, list) else []
                if entries:
                    injected_summary.append({
                        'attachment_id': att.id,
                        'filename': att.filename,
                        'kind': 'doc',
                        'entry_count': len(entries),
                    })
                    for entry in entries[:5]:
                        injection_parts.append(
                            f"- [文档] {att.filename} 第{entry['index'] + 1}条 "
                            f"({entry['heading']}): {entry['text'][:300]}"
                        )

            elif att.kind == 'image':
                desc = (att.processed or {}).get('vlm_description', '')
                if desc:
                    injected_summary.append({
                        'attachment_id': att.id,
                        'filename': att.filename,
                        'kind': 'image',
                        'desc_excerpt': desc[:120],
                    })
                    injection_parts.append(
                        f"- [图片] {att.filename}: {desc[:500]}"
                    )

        if not injection_parts:
            return '', []

        injection_text = (
            "[本轮上传资料] (以下是本轮上传的资料内容，用户可能在消息中直接引用)\n"
            + "\n".join(injection_parts)
        )

        global_logger.info(
            f"📌 [Attachment] 直接注入完成 | ids={attachment_ids} | "
            f"files={len(injected_summary)} | injection_len={len(injection_text)}"
        )

        return injection_text, injected_summary

    # ── 确定性匹配 + 注入 ──

    @staticmethod
    def match_and_inject(
        session_id: str,
        user_message: str,
        exclude_ids: Optional[List[int]] = None,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """确定性关键词匹配: 用户消息 → 池中资料 → 匹配条目。

        零 LLM 调用。纯关键词交集匹配。

        Args:
            session_id: 会话 ID
            user_message: 用户消息文本
            exclude_ids: 排除的资料 ID 列表 (已被 inject_by_ids 直注的, 不重复匹配)

        Returns:
            (injection_text, matched_summary)
            - injection_text: 格式化的 [本轮参考资料] 块, 无匹配时为空字符串
            - matched_summary: 匹配摘要列表, 供日志/调试
        """
        exclude_set: set = set(exclude_ids or [])

        attachments = SessionAttachmentService.list_attachments(session_id)
        if not attachments:
            return '', []

        user_keywords = extract_keywords(user_message)

        matched_summary: list = []
        injection_parts: list = []

        for att in attachments:
            if not att.processed:
                continue

            # 已被 inject_by_ids 直注的附件不重复匹配 (一图一路径)
            if att.id in exclude_set:
                continue

            att_keywords = extract_keywords_from_processed(att.processed)
            overlap = user_keywords & att_keywords

            if not overlap:
                continue

            if att.kind == 'doc':
                entries = att.processed if isinstance(att.processed, list) else []
                matched_entries = []
                for entry in entries:
                    entry_text = (entry.get('heading', '') + ' ' + entry.get('text', ''))
                    entry_kw = extract_keywords(entry_text)
                    if user_keywords & entry_kw:
                        matched_entries.append(entry)

                if matched_entries:
                    matched_summary.append({
                        'attachment_id': att.id,
                        'filename': att.filename,
                        'kind': 'doc',
                        'matched_entries': [
                            {'index': e['index'], 'heading': e['heading']}
                            for e in matched_entries
                        ],
                    })
                    for entry in matched_entries[:5]:
                        injection_parts.append(
                            f"- [文档] {att.filename} 第{entry['index'] + 1}条 "
                            f"({entry['heading']}): {entry['text'][:300]}"
                        )

            elif att.kind == 'image':
                desc = (att.processed or {}).get('vlm_description', '')
                if desc:
                    matched_summary.append({
                        'attachment_id': att.id,
                        'filename': att.filename,
                        'kind': 'image',
                        'desc_excerpt': desc[:120],
                    })
                    injection_parts.append(
                        f"- [图片] {att.filename}: {desc[:500]}"
                    )

        if not injection_parts:
            return '', []

        injection_text = (
            "[本轮参考资料] (以下资料由系统根据你的问题自动匹配, 非 LLM 自主选择)\n"
            + "\n".join(injection_parts)
        )

        global_logger.info(
            f"🔗 [Attachment] 匹配完成 | session={session_id} | "
            f"user_kw_count={len(user_keywords)} | matched_files={len(matched_summary)} | "
            f"injection_len={len(injection_text)}"
        )

        return injection_text, matched_summary
