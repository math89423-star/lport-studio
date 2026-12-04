<!-- frontend/src/features/creative/components/param-fields/SliderParam.vue -->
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
    <div class="param-slider-group">
      <input
        type="range"
        class="param-slider"
        :value="value"
        :min="param.min"
        :max="param.max"
        :step="param.step || 0.01"
        @input="onInput(Number(($event.target as HTMLInputElement).value))"
      />
      <input
        type="number"
        class="param-slider-value"
        :value="value"
        :min="param.min"
        :max="param.max"
        :step="param.step || 0.01"
        @input="onInput(Number(($event.target as HTMLInputElement).value))"
      />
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

.param-slider-group { display: flex; gap: 12px; align-items: center; }
.param-slider {
  flex: 1; height: 6px; background: color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  border-radius: 3px; outline: none; -webkit-appearance: none;
}
.param-slider::-webkit-slider-thumb {
  -webkit-appearance: none; width: 16px; height: 16px;
  background: var(--color-primary-400); border-radius: 50%; cursor: pointer;
}
.param-slider-value {
  width: 80px; padding: 6px 8px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px; color: var(--color-text-primary); font-size: 13px; text-align: center;
}
</style>
