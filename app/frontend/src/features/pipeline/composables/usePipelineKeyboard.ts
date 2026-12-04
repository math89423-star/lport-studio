/**
 * 快捷键处理 Composable
 * 提供 ComfyUI 风格的快捷键支持
 */

import { ref, onMounted, onBeforeUnmount, type Ref } from 'vue'

export interface KeyboardHandlers {
  onDelete?: () => void
  onEscape?: () => void
  onDuplicate?: () => void
  onCopy?: () => void
  onPaste?: () => void
  onSelectAll?: () => void
  onRun?: () => void
  onSave?: () => void
  onNavigateUpstream?: () => void
  onNavigateDownstream?: () => void
  onDisconnectBoundary?: () => void
  onUndo?: () => void
  onRedo?: () => void
  onToggleAI?: () => void
}

export function usePipelineKeyboard(handlers: KeyboardHandlers) {
  function handleKeydown(ev: KeyboardEvent) {
    const target = ev.target as HTMLElement
    // 在输入框里不拦截
    if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
      return
    }

    const ctrl = ev.ctrlKey || ev.metaKey
    const key = ev.key.toLowerCase()

    // 删除
    if (!ctrl && (ev.key === 'Delete' || ev.key === 'Backspace')) {
      ev.preventDefault()
      handlers.onDelete?.()
      return
    }

    // 取消选择
    if (!ctrl && ev.key === 'Escape') {
      ev.preventDefault()
      handlers.onEscape?.()
      return
    }

    // Ctrl+Z 撤销
    if (ctrl && !ev.shiftKey && key === 'z') {
      ev.preventDefault()
      handlers.onUndo?.()
      return
    }

    // Ctrl+Shift+Z (或 Ctrl+Y) 重做
    if ((ctrl && ev.shiftKey && key === 'z') || (ctrl && key === 'y')) {
      ev.preventDefault()
      handlers.onRedo?.()
      return
    }

    // Ctrl+D 复制
    if (ctrl && key === 'd') {
      ev.preventDefault()
      handlers.onDuplicate?.()
      return
    }

    // Ctrl+C 拷贝到剪贴板
    if (ctrl && key === 'c') {
      ev.preventDefault()
      handlers.onCopy?.()
      return
    }

    // Ctrl+V 粘贴
    if (ctrl && key === 'v') {
      ev.preventDefault()
      handlers.onPaste?.()
      return
    }

    // Ctrl+A 全选
    if (ctrl && key === 'a') {
      ev.preventDefault()
      handlers.onSelectAll?.()
      return
    }

    // Ctrl+L 切换 AI 助手
    if (ctrl && key === 'l') {
      ev.preventDefault()
      handlers.onToggleAI?.()
      return
    }

    // Ctrl+Shift+B 断开边界连线（选中节点 ↔ 未选中节点）
    if (ctrl && ev.shiftKey && key === 'b') {
      ev.preventDefault()
      handlers.onDisconnectBoundary?.()
      return
    }

    // Ctrl+S 保存
    if (ctrl && key === 's') {
      ev.preventDefault()
      handlers.onSave?.()
      return
    }

    // Ctrl+Enter 运行
    if (ctrl && ev.key === 'Enter') {
      ev.preventDefault()
      handlers.onRun?.()
      return
    }

    // Ctrl+← 导航到上游节点
    if (ctrl && ev.key === 'ArrowLeft') {
      ev.preventDefault()
      handlers.onNavigateUpstream?.()
      return
    }

    // Ctrl+→ 导航到下游节点
    if (ctrl && ev.key === 'ArrowRight') {
      ev.preventDefault()
      handlers.onNavigateDownstream?.()
      return
    }
  }

  onMounted(() => {
    window.addEventListener('keydown', handleKeydown)
  })

  onBeforeUnmount(() => {
    window.removeEventListener('keydown', handleKeydown)
  })

  return {
    handleKeydown
  }
}

// ── Clipboard with Edge Support ──────────────────────────────────

export interface ClipboardNodeEntry {
  type: string
  position: { x: number; y: number }
  params: Record<string, any>
  originalId: string
  data?: Record<string, any>  // extra metadata (label, inputs, etc.)
}

export interface ClipboardEdgeEntry {
  sourceOriginalId: string
  targetOriginalId: string
  sourceHandle: string | null
  targetHandle: string | null
}

export interface SubgraphClipboard {
  nodes: ClipboardNodeEntry[]
  edges: ClipboardEdgeEntry[]
  offset: { x: number; y: number }  // cumulative paste offset
}

/**
 * 剪贴板管理 Composable — 支持子图（节点+连线）复制粘贴
 */
export function usePipelineClipboard() {
  const clipboard: Ref<SubgraphClipboard | null> = ref(null)

  /** 旧版兼容：仅复制节点（无连线） */
  function copyNodes(nodes: any[]) {
    clipboard.value = {
      nodes: nodes.map(n => ({
        type: n.data?.nodeType || n.type,
        position: { ...n.position },
        params: { ...n.data?.params },
        originalId: n.id,
      })),
      edges: [],
      offset: { x: 40, y: 40 },
    }
  }

  /** 复制子图：节点 + 选中节点之间的连线 */
  function copySubgraph(nodes: any[], allEdges: any[]) {
    const selectedIds = new Set(nodes.map(n => n.id))

    // 只保留两端都在选中集内的连线
    const internalEdges = allEdges.filter(
      e => selectedIds.has(e.source) && selectedIds.has(e.target)
    )

    clipboard.value = {
      nodes: nodes.map(n => ({
        type: n.data?.nodeType || n.type,
        position: { ...n.position },
        params: { ...n.data?.params },
        originalId: n.id,
        data: {
          label: n.data?.label,
          nodeType: n.data?.nodeType,
          category: n.data?.category,
          inputs: n.data?.inputs,
          outputs: n.data?.outputs,
          pinnedParams: n.data?.pinnedParams,
          icon: n.data?.icon,
          description: n.data?.description || n.data?.customDescription,
        },
      })),
      edges: internalEdges.map(e => ({
        sourceOriginalId: e.source,
        targetOriginalId: e.target,
        sourceHandle: e.sourceHandle ?? null,
        targetHandle: e.targetHandle ?? null,
      })),
      offset: { x: 40, y: 40 },
    }
  }

  /** 粘贴子图：创建新节点 + 重映射连线 */
  function pasteSubgraph(
    createNodeFn: (type: string, position: { x: number; y: number }, params?: any) => any,
    addEdgeFn: (edge: { source: string; target: string; sourceHandle: string | null; targetHandle: string | null }) => void,
  ) {
    const data = clipboard.value
    if (!data || !data.nodes.length) return

    // 生成新 ID 映射
    const idMap: Record<string, string> = {}
    data.nodes.forEach(n => {
      idMap[n.originalId] = genId()
    })

    // 创建节点
    const createdIds: string[] = []
    data.nodes.forEach(n => {
      const position = {
        x: (n.position?.x ?? 0) + data.offset.x,
        y: (n.position?.y ?? 0) + data.offset.y,
      }
      const created = createNodeFn(n.type, position, n.params)
      if (created) {
        createdIds.push(created.id || idMap[n.originalId])
      }
    })

    // 重映射并创建连线
    data.edges.forEach(e => {
      const newSource = idMap[e.sourceOriginalId]
      const newTarget = idMap[e.targetOriginalId]
      if (newSource && newTarget) {
        addEdgeFn({
          source: newSource,
          target: newTarget,
          sourceHandle: e.sourceHandle,
          targetHandle: e.targetHandle,
        })
      }
    })

    // 累计偏移（每次粘贴后递增）
    data.offset.x += 40
    data.offset.y += 40
  }

  /** 获取剪贴板数据（供外部子图复制使用） */
  function getClipboard(): SubgraphClipboard | null {
    return clipboard.value
  }

  /** 重置偏移 */
  function resetOffset() {
    if (clipboard.value) {
      clipboard.value.offset = { x: 40, y: 40 }
    }
  }

  function hasClipboard() {
    return clipboard.value !== null && clipboard.value.nodes.length > 0
  }

  return {
    clipboard,
    copyNodes,
    copySubgraph,
    pasteSubgraph,
    getClipboard,
    resetOffset,
    hasClipboard,
  }
}

let _idCounter = 0
function genId(): string {
  return `paste-${Date.now()}-${++_idCounter}`
}
