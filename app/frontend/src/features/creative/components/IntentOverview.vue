<template>
  <div class="intent-overview">
    <!-- Diff 对比卡片 -->
    <DiffCard
      :visible="refinement.showDiffDialog.value"
      :diff-data="refinement.diffData.value"
      @confirm="handleConfirmDiff"
      @cancel="refinement.cancelDiff"
    />

    <!-- 全景叙事展示 -->
    <NarrativeEditor
      v-if="intent.panoramic_narrative_cn"
      :narrative-cn="intent.panoramic_narrative_cn"
      :narrative-en="intent.panoramic_narrative_en"
      :disabled="refinement.isRefining.value || editingDimensionKey !== null"
      :preview-loading="refinement.isLoadingPreview.value"
      @save="handleSaveNarrative"
      @preview="handlePreviewPrompt"
    />

    <!-- 提示词预览 -->
    <PromptPreview :preview="promptPreview" />

    <!-- 八维度细节 -->
    <DimensionsList
      :dimensions="intent.dimensions"
      :show-by-default="showDimensionsDefault"
      :disabled="refinement.isRefining.value"
      :pending-edits="pendingEditsManager.pendingEdits.value"
      :has-pending-edits="pendingEditsManager.hasPendingEdits.value"
      :pending-count="pendingEditsManager.pendingEdits.value.size"
      @save="handleSaveDimension"
      @revert="pendingEditsManager.removeEdit"
      @revert-all="pendingEditsManager.clearAll"
      @flush="handleFlushPendingEdits"
    />

    <!-- Toast 通知 -->
    <Toast
      :message="toastState.message"
      :type="toastState.type"
      :visible="toastState.visible"
      @close="hideToast"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { StructuredIntent } from '@/core/api/copilot'
import Toast from '@/components/Toast.vue'
import { useToast } from '@/core/composables/useToast'
import { useIntentRefinement } from './intent-overview/composables/useIntentRefinement'
import { usePendingEdits } from './intent-overview/composables/usePendingEdits'
import NarrativeEditor from './intent-overview/NarrativeEditor.vue'
import PromptPreview from './intent-overview/PromptPreview.vue'
import DiffCard from './intent-overview/DiffCard.vue'
import DimensionsList from './intent-overview/DimensionsList.vue'

interface Props {
  intent: StructuredIntent
  showDimensionsDefault?: boolean
  targetEngine?: 'auto' | 'sdxl' | 'flux' | 'nano_banana' | 'anima'
}

const props = withDefaults(defineProps<Props>(), {
  showDimensionsDefault: false,
  targetEngine: 'auto'
})

const emit = defineEmits<{
  update: [intent: StructuredIntent]
  'dirty-change': [hasPending: boolean]
}>()

const { toastState, success, error, hideToast } = useToast()
const refinement = useIntentRefinement()
const pendingEditsManager = usePendingEdits()

const promptPreview = ref<{
  positive: string
  negative: string
  parameters?: any
  translator_used: string
} | null>(null)

const editingDimensionKey = ref<string | null>(null)

watch(pendingEditsManager.hasPendingEdits, (val) => {
  emit('dirty-change', val)
})

async function handleSaveNarrative(text: string) {
  try {
    await refinement.refineNarrative(
      props.intent.intent_id,
      text,
      props.intent.panoramic_narrative_cn || ''
    )
  } catch (err) {
    console.error('❌ 重新提纯失败:', err)
    error('重新提纯失败，请重试')
  }
}

function handleSaveDimension(key: string, text: string) {
  const original = (props.intent.dimensions[key as keyof typeof props.intent.dimensions]?.values as any)?.narrative_cn || ''
  if (text === original) return

  pendingEditsManager.addEdit(key, text)
  success(`${getDimensionLabel(key)} 已暂存，点击"更新叙事"同步`)
}

async function handleFlushPendingEdits() {
  if (!pendingEditsManager.hasPendingEdits.value) return

  try {
    const allEdits = pendingEditsManager.getAllEdits()
    await refinement.flushBatchEdits(
      props.intent.intent_id,
      allEdits,
      props.intent.panoramic_narrative_cn || ''
    )
    pendingEditsManager.clearAll()
  } catch (err) {
    console.error('❌ 更新叙事失败:', err)
    error('更新叙事失败，请重试')
  }
}

async function handlePreviewPrompt() {
  try {
    const preview = await refinement.previewPrompt(props.intent.intent_id, props.targetEngine)
    promptPreview.value = preview
    console.log('✅ 提示词预览成功:', preview)
  } catch (err) {
    console.error('❌ 提示词预览失败:', err)
    error('提示词预览失败，请重试')
  }
}

function handleConfirmDiff() {
  const updatedIntent = refinement.confirmDiff()
  if (updatedIntent) {
    emit('update', updatedIntent)
    promptPreview.value = null

    if (refinement.diffData.value?.type === 'narrative') {
      success('已重新提纯八维度数据')
    } else {
      success('已重新合成全景叙事')
    }
  }
}

function getDimensionLabel(key: string): string {
  const labels: Record<string, string> = {
    entity_count: '人物数量',
    character: '角色',
    composition: '构图',
    pose: '姿势',
    outfit: '服装',
    scene: '场景',
    lighting: '光影',
    style: '风格',
    custom: '自定义'
  }
  return labels[key] || key
}

defineExpose({
  flushPendingEdits: handleFlushPendingEdits,
  hasPendingEdits: pendingEditsManager.hasPendingEdits,
  revertAllEdits: pendingEditsManager.clearAll
})
</script>

<style scoped>
.intent-overview {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
  padding: 1rem;
}
</style>
