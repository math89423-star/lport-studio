<script setup lang="ts">
import { computed } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { Check, X } from 'lucide-vue-next'

interface DiffChange {
  field: string
  old_value: any
  new_value: any
  dimension?: string
}

interface DiffData {
  dimension: string
  changes: DiffChange[]
  reasoning?: string
}

interface Props {
  diff: DiffData
  dimensionConfigs?: Array<{ key: string; label: string; icon: string }>
}

interface Emits {
  (e: 'approve'): void
  (e: 'reject'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const groupedChanges = computed(() => {
  if (props.diff.dimension !== 'multiple') return {}

  const groups: Record<string, DiffChange[]> = {}
  props.diff.changes.forEach(change => {
    const dim = change.dimension || 'unknown'
    if (!groups[dim]) groups[dim] = []
    groups[dim].push(change)
  })
  return groups
})

function getDimensionLabel(dimensionKey: string): string {
  if (!props.dimensionConfigs) return dimensionKey
  const config = props.dimensionConfigs.find(c => c.key === dimensionKey)
  return config ? `${config.icon} ${config.label}` : dimensionKey
}

function formatValue(value: any): string {
  if (value === null || value === undefined) return '(空)'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}
</script>

<template>
  <div class="diff-card" :class="{ 'batch-diff': diff.dimension === 'multiple' }">
    <div class="diff-header">
      <span class="diff-icon"><component :is="resolveIcon(diff.dimension === 'multiple' ? 'RefreshCw' : 'RefreshCw')" :size="14" /></span>
      <span class="diff-title">
        {{ diff.dimension === 'multiple' ? '批量修改建议' : 'AI 建议修改' }}
      </span>
    </div>

    <div v-if="diff.reasoning" class="diff-reasoning">
      {{ diff.reasoning }}
    </div>

    <div class="diff-changes">
      <template v-if="diff.dimension === 'multiple'">
        <div
          v-for="(group, dimensionKey) in groupedChanges"
          :key="dimensionKey"
          class="dimension-group"
        >
          <div class="dimension-group-header">
            {{ getDimensionLabel(dimensionKey) }}
          </div>
          <div
            v-for="change in group"
            :key="change.field"
            class="change-item"
          >
            <div class="field-name">{{ change.field }}</div>
            <div class="change-values">
              <span class="old-value">{{ formatValue(change.old_value) }}</span>
              <span class="arrow">→</span>
              <span class="new-value">{{ formatValue(change.new_value) }}</span>
            </div>
          </div>
        </div>
      </template>

      <template v-else>
        <div v-for="change in diff.changes" :key="change.field" class="change-item">
          <div class="field-name">{{ change.field }}</div>
          <div class="change-values">
            <span class="old-value">{{ formatValue(change.old_value) }}</span>
            <span class="arrow">→</span>
            <span class="new-value">{{ formatValue(change.new_value) }}</span>
          </div>
        </div>
      </template>
    </div>

    <div class="diff-actions">
      <button class="btn-approve" @click="emit('approve')">
        <Check :size="16" /> 采纳{{ diff.dimension === 'multiple' ? '全部' : '' }}
      </button>
      <button class="btn-reject" @click="emit('reject')">
        <X :size="16" /> 拒绝{{ diff.dimension === 'multiple' ? '全部' : '' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.diff-card {
  margin-top: 12px;
  padding: 12px;
  background: rgba(255, 200, 100, 0.1);
  border: 1px solid rgba(255, 200, 100, 0.3);
  border-radius: 8px;
}

.batch-diff {
  background: rgba(150, 200, 255, 0.1);
  border-color: rgba(150, 200, 255, 0.3);
}

.diff-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  font-weight: 600;
}

.diff-reasoning {
  font-size: 13px;
  color: var(--color-text-secondary);
  margin-bottom: 12px;
  font-style: italic;
}

.dimension-group-header {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  margin-bottom: 6px;
}

.change-item {
  margin-bottom: 8px;
  padding: 8px;
  background: rgba(0, 0, 0, 0.2);
  border-radius: 4px;
}

.field-name {
  font-size: 11px;
  color: var(--color-text-tertiary);
  margin-bottom: 4px;
}

.change-values {
  display: flex;
  align-items: center;
  gap: 8px;
}

.old-value {
  color: rgba(255, 100, 100, 0.8);
  text-decoration: line-through;
}

.new-value {
  color: rgba(100, 255, 100, 0.9);
  font-weight: 600;
}

.diff-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}

.btn-approve, .btn-reject {
  flex: 1;
  padding: 8px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-weight: 600;
}

.btn-approve {
  background: rgba(100, 255, 100, 0.2);
  color: #6f6;
}

.btn-reject {
  background: rgba(255, 100, 100, 0.2);
  color: #f66;
}
</style>
