<!--
  C5.4 — PatrolStatusBadge.vue
  Read-only color-coded badge for patrol status: pass / warn / block
  Blueprint ref: §C5.4 Read-only Patrol UI
-->
<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle, AlertTriangle, ShieldX } from 'lucide-vue-next'

interface Props {
  status: 'pass' | 'warn' | 'block'
  size?: 'sm' | 'md'
  showLabel?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  size: 'md',
  showLabel: true,
})

const statusConfig = computed(() => {
  switch (props.status) {
    case 'pass':
      return { icon: CheckCircle, color: 'text-green-600', bg: 'bg-green-50', border: 'border-green-200', label: 'PASS' }
    case 'warn':
      return { icon: AlertTriangle, color: 'text-yellow-600', bg: 'bg-yellow-50', border: 'border-yellow-200', label: 'WARN' }
    case 'block':
      return { icon: ShieldX, color: 'text-red-600', bg: 'bg-red-50', border: 'border-red-200', label: 'BLOCK' }
  }
})

const sizeClass = computed(() => props.size === 'sm' ? 'text-xs px-2 py-0.5' : 'text-sm px-3 py-1')
</script>

<template>
  <span
    :class="[statusConfig.bg, statusConfig.color, statusConfig.border, sizeClass]"
    class="inline-flex items-center gap-1 rounded-full border font-medium"
  >
    <component :is="statusConfig.icon" :class="props.size === 'sm' ? 'w-3 h-3' : 'w-4 h-4'" />
    <span v-if="showLabel">{{ statusConfig.label }}</span>
  </span>
</template>
