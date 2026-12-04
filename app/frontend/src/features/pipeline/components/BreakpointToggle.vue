<!-- BreakpointToggle — 节点断点开关小按钮 Phase 5+6 -->

<template>
  <button
    class="breakpoint-toggle"
    :class="{ active: modelValue, loading: isLoading }"
    :title="isLoading ? '操作中...' : modelValue ? '取消断点 (暂停)' : '设置断点 (在此节点后暂停)'"
    :disabled="isLoading"
    @click.stop="$emit('update:modelValue', !modelValue)"
  >
    <Loader v-if="isLoading" :size="13" class="spin" />
    <CircleDot v-else :size="14" />
  </button>
</template>

<script setup lang="ts">
import { CircleDot, Loader } from 'lucide-vue-next'

defineProps<{ modelValue: boolean; isLoading?: boolean }>()
defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()
</script>

<style scoped>
.breakpoint-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: #6b7280;
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.breakpoint-toggle:hover {
  background: rgba(255, 255, 255, 0.06);
  color: #e5e7eb;
}

.breakpoint-toggle.active {
  color: #ef4444;
  background: rgba(239, 68, 68, 0.12);
  box-shadow: 0 0 6px rgba(239, 68, 68, 0.3);
}

.breakpoint-toggle.active:hover {
  color: #f87171;
  background: rgba(239, 68, 68, 0.22);
  box-shadow: 0 0 10px rgba(239, 68, 68, 0.45);
}

.breakpoint-toggle.loading {
  color: #60a5fa;
  cursor: wait;
  opacity: 0.8;
}

.breakpoint-toggle:disabled {
  pointer-events: none;
}

.spin {
  animation: bp-spin 0.8s linear infinite;
}

@keyframes bp-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
