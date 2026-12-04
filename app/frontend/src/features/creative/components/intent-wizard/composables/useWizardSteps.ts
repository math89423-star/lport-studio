// composables/useWizardSteps.ts
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useIntentStore, type WizardStep, type EngineType } from '@/stores/useIntentStore'
import type { CreateIntentResponse, StructuredIntent } from '@/core/api/copilot'

export type { WizardStep, EngineType }

export interface WizardProps {
  intentData: CreateIntentResponse | null
  hasDirtyDimensions?: boolean
}

export function useWizardSteps(props: WizardProps) {
  const store = useIntentStore()
  const {
    wizardStep: currentStep,
    selectedVariantIndex,
    selectedEngine
  } = storeToRefs(store)

  const selectedVariant = computed<StructuredIntent | null>(() => {
    if (selectedVariantIndex.value === null || !props.intentData) return null
    const intentData = props.intentData.data as { intent_id: string; variants: StructuredIntent[] }
    return intentData.variants[selectedVariantIndex.value]
  })

  const stepLabels: Record<WizardStep, string> = {
    1: '选择变体',
    2: '确认总览',
    3: '预览提示词',
    4: '参数配置'
  }

  const currentStepLabel = computed(() => stepLabels[currentStep.value])

  const canProceed = computed(() => {
    switch (currentStep.value) {
      case 1:
        return selectedVariantIndex.value !== null
      case 2:
        return selectedVariant.value !== null
      case 3:
        return true
      case 4:
        return true
      default:
        return false
    }
  })

  function selectVariant(index: number) {
    store.selectVariant(index)
  }

  function selectEngine(engine: EngineType) {
    store.setEngine(engine)
  }

  function nextStep() {
    if (currentStep.value === 2 && props.hasDirtyDimensions) {
      return { needConfirm: true, reason: 'dirty_dimensions' }
    }

    if (currentStep.value < 4) {
      store.setWizardStep((currentStep.value + 1) as WizardStep)
    }

    return { needConfirm: false }
  }

  function prevStep() {
    if (currentStep.value > 1) {
      store.setWizardStep((currentStep.value - 1) as WizardStep)
    }
  }

  function goToStep(step: WizardStep) {
    if (step >= 1 && step <= 4) {
      store.setWizardStep(step)
    }
  }

  function reset() {
    store.setWizardStep(1)
    store.selectVariant(0)
  }

  return {
    currentStep,
    selectedVariantIndex,
    selectedEngine,
    selectedVariant,
    currentStepLabel,
    canProceed,
    selectVariant,
    selectEngine,
    nextStep,
    prevStep,
    goToStep,
    reset
  }
}
