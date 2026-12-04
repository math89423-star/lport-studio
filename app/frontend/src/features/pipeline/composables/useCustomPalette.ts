// useCustomPalette.ts - 用户自定义分组（新建/重命名/删除）+ 节点归属覆盖 + 系统分组重命名
// 仅 localStorage 持久化，不走后端

import { ref, computed, watch } from 'vue'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

export interface CustomGroup {
  key: string          // 唯一 id，如 'custom.abc123'
  name: string         // 显示名
  icon: string         // lucide 图标名
  color: string        // 主题色
  order: number        // 排序权重
  parentKey?: string   // 父分组 key，顶层分组无此字段
}

const STORAGE_KEY_GROUPS = 'palette.customGroups'
const STORAGE_KEY_ASSIGNMENTS = 'palette.nodeAssignments'
const STORAGE_KEY_OVERRIDES = 'palette.sectionOverrides'
const CUSTOM_GROUP_PREFIX = 'custom.'

const DEFAULT_COLORS = [
  '#06b6d4', '#ec4899', '#f59e0b', '#10b981',
  '#8b5cf6', '#ef4444', '#14b8a6', '#f97316',
]

function genId(): string {
  return CUSTOM_GROUP_PREFIX + Math.random().toString(36).slice(2, 10)
}

function safeLoad<T>(key: string, fallback: T): T {
  try {
    const raw = safeLocalStorage.getItem(key)
    if (!raw) return fallback
    return JSON.parse(raw) as T
  } catch (e) {
    console.warn(`Failed to load ${key} from localStorage:`, e)
    return fallback
  }
}

function safeSave(key: string, value: unknown) {
  try {
    safeLocalStorage.setItem(key, JSON.stringify(value))
  } catch (e) {
    console.warn(`Failed to save ${key} to localStorage:`, e)
  }
}

export function useCustomPalette() {
  const customGroups = ref<CustomGroup[]>(safeLoad(STORAGE_KEY_GROUPS, []))
  const nodeAssignments = ref<Record<string, string>>(safeLoad(STORAGE_KEY_ASSIGNMENTS, {}))
  const sectionOverrides = ref<Record<string, { name?: string }>>(safeLoad(STORAGE_KEY_OVERRIDES, {}))

  watch(customGroups, v => safeSave(STORAGE_KEY_GROUPS, v), { deep: true })
  watch(nodeAssignments, v => safeSave(STORAGE_KEY_ASSIGNMENTS, v), { deep: true })
  watch(sectionOverrides, v => safeSave(STORAGE_KEY_OVERRIDES, v), { deep: true })

  function createGroup(name: string, parentKey?: string): CustomGroup {
    const trimmed = name.trim()
    if (!trimmed) throw new Error('分组名不能为空')
    const existing = customGroups.value.find(g => g.name === trimmed && g.parentKey === parentKey)
    if (existing) throw new Error(`分组 "${trimmed}" 已存在`)

    const order = customGroups.value.length > 0
      ? Math.max(...customGroups.value.map(g => g.order)) + 1
      : 0
    const color = DEFAULT_COLORS[customGroups.value.length % DEFAULT_COLORS.length]

    const group: CustomGroup = {
      key: genId(),
      name: trimmed,
      icon: 'Folder',
      color,
      order,
      parentKey,
    }
    customGroups.value = [...customGroups.value, group]
    return group
  }

  function renameGroup(key: string, newName: string) {
    const trimmed = newName.trim()
    if (!trimmed) throw new Error('分组名不能为空')
    const conflict = customGroups.value.find(g => g.name === trimmed && g.key !== key)
    if (conflict) throw new Error(`分组 "${trimmed}" 已存在`)

    customGroups.value = customGroups.value.map(g =>
      g.key === key ? { ...g, name: trimmed } : g
    )
  }

  function deleteGroup(key: string) {
    const childKeys = getChildGroupKeys(key)
    customGroups.value = customGroups.value.filter(g => g.key !== key && !childKeys.includes(g.key))
    // 清理对这个分组及子分组的归属引用（节点回退到系统分组）
    const next: Record<string, string> = {}
    for (const [nodeType, groupKey] of Object.entries(nodeAssignments.value)) {
      if (groupKey !== key && !childKeys.includes(groupKey)) {
        next[nodeType] = groupKey
      }
    }
    nodeAssignments.value = next
  }

  function getChildGroupKeys(parentKey: string): string[] {
    const direct = customGroups.value.filter(g => g.parentKey === parentKey).map(g => g.key)
    const descendants = direct.flatMap(k => getChildGroupKeys(k))
    return [...direct, ...descendants]
  }

  function getChildGroups(parentKey: string): CustomGroup[] {
    return customGroups.value.filter(g => g.parentKey === parentKey)
  }

  function assignNode(nodeType: string, groupKey: string | null) {
    // groupKey 为 null/空 → 回退到系统分组
    const next = { ...nodeAssignments.value }
    if (!groupKey) {
      delete next[nodeType]
    } else {
      next[nodeType] = groupKey
    }
    nodeAssignments.value = next
  }

  function renameSection(sectionKey: string, newName: string) {
    const trimmed = newName.trim()
    const next = { ...sectionOverrides.value }
    if (!trimmed) {
      delete next[sectionKey]
    } else {
      next[sectionKey] = { ...(next[sectionKey] || {}), name: trimmed }
    }
    sectionOverrides.value = next
  }

  function resetSectionName(sectionKey: string) {
    const next = { ...sectionOverrides.value }
    delete next[sectionKey]
    sectionOverrides.value = next
  }

  const isCustomGroupKey = (key: string) => key.startsWith(CUSTOM_GROUP_PREFIX)

  const groupByKey = computed(() => {
    const map: Record<string, CustomGroup> = {}
    for (const g of customGroups.value) map[g.key] = g
    return map
  })

  // 对外暴露：某节点当前归属的自定义分组 key（失效引用自动清理）
  function getAssignment(nodeType: string): string | null {
    const groupKey = nodeAssignments.value[nodeType]
    if (!groupKey) return null
    if (!groupByKey.value[groupKey]) {
      // 引用的分组已被删 → 清理
      assignNode(nodeType, null)
      return null
    }
    return groupKey
  }

  function getSectionName(sectionKey: string, fallback: string): string {
    return sectionOverrides.value[sectionKey]?.name || fallback
  }

  return {
    customGroups,
    nodeAssignments,
    sectionOverrides,
    createGroup,
    renameGroup,
    deleteGroup,
    getChildGroups,
    assignNode,
    getAssignment,
    renameSection,
    resetSectionName,
    getSectionName,
    isCustomGroupKey,
  }
}
