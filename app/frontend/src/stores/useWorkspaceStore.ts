// frontend/src/stores/useWorkspaceStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { TemplateParam, ParamValues, WorkflowMode } from '@/features/creative/types'

/**
 * 工作区上下文接口
 */
export interface WorkspaceContext {
  templateId: string | null
  templateName: string | null
  modelFamily: string
  mode: WorkflowMode
  taskType: string | null
  bottomLevel: string | null
  schema: TemplateParam[]
  values: ParamValues
}

/**
 * 工作区 Store
 *
 * 用于在工作台/参数面板与 ChatWorkspace 之间共享上下文，
 * 替代通过 props 传递大量字段的方式
 */
export const useWorkspaceStore = defineStore('workspace', () => {
  // ============================================
  // State
  // ============================================
  const context = ref<WorkspaceContext>({
    templateId: null,
    templateName: null,
    modelFamily: '',
    mode: 'txt2img',
    taskType: null,
    bottomLevel: null,
    schema: [],
    values: {}
  })

  // ============================================
  // Getters
  // ============================================
  const hasTemplate = computed(() => context.value.templateId !== null)

  const isCloudMode = computed(() =>
    context.value.bottomLevel === 'cloud' ||
    context.value.mode === 'cloud_image'
  )

  const workflowMode = computed(() => {
    const tt = context.value.taskType
    if (tt === 'img2img') return 'i2i'
    if (tt === 'inpaint') return 'inpaint'
    if (tt === 'txt2img') return 't2i'

    const mode = context.value.mode
    if (mode === 'txt2img') return 't2i'
    if (mode === 'img2img') return 'i2i'
    if (mode === 'inpaint') return 'inpaint'
    if (mode === 'cloud_image') return 'cloud'

    return 't2i'
  })

  const requiresBaseImage = computed(() =>
    workflowMode.value === 'i2i' || workflowMode.value === 'inpaint'
  )

  // ============================================
  // Actions
  // ============================================

  /**
   * 设置工作区上下文（部分更新）
   */
  function setContext(newContext: Partial<WorkspaceContext>) {
    context.value = { ...context.value, ...newContext }
  }

  /**
   * 完整替换工作区上下文
   */
  function replaceContext(newContext: WorkspaceContext) {
    context.value = newContext
  }

  /**
   * 清空工作区上下文
   */
  function clearContext() {
    context.value = {
      templateId: null,
      templateName: null,
      modelFamily: '',
      mode: 'txt2img',
      taskType: null,
      bottomLevel: null,
      schema: [],
      values: {}
    }
  }

  /**
   * 更新参数值
   */
  function updateValue(key: string, value: any) {
    context.value.values = {
      ...context.value.values,
      [key]: value
    }
  }

  /**
   * 批量更新参数值
   */
  function updateValues(values: ParamValues) {
    context.value.values = {
      ...context.value.values,
      ...values
    }
  }

  return {
    // State
    context,

    // Getters
    hasTemplate,
    isCloudMode,
    workflowMode,
    requiresBaseImage,

    // Actions
    setContext,
    replaceContext,
    clearContext,
    updateValue,
    updateValues
  }
})
