<!-- frontend/src/features/creative/components/param-fields/BooleanParam.vue -->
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

function onInput(v: boolean) {
  emit('update', props.param.key, v)
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <label class="param-checkbox">
      <input
        type="checkbox"
        :checked="!!value"
        @change="onInput(($event.target as HTMLInputElement).checked)"
      />
      <span class="checkbox-label">启用</span>
    </label>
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

.param-checkbox { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.param-checkbox input[type="checkbox"] { width: 18px; height: 18px; cursor: pointer; }
.checkbox-label { font-size: 13px; color: var(--color-text-secondary); }
</style>
