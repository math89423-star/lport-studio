/**
 * 管线持久化 Composable
 * 负责自动保存和恢复工作流到 localStorage
 * 支持变更检测、显式保存、离开确认
 */

import { ref, watch, computed } from 'vue'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

const STORAGE_KEY = 'lport_pipeline_autosave'
const DEBOUNCE_DELAY = 1000 // 1秒防抖
const MAX_SIZE_BYTES = 4 * 1024 * 1024 // 4MB 安全阈值

interface PipelineState {
  nodes: any[]
  edges: any[]
  timestamp: number
  version: string
}

function buildNodesSignature(nodeList: any[]): any[] {
  return nodeList.map((n: any) => ({
    id: n.id,
    type: n.type,
    position: n.position,
    data: {
      label: n.data?.label,
      params: n.data?.params,
    }
  }))
}

function buildEdgesSignature(edgeList: any[]): any[] {
  return edgeList.map((e: any) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    sourceHandle: e.sourceHandle,
    targetHandle: e.targetHandle
  }))
}

function signaturesEqual(a: any[], b: any[]): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

/** 合并 nodes + edges 签名为单个字符串，用于快速对比 */
function combinedSignature(nodesSig: any[], edgesSig: any[]): string {
  return JSON.stringify({ n: nodesSig, e: edgesSig })
}

export function usePipelinePersistence(
  nodes: any,
  edges: any,
  options: {
    autoSave?: boolean
    onPaneReady?: (restoreFn: () => void) => void
  } = {}
) {
  const { autoSave = true, onPaneReady } = options

  let saveTimer: number | null = null

  // 最后一次 auto-save 时的签名（崩溃恢复用）
  const lastSavedNodesSig = ref<any[]>([])
  const lastSavedEdgesSig = ref<any[]>([])
  const lastSavedAt = ref<number | null>(null)

  // 最后一次显式保存时的合并签名（脏状态追踪用）
  const lastExplicitSaveSig = ref<string>('__uninit__')
  const isDirty = ref(false)

  function updateLastSavedSignature(currentNodes: any[], currentEdges: any[]) {
    lastSavedNodesSig.value = buildNodesSignature(currentNodes)
    lastSavedEdgesSig.value = buildEdgesSignature(currentEdges)
    lastSavedAt.value = Date.now()
  }

  function updateExplicitSaveSignature(currentNodes: any[], currentEdges: any[]) {
    const sig = combinedSignature(
      buildNodesSignature(currentNodes),
      buildEdgesSignature(currentEdges)
    )
    lastExplicitSaveSig.value = sig
    isDirty.value = false
  }

  function _recheckDirty() {
    const cur = combinedSignature(
      buildNodesSignature(nodes.value || []),
      buildEdgesSignature(edges.value || [])
    )
    // 首次检测：以当前画布状态为基线，不标记为脏
    if (lastExplicitSaveSig.value === '__uninit__') {
      lastExplicitSaveSig.value = cur
      isDirty.value = false
      return
    }
    isDirty.value = cur !== lastExplicitSaveSig.value
  }

  /**
   * 保存当前管线状态到 localStorage
   */
  function savePipelineState() {
    if (!autoSave) return

    const currentNodes = nodes.value || []
    const currentEdges = edges.value || []

    if (currentNodes.length === 0 && currentEdges.length === 0) {
      return
    }

    const state: PipelineState = {
      nodes: currentNodes,
      edges: currentEdges,
      timestamp: Date.now(),
      version: '1.0'
    }

    try {
      const json = JSON.stringify(state)
      if (json.length > MAX_SIZE_BYTES) {
        console.warn(
          `⚠️ 草稿数据过大 (${(json.length / 1024 / 1024).toFixed(1)}MB)，` +
          `超过 localStorage 安全阈值 (4MB)。请清理内嵌图片或大文本参数，避免数据丢失。`
        )
        return
      }
      const success = safeLocalStorage.setItem(STORAGE_KEY, json)
      if (success) {
        updateLastSavedSignature(currentNodes, currentEdges)
      }
    } catch (error) {
      console.error('❌ 管线自动保存失败:', error)
    }
  }

  /**
   * 显式保存草稿（供离开确认使用），返回是否成功
   */
  function saveDraftExplicit(): boolean {
    const currentNodes = nodes.value || []
    const currentEdges = edges.value || []

    if (currentNodes.length === 0 && currentEdges.length === 0) {
      clearPipelineState()
      return true
    }

    const state: PipelineState = {
      nodes: currentNodes,
      edges: currentEdges,
      timestamp: Date.now(),
      version: '1.0'
    }

    try {
      const json = JSON.stringify(state)
      if (json.length > MAX_SIZE_BYTES) {
        console.warn(
          `⚠️ 草稿数据过大 (${(json.length / 1024 / 1024).toFixed(1)}MB)，` +
          `超过 localStorage 安全阈值 (4MB)。请清理内嵌图片或大文本参数。`
        )
        return false
      }
      const success = safeLocalStorage.setItem(STORAGE_KEY, json)
      if (success) {
        updateLastSavedSignature(currentNodes, currentEdges)
        updateExplicitSaveSignature(currentNodes, currentEdges)
      }
      return success
    } catch (error) {
      console.error('❌ 草稿显式保存失败:', error)
      return false
    }
  }

  /**
   * 检测是否有未显式保存的修改（与 isDirty 对齐）
   */
  function hasUnsavedChanges(): boolean {
    return isDirty.value
  }

  /**
   * 获取草稿摘要信息（供确认对话框展示）
   */
  function getDraftInfo(): { nodeCount: number; edgeCount: number; lastSavedAt: number | null } {
    return {
      nodeCount: (nodes.value || []).length,
      edgeCount: (edges.value || []).length,
      lastSavedAt: lastSavedAt.value
    }
  }

  /**
   * 从 localStorage 恢复管线状态
   */
  function restorePipelineState(): PipelineState | null {
    try {
      const json = safeLocalStorage.getItem(STORAGE_KEY)
      if (!json) return null

      const state = JSON.parse(json) as PipelineState

      if (!state.nodes || !state.edges || !Array.isArray(state.nodes) || !Array.isArray(state.edges)) {
        console.warn('⚠️ 管线数据格式错误，跳过恢复')
        return null
      }

      console.log('✅ 管线状态恢复成功:', {
        nodes: state.nodes.length,
        edges: state.edges.length,
        timestamp: new Date(state.timestamp).toLocaleString()
      })

      return state
    } catch (error) {
      console.error('❌ 管线状态恢复失败:', error)
      return null
    }
  }

  /**
   * 清除保存的管线状态
   */
  function clearPipelineState() {
    safeLocalStorage.removeItem(STORAGE_KEY)
    lastSavedNodesSig.value = []
    lastSavedEdgesSig.value = []
    lastSavedAt.value = null
    lastExplicitSaveSig.value = ''
    isDirty.value = false
  }

  /**
   * 防抖保存
   */
  function debouncedSave() {
    if (saveTimer) {
      clearTimeout(saveTimer)
    }
    saveTimer = window.setTimeout(() => {
      savePipelineState()
      saveTimer = null
    }, DEBOUNCE_DELAY)
  }

  /**
   * 生成节点签名（只包含关键字段，排除大字段如 result.dataUrl）
   */
  const nodesSignature = computed(() => buildNodesSignature(nodes.value))

  /**
   * 生成连线签名
   */
  const edgesSignature = computed(() => buildEdgesSignature(edges.value))

  // 监听节点和连线变化：自动保存（崩溃恢复）+ 更新脏标记
  if (autoSave) {
    watch([nodesSignature, edgesSignature], () => {
      debouncedSave()
      _recheckDirty()
    })
  }

  /**
   * 执行恢复操作
   */
  function performRestore() {
    const state = restorePipelineState()
    if (state) {
      nodes.value = state.nodes
      edges.value = state.edges
      updateLastSavedSignature(state.nodes, state.edges)
      updateExplicitSaveSignature(state.nodes, state.edges)
    }
  }

  // 如果提供了 onPaneReady 回调，则在 VueFlow 初始化完成后恢复
  if (onPaneReady) {
    onPaneReady(performRestore)
  }

  return {
    savePipelineState,
    restorePipelineState,
    clearPipelineState,
    saveDraftExplicit,
    hasUnsavedChanges,
    getDraftInfo,
    isDirty
  }
}
