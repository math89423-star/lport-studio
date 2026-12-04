<!-- frontend/src/features/creative/components/param-fields/TextParam.vue -->
<script setup lang="ts">
import { computed } from 'vue'
import type { TemplateParam } from '@/features/creative/types'

interface Props {
  param: TemplateParam
  value: any
}

const props = defineProps<Props>()
const emit = defineEmits<{
  update: [key: string, value: any]
}>()

const isTextarea = computed(() => {
  // 显式类型标记
  if (props.param.type === 'textarea') return true
  // Scanner 输出的 format 字段
  if (props.param.format === 'textarea' || props.param.format === 'multiline') return true
  // semantic_role 兜底：prompt 类字段始终用 textarea（即使 format 丢失）
  const role = props.param.semantic_role || ''
  if (role.includes('prompt')) return true
  // 注入字段名兜底：CLIPTextEncode 的 text / text_g / text_l 始终用 textarea
  // （兼容旧模板扫描结果中 format / semantic_role 缺失的情况）
  const injectField = props.param.inject?.[0]?.field
  if (injectField && ['text', 'text_g', 'text_l', 'prompt', 'positive', 'negative'].includes(injectField)) return true
  // 内容兜底：长文本或逗号分隔的 tag 串自动用 textarea
  const dv = String(props.value || props.param.default || '')
  if (dv.length > 120) return true
  if (dv.length > 50 && dv.includes(',')) return true
  return false
})

function onInput(v: string) {
  emit('update', props.param.key, v)
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <textarea
      v-if="isTextarea"
      class="param-input param-textarea"
      :rows="6"
      :value="value"
      @input="onInput(($event.target as HTMLTextAreaElement).value)"
    />
    <input
      v-else
      type="text"
      class="param-input"
      :value="value"
      @input="onInput(($event.target as HTMLInputElement).value)"
    />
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

.param-input, .param-textarea {
  padding: 8px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  color: var(--color-text-primary);
  font-size: 13px;
  transition: all 0.15s;
  width: 100%;
  box-sizing: border-box;
}
.param-input:focus, .param-textarea:focus {
  outline: none;
  border-color: var(--color-primary-400);
  background: var(--color-bg-input-hover);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}
.param-textarea { resize: vertical; font-family: inherit; min-height: 72px; max-width: 100%; }
</style>
