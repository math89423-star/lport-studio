/**
 * proposalStatusStore 单元测试 — proposal 状态持久化
 *
 * 覆盖: get/set 持久化 / 覆盖旧值 / 不同 sessionId 隔离 / prune / 降级
 */
import { describe, it, expect, beforeEach } from 'vitest'
import { proposalStatusStore } from '../proposalStatusStore'

beforeEach(() => {
  localStorage.removeItem('copilot_proposal_statuses')
})

describe('proposalStatusStore', () => {
  // ── 基础 get/set ──

  it('初始时无持久化状态', () => {
    expect(proposalStatusStore.get('s1', 'm1')).toBeNull()
  })

  it('set() 持久化后 get() 可读取', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    expect(proposalStatusStore.get('s1', 'm1')).toBe('applied')
  })

  it('set() 覆盖同 sessionId+messageId 的旧状态', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    proposalStatusStore.set('s1', 'm1', 'rejected')
    expect(proposalStatusStore.get('s1', 'm1')).toBe('rejected')
  })

  it('不同 sessionId 的状态互不干扰', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    proposalStatusStore.set('s2', 'm1', 'rejected')
    expect(proposalStatusStore.get('s1', 'm1')).toBe('applied')
    expect(proposalStatusStore.get('s2', 'm1')).toBe('rejected')
  })

  it('不同 messageId 的状态互不干扰', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    proposalStatusStore.set('s1', 'm2', 'rejected')
    expect(proposalStatusStore.get('s1', 'm1')).toBe('applied')
    expect(proposalStatusStore.get('s1', 'm2')).toBe('rejected')
  })

  it('支持三种状态: applied / rejected / auto-applied', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    proposalStatusStore.set('s1', 'm2', 'rejected')
    proposalStatusStore.set('s1', 'm3', 'auto-applied')

    expect(proposalStatusStore.get('s1', 'm1')).toBe('applied')
    expect(proposalStatusStore.get('s1', 'm2')).toBe('rejected')
    expect(proposalStatusStore.get('s1', 'm3')).toBe('auto-applied')
  })

  // ── prune 过期清理 ──

  it('prune() 不删除未过期的条目', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    proposalStatusStore.prune()
    expect(proposalStatusStore.get('s1', 'm1')).toBe('applied')
  })

  // ── localStorage 跨调用持久化 ──

  it('状态在两次 get() 调用间持久化 (跨模块实例)', () => {
    proposalStatusStore.set('s1', 'm1', 'applied')
    // 模拟"重新加载" — 直接读 localStorage
    const raw = localStorage.getItem('copilot_proposal_statuses')
    expect(raw).toBeTruthy()
    const parsed = JSON.parse(raw!)
    expect(Array.isArray(parsed)).toBe(true)
    const entry = parsed.find(
      (e: any) => e.sessionId === 's1' && e.messageId === 'm1',
    )
    expect(entry).toBeTruthy()
    expect(entry.status).toBe('applied')
  })

  // ── 降级: localStorage 损坏 ──

  it('localStorage 含非法 JSON 时 get() 返回 null', () => {
    localStorage.setItem('copilot_proposal_statuses', '{not valid')
    expect(proposalStatusStore.get('s1', 'm1')).toBeNull()
  })

  it('localStorage 含非数组 JSON 时 get() 返回 null', () => {
    localStorage.setItem('copilot_proposal_statuses', '{"foo": 1}')
    expect(proposalStatusStore.get('s1', 'm1')).toBeNull()
  })
})
