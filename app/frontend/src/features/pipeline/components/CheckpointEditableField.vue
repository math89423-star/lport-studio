<!-- CheckpointEditableField — 单个检查点可编辑字段 -->

<template>
  <div class="editable-field" :class="{ dirty: isDirty, error: !!fieldError }">
    <div class="ef-header">
      <span class="ef-label">{{ userLabel || jsonPath }}</span>
      <span class="ef-mode-badge" :class="'mode-' + editMode">
        {{ modeLabel }}
      </span>
    </div>

    <div v-if="helpText" class="ef-help">{{ helpText }}</div>

    <!-- Readonly -->
    <div v-if="editMode === 'readonly'" class="ef-readonly">
      {{ displayValue }}
    </div>

    <!-- Select Candidate -->
    <select
      v-else-if="editMode === 'select_candidate'"
      class="ef-input ef-select"
      :value="value"
      @change="emit('update:value', ($event.target as HTMLSelectElement).value)"
    >
      <option value="">-- 选择候选 --</option>
      <option v-for="c in candidates" :key="c.id" :value="c.id">
        {{ c.label || c.id }}
      </option>
    </select>

    <!-- Long text (textarea) -->
    <textarea
      v-else-if="isLongText"
      class="ef-input ef-textarea"
      :value="value"
      rows="3"
      :placeholder="'输入 ' + (userLabel || jsonPath)"
      @input="emit('update:value', ($event.target as HTMLTextAreaElement).value)"
    />

    <!-- Short text (input) -->
    <input
      v-else
      class="ef-input ef-text"
      type="text"
      :value="value"
      :placeholder="'输入 ' + (userLabel || jsonPath)"
      @input="emit('update:value', ($event.target as HTMLInputElement).value)"
    />

    <!-- Edit-as-unverified warning -->
    <CheckpointWarningBanner
      v-if="editMode === 'edit_as_unverified'"
      message="此字段将作为未验证候选重新进入 provider 验证流程"
      variant="warning"
    />

    <!-- Validation error -->
    <CheckpointWarningBanner
      v-if="fieldError"
      :message="fieldError"
      variant="error"
    />

    <!-- Reset button for dirty fields -->
    <button v-if="isDirty" class="ef-reset-btn" title="恢复原始值" @click="emit('reset')">
      <Undo2 :size="12" />
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Undo2 } from 'lucide-vue-next'
import CheckpointWarningBanner from './CheckpointWarningBanner.vue'

interface Props {
  jsonPath: string
  editMode: string
  value: any
  originalValue?: any
  userLabel: string
  helpText: string
  invalidateScope?: string
  fieldError?: string
  candidates?: Array<{ id: string; label?: string }>
}

const props = withDefaults(defineProps<Props>(), {
  originalValue: undefined,
  invalidateScope: 'downstream',
  fieldError: undefined,
  candidates: () => [],
})

const emit = defineEmits<{
  (e: 'update:value', v: any): void
  (e: 'reset'): void
}>()

const isDirty = computed(() => props.value !== props.originalValue)

const isLongText = computed(() => {
  const v = props.value
  return typeof v === 'string' && (v.length > 80 || v.includes('\n'))
})

const displayValue = computed(() => {
  const v = props.value
  if (v === null || v === undefined) return '(null)'
  if (typeof v === 'object') return JSON.stringify(v, null, 2)
  return String(v)
})

const modeLabel = computed(() => {
  switch (props.editMode) {
    case 'select_candidate': return '候选选择'
    case 'edit_as_unverified': return '待验证'
    case 'editable': return '可编辑'
    case 'readonly': return '只读'
    case 'edit_params_only': return '仅参数'
    default: return props.editMode
  }
})
</script>

<style scoped>
.editable-field {
  position: relative;
  padding: 10px 12px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.06);
  transition: border-color 0.15s, background 0.15s;
}

.editable-field.dirty {
  border-color: rgba(168, 85, 247, 0.3);
  background: rgba(168, 85, 247, 0.06);
}

.editable-field.error {
  border-color: rgba(239, 68, 68, 0.3);
  background: rgba(239, 68, 68, 0.04);
}

.ef-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.ef-label {
  font-size: 12px;
  font-weight: 600;
  color: #e5e7eb;
}

.ef-mode-badge {
  font-size: 9px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 3px;
  letter-spacing: 0.05em;
  flex-shrink: 0;
}

.mode-editable {
  background: rgba(34, 197, 94, 0.15);
  color: #4ade80;
}

.mode-readonly {
  background: rgba(107, 114, 128, 0.15);
  color: #9ca3af;
}

.mode-select_candidate {
  background: rgba(59, 130, 246, 0.15);
  color: #60a5fa;
}

.mode-edit_as_unverified {
  background: rgba(245, 158, 11, 0.15);
  color: #fbbf24;
}

.ef-help {
  font-size: 10px;
  color: #6b7280;
  margin-bottom: 6px;
}

.ef-readonly {
  padding: 6px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: 4px;
  font-size: 12px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  color: #9ca3af;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 120px;
  overflow-y: auto;
}

.ef-input {
  width: 100%;
  padding: 6px 8px;
  background: rgba(0, 0, 0, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 4px;
  color: #e5e7eb;
  font-size: 12px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  outline: none;
  transition: border-color 0.15s;
}

.ef-input:focus {
  border-color: rgba(168, 85, 247, 0.5);
  box-shadow: 0 0 8px rgba(168, 85, 247, 0.2);
}

.ef-select {
  cursor: pointer;
}

.ef-textarea {
  resize: vertical;
  min-height: 60px;
}

.ef-reset-btn {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 22px;
  height: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  background: rgba(0, 0, 0, 0.5);
  color: #9ca3af;
  cursor: pointer;
  opacity: 0;
  transition: all 0.15s;
}

.editable-field.dirty:hover .ef-reset-btn {
  opacity: 1;
}

.ef-reset-btn:hover {
  background: rgba(168, 85, 247, 0.2);
  border-color: rgba(168, 85, 247, 0.5);
  color: #a78bfa;
}
</style>
