/**
 * autoApplyStore 单元测试 — 自动应用规则持久化 + 匹配逻辑
 *
 * 覆盖: add/remove / matchesAny / removeByFields / 降级
 */
import { describe, it, expect, beforeEach } from 'vitest'
import { autoApplyStore } from '../autoApplyStore'

// autoApplyStore 模块级缓存 → 每次测试前清空 localStorage
beforeEach(() => {
  localStorage.removeItem('copilot_auto_apply_rules')
})

describe('autoApplyStore', () => {
  // ── 基础 CRUD ──

  it('初始时无规则', () => {
    expect(autoApplyStore.getAll()).toEqual([])
  })

  it('add() 创建规则并持久化', () => {
    const rule = autoApplyStore.add(['steps', 'cfg'], '步数, CFG')
    expect(rule.id).toMatch(/^aar_\d+_\d+$/)
    expect(rule.fields).toEqual(['steps', 'cfg'])
    expect(rule.label).toBe('步数, CFG')
    expect(rule.createdAt).toBeGreaterThan(0)

    // 重新加载验证持久化
    const all = autoApplyStore.getAll()
    expect(all).toHaveLength(1)
    expect(all[0].id).toBe(rule.id)
  })

  it('remove() 按 ID 删除单条规则', () => {
    const r1 = autoApplyStore.add(['steps'], '步数')
    autoApplyStore.add(['cfg'], 'CFG')
    autoApplyStore.remove(r1.id)

    const all = autoApplyStore.getAll()
    expect(all).toHaveLength(1)
    expect(all[0].fields).toEqual(['cfg'])
  })

  it('removeByFields() 删除字段有交集的规则', () => {
    autoApplyStore.add(['steps', 'cfg'], '步数, CFG')
    autoApplyStore.add(['checkpoint'], '模型')
    autoApplyStore.add(['seed'], '种子')

    // 删除与 steps 或 cfg 有交集的规则
    autoApplyStore.removeByFields(['steps'])

    const all = autoApplyStore.getAll()
    expect(all).toHaveLength(2)
    // checkpoint 和 seed 规则保留
    const remainingFields = all.flatMap(r => r.fields).sort()
    expect(remainingFields).toEqual(['checkpoint', 'seed'])
  })

  // ── matchesAny 匹配逻辑 ──

  it('matchesAny: 无规则时返回 false', () => {
    const changes = [{ field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' }]
    expect(autoApplyStore.matchesAny(changes)).toBe(false)
  })

  it('matchesAny: 空 changes 数组返回 false', () => {
    autoApplyStore.add(['steps'], '步数')
    expect(autoApplyStore.matchesAny([])).toBe(false)
  })

  it('matchesAny: 规则完全覆盖 → true', () => {
    autoApplyStore.add(['steps', 'cfg'], '步数, CFG')
    const changes = [
      { field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' },
      { field: 'cfg', label: 'CFG', old: 7, new: 5, reason: 'r2' },
    ]
    expect(autoApplyStore.matchesAny(changes)).toBe(true)
  })

  it('matchesAny: 规则部分覆盖 → false (checkpoint 不在规则中)', () => {
    autoApplyStore.add(['steps'], '步数')
    const changes = [
      { field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' },
      { field: 'checkpoint', label: '模型', old: 'v1', new: 'v2', reason: 'r2' },
    ]
    expect(autoApplyStore.matchesAny(changes)).toBe(false)
  })

  it('matchesAny: 多条规则取并集覆盖 → true', () => {
    autoApplyStore.add(['steps'], '步数')
    autoApplyStore.add(['cfg'], 'CFG')
    const changes = [
      { field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' },
      { field: 'cfg', label: 'CFG', old: 7, new: 5, reason: 'r2' },
    ]
    expect(autoApplyStore.matchesAny(changes)).toBe(true)
  })

  it('matchesAny: 单条规则子集匹配 → true', () => {
    autoApplyStore.add(['steps', 'cfg', 'seed'], '步数, CFG, 种子')
    const changes = [{ field: 'steps', label: '步数', old: 20, new: 30, reason: 'r' }]
    expect(autoApplyStore.matchesAny(changes)).toBe(true)
  })

  it('matchesAny: 无交集的字段 → false', () => {
    autoApplyStore.add(['steps'], '步数')
    const changes = [{ field: 'checkpoint', label: '模型', old: 'v1', new: 'v2', reason: 'r' }]
    expect(autoApplyStore.matchesAny(changes)).toBe(false)
  })

  // ── 降级：localStorage 损坏 ──

  it('localStorage 含非法 JSON 时降级为空数组', () => {
    localStorage.setItem('copilot_auto_apply_rules', '{not valid')
    expect(autoApplyStore.getAll()).toEqual([])
    expect(autoApplyStore.matchesAny([{ field: 'steps', label: 'S', old: 1, new: 2, reason: 'r' }])).toBe(false)
  })

  it('localStorage 含非数组 JSON 时降级为空数组', () => {
    localStorage.setItem('copilot_auto_apply_rules', '{"foo": 1}')
    expect(autoApplyStore.getAll()).toEqual([])
  })
})
