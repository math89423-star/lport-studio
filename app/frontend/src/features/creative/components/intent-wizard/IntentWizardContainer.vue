<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { useNotify } from '@/composables/useNotify'
import { useWizardSteps, type WizardStep, type EngineType } from './composables/useWizardSteps'
import { usePromptPreview } from './composables/usePromptPreview'
import { useIntentStore } from '@/stores/useIntentStore'
import type { CreateIntentResponse, StructuredIntent } from '@/core/api/copilot'
import type { ParamConfig } from './types'

import Step1VariantSelector from './steps/Step1VariantSelector.vue'
import Step2OverviewConfirm from './steps/Step2OverviewConfirm.vue'
import Step4PromptPreview from './steps/Step4PromptPreview.vue'
import Step5ParamEditor from './steps/Step5ParamEditor.vue'
import CloudParamEditor from './steps/CloudParamEditor.vue'

interface Props {
  intentData: CreateIntentResponse | null
  hasDirtyDimensions?: boolean
  intentId?: string
}

interface Emits {
  (e: 'confirm', data: { variant: StructuredIntent; targetEngine: string; customParams?: ParamConfig }): void
  (e: 'cancel'): void
  (e: 'step-change', data: { step: number; variant: StructuredIntent }): void
  (e: 'request-refine'): void
  (e: 'discard-edits'): void
  (e: 'delete-variant', index: number): void
  (e: 'clear-variants'): void
  (e: 'dimension-edit', edits: Record<string, string>): void
}

const props = withDefaults(defineProps<Props>(), {
  hasDirtyDimensions: false,
  intentId: ''
})

const emit = defineEmits<Emits>()
const notify = useNotify()

// 路由
const route = useRoute()

// Store（单一数据源）
const intentStore = useIntentStore()

// 如果 URL 带 engine 参数，覆盖 store 中的值
const urlEngine = route.query.engine as EngineType | undefined
if (urlEngine) {
  intentStore.setEngine(urlEngine)
}

const {
  currentStep,
  selectedVariantIndex,
  selectedEngine,
  selectedVariant,
  canProceed,
  selectVariant,
  nextStep,
  prevStep
} = useWizardSteps(props)

const {
  loading: previewLoading,
  error: previewError,
  promptData,
  previewParams,
  previewMeta,
  segmentedTags,
  synthesizedTemplateId,
  synthesizedFullParams,
  cloudParams,
  loadPreview,
  cancelPreview,
  paramSuggestions,
  suggestionsLoading,
  suggestionsError,
  loadParamSuggestions,
  cancelSuggestions,
  cloudSuggestions,
  cloudSuggestionsLoading,
  cloudSuggestionsError,
  loadCloudParamSuggestions,
  cancelCloudSuggestions
} = usePromptPreview()

const stepLabels = ['选方案', '确认总览', '预览提示词', '参数配置']

// 步骤内容容器 ref（用于切步时滚动到顶部）
const stepContentRef = ref<HTMLElement | null>(null)

// 切步时滚动到顶部
watch(currentStep, () => {
  nextTick(() => {
    stepContentRef.value?.scrollTo(0, 0)
  })
})

// 当前步骤组件
const currentStepComponent = computed(() => {
  const components: Record<WizardStep, any> = {
    1: Step1VariantSelector,
    2: Step2OverviewConfirm,
    3: Step4PromptPreview,
    4: selectedEngine.value === 'cloud_image' ? CloudParamEditor : Step5ParamEditor
  }
  return components[currentStep.value]
})

// 当前步骤的 props
const currentStepProps = computed(() => {
  switch (currentStep.value) {
    case 1:
      return {
        intentData: props.intentData,
        selectedIndex: selectedVariantIndex.value
      }
    case 2:
      return {
        variant: selectedVariant.value
      }
    case 3:
      return {
        variant: selectedVariant.value,
        selectedEngine: selectedEngine.value,
        promptData: promptData.value,
        previewLoading: previewLoading.value,
        previewError: previewError.value,
        segmentedTags: segmentedTags.value
      }
    case 4:
      return selectedEngine.value === 'cloud_image'
        ? {
            cloudParams: cloudParams.value,
            cloudSuggestions: cloudSuggestions.value,
            cloudSuggestionsLoading: cloudSuggestionsLoading.value,
            cloudSuggestionsError: cloudSuggestionsError.value
          }
        : {
            paramSuggestions: paramSuggestions.value,
            suggestionsLoading: suggestionsLoading.value,
            suggestionsError: suggestionsError.value,
            previewParams: previewParams.value,
            previewMeta: previewMeta.value
          }
    default:
      return {}
  }
})

function emitStepChange() {
  if (selectedVariant.value) {
    emit('step-change', { step: currentStep.value, variant: selectedVariant.value })
  }
}

// 处理步骤1：选择变体（调用后端确认，推进状态到 clarified）
async function handleSelectVariant(index: number) {
  selectVariant(index)
  try {
    await intentStore.confirmVariantSelection(index, props.intentId)
  } catch {
    // 后端确认失败不阻断 wizard 流程，仅前端选中
  }
  nextStep()
  emitStepChange()
}

// 处理下一步
async function handleNext() {
  const prevStep = currentStep.value
  const result = nextStep()

  // 步骤2→3：检查脏维度
  if (result.needConfirm && result.reason === 'dirty_dimensions') {
    if (await notify.confirm('未同步的修改', '有未同步的维度修改，是否先更新叙事？')) {
      emit('request-refine')
    } else {
      emit('discard-edits')
      currentStep.value = 3
    }
    emitStepChange()
    return
  }

  // 步骤2→3：仅首次进入或数据为空时加载预览
  if (currentStep.value === 3 && selectedVariant.value && !promptData.value) {
    // 确保 status 已推进到 clarified（缓存恢复或 confirmVariantSelection 失败时可能仍是 draft）
    if (intentStore.status === 'draft' && selectedVariantIndex.value !== null) {
      try {
        await intentStore.confirmVariantSelection(selectedVariantIndex.value, props.intentId)
      } catch {
        // 静默失败，loadPreview 会收到后端 400 错误
      }
    }
    loadPreview(selectedVariant.value, selectedEngine.value)
  }

  // 步骤3→4：进入参数建议页面
  if (currentStep.value === 4 && selectedVariant.value && promptData.value) {
    if (selectedEngine.value === 'cloud_image') {
      loadCloudParamSuggestions(
        selectedVariant.value.intent_id,
        promptData.value.positive,
        cloudParams.value || {}
      )
    } else {
      loadParamSuggestions(
        selectedVariant.value.intent_id,
        selectedEngine.value,
        promptData.value.positive,
        promptData.value.negative,
        segmentedTags.value
      )
    }
  }

  emitStepChange()
}

// 处理上一步
function handlePrev() {
  prevStep()
  emitStepChange()
}

// 处理确认生成
function handleConfirm(params: ParamConfig) {
  if (!selectedVariant.value) return

  const mergedParams = {
    ...synthesizedFullParams.value,
    ...params
  }

  emit('confirm', {
    variant: selectedVariant.value,
    targetEngine: selectedEngine.value,
    customParams: mergedParams,
    templateId: synthesizedTemplateId.value
  } as any)
}

// 处理取消
function handleCancel() {
  emit('cancel')
}

// 处理删除变体
function handleDeleteVariant(index: number) {
  emit('delete-variant', index)
  if (selectedVariantIndex.value === index) {
    selectedVariantIndex.value = null as any
  } else if (selectedVariantIndex.value !== null && selectedVariantIndex.value > index) {
    selectedVariantIndex.value--
  }
}

// 处理清空变体
function handleClearVariants() {
  emit('clear-variants')
  selectedVariantIndex.value = null as any
  currentStep.value = 1
}

// 处理取消预览
function handleCancelPreview() {
  cancelPreview()
}

// 处理取消参数建议
function handleCancelSuggestions() {
  cancelSuggestions()
}

// Step2: 维度叙事编辑 → 冒泡给父组件处理
function handleDimensionEdit(edits: Record<string, string>) {
  emit('dimension-edit', edits)
}

// Step4: 更新某维度的 tags
function handleUpdateTags(dimKey: string, tags: string[]) {
  if (!segmentedTags.value?.dimensions?.[dimKey]) return
  segmentedTags.value.dimensions[dimKey].tags = tags
}

// Step4: 删除某维度的单个 tag
function handleRemoveTag(dimKey: string, tagIndex: number) {
  const tags = segmentedTags.value?.dimensions?.[dimKey]?.tags
  if (!tags) return
  tags.splice(tagIndex, 1)
}
</script>

<template>
  <div class="intent-wizard-container">
    <!-- 步骤进度条 -->
    <div class="wizard-progress">
      <div
        v-for="(label, idx) in stepLabels"
        :key="idx"
        class="progress-step"
        :class="{
          active: currentStep === idx + 1,
          completed: currentStep > idx + 1
        }"
      >
        <div class="step-dot">
          <span v-if="currentStep > idx + 1" class="dot-check">&#10003;</span>
          <span v-else class="dot-num">{{ idx + 1 }}</span>
        </div>
        <span class="step-label">{{ label }}</span>
        <div v-if="idx < stepLabels.length - 1" class="step-line" :class="{ filled: currentStep > idx + 1 }" />
      </div>
    </div>

    <!-- 当前步骤内容 -->
    <div ref="stepContentRef" class="step-content">
      <component
        :is="currentStepComponent"
        :key="currentStep"
        v-bind="currentStepProps"
        @select="handleSelectVariant"
        @next="handleNext"
        @prev="handlePrev"
        @confirm="handleConfirm"
        @delete-variant="handleDeleteVariant"
        @clear-variants="handleClearVariants"
        @cancel-preview="handleCancelPreview"
        @cancel-suggestions="handleCancelSuggestions"
        @dimension-edit="handleDimensionEdit"
        @update-tags="handleUpdateTags"
        @remove-tag="handleRemoveTag"
      />
    </div>
  </div>
</template>

<style scoped>
.intent-wizard-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--bg-primary, #0a0a0a);
  color: rgba(255, 255, 255, 0.9);
}

.wizard-progress {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 16px 24px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  flex-shrink: 0;
}

.progress-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  position: relative;
  flex: 1;
  max-width: 120px;
}

.step-dot {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 600;
  border: 2px solid rgba(255, 255, 255, 0.15);
  background: rgba(255, 255, 255, 0.03);
  color: rgba(255, 255, 255, 0.4);
  transition: all 0.3s;
  z-index: 1;
}

.progress-step.active .step-dot {
  border-color: #667eea;
  background: #667eea;
  color: white;
}

.progress-step.completed .step-dot {
  border-color: #10b981;
  background: #10b981;
  color: white;
}

.dot-check {
  font-size: 14px;
}

.step-label {
  margin-top: 6px;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.3);
  text-align: center;
  white-space: nowrap;
  transition: color 0.3s;
}

.progress-step.active .step-label {
  color: #667eea;
  font-weight: 600;
}

.progress-step.completed .step-label {
  color: rgba(255, 255, 255, 0.6);
}

.step-line {
  position: absolute;
  top: 14px;
  left: calc(50% + 18px);
  width: calc(100% - 36px);
  height: 2px;
  background: rgba(255, 255, 255, 0.1);
  transition: background 0.3s;
}

.step-line.filled {
  background: #10b981;
}

.step-content {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
}
</style>
