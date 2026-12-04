/**
 * 画布操作历史（undo/redo）
 * 记录每次节点/连线变更前的完整状态快照
 */
import { ref } from 'vue'

interface Snapshot {
  nodes: any[]
  edges: any[]
}

const MAX_HISTORY = 50

export function useHistory() {
  const undoStack = ref<Snapshot[]>([])
  const redoStack = ref<Snapshot[]>([])
  const canUndo = ref(false)
  const canRedo = ref(false)

  function push(snapshot: Snapshot) {
    undoStack.value.push(snapshot)
    if (undoStack.value.length > MAX_HISTORY) {
      undoStack.value.shift()
    }
    redoStack.value = []
    canUndo.value = true
    canRedo.value = false
  }

  function undo(current: Snapshot): Snapshot | null {
    if (undoStack.value.length === 0) return null
    redoStack.value.push(current)
    const prev = undoStack.value.pop()!
    canUndo.value = undoStack.value.length > 0
    canRedo.value = true
    return prev
  }

  function redo(current: Snapshot): Snapshot | null {
    if (redoStack.value.length === 0) return null
    undoStack.value.push(current)
    const next = redoStack.value.pop()!
    canUndo.value = true
    canRedo.value = redoStack.value.length > 0
    return next
  }

  function reset() {
    undoStack.value = []
    redoStack.value = []
    canUndo.value = false
    canRedo.value = false
  }

  return { canUndo, canRedo, push, undo, redo, reset }
}
