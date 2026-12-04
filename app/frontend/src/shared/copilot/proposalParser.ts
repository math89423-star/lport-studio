// shared/copilot/proposalParser.ts — ::proposal 块解析 (纯函数, 可单元测试)

import type { ProposalBlock, ProposalChange } from './types'

export interface ParsedProposal {
  cleanContent: string
  proposal: ProposalBlock | null
}

/**
 * 校验 template_id 是否为合法值。
 * 防御 8B 小模型格式混淆: 模型可能将 prompt 中的中文标签 "模板ID" 当作值输出,
 * 导致前端拿占位符文本去请求 API → 404。
 *
 * 合法格式: UUID / 正整数 / ASCII 标识符 (无中文、无空格、无占位符文本)
 */
export function isValidTemplateId(id: unknown): id is string {
  if (id === undefined || id === null) return false
  // 数字 ID → 转为字符串后校验
  if (typeof id === 'number') {
    if (!Number.isFinite(id) || id < 0 || !Number.isInteger(id)) return false
    return true  // 非负整数 → 合法 (后续 String() 转换)
  }
  if (typeof id !== 'string') return false
  // UUID (36 字符, 含连字符)
  if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) return true
  // 纯数字字符串
  if (/^\d+$/.test(id)) return true
  // 含中文 → 非法 (LLM 把标签当值输出的典型症状)
  if (/[一-鿿]/.test(id)) return false
  // 含空白 → 非法
  if (/\s/.test(id)) return false
  // ASCII 标识符 (字母/数字/下划线/连字符, 1-100 字符)
  return /^[a-zA-Z0-9_-]+$/.test(id) && id.length <= 100
}

/**
 * 解析 LLM 回复中的 ::proposal ... ::end 块。
 *
 * 成功 → 返回剥离 proposal 后的 cleanContent + 结构化 ProposalBlock。
 * 失败 → 降级返回 cleanContent = 原始 content, proposal = null (不抛异常, 不阻断渲染)。
 */
export function parseProposalBlock(content: string): ParsedProposal {
  const regex = /::proposal\s*\n([\s\S]*?)\n?::end/
  const match = content.match(regex)
  if (!match) return { cleanContent: content, proposal: null }

  try {
    const raw = match[1].trim()
    const parsed = JSON.parse(raw)

    // 基本结构校验
    if (!Array.isArray(parsed.changes)) {
      return { cleanContent: content, proposal: null }
    }

    const changes: ProposalChange[] = parsed.changes.map((c: any) => ({
      field: String(c.field || ''),
      label: String(c.label || c.field || ''),
      old: c.old,
      new: c.new,
      reason: String(c.reason || ''),
    }))

    const proposal: ProposalBlock = {
      changes,
      summary: String(parsed.summary || ''),
      status: 'pending',
      templateId: isValidTemplateId(parsed.template_id) ? String(parsed.template_id) : undefined,
    }

    const cleanContent = content.replace(regex, '').trim()
    return { cleanContent, proposal }
  } catch {
    // JSON 解析失败 → 降级为纯文本 (不阻断)
    return { cleanContent: content, proposal: null }
  }
}
