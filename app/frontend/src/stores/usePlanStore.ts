// frontend/src/stores/usePlanStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { getPlan, updateNegative, updateTagsManual, rewriteDimensionWithSeed, type GenerationPlanV3 } from '@/core/api/plan'

export const usePlanStore = defineStore('plan', () => {
  // State
  const currentPlan = ref<GenerationPlanV3 | null>(null)
  const originalPlan = ref<GenerationPlanV3 | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  // 撤销/重做历史栈
  const history = ref<GenerationPlanV3[]>([])
  const historyIndex = ref(-1)

  // Getters
  const hasPlan = computed(() => currentPlan.value !== null)

  const segmentedTags = computed(() => {
    return currentPlan.value?.primary_stage?.segmented_tags ?? null
  })

  const params = computed(() => {
    return currentPlan.value?.primary_stage?.params ?? {}
  })

  const canUndo = computed(() => historyIndex.value > 0)
  const canRedo = computed(() => historyIndex.value < history.value.length - 1)

  const templateId = computed(() => {
    return currentPlan.value?.primary_stage?.template_id ?? null
  })

  const engine = computed(() => {
    return currentPlan.value?.primary_stage?.engine ?? null
  })

  // Actions
  async function loadPlan(planId: string) {
    loading.value = true
    error.value = null
    try {
      const plan = await getPlan(planId)
      currentPlan.value = plan
      originalPlan.value = JSON.parse(JSON.stringify(plan))

      // 初始化历史栈
      history.value = [JSON.parse(JSON.stringify(plan))]
      historyIndex.value = 0
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载 Plan 失败'
      currentPlan.value = null
      throw err
    } finally {
      loading.value = false
    }
  }

  function setPlan(plan: GenerationPlanV3) {
    currentPlan.value = plan
    originalPlan.value = JSON.parse(JSON.stringify(plan))
    history.value = [JSON.parse(JSON.stringify(plan))]
    historyIndex.value = 0
    error.value = null
  }

  function saveToHistory() {
    if (!currentPlan.value) return

    // 清除 redo 历史
    history.value = history.value.slice(0, historyIndex.value + 1)

    // 添加当前状态
    history.value.push(JSON.parse(JSON.stringify(currentPlan.value)))
    historyIndex.value = history.value.length - 1
  }

  function undo() {
    if (!canUndo.value) return
    historyIndex.value--
    currentPlan.value = JSON.parse(JSON.stringify(history.value[historyIndex.value]))
  }

  function redo() {
    if (!canRedo.value) return
    historyIndex.value++
    currentPlan.value = JSON.parse(JSON.stringify(history.value[historyIndex.value]))
  }

  function resetToDefault() {
    if (!originalPlan.value) return
    currentPlan.value = JSON.parse(JSON.stringify(originalPlan.value))
    saveToHistory()
  }

  async function updateDimensionTags(planId: string, dimKey: string, tags: string[]) {
    try {
      const result = await updateTagsManual(planId, dimKey, tags)

      if (currentPlan.value?.primary_stage?.segmented_tags?.dimensions[dimKey]) {
        currentPlan.value.primary_stage.segmented_tags = {
          ...currentPlan.value.primary_stage.segmented_tags,
          dimensions: {
            ...currentPlan.value.primary_stage.segmented_tags.dimensions,
            [dimKey]: result.dimension
          }
        }
        saveToHistory()
      }

      return result
    } catch (err) {
      console.error('更新 tags 失败:', err)
      throw err
    }
  }

  async function rewriteDimension(planId: string, dimKey: string, seeds: string[]) {
    try {
      const result = await rewriteDimensionWithSeed(planId, dimKey, seeds)

      if (currentPlan.value?.primary_stage?.segmented_tags?.dimensions[dimKey]) {
        currentPlan.value.primary_stage.segmented_tags = {
          ...currentPlan.value.primary_stage.segmented_tags,
          dimensions: {
            ...currentPlan.value.primary_stage.segmented_tags.dimensions,
            [dimKey]: result.dimension
          }
        }
        saveToHistory()
      }

      return result
    } catch (err) {
      console.error('AI 重编排失败:', err)
      throw err
    }
  }

  async function updateNegativeTags(planId: string, tags: string[]) {
    try {
      const result = await updateNegative(planId, tags)

      if (segmentedTags.value) {
        segmentedTags.value.negative = result.negative
        saveToHistory()
      }

      return result
    } catch (err) {
      console.error('更新 negative 失败:', err)
      throw err
    }
  }

  function updateParams(newParams: Record<string, any>) {
    if (!currentPlan.value) return
    currentPlan.value.primary_stage.params = { ...newParams }
    saveToHistory()
  }

  function clearPlan() {
    currentPlan.value = null
    originalPlan.value = null
    history.value = []
    historyIndex.value = -1
    error.value = null
    loading.value = false
  }

  return {
    // State
    currentPlan,
    originalPlan,
    loading,
    error,
    history,
    historyIndex,
    // Getters
    hasPlan,
    segmentedTags,
    params,
    canUndo,
    canRedo,
    templateId,
    engine,
    // Actions
    loadPlan,
    setPlan,
    saveToHistory,
    undo,
    redo,
    resetToDefault,
    updateDimensionTags,
    rewriteDimension,
    updateNegativeTags,
    updateParams,
    clearPlan
  }
})
