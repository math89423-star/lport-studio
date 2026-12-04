<!-- frontend/src/features/creative/components/param-fields/ImageArrayParam.vue -->
<script setup lang="ts">
import { ref, computed } from 'vue'
import { X, Plus } from 'lucide-vue-next'
import type { TemplateParam } from '@/features/creative/types'

interface Props {
  param: TemplateParam
  value: any
}

const props = defineProps<Props>()
const emit = defineEmits<{
  update: [key: string, value: any]
  'insert-reference': [key: string, snippet: string]
}>()

const multiFileInputRef = ref<HTMLInputElement | null>(null)
const isDragOver = ref(false)

interface ReferenceImageItem { data: string; name: string }

const imageList = computed<ReferenceImageItem[]>(() => {
  if (!Array.isArray(props.value)) return []
  return props.value.reduce<ReferenceImageItem[]>((acc, item) => {
    if (typeof item === 'string' && item) {
      acc.push({ data: item, name: '' })
    } else if (item && typeof item === 'object' && typeof item.data === 'string' && item.data) {
      acc.push({ data: item.data, name: typeof item.name === 'string' ? item.name : '' })
    }
    return acc
  }, [])
})

const maxImages = computed<number>(() => {
  const m = (props.param as any).max
  return typeof m === 'number' && m > 0 ? m : 16
})

const minImages = computed<number>(() => {
  const m = (props.param as any).min
  return typeof m === 'number' && m > 0 ? m : ((props.param as any).required ? 1 : 0)
})

const canAddMoreImages = computed(() => imageList.value.length < maxImages.value)
const isArrayCountValid = computed(
  () => imageList.value.length >= minImages.value && imageList.value.length <= maxImages.value
)

function onInput(v: any) {
  emit('update', props.param.key, v)
}

function triggerMultiFileInput() {
  multiFileInputRef.value?.click()
}

function readFilesAsDataURL(files: FileList | File[]): Promise<ReferenceImageItem[]> {
  const list = Array.from(files).filter(f => f.type.startsWith('image/'))
  return Promise.all(
    list.map(f => new Promise<ReferenceImageItem>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = e => {
        const dot = f.name.lastIndexOf('.')
        const baseName = dot > 0 ? f.name.slice(0, dot) : f.name
        resolve({ data: e.target?.result as string, name: baseName })
      }
      reader.onerror = reject
      reader.readAsDataURL(f)
    }))
  )
}

function appendToArray(newItems: ReferenceImageItem[]) {
  const remaining = Math.max(0, maxImages.value - imageList.value.length)
  onInput([...imageList.value, ...newItems.slice(0, remaining)])
}

function removeArrayImage(idx: number) {
  const nextList = imageList.value.slice()
  nextList.splice(idx, 1)
  onInput(nextList)
}

function updateArrayName(idx: number, name: string) {
  const nextList = imageList.value.slice()
  if (!nextList[idx]) return
  nextList[idx] = { ...nextList[idx], name }
  onInput(nextList)
}

function insertReference(idx: number) {
  const item = imageList.value[idx]
  if (!item) return
  const label = item.name?.trim() || `图${idx + 1}`
  const snippet = item.name?.trim() ? `[图${idx + 1}: ${label}]` : `[图${idx + 1}]`
  emit('insert-reference', props.param.key, snippet)
}

async function handleMultiImageUpload(event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.files?.length) return
  const items = await readFilesAsDataURL(input.files)
  appendToArray(items)
  input.value = ''
}

async function handleMultiImageDrop(event: DragEvent) {
  isDragOver.value = false
  const files = event.dataTransfer?.files
  if (!files?.length) return
  const items = await readFilesAsDataURL(files)
  appendToArray(items)
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <div class="image-array-zone">
      <div class="image-array-grid">
        <div
          v-for="(item, idx) in imageList"
          :key="idx"
          class="image-array-item"
        >
          <img class="array-thumb" :src="item.data" :alt="item.name || `${param.label} ${idx + 1}`" />
          <button
            type="button"
            class="array-remove"
            title="移除"
            @click.stop="removeArrayImage(idx)"
          ><X :size="12" /></button>
          <span class="array-index">#{{ idx + 1 }}</span>
          <div class="array-label-row" @click.stop>
            <input
              type="text"
              class="array-label-input"
              :value="item.name"
              :placeholder="`图${idx + 1}`"
              @input="updateArrayName(idx, ($event.target as HTMLInputElement).value)"
            />
            <button
              type="button"
              class="array-insert-btn"
              title="把 [图N: 名字] 插入到下方的图像描述"
              @click.stop="insertReference(idx)"
            >⤵</button>
          </div>
        </div>
        <div
          v-if="canAddMoreImages"
          class="image-array-add"
          :class="{ 'drag-over': isDragOver }"
          @click="triggerMultiFileInput"
          @dragover.prevent="isDragOver = true"
          @dragleave="isDragOver = false"
          @drop.prevent="handleMultiImageDrop"
        >
          <input
            ref="multiFileInputRef"
            type="file"
            accept="image/*"
            multiple
            style="display:none"
            @change="handleMultiImageUpload"
          />
          <span class="drop-zone-icon"><Plus :size="20" /></span>
          <span class="drop-zone-text">添加图片</span>
        </div>
      </div>
      <div class="image-array-hint">
        <span class="array-counter" :class="{ 'count-invalid': !isArrayCountValid }">
          已选 {{ imageList.length }} / {{ maxImages }} 张
          <template v-if="minImages > 0"> · 至少 {{ minImages }} 张</template>
        </span>
      </div>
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

.image-array-zone {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.image-array-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(92px, 1fr));
  gap: 8px;
}
.image-array-item {
  position: relative;
  aspect-ratio: 3 / 4;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(102, 126, 234, 0.35);
  background: rgba(0, 0, 0, 0.3);
  display: flex;
  flex-direction: column;
}
.array-thumb {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.array-label-row {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 3px 4px;
  background: rgba(0, 0, 0, 0.55);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}
.array-label-input {
  flex: 1;
  min-width: 0;
  padding: 2px 4px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 3px;
  color: #fff;
  font-size: 11px;
  line-height: 1.3;
  outline: none;
  transition: border-color 0.15s;
}
.array-label-input:focus {
  border-color: var(--color-brand-primary);
}
.array-label-input::placeholder {
  color: #666;
}
.array-insert-btn {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  padding: 0;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 4px;
  color: var(--color-brand-primary);
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
  transition: all 0.12s;
}
.array-insert-btn:hover {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-brand-primary);
}
.array-insert-btn:active {
  transform: scale(0.9);
  background: var(--color-brand-primary);
}
.array-index {
  position: absolute;
  top: 3px;
  left: 4px;
  font-size: 10px;
  color: #fff;
  background: rgba(0, 0, 0, 0.6);
  padding: 1px 5px;
  border-radius: 3px;
  line-height: 1.3;
  pointer-events: none;
}
.array-remove {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 20px;
  height: 20px;
  padding: 0;
  background: rgba(255, 0, 0, 0.65);
  border: none;
  border-radius: 50%;
  color: #fff;
  font-size: 11px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s;
}
.image-array-item:hover .array-remove { opacity: 1; }
.array-remove:hover { background: rgba(255, 0, 0, 0.85); }

.image-array-add {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  aspect-ratio: 1;
  border: 2px dashed rgba(102, 126, 234, 0.35);
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.15);
  color: #888;
  cursor: pointer;
  transition: all 0.2s;
}
.image-array-add:hover {
  border-color: rgba(102, 126, 234, 0.6);
  background: rgba(102, 126, 234, 0.06);
  color: #aaa;
}
.image-array-add.drag-over {
  border-color: #667eea;
  border-style: solid;
  background: rgba(102, 126, 234, 0.12);
}
.drop-zone-icon { font-size: 22px; }
.drop-zone-text { font-size: 11px; }
.image-array-hint {
  font-size: 11px;
  color: #666;
  text-align: right;
}
.array-counter.count-invalid { color: #f87171; }
</style>
