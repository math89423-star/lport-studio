import { describe, expect, it } from 'vitest'
import {
  answerQuestion,
  applyAutonomy,
  buildOutcomePlan,
  canRunPlan,
  extractReferenceCount,
  extractSlideCount,
  extractQuotedTitle,
  makeInputFile,
} from '../intentCompiler'

const COMPLETE_PROMPT =
  '写一篇《生成式 AI 辅助软件工程的技术路线研究》论文，引用不少于 20 篇真实 PDF，最后做 15 页答辩 PPT，中文。'

describe('outcome intent compiler', () => {
  it('compiles a complete academic command into three dependent nodes and records defaults', () => {
    const plan = buildOutcomePlan(COMPLETE_PROMPT, [], 'auto')

    expect(plan.nodes.map(node => node.kind)).toEqual(['research', 'writing', 'slides'])
    expect(plan.deliverables).toEqual(['论文.docx', '答辩.pptx'])
    expect(plan.questions).toHaveLength(0)
    expect(canRunPlan(plan)).toBe(true)
    expect(plan.nodes[0].deliverable).toContain('20 篇 PDF')
    expect(plan.nodes[1].deliverable).toBe('论文.docx')
    expect(plan.nodes[2].deliverable).toBe('答辩.pptx')
    expect(plan.assumptions.some(item => item.includes('20 篇参考文献'))).toBe(true)
    expect(plan.gateCount).toBe(11)
  })

  it('asks for a title when the command is materially ambiguous, and unblocks only after an answer', () => {
    const plan = buildOutcomePlan('帮我写一篇论文，最后做个答辩 PPT。', [], 'auto')

    expect(plan.questions.map(question => question.id)).toContain('title')
    expect(canRunPlan(plan)).toBe(false)
    expect(plan.title).toContain('题目待确认')
    expect(plan.goal).not.toContain('《》')
    expect(plan.goal).toContain('题目确认后')

    answerQuestion(plan, 'title', '本地 AI 编排的验收门设计')
    expect(canRunPlan(plan)).toBe(true)
    expect(plan.title).toContain('本地 AI 编排的验收门设计')
  })

  it('asks for a deliverable type instead of fabricating a report when the intent is unclear', () => {
    const plan = buildOutcomePlan('帮我搞一下。', [], 'auto')

    expect(plan.questions.map(question => question.id)).toContain('intent')
    expect(plan.nodes).toHaveLength(0)
    expect(canRunPlan(plan)).toBe(false)

    answerQuestion(plan, 'intent', '调研报告')
    expect(plan.questions.map(question => question.id)).toContain('title')
    expect(plan.nodes).toHaveLength(2)

    answerQuestion(plan, 'title', '成都 AI 办公调研')
    expect(canRunPlan(plan)).toBe(true)
    expect(plan.title).toContain('成都 AI 办公调研')
  })

  it('treats a missing template as a blocking question instead of silently assuming one', () => {
    const plan = buildOutcomePlan('用附件模板写一篇《测试题目》论文。', [], 'auto')

    expect(plan.questions.map(question => question.id)).toContain('template')
    expect(canRunPlan(plan)).toBe(false)

    answerQuestion(plan, 'template', '按通用学术模板继续')
    expect(canRunPlan(plan)).toBe(true)
  })

  it('infers file roles and feeds the template into the contract', () => {
    const template = makeInputFile('毕业论文模板.docx', 1024)
    const reference = makeInputFile('related-work.pdf', 2048)
    const style = makeInputFile('答辩样式.pptx', 4096)

    expect(template.role).toBe('template')
    expect(reference.role).toBe('reference')
    expect(style.role).toBe('style')

    const plan = buildOutcomePlan('写一篇《测试题目》论文，引用 20 篇真实 PDF。', [template, reference], 'auto')
    expect(plan.contract.inputFiles).toHaveLength(2)
    expect(plan.nodes[1].goal).toContain('毕业论文模板.docx')
    expect(plan.contract.must.some(item => item.includes('毕业论文模板.docx'))).toBe(true)
  })

  it('changes approval points with autonomy without changing the contract', () => {
    const plan = buildOutcomePlan(COMPLETE_PROMPT, [], 'auto')
    expect(plan.nodes.every(node => node.requiresApproval === false)).toBe(true)

    applyAutonomy(plan, 'checkpoints')
    expect(plan.nodes[0].requiresApproval).toBe(true)
    expect(plan.nodes[1].requiresApproval).toBe(true)
    expect(plan.nodes[2].requiresApproval).toBe(false)

    applyAutonomy(plan, 'step')
    expect(plan.nodes.every(node => node.requiresApproval)).toBe(true)
    expect(plan.contract.acceptance).toHaveLength(11)
  })

  it('extracts counts and quoted titles from natural language', () => {
    expect(extractQuotedTitle(COMPLETE_PROMPT)).toBe('生成式 AI 辅助软件工程的技术路线研究')
    expect(extractReferenceCount(COMPLETE_PROMPT)).toBe(20)
    expect(extractSlideCount(COMPLETE_PROMPT)).toBe(15)
    expect(extractReferenceCount('引用至少 8 篇参考文献')).toBe(8)
    expect(extractSlideCount('做 12 页 PPT')).toBe(12)
  })
})
