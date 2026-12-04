<!-- frontend/src/features/creative/components/param-fields/NumberParam.vue -->
<script setup lang="ts">
import type { TemplateParam } from '@/features/creative/types'

interface Props {
  param: TemplateParam
  value: any
}

const props = defineProps<Props>()
const emit = defineEmits<{
  update: [key: string, value: any]
}>()

function onInput(v: number) {
  emit('update', props.param.key, v)
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <input
      type="number"
      class="param-input"
      :value="value"
      :min="param.min"
      :max="param.max"
      :step="param.step || 1"
      @input="onInput(Number(($event.target as HTMLInputElement).value))"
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

.param-input {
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
.param-input:focus {
  outline: none;
  border-color: var(--color-primary-400);
  background: var(--color-bg-input-hover);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}
</style>
