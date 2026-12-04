import { beforeEach, describe, expect, it } from 'vitest'
import { useStewardActivityStore } from '../stewardActivityStore'

describe('stewardActivityStore', () => {
  beforeEach(() => {
    useStewardActivityStore().reset()
  })

  it('tracks a background run through completion', () => {
    const store = useStewardActivityStore()
    const controller = new AbortController()
    store.setForeground(false)
    expect(store.begin(controller, null)).toBe(true)
    expect(store.running).toBe(true)
    expect(store.visible).toBe(true)

    store.noteTool('环境体检')
    store.noteApproval('apr_test')
    store.appendPreview('正在整理结果')
    expect(store.toolCount).toBe(1)
    expect(store.approvalCount).toBe(1)
    expect(store.lastTool).toBe('环境体检')
    expect(store.preview).toContain('正在整理结果')

    store.complete('steward_test', '全部完成')
    expect(store.status).toBe('done')
    expect(store.sessionId).toBe('steward_test')
    expect(store.unread).toBe(true)
    expect(store.visible).toBe(true)

    store.markRead()
    expect(store.visible).toBe(false)
    store.dismiss()
    expect(store.status).toBe('idle')
  })

  it('does not start a second run while one is active', () => {
    const store = useStewardActivityStore()
    expect(store.begin(new AbortController(), 's1')).toBe(true)
    expect(store.begin(new AbortController(), 's2')).toBe(false)
    expect(store.sessionId).toBe('s1')
  })

  it('aborts the controller when stopped', () => {
    const store = useStewardActivityStore()
    const controller = new AbortController()
    store.begin(controller)
    store.stop()
    expect(controller.signal.aborted).toBe(true)
    expect(store.status).toBe('idle')
    expect(store.visible).toBe(false)
  })

  it('keeps an error visible until dismissed', () => {
    const store = useStewardActivityStore()
    store.setForeground(false)
    store.begin(new AbortController(), 's1')
    store.fail('工具调用失败')
    expect(store.status).toBe('error')
    expect(store.error).toBe('工具调用失败')
    expect(store.visible).toBe(true)
    store.dismiss()
    expect(store.status).toBe('idle')
  })
})
