<!-- frontend/src/features/creative/components/param-fields/SeedParam.vue -->
<script setup lang="ts">
import type { TemplateParam } from '@/features/creative/types'

interface Props {
  param: TemplateParam
  value: any
}

import { Dices } from 'lucide-vue-next'

const props = defineProps<Props>()
const emit = defineEmits<{
  update: [key: string, value: any]
}>()

function onInput(v: number) {
  emit('update', props.param.key, v)
}

function randomSeed() {
  onInput(Math.floor(Math.random() * 2147483647))
}
</script>

<template>
  <div class="param-field">
    <label class="param-label">
      {{ param.label }}
      <span v-if="param.description" class="param-hint" :title="param.description">ⓘ</span>
    </label>
    <div class="param-seed-group">
      <input
        type="number"
        class="param-input"
        :value="value"
        @input="onInput(Number(($event.target as HTMLInputElement).value))"
      />
      <button
        type="button"
        class="seed-random-btn"
        title="随机种子"
        @click="randomSeed"
      ><Dices :size="16" /></button>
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

.param-seed-group { display: flex; gap: 8px; }
.param-input {
  flex: 1;
  padding: 8px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  color: var(--color-text-primary);
  font-size: 13px;
  transition: all 0.15s;
}
.param-input:focus {
  outline: none;
  border-color: var(--color-primary-400);
  background: var(--color-bg-input-hover);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}
.seed-random-btn {
  padding: 8px 12px;
  background: color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 30%, transparent);
  border-radius: 6px; color: var(--color-primary-400); cursor: pointer; font-size: 16px;
  transition: all 0.15s;
}
.seed-random-btn:hover { background: color-mix(in srgb, var(--color-primary-500) 20%, transparent); }
</style>
