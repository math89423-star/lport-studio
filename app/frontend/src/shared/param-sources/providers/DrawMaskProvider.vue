<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { API_BASE } from '@/utils/request'
import MaskEditor from '@/shared/components/MaskEditor.vue'
import type { ProviderProps } from '../types'

const props = defineProps<ProviderProps>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | null): void
}>()

// ── Modal state ──
const showModal = ref(false)
const maskEditorRef = ref<InstanceType<typeof MaskEditor> | null>(null)

// ── Upload state ──
const saving = ref(false)
const error = ref<string | null>(null)

// ── Source image resolution ──
function resolveImageUrl(raw: string | null): string | null {
  if (!raw) return null

  // Already a loadable URL
  if (raw.startsWith('data:image/')) return raw
  if (/^https?:\/\//i.test(raw)) return raw
  if (raw.startsWith('/api/')) return `${API_BASE}${raw}`
  if (raw.startsWith('/')) return raw

  // Windows path or local file — try to extract filename and build URL
  const name = raw.split(/[\\/]/).pop()
  if (name && /\.(png|jpg|jpeg|webp|gif|bmp)$/i.test(name)) {
    return `${API_BASE}/api/generate/image/${name}`
  }

  return null
}

const sourceUrl = computed(() => resolveImageUrl(props.context.sourceImage))

// ── Current mask display ──
const currentMaskUrl = computed(() => {
  const v = props.modelValue
  if (!v) return null
  if (typeof v === 'string') {
    if (v.startsWith('data:image/')) return v
    if (/^https?:\/\//i.test(v)) return v
    if (v.startsWith('/')) return v
    // Try as upload filename
    const name = v.split(/[\\/]/).pop()
    if (name) return `${API_BASE}/api/generate/image/${name}`
  }
  if (v !== null && typeof v === 'object' && 'url' in v && (v as Record<string, unknown>).url) return (v as Record<string, unknown>).url as string
  return null
})

// ── Actions ──
function openEditor() {
  showModal.value = true
  error.value = null
}

function closeEditor() {
  showModal.value = false
}

async function handleSave() {
  if (!maskEditorRef.value) return
  saving.value = true
  error.value = null

  try {
    const blob = await maskEditorRef.value.getMaskBlob()
    if (!blob) {
      error.value = 'mask 为空'
      return
    }

    const fd = new FormData()
    fd.append('file', blob, 'mask.png')
    const res = await fetch(`${API_BASE}/api/pipeline/upload`, { method: 'POST', body: fd })
    if (!res.ok) throw new Error(`upload failed: ${res.status}`)
    const json = await res.json()
    if (!json?.success || !json?.data?.url) throw new Error(json?.error || 'invalid response')

    emit('update:modelValue', json.data.url as string)
    showModal.value = false
  } catch (e: any) {
    error.value = e?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

function clearMask() {
  emit('update:modelValue', null)
  error.value = null
}
</script>

<template>
  <div class="draw-mask-provider">
    <!-- Thumbnail + actions -->
    <div class="dm-thumb-row">
      <div v-if="currentMaskUrl" class="dm-thumb">
        <img :src="currentMaskUrl" alt="mask preview" @error="(e) => { (e.target as HTMLImageElement).style.display = 'none' }" />
      </div>
      <div v-else class="dm-empty-thumb">
        <span class="dm-empty-icon">🎭</span>
        <span class="dm-empty-label">无遮罩</span>
      </div>

      <div class="dm-actions">
        <button
          class="dm-btn dm-btn-edit"
          :disabled="disabled"
          :title="sourceUrl ? '编辑遮罩' : '盲绘遮罩（无原图参照）'"
          @click="openEditor"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m9.06 11.9 8.07-8.06a2.85 2.85 0 1 1 4.03 4.03l-8.06 8.08"/><path d="M14.5 14.5 6.31 20.14a3.1 3.1 0 0 1-4.52-4.52L9.5 9.5"/></svg>
          <span>编辑</span>
        </button>
        <button
          v-if="currentMaskUrl && !disabled"
          class="dm-btn dm-btn-clear"
          title="清除手绘遮罩"
          @click="clearMask"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/></svg>
          <span>清除</span>
        </button>
      </div>
    </div>

    <div v-if="error" class="dm-error">{{ error }}</div>

    <!-- Fullscreen Modal -->
    <Teleport to="body">
      <div v-if="showModal" class="dm-modal-backdrop" @click.self="closeEditor">
        <div class="dm-modal">
          <div class="dm-modal-header">
            <h3 class="dm-modal-title">手绘遮罩</h3>
            <div class="dm-modal-header-actions">
              <span v-if="!sourceUrl" class="dm-no-source-warn">⚠️ 无原图参照</span>
              <button class="dm-btn dm-btn-save" :disabled="saving" @click="handleSave">
                {{ saving ? '保存中...' : '保存遮罩' }}
              </button>
              <button class="dm-btn dm-btn-close" @click="closeEditor">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>
              </button>
            </div>
          </div>

          <div class="dm-modal-body">
            <MaskEditor
              v-if="showModal"
              ref="maskEditorRef"
              :source-image="sourceUrl"
              :initial-mask="currentMaskUrl"
              :disabled="saving"
            />
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.draw-mask-provider {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

/* ── Thumbnail row ── */
.dm-thumb-row {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.dm-thumb {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid var(--color-border-subtle);
  background: var(--color-surface-muted);
}

.dm-thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.dm-empty-thumb {
  width: 72px;
  height: 72px;
  flex-shrink: 0;
  border-radius: 6px;
  border: 1px dashed var(--color-border-subtle);
  background: var(--color-surface-muted);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
}

.dm-empty-icon {
  font-size: 18px;
  opacity: 0.5;
}

.dm-empty-label {
  font-size: 9px;
  color: var(--color-text-muted);
}

/* ── Buttons ── */
.dm-actions {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.dm-btn {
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
}

.dm-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.dm-btn-edit {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.dm-btn-edit:hover:not(:disabled) {
  background: var(--color-brand-primary-soft);
  filter: brightness(0.9);
}

.dm-btn-clear {
  background: transparent;
  border-color: var(--color-status-error-border);
  color: var(--color-status-error);
}

.dm-btn-clear:hover:not(:disabled) {
  background: var(--color-status-error-soft);
}

.dm-error {
  font-size: 10px;
  color: var(--color-status-error);
}

/* ── Modal ── */
.dm-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}

.dm-modal {
  width: 100%;
  max-width: 1500px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  background: var(--color-bg-panel);
  border: 1px solid var(--color-border-subtle);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: var(--shadow-xl);
}

.dm-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-surface-card);
}

.dm-modal-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-heading);
  margin: 0;
}

.dm-modal-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.dm-no-source-warn {
  font-size: 11px;
  color: var(--color-warning);
}

.dm-btn-save {
  background: var(--color-brand-primary);
  border-color: var(--color-brand-primary);
  color: var(--color-text-on-brand);
  padding: 6px 14px;
}

.dm-btn-save:hover:not(:disabled) {
  filter: brightness(1.1);
}

.dm-btn-save:disabled {
  opacity: 0.6;
}

.dm-btn-close {
  background: transparent;
  color: var(--color-text-muted);
  padding: 4px;
}

.dm-btn-close:hover {
  color: var(--color-text-heading);
  background: var(--color-interact-hover);
}

.dm-modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
}
</style>
