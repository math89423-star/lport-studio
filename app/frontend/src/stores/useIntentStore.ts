// frontend/src/stores/useIntentStore.ts
import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'
import {
  getVariants,
  deleteIntent,
  selectVariant as selectVariantApi,
  type StructuredIntent,
  type CreateIntentResponse
} from '@/core/api/copilot'
import { useIntentCache } from '@/core/composables/useIntentCache'
import { logger } from '@/core/utils/logger'

export type IntentStatus = 'draft' | 'clarified' | 'synthesized' | 'executed'
export type WizardStep = 1 | 2 | 3 | 4
export type EngineType = 'auto' | 'sdxl' | 'flux' | 'nano_banana' | 'cloud_image' | 'anima'
export type WorkflowMode = 'txt2img' | 'img2img' | 'inpaint' | 'cloud_image'

const SS_PARAMS_KEY = 'intent_synthesized_params'
const SS_TEMPLATE_KEY = 'intent_synthesized_template_id'

function safeParse<T>(raw: string | null): T | null {
  if (!raw) return null
  try { return JSON.parse(raw) as T } catch { return null }
}

export const useIntentStore = defineStore('intent', () => {
  // ============================================
  // Core State
  // ============================================
  const currentIntent = ref<CreateIntentResponse | null>(null)
  const selectedVariantIndex = ref<number>(0)
  const loading = ref<boolean>(false)
  const error = ref<string | null>(null)
  let currentLoadingId: string | null = null

  // ============================================
  // 新增：状态机 + Wizard 状态（单一数据源）
  // ============================================
  const status = ref<IntentStatus>('draft')
  const wizardStep = ref<WizardStep>(1)
  const selectedEngine = ref<EngineType>('auto')
  const currentMode = ref<WorkflowMode>('txt2img')
  // 跨页传参：合成结果（替代 sessionStorage 直读）
  const synthesizedParams = ref<Record<string, any> | null>(
    safeParse<Record<string, any>>(sessionStorage.getItem(SS_PARAMS_KEY))
  )
  const synthesizedTemplateId = ref<string | null>(
    sessionStorage.getItem(SS_TEMPLATE_KEY)
  )

  // ============================================
  // Cache (自动持久化层)
  // ============================================
  const cache = useIntentCache()

  // ============================================
  // Getters
  // ============================================
  const hasIntent = computed(() => currentIntent.value !== null)

  const variants = computed(() => {
    if (!currentIntent.value) return []
    const data = currentIntent.value.data
    if (!('variants' in data)) return []
    return data.variants
  })

  const selectedVariant = computed(() => {
    const vars = variants.value
    if (!vars || vars.length === 0) return null
    const idx = selectedVariantIndex.value
    return vars[idx] ?? vars[0] ?? null
  })

  const intentId = computed(() => {
    return selectedVariant.value?.intent_id || null
  })

  const variantCount = computed(() => variants.value.length)

  // 状态机派生：当前是否允许进入合成
  const canSynthesize = computed(() => status.value === 'clarified')
  // 状态机派生：当前是否已合成完毕
  const isSynthesized = computed(
    () => status.value === 'synthesized' || status.value === 'executed'
  )

  // ============================================
  // 自动持久化（watch）
  // ============================================
  watch(selectedVariantIndex, (idx) => {
    cache.saveSelectedVariantIndex(idx)
  })

  watch(wizardStep, (step) => {
    const id = (currentIntent.value?.data as any)?.intent_id
    if (id) cache.saveWizardStep(id, step)
  })

  // 合成结果同步到 sessionStorage（保证刷新仍可应用）
  watch(synthesizedParams, (val) => {
    if (val) {
      sessionStorage.setItem(SS_PARAMS_KEY, JSON.stringify(val))
    } else {
      sessionStorage.removeItem(SS_PARAMS_KEY)
    }
  })

  watch(synthesizedTemplateId, (val) => {
    if (val) {
      sessionStorage.setItem(SS_TEMPLATE_KEY, val)
    } else {
      sessionStorage.removeItem(SS_TEMPLATE_KEY)
    }
  })

  // ============================================
  // Actions
  // ============================================

  /**
   * 加载 intent + 从缓存恢复 wizard 状态 + 从后端读取 status
   */
  async function loadIntent(id: string) {
    if (currentLoadingId === id && loading.value) {
      return
    }

    currentLoadingId = id
    loading.value = true
    error.value = null

    try {
      const variantsData = await getVariants(id)

      if (currentLoadingId !== id) {
        return
      }

      if (!variantsData || variantsData.length === 0) {
        throw new Error('该意图暂无变体数据')
      }

      currentIntent.value = {
        message: 'success',
        data: {
          intent_id: id,
          variants: variantsData
        }
      }

      // 从缓存恢复 wizard 状态
      const cachedStep = cache.getWizardStep(id) as WizardStep | null
      const cachedVariantIdx = cache.getSelectedVariantIndex()

      selectedVariantIndex.value =
        typeof cachedVariantIdx === 'number' && cachedVariantIdx < variantsData.length
          ? cachedVariantIdx
          : 0

      if (cachedStep && cachedStep >= 1 && cachedStep <= 4) {
        wizardStep.value = cachedStep
      } else {
        wizardStep.value = 1
      }

      // 从后端读取 status（取选中变体的 status）
      const selectedRaw = variantsData[selectedVariantIndex.value]
      status.value = (selectedRaw?.status as IntentStatus) || 'draft'
    } catch (err) {
      if (currentLoadingId !== id) return
      error.value = err instanceof Error ? err.message : '加载意图数据失败'
      currentIntent.value = null
      throw err
    } finally {
      if (currentLoadingId === id) {
        loading.value = false
        currentLoadingId = null
      }
    }
  }

  function setIntent(intent: CreateIntentResponse) {
    currentIntent.value = intent
    selectedVariantIndex.value = 0
    error.value = null
    // 新建 intent 默认 draft，且 wizard 回到第 1 步
    status.value = 'draft'
    wizardStep.value = 1
    selectedEngine.value = 'auto'
    synthesizedParams.value = null
    synthesizedTemplateId.value = null
  }

  function selectVariant(index: number) {
    const vars = variants.value
    if (index >= 0 && index < vars.length) {
      selectedVariantIndex.value = index
      // 切换变体时同步 status
      const v = vars[index]
      if (v?.status) status.value = v.status as IntentStatus
    }
  }

  /**
   * 调用后端确认变体选择，推进状态到 clarified
   */
  async function confirmVariantSelection(index: number, baseIntentId?: string) {
    const id = baseIntentId || (currentIntent.value?.data as any)?.intent_id
    if (!id) {
      throw new Error('缺少 intent_id，无法确认变体选择')
    }
    try {
      const result = await selectVariantApi(id, index)
      selectedVariantIndex.value = index
      status.value = (result.status as IntentStatus) || 'clarified'
      logger.info(`[intentStore] 变体选择已确认: index=${index}, status=${status.value}`)
      return result
    } catch (err) {
      error.value = err instanceof Error ? err.message : '确认变体失败'
      throw err
    }
  }

  function updateVariant(updated: StructuredIntent) {
    if (!currentIntent.value) return
    const data = currentIntent.value.data
    if (!('variants' in data)) return

    const idx = data.variants.findIndex(
      (v: StructuredIntent) => v.intent_id === updated.intent_id
    )

    if (idx >= 0) {
      data.variants[idx] = updated
      // 更新后回退到 draft（与后端保持一致）
      if (idx === selectedVariantIndex.value) {
        status.value = (updated.status as IntentStatus) || 'draft'
      }
    }
  }

  function clearIntent() {
    currentIntent.value = null
    selectedVariantIndex.value = 0
    error.value = null
    loading.value = false
    status.value = 'draft'
    wizardStep.value = 1
    selectedEngine.value = 'auto'
    currentMode.value = 'txt2img'
    synthesizedParams.value = null
    synthesizedTemplateId.value = null
  }

  async function deleteVariant(index: number) {
    if (!currentIntent.value) return
    const data = currentIntent.value.data
    if (!('variants' in data)) return
    const vars = data.variants
    if (vars.length <= 1) return

    const variantToDelete = vars[index]
    if (!variantToDelete) return

    try {
      await deleteIntent(variantToDelete.intent_id)
      vars.splice(index, 1)
      if (selectedVariantIndex.value >= vars.length) {
        selectedVariantIndex.value = vars.length - 1
      }
    } catch (err) {
      error.value = err instanceof Error ? err.message : '删除变体失败'
      throw err
    }
  }

  function clearVariants() {
    if (!currentIntent.value) return
    const data = currentIntent.value.data
    if (!('variants' in data)) return
    currentIntent.value = null
    selectedVariantIndex.value = 0
  }

  // ============================================
  // 状态机 / Wizard actions
  // ============================================

  function setWizardStep(step: WizardStep) {
    wizardStep.value = step
  }

  function setEngine(engine: EngineType) {
    selectedEngine.value = engine
  }

  function setMode(mode: WorkflowMode) {
    currentMode.value = mode
  }

  const requiresBaseImage = computed(
    () => currentMode.value === 'img2img' || currentMode.value === 'inpaint'
  )

  /**
   * 标记合成完成（由 synthesize 接口的响应触发）
   */
  function setSynthesized(params: Record<string, any>, templateId: string | null) {
    synthesizedParams.value = params
    synthesizedTemplateId.value = templateId
    status.value = 'synthesized'
  }

  /**
   * 用户改了维度/叙事，等价于回退到 draft，需要重新走 clarify → synthesize
   */
  function resetToDraft() {
    if (status.value !== 'draft') {
      status.value = 'draft'
      logger.info('[intentStore] 状态回退到 draft（内容已变更）')
    }
  }

  /**
   * 任务提交后，标记为 executed
   */
  function setExecuted() {
    status.value = 'executed'
  }

  /**
   * 清除合成结果（用于跨页应用后清理）
   */
  function clearSynthesizedResult() {
    synthesizedParams.value = null
    synthesizedTemplateId.value = null
  }

  return {
    // State
    currentIntent,
    selectedVariantIndex,
    loading,
    error,
    status,
    wizardStep,
    selectedEngine,
    currentMode,
    synthesizedParams,
    synthesizedTemplateId,
    // Getters
    hasIntent,
    variants,
    selectedVariant,
    intentId,
    variantCount,
    canSynthesize,
    isSynthesized,
    requiresBaseImage,
    // Core actions
    loadIntent,
    setIntent,
    selectVariant,
    confirmVariantSelection,
    updateVariant,
    clearIntent,
    deleteVariant,
    clearVariants,
    // Wizard / state machine actions
    setWizardStep,
    setEngine,
    setMode,
    setSynthesized,
    resetToDraft,
    setExecuted,
    clearSynthesizedResult
  }
})
