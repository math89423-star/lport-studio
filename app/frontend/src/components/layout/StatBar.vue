<script setup lang="ts">
import type { Component } from 'vue'

export interface StatItem {
  label: string
  value: string | number
  color?: 'primary' | 'success' | 'warning' | 'error' | 'secondary'
  icon?: Component
}

defineProps<{
  items: StatItem[]
  /** 每行列数，默认 4 */
  cols?: number
}>()
</script>

<template>
  <div
    class="stat-bar"
    :style="{ '--stat-cols': cols || 4 }"
  >
    <div
      v-for="(item, i) in items"
      :key="i"
      :class="['stat-bar__card', `stat-bar__card--${item.color || 'primary'}`]"
    >
      <div class="stat-bar__label">
        <component v-if="item.icon" :is="item.icon" :size="14" class="stat-bar__label-icon" />
        {{ item.label }}
      </div>
      <div class="stat-bar__value">{{ item.value }}</div>
    </div>
  </div>
</template>

<style scoped>
.stat-bar {
  display: grid;
  grid-template-columns: repeat(var(--stat-cols, 4), 1fr);
  gap: var(--spacing-4);
  margin-bottom: var(--spacing-6);
}

.stat-bar__card {
  background: var(--color-bg-glass);
  backdrop-filter: blur(var(--blur-base));
  border-radius: var(--radius-lg);
  padding: var(--spacing-4);
  border: 1px solid var(--color-border-secondary);
}

.stat-bar__card--primary {
  border-color: var(--color-brand-primary-soft);
}

.stat-bar__card--success {
  border-color: rgba(0, 255, 136, 0.2);
}

.stat-bar__card--warning {
  border-color: rgba(255, 187, 0, 0.2);
}

.stat-bar__card--error {
  border-color: rgba(255, 0, 85, 0.2);
}

.stat-bar__card--secondary {
  border-color: rgba(255, 0, 170, 0.2);
}

.stat-bar__label {
  font-size: var(--font-size-sm);
  color: var(--color-text-quaternary);
  margin-bottom: var(--spacing-1);
  display: flex;
  align-items: center;
  gap: var(--spacing-1);
}

.stat-bar__label-icon {
  opacity: 0.6;
}

.stat-bar__value {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
}

.stat-bar__card--primary .stat-bar__value { color: var(--color-primary-400); }
.stat-bar__card--success .stat-bar__value { color: var(--color-success-400); }
.stat-bar__card--warning .stat-bar__value { color: var(--color-warning-400); }
.stat-bar__card--error .stat-bar__value { color: var(--color-error-400); }
.stat-bar__card--secondary .stat-bar__value { color: var(--color-secondary-400); }
</style>
