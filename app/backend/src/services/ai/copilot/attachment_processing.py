"""附件处理函数 — 关键词提取 + 文档解析 + 图片VLM描述

纯处理逻辑, 无 DB 依赖。供 SessionAttachmentService 和 API 层调用。
"""

from __future__ import annotations

import base64
import os
import re
from typing import List, Dict, Any, Optional, Union

from src.utils.logger import global_logger


# ═══════════════════════════════════════════════════════════════
# 关键词提取 (确定性, 零 LLM)
# ═══════════════════════════════════════════════════════════════

# 中文停用词
_STOP_WORDS = {
    '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一',
    '一个', '上', '也', '很', '到', '说', '要', '去', '你', '会', '着',
    '没有', '看', '好', '自己', '这', '他', '她', '它', '们', '那', '些',
    '什么', '怎么', '如何', '为什么', '可以', '这个', '那个', '哪个',
    '还是', '或者', '以及', '但', '因为', '所以', '如果', '虽然', '然而',
    '能', '能够', '应该', '需要', '想', '想要', '让', '把', '被', '从',
    '对', '向', '与', '跟', '关于', '对于', '除了', '按', '按照', '根据',
    '用', '使用', '通过', '用来', '帮', '帮帮', '帮忙', '给', '帮帮忙',
    '帮忙找', '能帮忙', '请', '请问', '麻烦', '谢谢', '多谢',
}

_CJK_RE = re.compile(r'[一-鿿]{2,}')
_ALNUM_RE = re.compile(r'[a-zA-Z0-9]{2,}')


def extract_keywords(text: str) -> set[str]:
    """从文本中提取关键词集合 (中文2-gram + 完整词 + 英文/数字词, 去停用词)。

    用于确定性匹配 —— 零 LLM 调用。
    """
    keywords: set[str] = set()

    for match in _CJK_RE.finditer(text):
        word = match.group()
        if len(word) >= 2:
            keywords.add(word)
            for i in range(len(word) - 1):
                keywords.add(word[i:i + 2])

    for match in _ALNUM_RE.finditer(text):
        keywords.add(match.group().lower())

    return {k for k in keywords if k not in _STOP_WORDS}


def extract_keywords_from_processed(processed: Union[dict, list, None]) -> set[str]:
    """从 processed 产物中提取关键词索引。

    doc 格式 [{index, heading, text}]  → 合并所有条目的 heading + text
    image 格式 {vlm_description: str}  → 用 vlm_description 文本
    """
    texts: list[str] = []

    if isinstance(processed, list):
        for entry in processed:
            heading = entry.get('heading', '')
            text = entry.get('text', '')
            if heading:
                texts.append(heading)
            if text:
                texts.append(text)
    elif isinstance(processed, dict):
        desc = processed.get('vlm_description', '')
        if desc:
            texts.append(desc)

    return extract_keywords(' '.join(texts))


# ═══════════════════════════════════════════════════════════════
# 文档解析 — 统一入口 + 各格式解析器
# ═══════════════════════════════════════════════════════════════

_MD_HEADING_RE = re.compile(r'^#{1,4}\s+(.+)$', re.MULTILINE)

DOC_ALLOWED_EXTS = {'.txt', '.md', '.csv', '.docx', '.xlsx', '.pdf'}


def process_doc_upload(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析文档文件为结构化条目列表。按扩展名分发到对应解析器。

    Returns: [{index: int, heading: str, text: str}]
    """
    ext = os.path.splitext(filename)[1].lower()

    if ext in ('.csv',):
        entries = _parse_csv(file_bytes, filename)
    elif ext in ('.docx',):
        entries = _parse_docx(file_bytes, filename)
    elif ext in ('.xlsx',):
        entries = _parse_xlsx(file_bytes, filename)
    elif ext in ('.pdf',):
        entries = _parse_pdf(file_bytes, filename)
    else:
        entries = _parse_text(file_bytes, filename)

    global_logger.info(
        f"📄 [Attachment] 文档解析完成 | file={filename} | ext={ext} | entries={len(entries)}"
    )
    return entries


# ═══ 纯文本 / Markdown ═══

def _parse_text(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析纯文本/Markdown — 按标题+空行切块。"""
    try:
        content = file_bytes.decode('utf-8')
    except UnicodeDecodeError:
        try:
            content = file_bytes.decode('gbk')
        except Exception:
            content = file_bytes.decode('utf-8', errors='replace')

    entries: list = []
    heading_positions = list(_MD_HEADING_RE.finditer(content))

    if heading_positions:
        for i, match in enumerate(heading_positions):
            heading = match.group(1).strip()
            start = match.end()
            end = heading_positions[i + 1].start() if i + 1 < len(heading_positions) else len(content)
            body = content[start:end].strip()

            sub_entries = _split_paragraphs(body)
            if sub_entries:
                for sub_text in sub_entries:
                    if len(sub_text) >= 10:
                        entries.append({
                            'index': len(entries),
                            'heading': heading,
                            'text': sub_text[:500],
                        })
            elif len(body) >= 10:
                entries.append({
                    'index': len(entries),
                    'heading': heading,
                    'text': body[:500],
                })
    else:
        paragraphs = _split_paragraphs(content)
        for para in paragraphs:
            if len(para) >= 10:
                heading = para[:30] + ('...' if len(para) > 30 else '')
                entries.append({
                    'index': len(entries),
                    'heading': heading,
                    'text': para[:500],
                })

    return entries


# ═══ CSV ═══

def _parse_csv(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析 CSV — 每行一个条目, heading 为表头或行号。"""
    import csv as _csv
    import io

    try:
        content = file_bytes.decode('utf-8')
    except UnicodeDecodeError:
        try:
            content = file_bytes.decode('gbk')
        except Exception:
            content = file_bytes.decode('utf-8', errors='replace')

    reader = _csv.reader(io.StringIO(content))
    entries: list = []
    headers: Optional[List[str]] = None

    for row in reader:
        if not row or all(not cell.strip() for cell in row):
            continue

        if headers is None:
            headers = [h.strip() for h in row]
            continue

        text_parts = []
        for i, cell in enumerate(row):
            label = headers[i] if headers and i < len(headers) else f"列{i + 1}"
            text_parts.append(f"{label}: {cell.strip()}")

        combined = '; '.join(text_parts)
        heading = combined[:40] + ('...' if len(combined) > 40 else '')

        entries.append({
            'index': len(entries),
            'heading': heading,
            'text': combined[:500],
        })

    # 无表头或只有一行 → 每行作为纯文本条目
    if not entries:
        reader2 = _csv.reader(io.StringIO(content))
        for row in reader2:
            text = ', '.join(cell.strip() for cell in row if cell.strip())
            if len(text) >= 10:
                entries.append({
                    'index': len(entries),
                    'heading': f"行 {len(entries) + 1}",
                    'text': text[:500],
                })

    return entries


# ═══ DOCX ═══

def _parse_docx(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析 Word 文档 — 按段落提取, 样式加粗段作为标题。

    已知限制: 嵌入图片被有意过滤 (只提取文字, 不含图片)。
    架构裁定: 文档嵌入图本轮不做 。
    """
    import io as _io
    from docx import Document

    doc = Document(_io.BytesIO(file_bytes))
    entries: list = []
    current_heading = filename

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue

        # 加粗 + 短文本 → 视为子标题
        is_bold = any(run.bold for run in para.runs if run.text.strip())
        if is_bold and len(text) <= 80:
            current_heading = text
            continue

        if len(text) >= 10:
            entries.append({
                'index': len(entries),
                'heading': current_heading,
                'text': text[:500],
            })

    # 也检查表格
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            text = ' | '.join(c for c in cells if c)
            if len(text) >= 10:
                entries.append({
                    'index': len(entries),
                    'heading': f"{filename} 表格",
                    'text': text[:500],
                })

    return entries


# ═══ XLSX ═══

def _parse_xlsx(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析 Excel — 每行一个条目, 首行作表头。"""
    import io as _io
    from openpyxl import load_workbook

    wb = load_workbook(_io.BytesIO(file_bytes), read_only=True, data_only=True)
    entries: list = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        headers: Optional[List[str]] = None

        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() if c is not None else '' for c in row]
            if not any(cells):
                continue

            if headers is None:
                headers = cells
                continue

            text_parts = []
            for i, cell in enumerate(cells):
                if not cell:
                    continue
                label = headers[i] if headers and i < len(headers) else f"列{i + 1}"
                text_parts.append(f"{label}: {cell}")

            combined = '; '.join(text_parts)
            if len(combined) >= 10:
                heading = combined[:40] + ('...' if len(combined) > 40 else '')
                entries.append({
                    'index': len(entries),
                    'heading': f"[{sheet_name}] {heading}",
                    'text': combined[:500],
                })

        # 单行/无表头 → 每行独立
        if headers is None or len(entries) == 0:
            for row in ws.iter_rows(values_only=True):
                cells = [str(c).strip() for c in row if c is not None]
                text = ', '.join(cells)
                if len(text) >= 10:
                    entries.append({
                        'index': len(entries),
                        'heading': f"[{sheet_name}] 行 {len(entries) + 1}",
                        'text': text[:500],
                    })

        if len(entries) >= 100:
            break  # 跨 sheet 上限, 避免超大 Excel 撑爆上下文

    wb.close()
    return entries


# ═══ PDF ═══

def _parse_pdf(file_bytes: bytes, filename: str) -> List[Dict[str, Any]]:
    """解析 PDF — 按页提取文本, 按空行切段。

    已知限制: 嵌入图片被有意过滤 (只提取文字, 不含图片)。
    架构裁定: 文档嵌入图本轮不做 。
    """
    import io as _io
    import pdfplumber

    entries: list = []

    with pdfplumber.open(_io.BytesIO(file_bytes)) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            text = page.extract_text()
            if not text:
                continue

            paragraphs = _split_paragraphs(text)
            for para in paragraphs:
                if len(para) >= 10:
                    entries.append({
                        'index': len(entries),
                        'heading': f"第 {page_num} 页",
                        'text': para[:500],
                    })

            # 页数上限
            if page_num >= 50:
                break

    return entries


# ═══ 通用工具 ═══

def _split_paragraphs(text: str) -> List[str]:
    """按连续空行拆分文本为段落列表。"""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    parts = re.split(r'\n{2,}', text.strip())
    return [p.strip() for p in parts if p.strip()]


# ═══════════════════════════════════════════════════════════════
# 图片 VLM 描述
# ═══════════════════════════════════════════════════════════════

VLM_ATTACHMENT_PROMPT = (
    "请用中文详细描述这张图片的内容，作为 AI 管线助手的参考资料。"
    "描述应包括以下维度：\n"
    "1. 主体/角色特征：角色身份、外貌、服装、姿态、表情\n"
    "2. 场景环境：地点、背景元素、空间关系\n"
    "3. 构图方式：视角、景别、主体位置、视觉引导线\n"
    "4. 色彩倾向：主色、辅色、点缀色、饱和度、明度倾向\n"
    "5. 笔触/渲染质感：赛璐珞平涂/厚涂/水彩/渐变/薄涂等\n"
    "6. 光影处理：光源方向、硬阴影/软阴影/无阴影、高光处理方式\n"
    "7. 线条特征：线条粗细、是否勾线、线条颜色、工整/速写感、有无粗细变化\n"
    "8. 氛围基调：整体画面感受（明亮/昏暗/柔和/强烈等）\n"
    "9. 任何可能对创作意图有用的视觉细节\n"
    "聚焦可复现的客观事实，不要主观评价。"
    "每个维度如果无法从图片中确定，写上'无法判断'，不要猜测。"
)


async def process_image_upload(file_bytes: bytes, ext: str) -> Dict[str, Optional[str]]:
    """调 VLM 生成图片结构化描述。

    Returns: {vlm_description: str | None}
    """
    from src.services.ai.llm_service import LLMService

    mime_map = {
        '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
        '.webp': 'image/webp', '.gif': 'image/gif', '.bmp': 'image/bmp',
    }
    mime = mime_map.get(ext.lower(), 'image/png')
    b64 = base64.b64encode(file_bytes).decode('ascii')
    data_uri = f"data:{mime};base64,{b64}"

    try:
        llm_service = LLMService()
        description = await llm_service.call_vlm(
            image_url=data_uri,
            prompt=VLM_ATTACHMENT_PROMPT,
        )
        global_logger.info(
            f"🖼️ [Attachment] VLM 描述完成 | desc_len={len(description) if description else 0}"
        )
        return {'vlm_description': description}
    except Exception as e:
        global_logger.warning(f"⚠️ [Attachment] VLM 调用失败 (不阻断上传): {e}")
        return {'vlm_description': None}
