import { ref } from 'vue'
import { refineFromNarrative, refineFromDimension, synthesize } from '@/core/api/copilot'
import type { StructuredIntent } from '@/core/api/copilot'

interface DiffData {
  type: 'narrative' | 'dimension'
  before: any
  after: any
  dimensionKey?: string
}

export function useIntentRefinement() {
  const isRefining = ref(false)
  const isLoadingPreview = ref(false)
  const showDiffDialog = ref(false)
  const diffData = ref<DiffData | null>(null)
  const pendingUpdate = ref<StructuredIntent | null>(null)

  async function refineNarrative(intentId: string, modifiedNarrative: string, originalNarrative: string) {
    try {
      isRefining.value = true

      const updatedIntent = await refineFromNarrative(intentId, modifiedNarrative)

      diffData.value = {
        type: 'narrative',
        before: originalNarrative,
        after: updatedIntent.panoramic_narrative_cn
      }
      pendingUpdate.value = updatedIntent
      showDiffDialog.value = true

      return updatedIntent
    } finally {
      isRefining.value = false
    }
  }

  async function refineDimension(
    intentId: string,
    dimensionKey: string,
    newValue: any,
    originalValue: any
  ) {
    try {
      isRefining.value = true

      const updatedIntent = await refineFromDimension(intentId, dimensionKey, newValue)

      diffData.value = {
        type: 'dimension',
        before: originalValue,
        after: (updatedIntent.dimensions as Record<string, any>)[dimensionKey]?.values,
        dimensionKey
      }
      pendingUpdate.value = updatedIntent
      showDiffDialog.value = true

      return updatedIntent
    } finally {
      isRefining.value = false
    }
  }

  async function flushBatchEdits(
    intentId: string,
    allEdits: Record<string, string>,
    originalNarrative: string
  ) {
    try {
      isRefining.value = true

      const firstKey = Object.keys(allEdits)[0]
      const updatedIntent = await refineFromDimension(intentId, firstKey, {
        narrative_cn: allEdits[firstKey],
        batch_edits: allEdits
      })

      diffData.value = {
        type: 'narrative',
        before: originalNarrative,
        after: updatedIntent.panoramic_narrative_cn
      }
      pendingUpdate.value = updatedIntent
      showDiffDialog.value = true

      return updatedIntent
    } finally {
      isRefining.value = false
    }
  }

  async function previewPrompt(intentId: string, targetEngine: 'auto' | 'sdxl' | 'flux' | 'nano_banana' | 'anima') {
    try {
      isLoadingPreview.value = true

      const generationPlan = await synthesize(intentId, targetEngine)

      return {
        positive: generationPlan.primary_stage.prompt_preview.positive,
        negative: generationPlan.primary_stage.prompt_preview.negative,
        parameters: generationPlan.primary_stage.params,
        translator_used: (generationPlan.decision_log?.translator_used as string) || ''
      }
    } finally {
      isLoadingPreview.value = false
    }
  }

  function confirmDiff() {
    const result = pendingUpdate.value
    showDiffDialog.value = false
    diffData.value = null
    pendingUpdate.value = null
    return result
  }

  function cancelDiff() {
    showDiffDialog.value = false
    diffData.value = null
    pendingUpdate.value = null
  }

  return {
    isRefining,
    isLoadingPreview,
    showDiffDialog,
    diffData,
    pendingUpdate,
    refineNarrative,
    refineDimension,
    flushBatchEdits,
    previewPrompt,
    confirmDiff,
    cancelDiff
  }
}
