/**
 * proposalParser 单元测试 — ::proposal 块解析纯逻辑
 *
 * 覆盖: 正常解析 / 无块 / 格式错误 / 边界 / 降级行为
 */
import { describe, it, expect } from 'vitest'
import { parseProposalBlock } from '../proposalParser'

// 有效的 ::proposal 块
const makeContent = (
  changes: Array<{ field: string; label: string; old: any; new: any; reason: string }>,
  summary: string,
) => {
  const json = JSON.stringify({ changes, summary })
  return `这是我的建议。\n\n::proposal\n${json}\n::end`
}

describe('parseProposalBlock', () => {
  // ── 正常路径 ──

  it('解析有效的单条变更 proposal', () => {
    const content = makeContent(
      [{ field: 'steps', label: '步数', old: 20, new: 30, reason: '提高步数获得更多细节' }],
      '建议提高步数',
    )
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes).toHaveLength(1)
    expect(result.proposal!.changes[0]).toMatchObject({
      field: 'steps',
      label: '步数',
      old: 20,
      new: 30,
      reason: '提高步数获得更多细节',
    })
    expect(result.proposal!.summary).toBe('建议提高步数')
    expect(result.proposal!.status).toBe('pending')
    // cleanContent 不应包含 ::proposal 块
    expect(result.cleanContent).not.toContain('::proposal')
    expect(result.cleanContent).toContain('这是我的建议')
  })

  it('解析多条变更 proposal', () => {
    const content = makeContent(
      [
        { field: 'steps', label: '步数', old: 20, new: 30, reason: '更多细节' },
        { field: 'cfg', label: 'CFG', old: 7, new: 5, reason: '降低过拟合' },
      ],
      '两项调整',
    )
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes).toHaveLength(2)
    expect(result.proposal!.changes[1].field).toBe('cfg')
    expect(result.proposal!.summary).toBe('两项调整')
  })

  it('处理 null / 空字符串 old 值', () => {
    const content = makeContent(
      [{ field: 'checkpoint', label: '模型', old: null, new: 'v2.safetensors', reason: '选择模型' }],
      '选模型',
    )
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes[0].old).toBeNull()
    expect(result.proposal!.changes[0].new).toBe('v2.safetensors')
  })

  it('处理 boolean 值', () => {
    const content = makeContent(
      [{ field: 'is_realistic', label: '写实', old: false, new: true, reason: '切换写实' }],
      '切换',
    )
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes[0].old).toBe(false)
    expect(result.proposal!.changes[0].new).toBe(true)
  })

  it('处理数字 0 作为 old 值 (非 falsy)', () => {
    const content = makeContent(
      [{ field: 'seed', label: '种子', old: 0, new: 42, reason: '换种子' }],
      '换种子',
    )
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes[0].old).toBe(0) // 0 应保留
  })

  // ── 降级路径 ──

  it('无 ::proposal 块时返回 proposal=null', () => {
    const content = '这是一条普通的回复，没有任何 proposal 块。'
    const result = parseProposalBlock(content)

    expect(result.proposal).toBeNull()
    expect(result.cleanContent).toBe(content) // 原样返回
  })

  it('::proposal 块为空内容时降级', () => {
    const content = '前面文本\n\n::proposal\n\n::end'
    const result = parseProposalBlock(content)

    // trim 后为空串 → JSON.parse('') 抛出 → 降级
    expect(result.proposal).toBeNull()
    expect(result.cleanContent).toBe(content)
  })

  it('::proposal 内含非法 JSON 时降级', () => {
    const content = '前面\n::proposal\n{ not valid json !!! }\n::end'
    const result = parseProposalBlock(content)

    expect(result.proposal).toBeNull()
    expect(result.cleanContent).toBe(content) // 原样返回, 不抛异常
  })

  it('changes 不是数组时降级', () => {
    const content = '前面\n::proposal\n{"changes": "not_array", "summary": "x"}\n::end'
    const result = parseProposalBlock(content)

    expect(result.proposal).toBeNull()
  })

  it('changes 数组为空时仍解析成功 (合法)', () => {
    const content = '前面\n::proposal\n{"changes": [], "summary": "无变更"}\n::end'
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes).toHaveLength(0)
    expect(result.proposal!.summary).toBe('无变更')
    expect(result.cleanContent).toBe('前面')
  })

  it('缺少 summary 字段时不降级 (使用空串)', () => {
    const content = '前面\n::proposal\n{"changes":[{"field":"s","label":"S","old":1,"new":2,"reason":"r"}]}\n::end'
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.summary).toBe('')
  })

  it('缺少 label 时退化为 field 值', () => {
    const json = JSON.stringify({
      changes: [{ field: 'steps', old: 20, new: 30, reason: 'r' }],
      summary: 'x',
    })
    const content = `前\n::proposal\n${json}\n::end`
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes[0].label).toBe('steps') // from field
  })

  it('reason 为空时使用空串', () => {
    const json = JSON.stringify({
      changes: [{ field: 's', label: 'S', old: 1, new: 2 }],
      summary: 'x',
    })
    const content = `前\n::proposal\n${json}\n::end`
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.proposal!.changes[0].reason).toBe('')
  })

  // ── ::proposal 与 ::clarify 共存 ──

  it('只剥离 ::proposal, 保留 ::clarify 在 cleanContent 中', () => {
    const changes = [{ field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' }]
    const json = JSON.stringify({ changes, summary: '提步数' })
    const content = `文本\n::proposal\n${json}\n::end\n::clarify\n- 选项A\n::end`
    const result = parseProposalBlock(content)

    expect(result.proposal).not.toBeNull()
    expect(result.cleanContent).not.toContain('::proposal')
    expect(result.cleanContent).toContain('::clarify') // ::clarify 保留
    expect(result.cleanContent).toContain('选项A')
  })

  // ── regex 边界 ──

  it('::proposal 后无换行不匹配', () => {
    const content = '文本::proposal{"changes":[]}::end 更多'
    const result = parseProposalBlock(content)

    // ::proposal 后必须有至少一个 \n
    expect(result.proposal).toBeNull()
  })

  it('::end 前无换行也能匹配 (容错)', () => {
    const json = JSON.stringify({
      changes: [{ field: 's', label: 'S', old: 1, new: 2, reason: 'r' }],
      summary: 'x',
    })
    // ::end 紧跟在 JSON 后, 无换行
    const content = `前\n::proposal\n${json}::end`
    const result = parseProposalBlock(content)

    // 新版 regex 支持 \n?::end
    expect(result.proposal).not.toBeNull()
    expect(result.cleanContent).toBe('前')
  })

  it('正文中含 ::proposal 字样但无 ::end 时不匹配', () => {
    const content = '我建议用 ::proposal 格式来提交修改。但是没有结束标记。'
    const result = parseProposalBlock(content)

    expect(result.proposal).toBeNull()
    expect(result.cleanContent).toBe(content)
  })
})
