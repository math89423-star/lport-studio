<script setup lang="ts">
import { ref, computed } from 'vue'
import { post, API_BASE } from '@/utils/request'
import type { ProviderProps } from '../types'

const props = defineProps<ProviderProps>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void
}>()

const prompt = ref('')
const generating = ref(false)
const error = ref<string | null>(null)
const generatedData = ref<{ path: string; url: string } | null>(null)

function resolveUrl(raw: string | null): string | null {
  if (!raw) return null
  if (raw.startsWith('data:image/')) return raw
  if (/^https?:\/\//i.test(raw)) return raw
  if (raw.startsWith('/api/')) return `${API_BASE}${raw}`
  if (raw.startsWith('/')) return raw
  return null
}

const sourceUrl = computed(() => resolveUrl(props.context.sourceImage))

const currentMaskUrl = computed(() => {
  const v = props.modelValue
  if (!v) return null
  if (typeof v === 'string') {
    if (v.startsWith('data:image/')) return v
    if (/^https?:\/\//i.test(v)) return v
    if (v.startsWith('/')) return v
    const name = v.split(/[\\/]/).pop()
    if (name) return `${API_BASE}/api/generate/image/${name}`
  }
  return null
})

const previewUrl = computed(() => {
  if (generatedData.value) return resolveUrl(generatedData.value.url)
  return null
})

async function generate() {
  if (!prompt.value.trim()) return
  generating.value = true
  error.value = null
  generatedData.value = null

  try {
    const json = await post<any>('/api/mask/generate', {
      source_image: props.context.sourceImage,
      prompt: prompt.value.trim(),
    })
    if (!json.success) throw new Error(json.error || '生成失败')
    generatedData.value = json.data
  } catch (e: any) {
    error.value = e?.message || '生成失败'
  } finally {
    generating.value = false
  }
}

function save() {
  if (!generatedData.value) return
  emit('update:modelValue', generatedData.value.path)
  generatedData.value = null
  prompt.value = ''
  error.value = null
}

function clearValue() {
  emit('update:modelValue', null)
  generatedData.value = null
  prompt.value = ''
  error.value = null
}
</script>

<template>
  <div class="ai-generate-mask-provider">
    <!-- Has saved value -->
    <template v-if="currentMaskUrl && !generatedData">
      <div class="ag-thumb-row">
        <div class="ag-thumb">
          <img
            :src="currentMaskUrl"
            alt="mask preview"
            @error="(e) => { (e.target as HTMLImageElement).style.display = 'none' }"
          />
        </div>
        <div class="ag-actions">
          <button
            class="ag-btn ag-btn-regenerate"
            :disabled="disabled || !sourceUrl"
            @click="generatedData = null"
          >
            重新生成
          </button>
          <button
            v-if="!disabled"
            class="ag-btn ag-btn-clear"
            @click="clearValue"
          >
            移除
          </button>
        </div>
      </div>
    </template>

    <!-- Generating state -->
    <template v-else-if="generating">
      <div class="ag-generating">
        <span class="ag-spinner" />
        <span class="ag-generating-text">AI 正在分析图片...</span>
      </div>
    </template>

    <!-- Generated preview (not yet saved) -->
    <template v-else-if="previewUrl">
      <div class="ag-thumb-row">
        <div class="ag-thumb">
          <img :src="previewUrl" alt="generated mask preview" />
        </div>
        <div class="ag-actions">
          <button class="ag-btn ag-btn-save" :disabled="disabled" @click="save">
            保存遮罩
          </button>
          <button class="ag-btn ag-btn-clear" @click="generatedData = null; prompt = ''">
            丢弃
          </button>
        </div>
      </div>
    </template>

    <!-- Input form -->
    <template v-else>
      <div v-if="!sourceUrl" class="ag-no-source">
        需要原图才能AI生成遮罩
      </div>

      <div v-else class="ag-input-row">
        <input
          v-model="prompt"
          type="text"
          class="ag-prompt-input"
          :disabled="disabled"
          placeholder="描述要遮罩的区域，例如：面部区域"
          @keydown.enter="generate"
        />
        <button
          class="ag-btn ag-btn-generate"
          :disabled="disabled || !prompt.trim()"
          @click="generate"
        >
          生成遮罩
        </button>
      </div>
    </template>

    <div v-if="error" class="ag-error">{{ error }}</div>
  </div>
</template>

<style scoped>
.ai-generate-mask-provider {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

/* Input row */
.ag-input-row {
  display: flex;
  gap: 6px;
}

.ag-prompt-input {
  flex: 1;
  background: rgba(0, 0, 0, 0.5);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  color: #e5e7eb;
  font-size: 11px;
  padding: 6px 8px;
  transition: all 0.15s;
  font-family: 'Inter', sans-serif;
}

.ag-prompt-input:focus {
  outline: none;
  border-color: rgba(168, 85, 247, 0.5);
  box-shadow: 0 0 0 2px rgba(168, 85, 247, 0.15);
}

.ag-prompt-input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* Thumbnail row */
.ag-thumb-row {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.ag-thumb {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(0, 0, 0, 0.4);
}

.ag-thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.ag-actions {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

/* Buttons */
.ag-btn {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid transparent;
  white-space: nowrap;
}

.ag-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.ag-btn-generate {
  background: rgba(168, 85, 247, 0.15);
  border-color: rgba(168, 85, 247, 0.3);
  color: #a855f7;
  flex-shrink: 0;
}

.ag-btn-generate:hover:not(:disabled) {
  background: rgba(168, 85, 247, 0.25);
}

.ag-btn-save {
  background: #a855f7;
  border-color: #a855f7;
  color: #fff;
}

.ag-btn-save:hover:not(:disabled) {
  background: #9333ea;
}

.ag-btn-regenerate {
  background: rgba(168, 85, 247, 0.1);
  border-color: rgba(168, 85, 247, 0.25);
  color: #a855f7;
}

.ag-btn-regenerate:hover:not(:disabled) {
  background: rgba(168, 85, 247, 0.2);
}

.ag-btn-clear {
  background: transparent;
  border-color: rgba(239, 68, 68, 0.25);
  color: #ef4444;
}

.ag-btn-clear:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.1);
}

/* Generating spinner */
.ag-generating {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
}

.ag-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgba(168, 85, 247, 0.2);
  border-top-color: #a855f7;
  border-radius: 50%;
  animation: ag-spin 0.6s linear infinite;
}

@keyframes ag-spin {
  to { transform: rotate(360deg); }
}

.ag-generating-text {
  font-size: 11px;
  color: #a855f7;
}

.ag-no-source {
  font-size: 11px;
  color: #6b7280;
  padding: 8px 0;
  text-align: center;
}

.ag-error {
  font-size: 10px;
  color: #ef4444;
}
</style>
