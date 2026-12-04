import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useOutcomeStore } from '../outcomeStore'

const PROMPT =
  '写一篇《生成式 AI 辅助软件工程的技术路线研究》论文，引用不少于 20 篇真实 PDF，最后做 15 页答辩 PPT，中文。'

describe('outcome run store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.useFakeTimers()
  })

  afterEach(() => {
    const store = useOutcomeStore()
    store.reset()
    vi.runOnlyPendingTimers()
    vi.useRealTimers()
  })

  it('runs the whole chain and produces artifacts with all gates passing', async () => {
    const store = useOutcomeStore()
    store.setPrompt(PROMPT)
    store.buildPlan()

    expect(store.phase).toBe('ready')
    expect(store.canRun).toBe(true)

    store.start()
    await vi.advanceTimersByTimeAsync(7000)

    expect(store.phase).toBe('done')
    expect(store.plan?.nodes.every(node => node.state === 'passed')).toBe(true)
    expect(store.allArtifacts.map(artifact => artifact.name)).toEqual([
      '参考文献包',
      'references.json',
      '论文.docx',
      '答辩.pptx',
    ])
    expect(store.gateSummary.total).toBe(11)
    expect(store.gateSummary.passed).toBe(11)
  })

  it('preserves upstream artifacts, blocks downstream, and repairs a failed gate', async () => {
    const store = useOutcomeStore()
    store.setPrompt(PROMPT)
    store.buildPlan()
    store.armFailure()
    store.start()

    await vi.advanceTimersByTimeAsync(2500)

    expect(store.phase).toBe('exception')
    expect(store.exception?.nodeId).toBe('research')
    expect(store.plan?.nodes[0].state).toBe('failed')
    expect(store.plan?.nodes[1].state).toBe('queued')
    expect(store.plan?.nodes[2].state).toBe('queued')
    expect(store.plan?.nodes[0].artifacts).toHaveLength(0)

    store.repairException()
    await vi.advanceTimersByTimeAsync(1600)

    expect(store.plan?.nodes[0].state).toBe('passed')
    expect(store.plan?.nodes[0].repairNote).toContain('复验通过')
    expect(store.plan?.nodes[0].artifacts).toHaveLength(2)
    expect(store.phase).not.toBe('exception')
  })

  it('reruns only the failed node and downstream, without touching passed upstream artifacts', async () => {
    const store = useOutcomeStore()
    store.setPrompt(PROMPT)
    store.buildPlan()
    store.armFailure()
    store.start()

    await vi.advanceTimersByTimeAsync(2500)
    expect(store.phase).toBe('exception')

    const failed = store.plan?.nodes[0]
    store.rerunFailedNode()

    expect(failed?.state).toBe('queued')
    expect(store.plan?.nodes[1].artifacts).toHaveLength(0)
    expect(store.plan?.nodes[2].artifacts).toHaveLength(0)

    await vi.advanceTimersByTimeAsync(7000)
    expect(store.phase).toBe('done')
    expect(store.plan?.nodes[0].repairAttempts).toBe(0)
  })
})
