// shared/copilot/autoApplyStore.ts — 自动应用规则持久化 (localStorage)
//
// 用户点击"总是接受此类修改"后，创建一条 AutoApplyRule。
// 后续 ::proposal 到达时，若其所有 change.field 都被已有规则覆盖 → 自动应用。
//
// 纯模块 (非 Vue composable)，无响应式依赖 — 规则只在特定交互点读写。

import type { AutoApplyRule, ProposalChange } from './types'

const STORAGE_KEY = 'copilot_auto_apply_rules'
let _idCounter = 0

function loadRules(): AutoApplyRule[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed
  } catch {
    return []
  }
}

function saveRules(rules: AutoApplyRule[]): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(rules))
}

export const autoApplyStore = {
  /** 获取全部规则 */
  getAll(): AutoApplyRule[] {
    return loadRules()
  },

  /** 添加一条规则 */
  add(fields: string[], label: string): AutoApplyRule {
    const rules = loadRules()
    const rule: AutoApplyRule = {
      id: `aar_${Date.now()}_${++_idCounter}`,
      fields: [...fields],
      label,
      createdAt: Date.now(),
    }
    rules.push(rule)
    saveRules(rules)
    return rule
  },

  /** 按 ID 删除单条规则 */
  remove(id: string): void {
    const rules = loadRules().filter(r => r.id !== id)
    saveRules(rules)
  },

  /** 删除所有与给定字段集合有交集的规则 */
  removeByFields(fields: string[]): void {
    const targetSet = new Set(fields)
    const rules = loadRules().filter(r => !r.fields.some(f => targetSet.has(f)))
    saveRules(rules)
  },

  /**
   * 检查 proposal 的所有变更字段是否都被已有规则覆盖。
   * 覆盖逻辑: 所有规则的 fields 取并集 → proposal 的每个 change.field 都在并集中。
   * 无规则 或 changes 为空 → 返回 false (不自动应用)。
   */
  matchesAny(changes: ProposalChange[]): boolean {
    if (!changes || changes.length === 0) return false
    const rules = loadRules()
    if (rules.length === 0) return false

    const coveredFields = new Set<string>()
    for (const rule of rules) {
      for (const f of rule.fields) {
        coveredFields.add(f)
      }
    }
    return changes.every(c => coveredFields.has(c.field))
  },
}
