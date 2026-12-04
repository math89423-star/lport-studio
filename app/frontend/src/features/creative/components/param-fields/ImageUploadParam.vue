<!-- frontend/src/features/creative/components/param-fields/ImageUploadParam.vue -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { Upload, X } from 'lucide-vue-next'
import type { TemplateParam } from '@/features/creative/types'

interface Props {
  param: TemplateParam
  value: any
}

const props = defineProps<Props>()
const emit = defineEmits<{
  update: [key: string, value: any]
}>()

const fileInputRef = ref<HTMLInputElement | null>(null)
const isDragOver = ref(false)

const hasImage = computed(
  () => !!props.value && typeof props.value === 'string' && props.value.length > 0
)

function triggerFileInput() {
  fileInputRef.value?.click()
}

function handleImageUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = e => emit('update', props.param.key, e.target?.result as string)
  reader.readAsDataURL(file)
}

function handleImageDrop(event: DragEvent) {
  isDragOver.value = false
  const file = event.dataTransfer?.files[0]
  if (!file || !file.type.startsWith('image/')) return
  const reader = new FileReader()
  reader.onload = e => emit('update', props.param.key, e.target?.result as string)
  reader.readAsDataURL(file)
}

function clearImage() {
  emit('update', props.param.key, '')
  if (fileInputRef.value) fileInputRef.value.value = ''
}

function getFileName(v: string): string {
  if (!v) return ''
  if (v.startsWith('data:')) {
    const m = v.match(/data:image\/(\w+);/)
    return m ? `image.${m[1]}` : 'image'
  }
  return v.split('/').pop() || v.split('\\').pop() || v
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <div
      class="image-drop-zone"
      :class="{ 'drag-over': isDragOver, 'has-image': hasImage }"
      @click="triggerFileInput"
      @dragover.prevent="isDragOver = true"
      @dragleave="isDragOver = false"
      @drop.prevent="handleImageDrop"
    >
      <input
        ref="fileInputRef"
        type="file"
        accept="image/*"
        style="display:none"
        @change="handleImageUpload"
      />
      <template v-if="hasImage">
        <img class="drop-zone-thumb" :src="value" :alt="param.label" />
        <div class="drop-zone-file-info">
          <span class="file-name">{{ getFileName(value) }}</span>
          <span class="file-hint">点击或拖拽替换</span>
        </div>
        <button
          type="button"
          class="drop-zone-clear"
          title="清除图片"
          @click.stop="clearImage"
        ><X :size="14" /></button>
      </template>
      <template v-else>
        <span class="drop-zone-icon"><Upload :size="24" /></span>
        <span class="drop-zone-text">点击选择或拖拽图片</span>
      </template>
    </div>
  </div>
</template>

<style scoped>
.param-field { display: flex; flex-direction: column; gap: 6px; }
.param-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text-tertiary);
  display: flex;
  align-items: center;
  gap: 6px;
}
.param-hint { color: var(--color-primary-400); cursor: help; font-size: 12px; }

.image-drop-zone {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 64px;
  padding: 10px 14px;
  border: 2px dashed rgba(102, 126, 234, 0.35);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.15);
  cursor: pointer;
  transition: all 0.2s;
  position: relative;
}
.image-drop-zone:hover {
  border-color: rgba(102, 126, 234, 0.6);
  background: rgba(102, 126, 234, 0.06);
}
.image-drop-zone.drag-over {
  border-color: #667eea;
  border-style: solid;
  background: rgba(102, 126, 234, 0.12);
}
.image-drop-zone.has-image {
  border-style: solid;
  border-color: rgba(102, 126, 234, 0.25);
  padding: 6px 10px;
}
.drop-zone-icon { font-size: 22px; flex-shrink: 0; }
.drop-zone-text { font-size: 12px; color: #888; }
.drop-zone-thumb {
  width: 52px;
  height: 52px;
  object-fit: cover;
  border-radius: 6px;
  flex-shrink: 0;
  border: 1px solid rgba(255, 255, 255, 0.1);
}
.drop-zone-file-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.file-name {
  font-size: 12px;
  color: var(--color-brand-primary);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-hint { font-size: 11px; color: #666; }
.drop-zone-clear {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  padding: 0;
  background: rgba(255, 0, 0, 0.6);
  border: none;
  border-radius: 50%;
  color: #fff;
  font-size: 11px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.15s;
  z-index: 2;
}
.image-drop-zone:hover .drop-zone-clear { opacity: 1; }
.drop-zone-clear:hover { background: rgba(255, 0, 0, 0.85); }
</style>
