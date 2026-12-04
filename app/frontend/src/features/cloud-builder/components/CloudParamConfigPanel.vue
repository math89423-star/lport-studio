<script setup lang="ts">
import type { ExposedParam } from '@/features/templates/types'

interface Props {
  params: ExposedParam[]
}

defineProps<Props>()

const emit = defineEmits<{
  toggleVisibility: [key: string]
  updateParam: [key: string, updates: Partial<ExposedParam>]
  addCustom: []
  removeCustom: [key: string]
}>()

const PARAM_TYPE_OPTIONS = [
  { value: 'text', label: '文本' },
  { value: 'textarea', label: '长文本' },
  { value: 'number', label: '数字' },
  { value: 'select', label: '下拉选择' },
  { value: 'slider', label: '滑块' },
  { value: 'checkbox', label: '开关' },
  { value: 'image_upload', label: '单图上传' },
  { value: 'image_array', label: '多图上传' },
]

const BUILTIN_KEYS = [
  'prompt', 'size', 'quality', 'format', 'n', 'background', 'moderation',
  'reference_images', 'mask_image', 'model',
]

function isBuiltin(key: string) {
  return BUILTIN_KEYS.includes(key)
}

function formatOptions(options?: string[]) {
  return options?.join(', ') || ''
}

function parseOptions(str: string): string[] {
  return str.split(',').map(s => s.trim()).filter(Boolean)
}
</script>

<template>
  <div class="cloud-param-panel">
    <div class="panel-header">
      <span class="panel-title">参数配置</span>
      <span class="param-count">{{ params.filter(p => !p.hidden).length }} / {{ params.length }} 可见</span>
    </div>

    <div class="param-list">
      <div
        v-for="param in params"
        :key="param.key"
        :class="['param-card', { 'is-hidden': param.hidden }]"
      >
        <div class="card-header">
          <div class="card-left">
            <span class="param-key">{{ param.key }}</span>
            <span v-if="isBuiltin(param.key)" class="badge builtin">内置</span>
            <span v-else class="badge custom">自定义</span>
            <span v-if="(param as any).required" class="badge required">必填</span>
          </div>
          <div class="card-actions">
            <button
              class="btn-icon"
              :title="param.hidden ? '显示参数' : '隐藏参数'"
              @click="emit('toggleVisibility', param.key)"
            >
              {{ param.hidden ? '👁️‍🗨️' : '🙈' }}
            </button>
            <button
              v-if="!isBuiltin(param.key)"
              class="btn-icon btn-delete"
              title="删除参数"
              @click="emit('removeCustom', param.key)"
            >
              ✕
            </button>
          </div>
        </div>

        <div v-if="!param.hidden" class="card-body">
          <div class="field-row">
            <label>标签</label>
            <input
              type="text"
              :value="param.label"
              class="field-input"
              @input="emit('updateParam', param.key, { label: ($event.target as HTMLInputElement).value })"
            />
          </div>

          <div class="field-row" v-if="!isBuiltin(param.key)">
            <label>Key</label>
            <input
              type="text"
              :value="param.key"
              class="field-input"
              @input="emit('updateParam', param.key, { key: ($event.target as HTMLInputElement).value })"
            />
          </div>

          <div class="field-row">
            <label>类型</label>
            <select
              :value="param.type"
              class="field-select"
              :disabled="isBuiltin(param.key)"
              @change="emit('updateParam', param.key, { type: ($event.target as HTMLSelectElement).value })"
            >
              <option v-for="opt in PARAM_TYPE_OPTIONS" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </div>

          <div class="field-row" v-if="param.type === 'select' && param.options">
            <label>选项</label>
            <input
              type="text"
              :value="formatOptions(param.options)"
              class="field-input"
              placeholder="逗号分隔"
              :disabled="isBuiltin(param.key)"
              @change="emit('updateParam', param.key, { options: parseOptions(($event.target as HTMLInputElement).value) })"
            />
          </div>

          <div class="field-row" v-if="param.type !== 'image_upload' && param.type !== 'image_array'">
            <label>默认值</label>
            <select
              v-if="param.type === 'select' && param.options"
              :value="param.default"
              class="field-select"
              @change="emit('updateParam', param.key, { default: ($event.target as HTMLSelectElement).value })"
            >
              <option v-for="opt in param.options" :key="opt" :value="opt">{{ opt }}</option>
            </select>
            <input
              v-else-if="param.type === 'number' || param.type === 'slider'"
              type="number"
              :value="param.default"
              :min="param.min"
              :max="param.max"
              :step="param.step"
              class="field-input"
              @input="emit('updateParam', param.key, { default: Number(($event.target as HTMLInputElement).value) })"
            />
            <textarea
              v-else-if="param.type === 'textarea'"
              :value="param.default"
              class="field-textarea"
              rows="2"
              @input="emit('updateParam', param.key, { default: ($event.target as HTMLTextAreaElement).value })"
            />
            <input
              v-else
              type="text"
              :value="param.default"
              class="field-input"
              @input="emit('updateParam', param.key, { default: ($event.target as HTMLInputElement).value })"
            />
          </div>

          <div class="field-row" v-if="param.type === 'number' || param.type === 'slider' || param.type === 'image_array'">
            <label>{{ param.type === 'image_array' ? '张数' : '范围' }}</label>
            <div class="range-inputs">
              <input
                type="number"
                :value="param.min"
                class="field-input small"
                :placeholder="param.type === 'image_array' ? '最少' : '最小'"
                @input="emit('updateParam', param.key, { min: Number(($event.target as HTMLInputElement).value) })"
              />
              <span class="range-sep">~</span>
              <input
                type="number"
                :value="param.max"
                class="field-input small"
                :placeholder="param.type === 'image_array' ? '最多' : '最大'"
                @input="emit('updateParam', param.key, { max: Number(($event.target as HTMLInputElement).value) })"
              />
            </div>
          </div>

          <div class="field-row">
            <label>说明</label>
            <input
              type="text"
              :value="param.description || ''"
              class="field-input"
              placeholder="可选"
              @input="emit('updateParam', param.key, { description: ($event.target as HTMLInputElement).value })"
            />
          </div>
        </div>
      </div>
    </div>

    <button class="btn-add" @click="emit('addCustom')">
      + 添加自定义字段
    </button>
  </div>
</template>

<style scoped>
.cloud-param-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 4px;
}

.panel-title {
  font-size: 14px;
  font-weight: 600;
  color: #e0e0e0;
}

.param-count {
  font-size: 12px;
  color: #888;
}

.param-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 60vh;
  overflow-y: auto;
  padding-right: 4px;
}

.param-card {
  background: rgba(0, 0, 0, 0.25);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  padding: 10px 12px;
  transition: all 0.2s;
}

.param-card:hover {
  border-color: var(--color-brand-primary-soft);
}

.param-card.is-hidden {
  opacity: 0.45;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}

.card-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.param-key {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-brand-primary);
  font-family: monospace;
}

.badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
}

.badge.builtin {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.badge.custom {
  background: rgba(168, 85, 247, 0.2);
  color: #c084fc;
}

.badge.required {
  background: rgba(239, 68, 68, 0.2);
  color: #f87171;
}

.card-actions {
  display: flex;
  gap: 4px;
}

.btn-icon {
  background: none;
  border: none;
  cursor: pointer;
  font-size: 14px;
  padding: 2px 4px;
  border-radius: 4px;
  transition: background 0.15s;
}

.btn-icon:hover {
  background: rgba(255, 255, 255, 0.1);
}

.btn-delete {
  color: #f87171;
  font-size: 12px;
}

.card-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.field-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.field-row label {
  width: 52px;
  flex-shrink: 0;
  font-size: 11px;
  color: #999;
  text-align: right;
}

.field-input {
  flex: 1;
  padding: 5px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  color: #fff;
  font-size: 12px;
  transition: border-color 0.2s;
}

.field-input:focus {
  outline: none;
  border-color: var(--color-brand-primary);
}

.field-input.small {
  width: 80px;
  flex: none;
}

.field-input:disabled, .field-select:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.field-select {
  flex: 1;
  padding: 5px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  color: #fff;
  font-size: 12px;
  transition: border-color 0.2s;
}

.field-select:focus {
  outline: none;
  border-color: var(--color-brand-primary);
}

.field-textarea {
  flex: 1;
  padding: 5px 8px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  color: #fff;
  font-size: 12px;
  resize: vertical;
  font-family: inherit;
}

.field-textarea:focus {
  outline: none;
  border-color: var(--color-brand-primary);
}

.range-inputs {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
}

.range-sep {
  color: #666;
  font-size: 12px;
}

.btn-add {
  width: 100%;
  padding: 10px;
  background: rgba(168, 85, 247, 0.1);
  border: 1px dashed rgba(168, 85, 247, 0.4);
  border-radius: 8px;
  color: #c084fc;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-add:hover {
  background: rgba(168, 85, 247, 0.2);
  border-color: rgba(168, 85, 247, 0.6);
}
</style>
