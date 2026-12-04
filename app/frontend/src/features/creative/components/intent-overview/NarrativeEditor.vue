<template>
  <div class="panoramic-narrative-section">
    <div class="section-header">
      <h3>创作蓝图</h3>
      <div class="header-actions">
        <button
          v-if="!isEditing"
          class="edit-btn"
          @click="startEdit"
          :disabled="disabled"
          title="编辑全景叙事"
        >
          {{ disabled ? '处理中...' : '编辑叙事' }}
        </button>
        <template v-else>
          <button class="save-btn" @click="save" :disabled="disabled">
            {{ disabled ? '提纯中...' : '保存' }}
          </button>
          <button class="cancel-btn" @click="cancel" :disabled="disabled">取消</button>
        </template>
        <button
          class="preview-btn"
          @click="$emit('preview')"
          :disabled="previewLoading"
          title="预览最终提示词"
        >
          {{ previewLoading ? '生成中...' : '预览提示词' }}
        </button>
      </div>
    </div>

    <div class="narrative-content">
      <textarea
        v-if="isEditing"
        ref="textareaRef"
        v-model="editText"
        class="narrative-textarea"
        rows="8"
        @keydown.meta.enter.prevent="save"
        @keydown.ctrl.enter.prevent="save"
        @keydown.escape="cancel"
      ></textarea>
      <p v-else class="narrative-text" @dblclick="startEdit">{{ narrativeCn }}</p>
      <span v-if="!isEditing" class="edit-hint">双击编辑</span>
    </div>

    <!-- 英文翻译（折叠） -->
    <details v-if="narrativeEn" class="narrative-en-details">
      <summary>查看英文翻译</summary>
      <p class="narrative-text-en">{{ narrativeEn }}</p>
    </details>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick } from 'vue'

interface Props {
  narrativeCn: string
  narrativeEn?: string
  disabled?: boolean
  previewLoading?: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  save: [text: string]
  preview: []
}>()

const isEditing = ref(false)
const editText = ref('')
const textareaRef = ref<HTMLTextAreaElement | null>(null)

function startEdit() {
  editText.value = props.narrativeCn || ''
  isEditing.value = true
  nextTick(() => {
    textareaRef.value?.focus()
  })
}

function cancel() {
  isEditing.value = false
  editText.value = ''
}

function save() {
  const text = editText.value.trim()
  if (!text || text === props.narrativeCn) {
    cancel()
    return
  }
  isEditing.value = false
  emit('save', text)
}

defineExpose({ startEdit, cancel })
</script>

<style scoped>
.panoramic-narrative-section {
  background: var(--color-background-soft);
  border-radius: 8px;
  padding: 1.5rem;
  border: 1px solid var(--color-border);
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1rem;
}

.section-header h3 {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 600;
}

.header-actions {
  display: flex;
  gap: 0.5rem;
}

.edit-btn,
.preview-btn {
  padding: 0.5rem 1rem;
  background: var(--color-background);
  border: 1px solid var(--color-border);
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.875rem;
  transition: all 0.2s ease;
}

.edit-btn:hover:not(:disabled),
.preview-btn:hover:not(:disabled) {
  background: var(--color-background-mute);
}

.edit-btn:disabled,
.preview-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.preview-btn {
  background: var(--color-primary, #667eea);
  color: white;
  border-color: var(--color-primary, #667eea);
}

.preview-btn:hover:not(:disabled) {
  background: var(--color-primary-dark, #5568d3);
}

.narrative-text {
  line-height: 1.8;
  font-size: 1rem;
  margin: 0;
  white-space: pre-wrap;
  cursor: pointer;
}

.narrative-content {
  position: relative;
}

.edit-hint {
  position: absolute;
  right: 0;
  bottom: -18px;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.25);
  pointer-events: none;
}

.narrative-textarea {
  width: 100%;
  min-height: 140px;
  padding: 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(102, 126, 234, 0.4);
  border-radius: 6px;
  color: inherit;
  font-size: 1rem;
  line-height: 1.8;
  resize: vertical;
  font-family: inherit;
  outline: none;
}

.narrative-textarea:focus {
  border-color: rgba(102, 126, 234, 0.7);
  box-shadow: 0 0 0 2px rgba(102, 126, 234, 0.15);
}

.save-btn, .cancel-btn {
  padding: 0.5rem 1rem;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.875rem;
  transition: all 0.2s ease;
  border: 1px solid var(--color-border);
}

.save-btn {
  background: rgba(16, 185, 129, 0.15);
  border-color: rgba(16, 185, 129, 0.4);
  color: #10b981;
}

.save-btn:hover:not(:disabled) {
  background: rgba(16, 185, 129, 0.25);
}

.cancel-btn {
  background: var(--color-background);
  color: inherit;
}

.cancel-btn:hover:not(:disabled) {
  background: var(--color-background-mute);
}

.save-btn:disabled, .cancel-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.narrative-en-details {
  margin-top: 1rem;
  padding-top: 1rem;
  border-top: 1px solid var(--color-border);
}

.narrative-en-details summary {
  cursor: pointer;
  font-size: 0.875rem;
}

.narrative-text-en {
  margin-top: 0.75rem;
  line-height: 1.6;
  font-size: 0.9rem;
  font-style: italic;
  opacity: 0.8;
}
</style>
