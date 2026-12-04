<script setup lang="ts">
import { ref, computed } from 'vue'
import { API_BASE } from '@/utils/request'
import type { ProviderProps } from '../types'

const props = defineProps<ProviderProps>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void
}>()

const uploading = ref(false)
const error = ref<string | null>(null)

const displayValue = computed(() => {
  const v = props.modelValue
  if (!v) return null
  if (typeof v === 'string') {
    // Show just the filename, not the full URL path
    const name = v.split(/[\\/]/).pop()
    return name || v
  }
  if (v !== null && typeof v === 'object' && 'path' in v && (v as Record<string, unknown>).path) return String((v as Record<string, unknown>).path).split(/[\\/]/).pop() || String((v as Record<string, unknown>).path)
  return null
})

const previewUrl = computed(() => {
  const v = props.modelValue
  if (!v) return null
  // Object with url field
  if (v !== null && typeof v === 'object' && 'url' in v && (v as Record<string, unknown>).url) return (v as Record<string, unknown>).url as string
  // String path — resolve to displayable URL (data URL, HTTP, local path, or upload filename)
  if (typeof v === 'string') {
    if (v.startsWith('data:image/')) return v
    if (/^https?:\/\//i.test(v)) return v
    if (v.startsWith('/')) return v
    const name = v.split(/[\\/]/).pop()
    if (name) return API_BASE + '/api/generate/image/' + name
  }
  return null
})

async function onFilePick(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return
  uploading.value = true
  error.value = null
  try {
    const fd = new FormData()
    fd.append('file', file)
    const res = await fetch(`${API_BASE}/api/pipeline/upload`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error(`upload failed: ${res.status}`)
    const json = await res.json()
    if (!json?.success || !json?.data?.url) throw new Error(json?.error || 'invalid response')
    emit('update:modelValue', json.data.url as string)
  } catch (e: any) {
    error.value = e?.message || '上传失败'
  } finally {
    uploading.value = false
    target.value = ''
  }
}

function clear() {
  emit('update:modelValue', null)
  error.value = null
}
</script>

<template>
  <div class="upload-mask-provider">
    <label class="upload-area" :class="{ 'has-value': !!displayValue, disabled }">
      <input
        type="file"
        accept="image/*"
        :disabled="disabled || uploading"
        class="hidden-input"
        @change="onFilePick"
      />
      <template v-if="displayValue">
        <div class="preview-row">
          <img v-if="previewUrl" :src="previewUrl" alt="mask preview" class="mask-preview" />
          <span v-else class="file-path">{{ displayValue }}</span>
        </div>
      </template>
      <div v-else class="placeholder">
        <span class="upload-icon">📁</span>
        <span>{{ uploading ? '上传中...' : '点击上传 mask 图片' }}</span>
      </div>
    </label>
    <div v-if="displayValue && !disabled" class="actions">
      <button class="clear-btn" title="清除已上传的遮罩" @click="clear">移除</button>
    </div>
    <div v-if="error" class="error-msg">{{ error }}</div>
  </div>
</template>

<style scoped>
.upload-mask-provider {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.upload-area {
  display: block;
  cursor: pointer;
  border: 1px dashed var(--color-border-default);
  border-radius: 6px;
  background: var(--color-surface-card);
  transition: all 0.15s;
  overflow: hidden;
}

.upload-area:hover:not(.disabled) {
  border-color: var(--color-primary-border);
  background: var(--color-brand-primary-soft);
}

.upload-area.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.hidden-input {
  display: none;
}

.placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 20px;
  color: var(--color-text-muted);
  font-size: 11px;
}

.upload-icon {
  font-size: 22px;
}

.preview-row {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px;
}

.mask-preview {
  max-width: 100%;
  max-height: 120px;
  object-fit: contain;
  background: var(--color-surface-muted);
  border-radius: 4px;
}

.file-path {
  font-size: 11px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--color-brand-primary);
  word-break: break-all;
  padding: 8px;
}

.actions {
  display: flex;
  justify-content: flex-end;
}

.clear-btn {
  background: transparent;
  border: 1px solid var(--color-status-error-border);
  color: var(--color-status-error);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 10px;
  cursor: pointer;
  transition: all 0.15s;
}

.clear-btn:hover {
  background: var(--color-status-error-soft);
}

.error-msg {
  font-size: 10px;
  color: var(--color-status-error);
}
</style>
