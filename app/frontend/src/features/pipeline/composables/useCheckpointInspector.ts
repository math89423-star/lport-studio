/**
 * useCheckpointInspector — 检查点视察/编辑状态管理
 *
 * Phase 3+4: 管理 CheckpointInspectorOverlay 的全部状态。
 * 在 PipelineView 中实例化，通过 props 传给 overlay。
 */

import { ref, computed } from 'vue'
import {
  fetchCheckpoint,
  editCheckpoint,
  rerunCheckpoint,
  type CheckpointInspectResponse,
  type EditableFieldMeta,
  type EditCheckpointResponse,
  type RerunCheckpointResponse,
  type CheckpointValidationError,
} from '../api/checkpointApi'
import { fetchWorkflowRun } from '../api/pipelineApi'
import { useToast } from '@/core/composables/useToast'

const { error: toastError } = useToast()

export function useCheckpointInspector() {
  // ── Visibility ──
  const overlayVisible = ref(false)
  const inspectRunId = ref('')
  const inspectNodeId = ref('')
  const inspectQueueItemId = ref<string | null>(null)

  // ── Loaded data ──
  const checkpointData = ref<CheckpointInspectResponse | null>(null)
  const baseRevision = ref(0)

  // ── Edit state ──
  const editValues = ref<Record<string, any>>({})
  const originalValues = ref<Record<string, any>>({})
  const editReason = ref('')

  // ── UI state ──
  const isLoading = ref(false)
  const isSaving = ref(false)
  const isRerunning = ref(false)
  const loadError = ref('')
  const saveError = ref('')
  const fieldErrors = ref<Record<string, string>>({})
  const saveWarnings = ref<string[]>([])
  const staleNodes = ref<string[]>([])
  const invalidScopes = ref<string[]>([])

  // ── Computed ──
  const dirtyCount = computed(() => {
    let count = 0
    for (const key of Object.keys(editValues.value)) {
      if (editValues.value[key] !== originalValues.value[key]) count++
    }
    return count
  })

  const hasChanges = computed(() => dirtyCount.value > 0)

  const editableFields = computed<EditableFieldMeta[]>(() => {
    return checkpointData.value?.editable_fields ?? []
  })

  /** 按 invalidate_scope 分组 */
  const fieldsByScope = computed(() => {
    const groups: Record<string, EditableFieldMeta[]> = {}
    for (const f of editableFields.value) {
      const scope = f.invalidate_scope
      if (!groups[scope]) groups[scope] = []
      groups[scope].push(f)
    }
    return groups
  })

  const downstreamImpact = computed(() => {
    return checkpointData.value?.downstream_impact ?? { downstream_nodes: [], count: 0 }
  })

  // ── Actions ──

  /** 打开检查器并加载检查点数据 */
  async function openInspector(runId: string, nodeId: string, queueItemId?: string) {
    inspectRunId.value = runId
    inspectNodeId.value = nodeId
    inspectQueueItemId.value = queueItemId ?? null
    overlayVisible.value = true
    await loadCheckpointData()
  }

  /** 关闭检查器，丢弃未保存更改 */
  function closeInspector() {
    overlayVisible.value = false
    resetState()
  }

  /** 加载检查点数据 */
  async function loadCheckpointData() {
    isLoading.value = true
    loadError.value = ''
    saveError.value = ''
    fieldErrors.value = {}
    saveWarnings.value = []
    staleNodes.value = []
    invalidScopes.value = []

    try {
      const [data, run] = await Promise.all([
        fetchCheckpoint(inspectRunId.value, inspectNodeId.value),
        fetchWorkflowRun(inspectRunId.value),
      ])

      checkpointData.value = data
      baseRevision.value = (run as any).revision ?? 0

      // 初始化 editValues 和 originalValues
      const output = data.output ?? {}
      const init: Record<string, any> = {}
      for (const field of data.editable_fields) {
        const val = getNestedValue(output, field.json_path)
        init[field.json_path] = val
      }
      editValues.value = { ...init }
      originalValues.value = { ...init }
    } catch (e: any) {
      const msg = e?.response?.data?.error || e?.message || '加载检查点失败'
      loadError.value = msg
      toastError(msg)
    } finally {
      isLoading.value = false
    }
  }

  /** 保存编辑 */
  async function saveEdit(reason?: string): Promise<EditCheckpointResponse | null> {
    if (!hasChanges.value) return null

    isSaving.value = true
    saveError.value = ''
    fieldErrors.value = {}
    saveWarnings.value = []

    // 构建 patch（仅包含变更字段）
    const patch: Record<string, any> = {}
    for (const key of Object.keys(editValues.value)) {
      if (editValues.value[key] !== originalValues.value[key]) {
        patch[key] = editValues.value[key]
      }
    }

    try {
      const result = await editCheckpoint(inspectRunId.value, inspectNodeId.value, {
        edit_type: 'edit_output',
        patch,
        base_revision: baseRevision.value,
        edit_reason: reason || editReason.value || 'User edited checkpoint',
      })

      // 成功后更新 originalValues 以匹配新状态
      originalValues.value = { ...editValues.value }
      baseRevision.value += 1 // 后端递增了 revision
      staleNodes.value = result.stale_nodes
      invalidScopes.value = result.invalid_scopes
      saveWarnings.value = result.warnings

      return result
    } catch (e: any) {
      const status = e?.response?.status
      const data = e?.response?.data

      if (status === 409) {
        saveError.value = data?.error || 'Revision 冲突：检查点已被他人修改，请刷新后重试'
      } else if (status === 422 && data?.validation) {
        const validation = data.validation as CheckpointValidationError
        saveError.value = '校验失败，请检查以下字段'
        // 将错误消息映射到字段
        const fieldMap: Record<string, string> = {}
        for (const err of validation.errors) {
          // 尝试从错误消息中提取字段名
          const match = err.match(/[''"]([^'"]+)[''"]/)
          if (match) {
            fieldMap[match[1]] = err
          }
        }
        fieldErrors.value = fieldMap
        saveWarnings.value = validation.warnings
      } else {
        saveError.value = data?.error || e?.message || '保存失败'
      }

      return null
    } finally {
      isSaving.value = false
    }
  }

  /** 重跑节点 */
  async function rerunNode(paramsPatch?: Record<string, any>): Promise<RerunCheckpointResponse | null> {
    isRerunning.value = true
    saveError.value = ''

    try {
      const result = await rerunCheckpoint(inspectRunId.value, inspectNodeId.value, {
        base_revision: baseRevision.value,
        params_patch: paramsPatch ?? null,
      })
      staleNodes.value = result.stale_nodes
      return result
    } catch (e: any) {
      const msg = e?.response?.data?.error || e?.message || '重跑失败'
      saveError.value = msg
      return null
    } finally {
      isRerunning.value = false
    }
  }

  /** 更新单个字段值 */
  function updateField(jsonPath: string, value: any) {
    editValues.value = { ...editValues.value, [jsonPath]: value }
    // 清除该字段的错误
    if (fieldErrors.value[jsonPath]) {
      const next = { ...fieldErrors.value }
      delete next[jsonPath]
      fieldErrors.value = next
    }
  }

  /** 重置单个字段为原始值 */
  function resetField(jsonPath: string) {
    editValues.value = { ...editValues.value, [jsonPath]: originalValues.value[jsonPath] }
  }

  function resetState() {
    checkpointData.value = null
    baseRevision.value = 0
    editValues.value = {}
    originalValues.value = {}
    editReason.value = ''
    loadError.value = ''
    saveError.value = ''
    fieldErrors.value = {}
    saveWarnings.value = []
    staleNodes.value = []
    invalidScopes.value = []
  }

  return {
    // Visibility
    overlayVisible,
    inspectRunId,
    inspectNodeId,
    inspectQueueItemId,

    // Data
    checkpointData,
    baseRevision,
    editValues,
    originalValues,
    editReason,

    // UI state
    isLoading,
    isSaving,
    isRerunning,
    loadError,
    saveError,
    fieldErrors,
    saveWarnings,
    staleNodes,
    invalidScopes,

    // Computed
    dirtyCount,
    hasChanges,
    editableFields,
    fieldsByScope,
    downstreamImpact,

    // Actions
    openInspector,
    closeInspector,
    loadCheckpointData,
    saveEdit,
    rerunNode,
    updateField,
    resetField,
  }
}

/** 从嵌套对象中按 json_path 获取值，支持 "a.b.c" 形式 */
function getNestedValue(obj: Record<string, any>, path: string): any {
  const parts = path.split('.')
  let current: any = obj
  for (const part of parts) {
    if (current === null || current === undefined || typeof current !== 'object') return undefined
    current = current[part]
  }
  return current
}
