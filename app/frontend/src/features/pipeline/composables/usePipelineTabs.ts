/**
 * 多标签画布状态管理
 * 草稿标签可编辑 + 队列标签只读，nodes/edges 按活跃标签动态派生
 */
import { ref, computed, watch } from 'vue'
import type { CanvasTab } from '../types'
import type { usePipelineQueue } from './usePipelineQueue'

export function usePipelineTabs(queue: ReturnType<typeof usePipelineQueue>) {
  // 草稿数据源（持久化的可编辑工作区）
  const draftNodes = ref<any[]>([])
  const draftEdges = ref<any[]>([])

  // 标签系统
  const tabs = ref<CanvasTab[]>([
    { id: '__draft__', label: '草稿', type: 'draft' }
  ])
  const activeTabId = ref<string>('__draft__')

  // 标签切换加载状态
  const isTabSwitching = ref(false)

  const activeTab = computed(() =>
    tabs.value.find(t => t.id === activeTabId.value) ?? null
  )

  function getQueueItemStatus(tab: CanvasTab): string | undefined {
    if (!tab.queueItemId) return undefined
    return queue.items.value.find(i => i.id === tab.queueItemId)?.status
  }

  // nodes / edges — 按活跃标签动态派生，草稿和队列标签均可读写
  const nodes = computed({
    get: () => {
      const tab = activeTab.value
      if (!tab) return []
      if (tab.type === 'draft') return draftNodes.value
      const item = queue.items.value.find(i => i.id === tab.queueItemId)
      return item?.nodes ?? []
    },
    set: (val) => {
      const tab = activeTab.value
      if (!tab) return
      if (tab.type === 'draft') {
        draftNodes.value = val
      } else {
        const item = queue.items.value.find(i => i.id === tab.queueItemId)
        if (item) item.nodes = val
      }
    }
  })

  const edges = computed({
    get: () => {
      const tab = activeTab.value
      if (!tab) return []
      if (tab.type === 'draft') return draftEdges.value
      const item = queue.items.value.find(i => i.id === tab.queueItemId)
      return item?.edges ?? []
    },
    set: (val) => {
      const tab = activeTab.value
      if (!tab) return
      if (tab.type === 'draft') {
        draftEdges.value = val
      } else {
        const item = queue.items.value.find(i => i.id === tab.queueItemId)
        if (item) item.edges = val
      }
    }
  })

  function beginTabSwitch(tabId: string) {
    activeTabId.value = tabId
  }

  function switchTab(tabId: string) {
    if (tabId === activeTabId.value) return
    beginTabSwitch(tabId)
  }

  function closeTab(tabId: string) {
    const tab = tabs.value.find(t => t.id === tabId)
    if (!tab || tab.type === 'draft') return
    const idx = tabs.value.indexOf(tab)
    tabs.value.splice(idx, 1)
    if (activeTabId.value === tabId) {
      const nextId = tabs.value[Math.min(idx, tabs.value.length - 1)]?.id ?? '__draft__'
      beginTabSwitch(nextId)
    }
  }

  function openQueueTab(itemId: string) {
    const existing = tabs.value.find(t => t.queueItemId === itemId)
    if (existing) {
      beginTabSwitch(existing.id)
      return
    }
    const item = queue.items.value.find(i => i.id === itemId)
    if (!item) return
    tabs.value.push({
      id: itemId,
      label: item.name,
      type: 'queue',
      queueItemId: itemId
    })
    beginTabSwitch(itemId)
  }

  function addQueueTab(itemId: string, label: string) {
    tabs.value.push({
      id: itemId,
      label,
      type: 'queue',
      queueItemId: itemId
    })
  }

  /** 将已完成队列项的执行结果回填到草稿节点 */
  function backfillDraftResults(item: { idMap?: Record<string, string>; nodes: any[] }) {
    if (!item.idMap) return
    // 反向索引: originalId → remappedId
    const originalToRemapped: Record<string, string> = {}
    for (const [remapped, original] of Object.entries(item.idMap)) {
      originalToRemapped[original] = remapped
    }
    const updated = draftNodes.value.map((dn: any) => {
      const remappedId = originalToRemapped[dn.id]
      if (!remappedId) return dn
      const qiNode = item.nodes.find((n: any) => n.id === remappedId)
      if (!qiNode?.data?.result) return dn
      return {
        ...dn,
        data: {
          ...dn.data,
          result: qiNode.data.result,
          status: qiNode.data.status,
          error: qiNode.data.error,
        },
      }
    })
    draftNodes.value = updated
  }

  // 队列项被删除时自动清理对应标签
  watch(
    () => queue.items.value.map(i => i.id),
    (newIds) => {
      tabs.value = tabs.value.filter(t =>
        t.type === 'draft' || (t.queueItemId && newIds.includes(t.queueItemId))
      )
      if (!tabs.value.find(t => t.id === activeTabId.value)) {
        activeTabId.value = '__draft__'
      }
    }
  )

  return {
    draftNodes,
    draftEdges,
    tabs,
    activeTabId,
    activeTab,
    nodes,
    edges,
    isTabSwitching,
    switchTab,
    closeTab,
    openQueueTab,
    addQueueTab,
    getQueueItemStatus,
    backfillDraftResults,
  }
}
