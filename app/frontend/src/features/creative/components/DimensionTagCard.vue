<script setup lang="ts">
import { ref, computed } from 'vue'
import { Lock, Bot } from 'lucide-vue-next'
import type { DimensionTags } from '@/core/api/plan'

interface Props {
  dimKey: string
  dimLabel: string
  dimension: DimensionTags
}

const props = defineProps<Props>()

const emit = defineEmits<{
  updateTags: [tags: string[]]
  requestRewrite: []
  removeTag: [index: number]
}>()

const isEditing = ref(false)
const editText = ref('')
const dragIndex = ref<number | null>(null)

const lockIcon = computed(() => {
  if (!props.dimension.locked) return null
  return props.dimension.lock_reason === 'manual_override' ? Lock : Bot
})

const lockTooltip = computed(() => {
  if (!props.dimension.locked) return ''
  return props.dimension.lock_reason === 'manual_override' ? '画师手写覆盖' : 'AI 种子重编排'
})

function startEdit() {
  editText.value = props.dimension.tags.join(', ')
  isEditing.value = true
}

function cancelEdit() {
  isEditing.value = false
  editText.value = ''
}

function saveEdit() {
  const tags = editText.value
    .split(',')
    .map(t => t.trim())
    .filter(Boolean)
  isEditing.value = false
  emit('updateTags', tags)
}

function removeTag(index: number) {
  emit('removeTag', index)
}

// HTML5 drag & drop for tag reorder
function onDragStart(index: number, e: DragEvent) {
  dragIndex.value = index
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(index))
  }
}

function onDragOver(e: DragEvent) {
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
}

function onDrop(targetIndex: number, e: DragEvent) {
  e.preventDefault()
  if (dragIndex.value === null || dragIndex.value === targetIndex) return
  const tags = [...props.dimension.tags]
  const [moved] = tags.splice(dragIndex.value, 1)
  tags.splice(targetIndex, 0, moved)
  dragIndex.value = null
  emit('updateTags', tags)
}

function onDragEnd() {
  dragIndex.value = null
}
</script>

<template>
  <div class="dim-tag-card" :class="{ locked: dimension.locked }">
    <div class="card-header">
      <div class="header-left">
        <component v-if="lockIcon" :is="lockIcon" :size="14" class="lock-badge" :title="lockTooltip" />
        <span class="dim-name">{{ dimLabel }}</span>
        <span class="tag-count">{{ dimension.tags.length }}</span>
      </div>
      <div class="header-actions">
        <button v-if="!isEditing" class="action-btn" @click="startEdit" title="手动编辑 tags">编辑</button>
        <button v-if="!isEditing" class="action-btn ai" @click="emit('requestRewrite')" title="AI 种子重编排">AI 扩写</button>
        <template v-if="isEditing">
          <button class="action-btn save" @click="saveEdit">保存</button>
          <button class="action-btn" @click="cancelEdit">取消</button>
        </template>
      </div>
    </div>

    <div v-if="isEditing" class="edit-area">
      <textarea
        v-model="editText"
        class="tag-textarea"
        rows="3"
        placeholder="输入 tags，逗号分隔"
        @keydown.meta.enter.prevent="saveEdit"
        @keydown.ctrl.enter.prevent="saveEdit"
        @keydown.escape="cancelEdit"
      ></textarea>
      <span class="edit-hint">Cmd+Enter 保存 / Esc 取消</span>
    </div>

    <div v-else class="tag-list">
      <span
        v-for="(tag, i) in dimension.tags"
        :key="i"
        class="tag-chip"
        :class="{ dragging: dragIndex === i }"
        draggable="true"
        @dragstart="onDragStart(i, $event)"
        @dragover="onDragOver"
        @drop="onDrop(i, $event)"
        @dragend="onDragEnd"
      >
        <span class="tag-text">{{ tag }}</span>
        <button class="tag-remove" @click.stop="removeTag(i)" title="删除">&times;</button>
      </span>
      <span v-if="!dimension.tags.length" class="empty-hint">暂无 tags</span>
    </div>
  </div>
</template>

<style scoped>
.dim-tag-card {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: 8px;
  padding: 12px;
  transition: border-color 0.2s;
}

.dim-tag-card.locked {
  border-color: rgba(251, 191, 36, 0.25);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.lock-badge {
  font-size: 13px;
  cursor: help;
}

.dim-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.tag-count {
  font-size: 11px;
  color: var(--color-text-quaternary);
  background: var(--color-bg-tertiary);
  padding: 1px 6px;
  border-radius: 8px;
}

.header-actions {
  display: flex;
  gap: 4px;
}

.action-btn {
  padding: 3px 8px;
  font-size: 11px;
  border-radius: 4px;
  border: 1px solid var(--color-border-primary);
  background: var(--color-bg-tertiary);
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.15s;
}

.action-btn:hover {
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
}

.action-btn.ai {
  border-color: rgba(102, 126, 234, 0.3);
  color: #667eea;
}

.action-btn.ai:hover {
  background: rgba(102, 126, 234, 0.12);
}

.action-btn.save {
  border-color: rgba(16, 185, 129, 0.3);
  color: #10b981;
}

.edit-area {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.tag-textarea {
  width: 100%;
  padding: 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(102, 126, 234, 0.3);
  border-radius: 4px;
  color: inherit;
  font-size: 12px;
  line-height: 1.5;
  resize: vertical;
  font-family: 'Courier New', monospace;
  outline: none;
}

.tag-textarea:focus {
  border-color: rgba(102, 126, 234, 0.6);
}

.edit-hint {
  font-size: 10px;
  color: var(--color-text-quaternary);
  text-align: right;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-height: 28px;
}

.tag-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 8px;
  background: rgba(102, 126, 234, 0.1);
  border: 1px solid rgba(102, 126, 234, 0.2);
  border-radius: 4px;
  font-size: 12px;
  color: var(--color-text-secondary);
  cursor: grab;
  transition: all 0.15s;
  user-select: none;
}

.tag-chip:hover {
  background: rgba(102, 126, 234, 0.18);
  border-color: rgba(102, 126, 234, 0.35);
}

.tag-chip.dragging {
  opacity: 0.4;
}

.tag-text {
  font-family: 'Courier New', monospace;
}

.tag-remove {
  background: none;
  border: none;
  color: var(--color-text-quaternary);
  cursor: pointer;
  font-size: 14px;
  line-height: 1;
  padding: 0 2px;
}

.tag-remove:hover {
  color: #ef4444;
}

.empty-hint {
  font-size: 12px;
  color: var(--color-text-quaternary);
  font-style: italic;
}
</style>
