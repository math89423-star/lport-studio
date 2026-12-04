/**
 * 节点参数分组 / 排序 / 折叠状态持久化
 *
 * 数据契约（仅依赖这两个字段）：
 * - group?: string       —— 分组名，通常是源工作流节点标题
 * - displayOrder?: number —— 组内排序权重，越小越靠前
 *
 * 使用方：
 * - NodeParamForm（右侧属性面板的参数编辑表单）
 * - PipelineCustomNode（画布节点卡片上的 pinned 参数预览）
 *
 * 两处共享同一 storageKey 时，折叠状态自动同步（同 nodeType 的所有节点）。
 */

import { computed, ref, onMounted, watch, type Ref } from 'vue'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

export interface GroupableItem {
  group?: string
  displayOrder?: number
}

export interface ParamGroup<T extends GroupableItem> {
  name: string
  items: T[]
}

const FALLBACK_GROUP_NAME = '其他'
const STORAGE_PREFIX = 'groupCollapse:'

function sortByDisplayOrder<T extends GroupableItem>(a: T, b: T): number {
  const ao = typeof a.displayOrder === 'number' ? a.displayOrder : Infinity
  const bo = typeof b.displayOrder === 'number' ? b.displayOrder : Infinity
  return ao - bo
}

export function useNodeGroupedParams<T extends GroupableItem>(
  itemsRef: Ref<T[]>,
  storageKeyRef: Ref<string>
) {
  const groups = computed<ParamGroup<T>[]>(() => {
    const items = itemsRef.value
    if (!items || items.length === 0) return []

    // 没有任何 group 字段 → 回退到扁平单组（name='' 作为哨兵）
    const hasGroupField = items.some(p => p.group)
    if (!hasGroupField) return [{ name: '', items: [...items] }]

    const bucket = new Map<string, T[]>()
    for (const item of items) {
      const key = item.group || FALLBACK_GROUP_NAME
      if (!bucket.has(key)) bucket.set(key, [])
      bucket.get(key)!.push(item)
    }

    const out: ParamGroup<T>[] = []
    for (const [name, arr] of bucket.entries()) {
      arr.sort(sortByDisplayOrder)
      out.push({ name, items: arr })
    }

    // 组之间按首项 displayOrder 排序
    out.sort((a, b) => sortByDisplayOrder(a.items[0] ?? {} as T, b.items[0] ?? {} as T))
    return out
  })

  // 是否需要渲染分组头（单一扁平组时不显示）
  const hasGroups = computed(() => groups.value.length > 1 || (groups.value[0]?.name !== ''))

  const collapsedMap = ref<Record<string, boolean>>({})

  function storageKey(): string {
    return storageKeyRef.value ? STORAGE_PREFIX + storageKeyRef.value : ''
  }

  function load() {
    collapsedMap.value = {}
    const key = storageKey()
    if (!key) return
    try {
      const raw = safeLocalStorage.getItem(key)
      if (raw) collapsedMap.value = JSON.parse(raw)
    } catch {
      // localStorage 不可用或数据损坏时静默回退到默认（全展开）
    }
  }

  function save() {
    const key = storageKey()
    if (!key) return
    try {
      safeLocalStorage.setItem(key, JSON.stringify(collapsedMap.value))
    } catch {
      // 写入失败时不阻塞交互
    }
  }

  function toggle(groupName: string) {
    collapsedMap.value = {
      ...collapsedMap.value,
      [groupName]: !collapsedMap.value[groupName]
    }
    save()
  }

  function isCollapsed(groupName: string): boolean {
    return collapsedMap.value[groupName] ?? false
  }

  onMounted(load)
  watch(storageKeyRef, load)

  return {
    groups,
    hasGroups,
    isCollapsed,
    toggle
  }
}
