<script setup lang="ts">
import { ref, computed } from 'vue'
import type { StructuredIntent } from '@/core/api/copilot'
import DimensionsList from '../../intent-overview/DimensionsList.vue'
import { usePendingEdits } from '../../intent-overview/composables/usePendingEdits'
import { useProvenance } from '../../intent-overview/composables/useProvenance'

interface Props {
  variant: StructuredIntent | null
}

interface Emits {
  (e: 'next'): void
  (e: 'prev'): void
  (e: 'dimension-edit', edits: Record<string, string>): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const currentLanguage = ref<'cn' | 'en'>('cn')
const pendingEditsManager = usePendingEdits()

// 🆕 v3.0 Pass B-1: 使用 useProvenance 判定用户锁定字段
const provenance = useProvenance(props.variant)

const overviewText = computed(() => {
  if (!props.variant) return '暂无数据'

  if (currentLanguage.value === 'cn') {
    return props.variant.panoramic_narrative_cn || '暂无中文总览'
  } else {
    return props.variant.panoramic_narrative_en || 'No English overview available'
  }
})

// 🆕 显示 user_stated_fields 统计
const userStatedCount = computed(() => {
  return props.variant?.user_stated_fields?.length || 0
})

function handleSaveDimension(key: string, text: string) {
  const original = (props.variant?.dimensions[key as keyof typeof props.variant.dimensions]?.values as any)?.narrative_cn || ''
  if (text === original) return
  pendingEditsManager.addEdit(key, text)
}

function handleFlush() {
  if (!pendingEditsManager.hasPendingEdits.value) return
  emit('dimension-edit', pendingEditsManager.getAllEdits())
  pendingEditsManager.clearAll()
}
</script>

<template>
  <div class="overview-confirm">
    <div class="overview-header">
      <h3 class="step-title">确认创意总览</h3>
      <div class="language-tabs">
        <button
          class="lang-tab"
          :class="{ active: currentLanguage === 'cn' }"
          @click="currentLanguage = 'cn'"
        >
          中文
        </button>
        <button
          class="lang-tab"
          :class="{ active: currentLanguage === 'en' }"
          @click="currentLanguage = 'en'"
        >
          English
        </button>
      </div>
    </div>

    <div class="overview-content">
      <div class="overview-text">{{ overviewText }}</div>
    </div>

    <!-- 八维度卡片 -->
    <DimensionsList
      v-if="variant?.dimensions"
      :dimensions="variant.dimensions"
      :show-by-default="true"
      :disabled="false"
      :pending-edits="pendingEditsManager.pendingEdits.value"
      :has-pending-edits="pendingEditsManager.hasPendingEdits.value"
      :pending-count="pendingEditsManager.pendingEdits.value.size"
      @save="handleSaveDimension"
      @revert="pendingEditsManager.removeEdit"
      @revert-all="pendingEditsManager.clearAll"
      @flush="handleFlush"
    />

    <div class="step-actions">
      <button class="btn-secondary" @click="emit('prev')">上一步</button>
      <button class="btn-primary" @click="emit('next')">下一步</button>
    </div>
  </div>
</template>

<style scoped>
.overview-confirm {
  padding: 24px;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.overview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.step-title {
  font-size: 20px;
  font-weight: 600;
  margin: 0;
  color: rgba(255, 255, 255, 0.9);
}

.language-tabs {
  display: flex;
  gap: 8px;
}

.lang-tab {
  padding: 8px 16px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.02);
  color: rgba(255, 255, 255, 0.6);
  cursor: pointer;
  transition: all 0.3s;
  font-size: 14px;
}

.lang-tab:hover {
  border-color: #667eea;
  color: rgba(255, 255, 255, 0.8);
}

.lang-tab.active {
  background: #667eea;
  color: white;
  border-color: #667eea;
}

.overview-content {
  background: rgba(255, 255, 255, 0.03);
  border-radius: 12px;
  padding: 20px;
  flex: 1;
  min-height: 300px;
}

.overview-text {
  font-family: inherit;
  font-size: 14px;
  line-height: 1.8;
  color: rgba(255, 255, 255, 0.8);
  white-space: pre-wrap;
  margin: 0;
}

.step-actions {
  display: flex;
  justify-content: center;
  gap: 16px;
}

.btn-primary,
.btn-secondary {
  padding: 12px 32px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
  border: none;
  font-size: 14px;
}

.btn-primary {
  background: #667eea;
  color: white;
}

.btn-primary:hover {
  background: #5568d3;
}

.btn-secondary {
  background: rgba(255, 255, 255, 0.05);
  color: #667eea;
  border: 2px solid #667eea;
}

.btn-secondary:hover {
  background: rgba(102, 126, 234, 0.1);
}
</style>
