<!-- features/creative/components/CloudParamPanel.vue -->
<!-- 云端图像引擎专用参数面板 — 动态消费 exposed_params -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Cloud, Loader, Rocket } from 'lucide-vue-next'
import { resolveIcon } from '@/composables/useIcon'
import { useNotify } from '@/composables/useNotify'
import ParamField from './ParamField.vue'
import PresetSelector from '@/shared/presets/PresetSelector.vue'
import PresetSaveDialog from '@/shared/presets/PresetSaveDialog.vue'
import PresetManageDialog from '@/shared/presets/PresetManageDialog.vue'
import { useParamPresets } from '@/shared/presets/useParamPresets'
import type { TemplateParam } from '../composables/useTemplateLoader'

const notify = useNotify()

interface Template {
  id: string
  name: string
  description?: string
  icon?: string
  target_engine?: string
  task_type?: string
  exposed_params?: TemplateParam[]
  param_schemas?: any[]
}

const props = defineProps<{
  template: Template
  modelValue: Record<string, any>
  generating: boolean
  submitting?: boolean
  taskName?: string
  hideHeader?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', v: Record<string, any>): void
  (e: 'update:taskName', v: string): void
  (e: 'generate'): void
}>()

function onTaskNameInput(e: Event) {
  emit('update:taskName', (e.target as HTMLInputElement).value)
}

// ---- 预设管理 ----
const paramSchemaId = computed(() => {
  const defaultSchema = props.template.param_schemas?.find((s: any) => s.is_default)
  return defaultSchema?.id || ''
})

const showSaveDialog = ref(false)
const showManageDialog = ref(false)

const {
  presets,
  loading: presetsLoading,
  selectedPresetId,
  loadPresets,
  savePreset,
  deletePreset,
  setDefault,
  exportPreset,
  importPreset
} = useParamPresets(paramSchemaId.value, props.template.id)

// 监听模板变化，加载预设
watch([() => paramSchemaId.value, () => props.template.id], ([schemaId]) => {
  loadPresets(schemaId || undefined)
}, { immediate: true })

function handleSelectPreset(presetId: string) {
  const preset = presets.value.find(p => p.id === presetId)
  if (preset) {
    emit('update:modelValue', { ...preset.params_data })
    selectedPresetId.value = presetId
  }
}

async function handleSavePreset(data: any) {
  if (!props.modelValue) return
  try {
    await savePreset(data.name, props.modelValue, {
      description: data.description,
      tags: data.tags,
      thumbnailUrl: data.thumbnailUrl,
      isDefault: data.isDefault
    })
    showSaveDialog.value = false
  } catch (e) {
    console.error('保存预设失败:', e)
  }
}

// 没有 exposed_params 时回退到硬编码文生图参数（兼容旧模板）
const FALLBACK_TXT2IMG_PARAMS: TemplateParam[] = [
  { key: 'prompt', label: '图像描述', type: 'textarea', default: '', inject: [] },
  { key: 'size', label: '图片尺寸', type: 'select', default: '1024x1024', inject: [],
    options: ['1024x1024', '1536x1024', '1024x1536', '2048x2048', '2048x1152', '3840x2160', '2160x3840', 'auto'] },
  { key: 'quality', label: '画质', type: 'select', default: 'medium', inject: [], options: ['low', 'medium', 'high', 'auto'] },
  { key: 'format', label: '格式', type: 'select', default: 'png', inject: [], options: ['png', 'jpeg', 'webp'] },
  { key: 'n', label: '生成数量', type: 'number', default: 1, inject: [], min: 1, max: 10, step: 1 },
]

function isParamVisible(p: TemplateParam): boolean {
  const cond = (p as any).visible_when as { key: string; contains: string } | undefined
  if (!cond) return true
  const v = (props.modelValue as any)?.[cond.key]
  if (v === undefined || v === null || v === '') return true
  const s = Array.isArray(v) ? v.join(' ') : String(v)
  return s.toLowerCase().includes(String(cond.contains).toLowerCase())
}

const visibleParams = computed<TemplateParam[]>(() => {
  const raw = props.template.exposed_params
  if (!raw || raw.length === 0) return FALLBACK_TXT2IMG_PARAMS
  return raw
    .filter(p => !(p as any).hidden && isParamVisible(p))
    .slice()
    .sort((a, b) => (a.display_order ?? 999999) - (b.display_order ?? 999999))
})

// 条件隐藏的参数若残留旧值则清空，避免误发（如 V5 + 参考图会被后端拒绝）
watch(visibleParams, (list) => {
  const keys = new Set(list.map(p => p.key))
  let changed = false
  const next = { ...props.modelValue }
  for (const k of Object.keys(next)) {
    if (keys.has(k)) continue
    const spec = (props.template.exposed_params || []).find(p => p.key === k)
    if (!(spec as any)?.visible_when) continue
    const v = (next as any)[k]
    const empty = Array.isArray(v) ? v.length === 0 : v === '' || v == null
    if (!empty) {
      delete (next as any)[k]
      changed = true
    }
  }
  if (changed) emit('update:modelValue', next)
})

const isImg2Img = computed(() => props.template.task_type === 'img2img' || props.template.task_type === 'inpaint')

// 模板图标：始终有兜底 (resolveIcon 可能对未知名字返回 null)
const templateIcon = computed(() => resolveIcon(props.template.icon || '') || Cloud)

// 校验：img2img 必须至少一张垫图（reference_images 或 input_image 任一）
function hasImageValue(v: any): boolean {
  if (typeof v === 'string') return !!v
  if (Array.isArray(v)) return v.some((item: any) => {
    if (typeof item === 'string') return !!item
    return item && typeof item === 'object' && typeof item.data === 'string' && !!item.data
  })
  return false
}

const referenceImagesError = computed<string | null>(() => {
  if (!isImg2Img.value) return null
  if (hasImageValue(props.modelValue.reference_images)) return null
  if (hasImageValue(props.modelValue.input_image)) return null
  return '请至少上传 1 张参考图片'
})

function updateValue(key: string, value: any) {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

function handleInsertReference(_key: string, snippet: string) {
  const current = typeof props.modelValue.prompt === 'string' ? props.modelValue.prompt : ''
  const sep = current && !/\s$/.test(current) ? ' ' : ''
  emit('update:modelValue', { ...props.modelValue, prompt: current + sep + snippet })
}

function handleGenerate() {
  const promptParam = visibleParams.value.find(p => p.key === 'prompt')
  if (promptParam && !String(props.modelValue.prompt || '').trim()) {
    notify.warning('请填写图像描述 (prompt)')
    return
  }
  if (referenceImagesError.value) {
    notify.warning(referenceImagesError.value)
    return
  }
  emit('generate')
}
</script>

<template>
  <div class="cloud-param-panel">
    <div v-if="!hideHeader" class="panel-header">
      <div class="header-info">
        <span class="template-icon"><component :is="templateIcon" :size="20" /></span>
        <div class="template-meta">
          <h3 class="template-name">{{ template.name }}</h3>
          <p class="template-desc">{{ template.description || '云端 AI 图像生成' }}</p>
        </div>
      </div>
      <div class="cloud-badge">
        <component :is="resolveIcon('Cloud')" :size="14" class="cloud-badge-icon" /> {{ isImg2Img ? '图生图' : '云端' }}
      </div>
    </div>

    <!-- 预设快速切换 -->
    <div class="preset-section">
      <PresetSelector
        :presets="presets"
        :selected-id="selectedPresetId"
        :loading="presetsLoading"
        @select="handleSelectPreset"
        @save="showSaveDialog = true"
        @manage="showManageDialog = true"
      />
    </div>

    <div class="params-form">
      <ParamField
        v-for="param in visibleParams"
        :key="param.key"
        :param="param"
        :value="modelValue[param.key]"
        :sibling-values="modelValue"
        @update="updateValue"
        @insert-reference="handleInsertReference"
      />
      <div v-if="referenceImagesError" class="validation-error">
        {{ referenceImagesError }}
      </div>
    </div>

    <div class="action-bar">
      <div class="task-name-row">
        <component :is="resolveIcon('FileText')" :size="14" class="name-input-icon" />
        <input
          type="text"
          class="task-name-input"
          :value="taskName"
          @input="onTaskNameInput"
          placeholder="任务名称"
          maxlength="60"
        />
      </div>
      <button class="generate-btn" :disabled="submitting" @click="handleGenerate">
        <span v-if="submitting" class="btn-content">
          <component :is="Loader" :size="18" class="spinner-icon btn-icon" />
          <span class="btn-label">提交中...</span>
        </span>
        <span v-else class="btn-content">
          <component :is="Rocket" :size="18" class="btn-icon" />
          <span class="btn-label">开始生成</span>
        </span>
      </button>
    </div>

    <!-- 预设保存对话框 -->
    <PresetSaveDialog
      v-if="showSaveDialog"
      :visible="showSaveDialog"
      :current-params="modelValue"
      @close="showSaveDialog = false"
      @save="handleSavePreset"
    />

    <!-- 预设管理对话框 -->
    <PresetManageDialog
      v-if="showManageDialog"
      :visible="showManageDialog"
      :presets="presets"
      @close="showManageDialog = false"
      @delete="deletePreset"
      @set-default="setDefault"
      @export="exportPreset"
      @import="importPreset"
    />
  </div>
</template>

<style scoped>
/* ============================================================
   CloudParamPanel — 云端参数面板
   视觉升级: 玻璃质感 + 光晕 + 紫色云端标识
   ============================================================ */

.cloud-param-panel {
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 20px;
  min-height: 100%;
  background: linear-gradient(170deg, var(--color-bg-glass) 0%, var(--color-bg-primary) 50%, var(--color-bg-secondary) 100%);
  position: relative;
}
/* 背景微光晕 — 紫色调 (云端) */
.cloud-param-panel::before {
  content: '';
  position: absolute; top: 0; left: 0; right: 0; bottom: 0;
  background:
    radial-gradient(ellipse at 50% 0%, var(--color-status-purple-soft) 0%, transparent 50%),
    radial-gradient(ellipse at 50% 100%, var(--color-brand-primary-soft) 0%, transparent 40%);
  pointer-events: none; z-index: 0;
}
.cloud-param-panel > * { position: relative; z-index: 1; }

/* ── Header ── */
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  padding: 0 0 16px 0;
  border-bottom: 1px solid transparent;
  border-image: linear-gradient(90deg, transparent 0%, var(--color-status-purple-soft) 30%, var(--color-status-purple-soft) 70%, transparent 100%) 1;
}

.header-info {
  display: flex;
  gap: 12px;
  align-items: center;
}

.template-icon {
  display: flex; align-items: center; justify-content: center;
  width: 40px; height: 40px;
  background: var(--color-status-purple-soft);
  border-radius: 10px; color: var(--color-status-purple);
  flex-shrink: 0;
}

.template-name {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--color-text-heading);
  line-height: 1.2;
}

.template-desc {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--color-text-muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 280px;
}

/* 云端徽标 — 紫色系，Dark/Light 双主题适配 */
.cloud-badge {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 5px 14px;
  font-size: 12px; font-weight: 600;
  color: var(--color-status-purple);
  background: var(--color-status-purple-soft);
  border: 1px solid var(--color-status-purple-border);
  border-radius: 100px;
  white-space: nowrap;
  transition: box-shadow 0.25s;
}
.cloud-badge:hover {
  box-shadow: 0 0 16px -4px var(--color-status-purple-soft);
}

/* ── 预设选择器 ── */
.preset-section {
  padding: 10px 14px;
  margin: 0;
  background: linear-gradient(135deg, var(--color-status-purple-soft), var(--color-surface-card-alt));
  border: 1px solid var(--color-status-purple-border);
  border-radius: 10px;
  display: flex; align-items: center;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.preset-section:hover {
  border-color: var(--color-status-purple);
  box-shadow: 0 0 0 1px var(--color-status-purple-soft);
}

/* ── 参数表单 ── */
.params-form {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow-y: auto;
  padding-right: 4px;
}
.params-form::-webkit-scrollbar { width: 4px; }
.params-form::-webkit-scrollbar-track { background: transparent; }
.params-form::-webkit-scrollbar-thumb { background: var(--color-widget-scrollbar-thumb); border-radius: 10px; }

.validation-error {
  padding: 10px 14px;
  font-size: 12px; font-weight: 500;
  color: var(--color-status-error);
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-status-error-border);
  border-radius: 8px;
  display: flex; align-items: center; gap: 6px;
}

/* ── 操作栏 ── */
.action-bar {
  margin-top: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 0 4px;
  background: linear-gradient(180deg, transparent 0%, var(--color-bg-primary) 30%, var(--color-bg-primary) 100%);
  border-top: 1px solid transparent;
  border-image: linear-gradient(90deg, transparent 0%, var(--color-status-purple-soft) 50%, transparent 100%) 1;
  position: sticky;
  bottom: 0;
  z-index: 2;
}

.task-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 2px;
}
.name-input-icon {
  color: var(--color-status-purple);
  opacity: 0.4;
  flex-shrink: 0;
}
.task-name-input {
  flex: 1;
  padding: 8px 12px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 8px;
  color: var(--color-text-heading);
  font-size: 12.5px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
}
.task-name-input::placeholder {
  color: var(--color-text-placeholder);
  font-size: 11.5px;
}
.task-name-input:focus {
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-brand-primary-soft);
}

.generate-btn {
  padding: 12px 24px;
  background: linear-gradient(135deg, var(--color-status-purple) 0%, #7c3aed 100%);
  color: #fff;
  border: none;
  border-radius: 10px;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative;
  overflow: hidden;
  box-shadow:
    0 4px 16px var(--color-status-purple-soft),
    inset 0 1px 0 rgba(255, 255, 255, 0.2);
}
.generate-btn::before {
  content: '';
  position: absolute;
  top: 0; left: -100%;
  width: 100%; height: 100%;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.15), transparent);
  transition: left 0.4s;
}
.generate-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow:
    0 8px 28px rgba(124, 58, 237, 0.35),
    inset 0 1px 0 rgba(255, 255, 255, 0.25);
}
.generate-btn:hover:not(:disabled)::before {
  left: 100%;
}
.generate-btn:active:not(:disabled) {
  transform: translateY(0);
  box-shadow: 0 2px 8px rgba(124, 58, 237, 0.3);
}
.generate-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  box-shadow: none;
}
.generate-btn:disabled::before { display: none; }

.spinner-icon {
  animation: spin 1.5s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.btn-content {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  position: relative;
  z-index: 1;
}
.btn-icon {
  flex-shrink: 0;
}
.btn-label {
  letter-spacing: 0.4px;
}
</style>
