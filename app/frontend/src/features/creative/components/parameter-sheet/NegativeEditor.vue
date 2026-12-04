<script setup lang="ts">
import { ref, watch } from 'vue'

interface Props {
  customTags: string[]
}

interface Emits {
  (e: 'update', tags: string[]): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const isEditing = ref(false)
const editText = ref('')

watch(() => props.customTags, (newTags) => {
  if (!isEditing.value) {
    editText.value = newTags.join(', ')
  }
}, { immediate: true })

function startEdit() {
  editText.value = props.customTags.join(', ')
  isEditing.value = true
}

function save() {
  const tags = editText.value.split(',').map(t => t.trim()).filter(Boolean)
  isEditing.value = false
  emit('update', tags)
}

function cancel() {
  isEditing.value = false
  editText.value = props.customTags.join(', ')
}
</script>

<template>
  <div class="negative-editor">
    <div class="neg-header">
      <span class="neg-title">Negative 自定义 Tags</span>
      <button v-if="!isEditing" class="action-btn" @click="startEdit">编辑</button>
      <template v-else>
        <button class="action-btn save" @click="save">保存</button>
        <button class="action-btn" @click="cancel">取消</button>
      </template>
    </div>
    <div v-if="isEditing" class="neg-edit">
      <textarea
        v-model="editText"
        class="neg-textarea"
        rows="2"
        placeholder="自定义负向 tags，逗号分隔"
        @keydown.meta.enter.prevent="save"
        @keydown.ctrl.enter.prevent="save"
        @keydown.escape="cancel"
      ></textarea>
    </div>
    <div v-else class="neg-tags-display">
      <span v-if="customTags.length" class="neg-preview">{{ customTags.join(', ') }}</span>
      <span v-else class="neg-empty">暂无自定义负向 tags</span>
    </div>
  </div>
</template>

<style scoped>
.negative-editor {
  background: rgba(239, 68, 68, 0.04);
  border: 1px solid rgba(239, 68, 68, 0.12);
  border-radius: 8px;
  padding: 12px;
}

.neg-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.neg-title {
  font-size: 13px;
  font-weight: 600;
  color: rgba(239, 68, 68, 0.8);
  flex: 1;
}

.action-btn {
  padding: 3px 8px;
  font-size: 11px;
  border-radius: 4px;
  border: 1px solid var(--color-border-subtle);
  background: var(--color-bg-muted);
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.2s;
}

.action-btn:hover {
  background: var(--color-bg-muted);
}

.action-btn.save {
  border-color: var(--color-status-success-border);
  color: var(--color-status-success);
}

.neg-edit {
  margin-top: 4px;
}

.neg-textarea {
  width: 100%;
  padding: 8px;
  background: var(--color-bg-panel-soft);
  border: 1px solid rgba(239, 68, 68, 0.25);
  border-radius: 4px;
  color: inherit;
  font-size: 12px;
  font-family: 'Courier New', monospace;
  resize: vertical;
  outline: none;
}

.neg-textarea:focus {
  border-color: rgba(239, 68, 68, 0.5);
}

.neg-tags-display {
  font-size: 12px;
}

.neg-preview {
  color: var(--color-text-tertiary);
  font-family: 'Courier New', monospace;
}

.neg-empty {
  color: var(--color-text-quaternary);
  font-style: italic;
}
</style>
